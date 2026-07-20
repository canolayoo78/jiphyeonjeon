"""
BGE-M3 + LangGraph 임베딩 파이프라인 (파일 동기화 지원)
========================================================

documents/ 디렉토리를 스캔해서
1) 삭제된 파일과 매칭되는 데이터는 pgvector에서 자동 삭제(Sync)
2) 새로 추가되었거나 내용이 바뀐 파일만 골라서
3) 로드(Load) -> 4) 청킹(Chunk) -> 5) 임베딩(Embed) -> 6) pgvector 저장(Store)
순서로 처리하는 파이프라인을 LangGraph의 StateGraph로 구현한 예제.

핵심 아이디어: "청크가 어느 파일에서 왔는지" 추적하기
------------------------------------------------------
각 청크를 저장할 때 그 청크의 출처(원본 파일)를 알 수 있도록
`source_id` 컬럼에 파일의 절대경로를 함께 저장한다.

이렇게 원본 파일과 청크를 source_id로 연결해두면:
- 원본 파일이 디렉토리에서 삭제됐을 때 -> source_id가 일치하는 행들을 찾아 삭제할 수 있고
- 원본 파일 내용이 수정됐을 때 -> 기존 source_id의 행들을 지우고 새로 임베딩해서 넣을 수 있고
- 원본 파일이 그대로일 때 -> 이미 처리된 파일이므로 다시 임베딩하지 않고 건너뛸 수 있다.

파일이 "그대로인지 / 바뀌었는지"는 파일의 수정시각(mtime)을 함께 저장해뒀다가
비교하는 방식으로 판단한다.

- 임베딩 모델: BAAI/bge-m3 (sentence-transformers를 통해 로드, dense 벡터 1024차원 사용)
- 벡터 DB: PostgreSQL + pgvector 확장

실행 전 준비사항
-----------------
1. PostgreSQL이 실행 중이어야 하고, pgvector 확장을 사용할 수 있어야 한다.
   (기존 pgvector_test.py와 동일한 접속 정보를 사용: postgres/postgres/password)
2. 처음 실행 시 BAAI/bge-m3 모델(약 2GB)을 허깅페이스에서 다운로드하므로
   인터넷 연결과 다소의 시간이 필요하다. (한 번 받으면 캐시되어 이후에는 빠르다)
3. venv를 사용 중이라면 아래 패키지가 설치되어 있어야 한다.
   pip install langgraph sentence-transformers psycopg2-binary pgvector
"""

import os
from typing import TypedDict, List, Dict

import psycopg2
from pgvector.psycopg2 import register_vector
from sentence_transformers import SentenceTransformer

from langgraph.graph import StateGraph, START, END


# ---------------------------------------------------------------------------
# 0. 설정값 모음
# ---------------------------------------------------------------------------

# 이 스크립트는 프로젝트 루트의 bge_m3/ 폴더 안에 있고, documents/ 폴더는
# 그 옆(루트)에 있다. "documents"처럼 상대경로만 쓰면 파이썬을 어느
# 위치에서 실행하느냐(cwd)에 따라 경로를 못 찾을 수 있으므로,
# 이 파일(__file__) 기준으로 절대경로를 계산해서 실행 위치와 무관하게 만든다.
_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
_PROJECT_ROOT = os.path.dirname(_THIS_DIR)  # bge_m3/ 의 부모 = 프로젝트 루트
DOCUMENT_DIR = os.path.join(_PROJECT_ROOT, "documents")

# documents/ 안에서 이 확장자를 가진 파일들만 대상으로 처리한다.
# (documents/ 폴더에는 sample.pptx도 있는데, 그건 별도의 test/pipeline.py가
#  처리하는 파일이라 이 파이프라인에서는 건드리지 않기 위해 확장자로 걸러낸다.)
TARGET_EXTENSIONS = {".txt"}

# 청킹(Chunking) 설정
# - CHUNK_SIZE: 한 청크에 들어갈 최대 글자 수
# - CHUNK_OVERLAP: 청크끼리 겹치게 할 글자 수 (문맥이 잘리는 것을 완화하기 위함)
CHUNK_SIZE = 200
CHUNK_OVERLAP = 30

# BGE-M3 모델 이름과 임베딩 차원 수
# bge-m3의 dense 벡터 차원은 1024로 고정되어 있다.
EMBEDDING_MODEL_NAME = "BAAI/bge-m3"
EMBEDDING_DIM = 1024

# pgvector에 저장할 테이블 이름
TABLE_NAME = "bge_m3_docs"

# 기존 실습 파일들과 동일한 PostgreSQL 접속 정보
DB_CONFIG = dict(
    dbname="postgres",
    user="postgres",
    password="password",
    host="localhost",
    port="5432",
)


# ---------------------------------------------------------------------------
# 1. LangGraph에서 노드 사이를 오갈 "상태(State)" 정의
# ---------------------------------------------------------------------------
# LangGraph의 각 노드(함수)는 State를 입력받아, 변경하고 싶은 필드만 담은
# dict를 반환한다. 그러면 LangGraph가 알아서 State에 병합해준다.
#
# 이번 버전은 문서 "하나"가 아니라 디렉토리 안의 "여러" 파일을 다루기 때문에,
# 파일 하나하나의 정보를 source_id(파일 절대경로) 기준으로 딕셔너리에 담아 옮긴다.
class FileInfo(TypedDict):
    source_id: str   # 파일의 절대경로. 이 청크가 "어디서 왔는지"를 나타내는 고유 ID로 사용한다.
    mtime: float      # 파일의 최종 수정시각(epoch seconds). 파일이 바뀌었는지 감지하는 용도.


class PipelineState(TypedDict):
    current_files: List[FileInfo]              # 지금 documents/ 안에 실제로 존재하는 파일들
    deleted_count: int                          # sync 단계에서 삭제된 청크 수
    targets: List[FileInfo]                     # 이번에 새로 (재)임베딩해야 할 파일들
    raw_texts: Dict[str, str]                    # source_id -> 원본 텍스트
    chunks_by_source: Dict[str, List[str]]       # source_id -> 청크 리스트
    embeddings_by_source: Dict[str, List[List[float]]]  # source_id -> 임베딩 리스트
    saved_count: int                             # 새로 저장된 청크 수


def _get_connection():
    """DB 커넥션을 만들고 pgvector 어댑터를 등록해서 반환하는 헬퍼."""
    conn = psycopg2.connect(**DB_CONFIG)
    register_vector(conn)
    return conn


# ---------------------------------------------------------------------------
# 2. 노드 함수 정의
#    LangGraph의 노드는 "State를 받아서 -> 갱신할 필드만 dict로 반환"하는 함수다.
# ---------------------------------------------------------------------------

def ensure_table_node(state: PipelineState) -> dict:
    """
    [노드 1] 테이블 준비
    bge_m3_docs 테이블이 없으면 새로 만든다.
    이미 있는데 source_id 컬럼이 없는 옛날 스키마라면(이전 실습 버전),
    스키마가 다르므로 한 번 지우고 새 스키마로 다시 만든다.
    (source_id로 원본 파일을 추적하려면 이 컬럼이 반드시 있어야 하기 때문)
    """
    conn = psycopg2.connect(**DB_CONFIG)
    cur = conn.cursor()

    cur.execute("CREATE EXTENSION IF NOT EXISTS vector;")

    cur.execute(
        "SELECT column_name FROM information_schema.columns WHERE table_name = %s;",
        (TABLE_NAME,),
    )
    existing_columns = {row[0] for row in cur.fetchall()}

    if existing_columns and "source_id" not in existing_columns:
        print(f"      기존 {TABLE_NAME} 테이블이 옛날 스키마라 재생성합니다 (source_id 컬럼 없음).")
        cur.execute(f"DROP TABLE {TABLE_NAME};")
        existing_columns = set()

    if not existing_columns:
        cur.execute(f"""
            CREATE TABLE {TABLE_NAME} (
                id serial PRIMARY KEY,
                source_id text NOT NULL,        -- 이 청크가 유래한 원본 파일의 절대경로
                source_mtime double precision NOT NULL,  -- 처리 시점의 파일 수정시각 (변경 감지용)
                content text NOT NULL,
                embedding vector({EMBEDDING_DIM})
            );
        """)
        # source_id로 자주 검색/삭제하므로 인덱스를 걸어둔다.
        cur.execute(f"""
            CREATE INDEX IF NOT EXISTS idx_{TABLE_NAME}_source_id
            ON {TABLE_NAME} (source_id);
        """)

    conn.commit()
    cur.close()
    conn.close()
    return {}


def scan_directory_node(state: PipelineState) -> dict:
    """
    [노드 2] 디렉토리 스캔
    documents/ 안에서 TARGET_EXTENSIONS에 해당하는 파일들을 찾아서,
    각 파일의 절대경로(source_id)와 수정시각(mtime)을 수집한다.
    """
    print(f"[1/6] {DOCUMENT_DIR} 디렉토리 스캔 중...")

    current_files: List[FileInfo] = []
    if os.path.isdir(DOCUMENT_DIR):
        for name in sorted(os.listdir(DOCUMENT_DIR)):
            path = os.path.join(DOCUMENT_DIR, name)
            if not os.path.isfile(path):
                continue
            ext = os.path.splitext(name)[1].lower()
            if ext not in TARGET_EXTENSIONS:
                continue

            current_files.append({
                "source_id": os.path.abspath(path),
                "mtime": os.path.getmtime(path),
            })

    print(f"      -> 대상 파일 {len(current_files)}개 발견: "
          f"{[os.path.basename(f['source_id']) for f in current_files]}")
    return {"current_files": current_files}


def sync_deleted_node(state: PipelineState) -> dict:
    """
    [노드 3] 삭제된 파일 동기화
    DB에는 남아있지만(source_id 존재) 실제 디렉토리에는 더 이상 없는 파일의
    청크들을 찾아서 삭제한다. -> "파일이 삭제되면 그 데이터도 DB에서 삭제"를
    구현하는 핵심 부분.
    """
    print("[2/6] 삭제된 파일과 매칭되는 데이터 정리 중...")

    current_ids = {f["source_id"] for f in state["current_files"]}

    conn = _get_connection()
    cur = conn.cursor()

    cur.execute(f"SELECT DISTINCT source_id FROM {TABLE_NAME};")
    stored_ids = {row[0] for row in cur.fetchall()}

    # DB에는 있는데 지금 디렉토리에는 없는 source_id = 원본 파일이 삭제된 것
    removed_ids = stored_ids - current_ids

    deleted_count = 0
    for source_id in removed_ids:
        cur.execute(f"DELETE FROM {TABLE_NAME} WHERE source_id = %s;", (source_id,))
        deleted_count += cur.rowcount
        print(f"      -> 원본 파일 삭제 감지: {os.path.basename(source_id)} "
              f"({cur.rowcount}개 청크 삭제)")

    conn.commit()
    cur.close()
    conn.close()

    if not removed_ids:
        print("      -> 삭제된 파일 없음")

    return {"deleted_count": deleted_count}


def filter_targets_node(state: PipelineState) -> dict:
    """
    [노드 4] (재)처리 대상 선별
    이미 같은 mtime으로 저장되어 있는 파일은 건너뛰고,
    - DB에 아예 없는 파일(신규)
    - mtime이 달라진 파일(수정됨)
    만 targets로 골라낸다. 불필요한 재임베딩(비용/시간)을 피하기 위함이다.
    """
    print("[3/6] 새로 처리할 파일 확인 중...")

    conn = _get_connection()
    cur = conn.cursor()
    cur.execute(f"SELECT DISTINCT source_id, source_mtime FROM {TABLE_NAME};")
    stored_mtime = {row[0]: row[1] for row in cur.fetchall()}
    cur.close()
    conn.close()

    targets: List[FileInfo] = []
    for f in state["current_files"]:
        prev_mtime = stored_mtime.get(f["source_id"])
        if prev_mtime is None:
            print(f"      -> 신규 파일: {os.path.basename(f['source_id'])}")
            targets.append(f)
        elif abs(prev_mtime - f["mtime"]) > 1e-6:
            print(f"      -> 수정된 파일: {os.path.basename(f['source_id'])}")
            targets.append(f)

    if not targets:
        print("      -> (재)처리할 파일 없음, 모두 최신 상태")

    return {"targets": targets}


def load_and_chunk_node(state: PipelineState) -> dict:
    """
    [노드 5] 문서 로드 + 청킹
    targets에 있는 파일들만 읽어서, CHUNK_SIZE/CHUNK_OVERLAP 기준으로
    슬라이딩 윈도우 방식으로 청크를 만든다.

    (외부 라이브러리 없이 직접 구현한 아주 단순한 방식.
     실제 서비스에서는 문장/문단 단위를 고려하는 langchain의
     RecursiveCharacterTextSplitter 등을 사용하는 것이 더 일반적이다.)
    """
    print("[4/6] 문서 로드 및 청킹 중...")

    chunks_by_source: Dict[str, List[str]] = {}

    for f in state["targets"]:
        source_id = f["source_id"]

        with open(source_id, "r", encoding="utf-8") as fp:
            raw_text = fp.read()

        # 빈 줄이 여러 번 겹치는 부분을 정리해서 순수 텍스트만 남긴다.
        cleaned = "\n".join(line.strip() for line in raw_text.splitlines() if line.strip())

        chunks: List[str] = []
        start = 0
        text_len = len(cleaned)

        while start < text_len:
            end = start + CHUNK_SIZE
            chunk = cleaned[start:end].strip()
            if chunk:
                chunks.append(chunk)

            if end >= text_len:
                break

            # 다음 청크 시작 위치를 CHUNK_OVERLAP 만큼 앞으로 당겨서 겹치게 만든다.
            start = end - CHUNK_OVERLAP

        chunks_by_source[source_id] = chunks
        print(f"      -> {os.path.basename(source_id)}: {len(chunks)}개 청크 생성")

    return {"chunks_by_source": chunks_by_source}


def embed_chunks_node(state: PipelineState) -> dict:
    """
    [노드 6] 임베딩(Embedding)
    BGE-M3 모델을 이용해 각 청크를 1024차원 dense 벡터로 변환한다.

    참고: BGE-M3는 dense / sparse / multi-vector(ColBERT) 세 종류의 임베딩을
    동시에 지원하는 모델이지만, 여기서는 가장 널리 쓰이는 dense 벡터만 사용한다.
    """
    chunks_by_source = state["chunks_by_source"]

    if not chunks_by_source:
        print("[5/6] 새로 임베딩할 청크가 없어 건너뜁니다.")
        return {"embeddings_by_source": {}}

    print("[5/6] BGE-M3 모델 로드 및 임베딩 중... "
          "(최초 실행 시 다운로드로 시간이 걸릴 수 있음)")
    model = SentenceTransformer(EMBEDDING_MODEL_NAME)

    embeddings_by_source: Dict[str, List[List[float]]] = {}
    for source_id, chunks in chunks_by_source.items():
        # normalize_embeddings=True로 벡터를 정규화하면, 이후 코사인 유사도 검색을
        # 내적(dot product)만으로 계산할 수 있어 pgvector에서 다루기 편해진다.
        embeddings = model.encode(
            chunks,
            normalize_embeddings=True,
            show_progress_bar=False,
        ).tolist()
        embeddings_by_source[source_id] = embeddings
        print(f"      -> {os.path.basename(source_id)}: {len(embeddings)}개 벡터 생성 "
              f"(차원: {len(embeddings[0])})")

    return {"embeddings_by_source": embeddings_by_source}


def store_to_pgvector_node(state: PipelineState) -> dict:
    """
    [노드 7] pgvector 저장
    각 파일(source_id)마다 (content, embedding, source_id, source_mtime)을 저장한다.

    같은 파일을 다시 처리하는 경우(파일 내용이 바뀌어서 targets에 다시 포함된 경우)
    기존 청크가 남아있으면 새 청크와 뒤섞여 중복이 생기므로, 저장 전에 해당
    source_id의 기존 행을 먼저 지우고 새로 넣는다(= upsert).
    """
    embeddings_by_source = state["embeddings_by_source"]
    chunks_by_source = state["chunks_by_source"]
    mtime_by_source = {f["source_id"]: f["mtime"] for f in state["targets"]}

    if not embeddings_by_source:
        print("[6/6] 새로 저장할 데이터가 없어 건너뜁니다.")
        return {"saved_count": 0}

    print(f"[6/6] pgvector에 저장 중... (테이블: {TABLE_NAME})")

    conn = _get_connection()
    cur = conn.cursor()

    saved_count = 0
    for source_id, embeddings in embeddings_by_source.items():
        chunks = chunks_by_source[source_id]
        mtime = mtime_by_source[source_id]

        # 같은 파일의 이전 청크를 먼저 삭제 (수정된 파일을 재처리하는 경우 대비)
        cur.execute(f"DELETE FROM {TABLE_NAME} WHERE source_id = %s;", (source_id,))

        for content, embedding in zip(chunks, embeddings):
            cur.execute(
                f"""
                INSERT INTO {TABLE_NAME} (source_id, source_mtime, content, embedding)
                VALUES (%s, %s, %s, %s);
                """,
                (source_id, mtime, content, embedding),
            )
            saved_count += 1

        print(f"      -> {os.path.basename(source_id)}: {len(chunks)}개 청크 저장")

    conn.commit()
    cur.close()
    conn.close()

    return {"saved_count": saved_count}


# ---------------------------------------------------------------------------
# 3. LangGraph 그래프 구성
#    노드들을 등록하고, 아래 순서로 순차 실행되도록 엣지(edge)를 연결한다.
#    START -> ensure_table -> scan_directory -> sync_deleted -> filter_targets
#           -> load_and_chunk -> embed_chunks -> store_to_pgvector -> END
# ---------------------------------------------------------------------------

def build_graph():
    graph = StateGraph(PipelineState)

    graph.add_node("ensure_table", ensure_table_node)
    graph.add_node("scan_directory", scan_directory_node)
    graph.add_node("sync_deleted", sync_deleted_node)
    graph.add_node("filter_targets", filter_targets_node)
    graph.add_node("load_and_chunk", load_and_chunk_node)
    graph.add_node("embed_chunks", embed_chunks_node)
    graph.add_node("store_to_pgvector", store_to_pgvector_node)

    graph.add_edge(START, "ensure_table")
    graph.add_edge("ensure_table", "scan_directory")
    graph.add_edge("scan_directory", "sync_deleted")
    graph.add_edge("sync_deleted", "filter_targets")
    graph.add_edge("filter_targets", "load_and_chunk")
    graph.add_edge("load_and_chunk", "embed_chunks")
    graph.add_edge("embed_chunks", "store_to_pgvector")
    graph.add_edge("store_to_pgvector", END)

    return graph.compile()


# ---------------------------------------------------------------------------
# 4. 실행부
# ---------------------------------------------------------------------------

def main():
    app = build_graph()

    initial_state: PipelineState = {
        "current_files": [],
        "deleted_count": 0,
        "targets": [],
        "raw_texts": {},
        "chunks_by_source": {},
        "embeddings_by_source": {},
        "saved_count": 0,
    }

    final_state = app.invoke(initial_state)

    print("\n=== 파이프라인 완료 ===")
    print(f"현재 디렉토리 파일 수: {len(final_state['current_files'])}")
    print(f"삭제되어 정리된 청크 수: {final_state['deleted_count']}")
    print(f"새로 저장된 청크 수: {final_state['saved_count']}")


if __name__ == "__main__":
    main()
