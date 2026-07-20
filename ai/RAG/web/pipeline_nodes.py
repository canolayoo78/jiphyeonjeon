"""
bge_m3_langgraph_pipeline.py에서 langgraph 없이 사용 가능한 노드 함수만 추출.
웹 서버에서 langgraph 의존성(langchain_core → langsmith → xxhash DLL) 없이
인덱싱 파이프라인 단계를 실행하기 위해 분리한 모듈.
"""
import os
from typing import TypedDict, List, Dict

import psycopg2
from pgvector.psycopg2 import register_vector
from pptx import Presentation

# ── 설정 ──────────────────────────────────────────────────────────────────────
_THIS_DIR    = os.path.dirname(os.path.abspath(__file__))
_PROJECT_ROOT = os.path.dirname(_THIS_DIR)
DOCUMENT_DIR = os.path.join(_PROJECT_ROOT, "documents")

TARGET_EXTENSIONS  = {".txt", ".pptx"}
CHUNK_SIZE         = 200
CHUNK_OVERLAP      = 30
EMBEDDING_MODEL_NAME = "BAAI/bge-m3"
EMBEDDING_DIM      = 1024
TABLE_NAME         = "bge_m3_docs"

DB_CONFIG = dict(
    dbname="postgres",
    user="postgres",
    password="password",
    host="localhost",
    port="5432",
)


# ── State TypedDict ────────────────────────────────────────────────────────────
class FileInfo(TypedDict):
    source_id: str
    mtime: float


class PipelineState(TypedDict):
    current_files: List[FileInfo]
    deleted_count: int
    targets: List[FileInfo]
    raw_texts: Dict[str, str]
    chunks_by_source: Dict[str, List[str]]
    embeddings_by_source: Dict[str, List[List[float]]]
    saved_count: int


# ── 헬퍼 ──────────────────────────────────────────────────────────────────────
def _get_connection():
    conn = psycopg2.connect(**DB_CONFIG)
    register_vector(conn)
    return conn


# ── 노드 함수 (langgraph 없이 dict 반환) ──────────────────────────────────────
def ensure_table_node(state: PipelineState) -> dict:
    conn = psycopg2.connect(**DB_CONFIG)
    cur  = conn.cursor()
    cur.execute("CREATE EXTENSION IF NOT EXISTS vector;")
    cur.execute(
        "SELECT column_name FROM information_schema.columns WHERE table_name = %s;",
        (TABLE_NAME,),
    )
    existing = {r[0] for r in cur.fetchall()}

    if existing and "source_id" not in existing:
        cur.execute(f"DROP TABLE {TABLE_NAME};")
        existing = set()

    if not existing:
        cur.execute(f"""
            CREATE TABLE {TABLE_NAME} (
                id           serial PRIMARY KEY,
                source_id    text NOT NULL,
                source_mtime double precision NOT NULL,
                content      text NOT NULL,
                embedding    vector({EMBEDDING_DIM})
            );
        """)
        cur.execute(f"""
            CREATE INDEX IF NOT EXISTS idx_{TABLE_NAME}_source_id
            ON {TABLE_NAME} (source_id);
        """)

    conn.commit()
    cur.close()
    conn.close()
    return {}


def scan_directory_node(state: PipelineState) -> dict:
    current_files: List[FileInfo] = []
    if os.path.isdir(DOCUMENT_DIR):
        for name in sorted(os.listdir(DOCUMENT_DIR)):
            path = os.path.join(DOCUMENT_DIR, name)
            if not os.path.isfile(path):
                continue
            if os.path.splitext(name)[1].lower() not in TARGET_EXTENSIONS:
                continue
            current_files.append({
                "source_id": os.path.abspath(path),
                "mtime": os.path.getmtime(path),
            })
    return {"current_files": current_files}


def sync_deleted_node(state: PipelineState) -> dict:
    current_ids = {f["source_id"] for f in state["current_files"]}
    conn = _get_connection()
    cur  = conn.cursor()
    cur.execute(f"SELECT DISTINCT source_id FROM {TABLE_NAME};")
    stored_ids  = {r[0] for r in cur.fetchall()}
    removed_ids = stored_ids - current_ids

    deleted_count = 0
    for sid in removed_ids:
        cur.execute(f"DELETE FROM {TABLE_NAME} WHERE source_id = %s;", (sid,))
        deleted_count += cur.rowcount

    conn.commit()
    cur.close()
    conn.close()
    return {"deleted_count": deleted_count}


def filter_targets_node(state: PipelineState) -> dict:
    conn = _get_connection()
    cur  = conn.cursor()
    cur.execute(f"SELECT DISTINCT source_id, source_mtime FROM {TABLE_NAME};")
    stored_mtime = {r[0]: r[1] for r in cur.fetchall()}
    cur.close()
    conn.close()

    targets: List[FileInfo] = []
    for f in state["current_files"]:
        prev = stored_mtime.get(f["source_id"])
        if prev is None or abs(prev - f["mtime"]) > 1e-6:
            targets.append(f)

    return {"targets": targets}


def _read_txt(path: str) -> str:
    try:
        with open(path, "r", encoding="utf-8") as fp:
            return fp.read()
    except UnicodeDecodeError:
        with open(path, "r", encoding="cp949") as fp:
            return fp.read()


def _read_pptx(path: str) -> str:
    prs = Presentation(path)
    slide_texts = []
    for slide in prs.slides:
        texts = [
            shape.text.strip() for shape in slide.shapes
            if hasattr(shape, "text") and shape.text.strip()
        ]
        if texts:
            slide_texts.append("\n".join(texts))
    return "\n".join(slide_texts)


def load_and_chunk_node(state: PipelineState) -> dict:
    chunks_by_source: Dict[str, List[str]] = {}
    for f in state["targets"]:
        sid = f["source_id"]
        ext = os.path.splitext(sid)[1].lower()
        raw = _read_pptx(sid) if ext == ".pptx" else _read_txt(sid)

        cleaned = "\n".join(line.strip() for line in raw.splitlines() if line.strip())
        chunks, start, text_len = [], 0, len(cleaned)
        while start < text_len:
            end   = start + CHUNK_SIZE
            chunk = cleaned[start:end].strip()
            if chunk:
                chunks.append(chunk)
            if end >= text_len:
                break
            start = end - CHUNK_OVERLAP

        chunks_by_source[sid] = chunks

    return {"chunks_by_source": chunks_by_source}


def store_to_pgvector_node(state: PipelineState) -> dict:
    embeddings_by_source = state["embeddings_by_source"]
    chunks_by_source     = state["chunks_by_source"]
    mtime_by_source      = {f["source_id"]: f["mtime"] for f in state["targets"]}

    if not embeddings_by_source:
        return {"saved_count": 0}

    conn = _get_connection()
    cur  = conn.cursor()
    saved = 0

    for sid, embeddings in embeddings_by_source.items():
        chunks = chunks_by_source[sid]
        mtime  = mtime_by_source[sid]
        cur.execute(f"DELETE FROM {TABLE_NAME} WHERE source_id = %s;", (sid,))
        for content, emb in zip(chunks, embeddings):
            cur.execute(
                f"""INSERT INTO {TABLE_NAME} (source_id, source_mtime, content, embedding)
                    VALUES (%s, %s, %s, %s);""",
                (sid, mtime, content, emb),
            )
            saved += 1

    conn.commit()
    cur.close()
    conn.close()
    return {"saved_count": saved}
