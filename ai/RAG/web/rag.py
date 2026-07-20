"""
RAG 핵심 로직 - 인덱싱/검색/생성/삭제
"""
import sys
import os
import asyncio
import psycopg2
from pgvector.psycopg2 import register_vector
from sentence_transformers import SentenceTransformer
import httpx

_WEB_DIR = os.path.dirname(os.path.abspath(__file__))
_PROJECT_ROOT = os.path.dirname(_WEB_DIR)

sys.path.insert(0, _WEB_DIR)

from pipeline_nodes import (
    ensure_table_node,
    scan_directory_node,
    sync_deleted_node,
    filter_targets_node,
    load_and_chunk_node,
    store_to_pgvector_node,
    PipelineState,
    DB_CONFIG,
    TABLE_NAME,
    EMBEDDING_MODEL_NAME,
    DOCUMENT_DIR as _DOCUMENT_DIR,
)
from config import GMS_API_KEY, GMS_API_URL, GMS_MODEL, TOP_K

DOCUMENT_DIR = _DOCUMENT_DIR

_model: SentenceTransformer | None = None


def get_model() -> SentenceTransformer:
    global _model
    if _model is None:
        _model = SentenceTransformer(EMBEDDING_MODEL_NAME)
    return _model


def _initial_state() -> PipelineState:
    return {
        "current_files": [], "deleted_count": 0, "targets": [],
        "raw_texts": {}, "chunks_by_source": {}, "embeddings_by_source": {},
        "saved_count": 0,
    }


async def run_indexing_async():
    """인덱싱 파이프라인을 단계별로 실행하는 비동기 제너레이터."""
    state = _initial_state()

    state.update(await asyncio.to_thread(ensure_table_node, state))
    yield {"step": "ensure_table", "status": "done", "message": "테이블 준비 완료"}

    state.update(await asyncio.to_thread(scan_directory_node, state))
    files = [os.path.basename(f["source_id"]) for f in state["current_files"]]
    yield {"step": "scan_directory", "status": "done",
           "message": f"{len(files)}개 파일 발견", "files": files}

    state.update(await asyncio.to_thread(sync_deleted_node, state))
    yield {"step": "sync_deleted", "status": "done",
           "message": f"삭제 동기화 완료 ({state['deleted_count']}개 청크 정리)"}

    state.update(await asyncio.to_thread(filter_targets_node, state))
    targets = [os.path.basename(f["source_id"]) for f in state["targets"]]
    yield {"step": "filter_targets", "status": "done",
           "message": f"{len(targets)}개 파일 처리 대상", "targets": targets}

    state.update(await asyncio.to_thread(load_and_chunk_node, state))
    total = sum(len(v) for v in state["chunks_by_source"].values())
    yield {"step": "load_and_chunk", "status": "done",
           "message": f"청킹 완료 (총 {total}개 청크)"}

    # 미리 로드된 모델로 임베딩 (embed_chunks_node 대신 직접 처리)
    if state["chunks_by_source"]:
        model = get_model()
        embeddings_by_source = {}
        for source_id, chunks in state["chunks_by_source"].items():
            vecs = await asyncio.to_thread(
                lambda c=chunks: model.encode(
                    c, normalize_embeddings=True, show_progress_bar=False
                ).tolist()
            )
            embeddings_by_source[source_id] = vecs
        state["embeddings_by_source"] = embeddings_by_source
    yield {"step": "embed_chunks", "status": "done",
           "message": "BGE-M3 임베딩 완료 (1024차원 dense 벡터)"}

    state.update(await asyncio.to_thread(store_to_pgvector_node, state))
    yield {"step": "store", "status": "done",
           "message": f"pgvector 저장 완료 ({state['saved_count']}개 청크)"}


def search_with_embedding(embedding: list, top_k: int = TOP_K) -> list[dict]:
    """임베딩 벡터로 pgvector에서 유사 청크 검색."""
    conn = psycopg2.connect(**DB_CONFIG)
    register_vector(conn)
    cur = conn.cursor()
    cur.execute(
        f"""
        SELECT id, source_id, content, embedding <=> %s::vector AS distance
        FROM {TABLE_NAME}
        ORDER BY distance ASC
        LIMIT %s;
        """,
        (embedding, top_k),
    )
    rows = cur.fetchall()
    cur.close()
    conn.close()
    return [
        {
            "id": r[0],
            "source": os.path.basename(r[1]),
            "content": r[2],
            "similarity": round(1 - r[3], 4),
        }
        for r in rows
    ]


def generate_answer_sync(query: str, chunks: list) -> str:
    """검색된 청크를 컨텍스트로 GMS LLM에 답변 생성 요청."""
    if not GMS_API_KEY or not GMS_API_URL:
        return "[config.py에 GMS_API_KEY와 GMS_API_URL을 설정해주세요.]"

    context = "\n\n".join(
        f"[출처: {c['source']}]\n{c['content']}" for c in chunks
    )
    messages = [
        {"role": "system", "content": "주어진 참고 문서를 바탕으로 질문에 정확하게 답변해주세요."},
        {"role": "user", "content": f"참고 문서:\n{context}\n\n질문: {query}"},
    ]

    with httpx.Client(timeout=60.0) as client:
        response = client.post(
            GMS_API_URL,
            headers={
                "Authorization": f"Bearer {GMS_API_KEY}",
                "Content-Type": "application/json",
            },
            json={
                "model": GMS_MODEL,
                "messages": messages,
                "max_completion_tokens": 2048,
                "reasoning_effort": "low",
            },
        )
        response.raise_for_status()
        choice = response.json()["choices"][0]
        content = choice["message"]["content"]
        if not content:
            # gpt-5-nano처럼 추론(reasoning) 모델은 max_completion_tokens를
            # 추론 토큰이 먼저 소진하면 답변 없이 잘릴 수 있음(finish_reason=length).
            return f"[답변 생성 실패: 토큰 한도 내에서 답변을 만들지 못했습니다 (finish_reason={choice.get('finish_reason')}). 다시 시도해주세요.]"
        return content


def get_stored_sources() -> list[dict]:
    """DB에 저장된 소스 파일 목록과 청크 수 반환."""
    try:
        conn = psycopg2.connect(**DB_CONFIG)
        register_vector(conn)
        cur = conn.cursor()
        cur.execute(
            f"""
            SELECT source_id, count(*) AS chunk_count
            FROM {TABLE_NAME}
            GROUP BY source_id
            ORDER BY source_id;
            """
        )
        rows = cur.fetchall()
        cur.close()
        conn.close()
        return [
            {"source": os.path.basename(r[0]), "chunk_count": r[1]}
            for r in rows
        ]
    except Exception:
        return []


def delete_source(filename: str) -> dict:
    """pgvector에서 해당 파일의 청크를 삭제하고 documents/에서 파일도 삭제."""
    file_path = os.path.join(DOCUMENT_DIR, filename)
    source_id = os.path.abspath(file_path)

    conn = psycopg2.connect(**DB_CONFIG)
    register_vector(conn)
    cur = conn.cursor()
    cur.execute(f"DELETE FROM {TABLE_NAME} WHERE source_id = %s;", (source_id,))
    deleted_chunks = cur.rowcount
    conn.commit()
    cur.close()
    conn.close()

    file_deleted = False
    if os.path.exists(file_path):
        os.remove(file_path)
        file_deleted = True

    return {
        "success": True,
        "filename": filename,
        "deleted_chunks": deleted_chunks,
        "file_deleted": file_deleted,
    }
