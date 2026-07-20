"""
BGE-M3 + pgvector 검색(Retrieval) 스크립트 (대화형)
================================================

bge_m3_langgraph_pipeline.py로 저장해둔 bge_m3_docs 테이블을 대상으로,
터미널에서 질문을 직접 입력받아 BGE-M3로 임베딩한 뒤 pgvector의 유사도
검색 연산자로 가장 유사한 문장(청크)을 찾아 보여준다.

RAG 파이프라인에서 "저장(Storage)" 다음 단계인 "검색(Retrieval)"에 해당하는 부분이다.

pgvector가 지원하는 거리 연산자
--------------------------------
- <->  : L2(유클리드) 거리, 값이 작을수록 유사
- <#>  : 음의 내적(negative inner product), 값이 작을수록(더 음수일수록) 유사
- <=>  : 코사인 거리(1 - 코사인유사도), 값이 작을수록 유사

파이프라인에서 임베딩할 때 normalize_embeddings=True로 정규화했기 때문에
L2 거리든 코사인 거리든 결과 순위는 동일하다. 여기서는 의미가 가장 직관적인
코사인 거리(<=>)를 사용한다.
"""

import psycopg2
from pgvector.psycopg2 import register_vector
from sentence_transformers import SentenceTransformer

# bge_m3_langgraph_pipeline.py와 동일한 설정을 그대로 재사용한다.
EMBEDDING_MODEL_NAME = "BAAI/bge-m3"
TABLE_NAME = "bge_m3_docs"
DB_CONFIG = dict(
    dbname="postgres",
    user="postgres",
    password="password",
    host="localhost",
    port="5432",
)

# 몇 개까지 참고용으로 보여줄지 (1위가 "가장 유사한 문장"이다)
TOP_K = 3

# 대화형 모드를 끝낼 때 입력할 명령어들
EXIT_COMMANDS = {"exit", "quit", "종료", "q"}

# 원본 파일은 남겨두고, pgvector에서만 특정 파일의 데이터를 지우고 싶을 때 입력할 명령어들.
# (원본 파일을 실제로 지우는 방식은 bge_m3_langgraph_pipeline.py의 sync_deleted_node가
#  처리하고, 이 명령어는 "파일은 그대로 두고 DB 데이터만" 지우고 싶을 때 쓰는 별도 기능이다.)
DELETE_COMMANDS = {"삭제", "delete"}


def search_most_similar(model: SentenceTransformer, conn, query: str, top_k: int = TOP_K):
    """
    질문 문자열 하나를 받아서, pgvector에서 가장 유사한 청크 top_k개를
    (id, content, similarity) 형태로 반환한다. 0번 인덱스가 가장 유사한 문장이다.

    모델(model)과 DB 커넥션(conn)을 매번 새로 만들지 않고 밖에서 받아오는 이유:
    BGE-M3 모델 로딩은 몇 초씩 걸리기 때문에, 대화형으로 질문을 여러 번
    입력받는 상황에서는 한 번만 로드해두고 재사용하는 것이 훨씬 효율적이다.
    """
    # 저장할 때와 동일하게 normalize_embeddings=True로 임베딩해야
    # 코사인 유사도 비교가 의미를 갖는다.
    query_embedding = model.encode(query, normalize_embeddings=True).tolist()

    cur = conn.cursor()
    # <=> 연산자로 코사인 거리를 계산해 오름차순(가장 유사한 것 먼저) 정렬한다.
    # psycopg2가 파이썬 list를 그냥 넘기면 numeric[] 배열로 취급되어
    # vector 타입과 비교하는 <=> 연산자를 찾지 못하므로, %s::vector 로
    # 명시적으로 vector 타입 캐스팅을 해준다.
    cur.execute(
        f"""
        SELECT id, content, embedding <=> %s::vector AS distance
        FROM {TABLE_NAME}
        ORDER BY distance ASC
        LIMIT %s;
        """,
        (query_embedding, top_k),
    )
    rows = cur.fetchall()
    cur.close()

    # 1 - 코사인 거리 = 코사인 유사도로 환산해서 돌려준다.
    return [(doc_id, content, 1 - distance) for doc_id, content, distance in rows]


def print_results(query: str, results: list):
    """검색 결과를 콘솔에 보기 좋게 출력한다. 1위를 '가장 유사한 문장'으로 강조."""
    print(f"\n질문: {query}")

    if not results:
        print("  -> pgvector에 저장된 데이터가 없습니다.")
        return

    best_id, best_content, best_similarity = results[0]
    print(f"\n[가장 유사한 문장] (id={best_id}, 유사도={best_similarity:.4f})")
    print(f"  {best_content}")

    if len(results) > 1:
        print(f"\n(참고) 그 다음 후보들:")
        for rank, (doc_id, content, similarity) in enumerate(results[1:], start=2):
            preview = content.replace("\n", " ")[:60]
            print(f"  [{rank}위] id={doc_id} 유사도={similarity:.4f}  {preview}...")


def list_sources(conn):
    """
    pgvector 테이블에 저장된 원본 파일(source_id) 목록과, 파일별 청크 개수를
    가져온다. 삭제할 파일을 고를 때 보여주기 위한 용도.
    """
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
    return rows


def delete_by_source(conn):
    """
    '삭제' 모드: 원본 파일은 그대로 두고, pgvector에 저장된 데이터 중
    사용자가 고른 파일(source_id)에 해당하는 청크들만 지운다.

    bge_m3_langgraph_pipeline.py의 sync_deleted_node는 "원본 파일이 실제로
    삭제됐을 때" DB를 맞춰주는 기능이고, 이 함수는 그것과 별개로 "원본 파일은
    그대로 둔 채 DB의 특정 파일 데이터만 수동으로 지우고 싶을 때" 쓰는 기능이다.

    주의: 여기서 지운 파일은 pgvector 쪽 기록(source_id, mtime)만 사라지므로,
    나중에 파이프라인을 다시 돌리면 그 파일은 "신규 파일"로 인식되어
    다시 임베딩된다. (파일 자체는 건드리지 않았기 때문)
    """
    sources = list_sources(conn)

    if not sources:
        print("  -> pgvector에 저장된 데이터가 없습니다.")
        return

    print("\n[삭제할 파일 선택]")
    for i, (source_id, chunk_count) in enumerate(sources, start=1):
        print(f"  {i}. {source_id}  ({chunk_count}개 청크)")
    print("  0. 취소")

    choice = input("번호 선택> ").strip()

    if not choice.isdigit():
        print("  -> 숫자를 입력해주세요. 삭제를 취소합니다.")
        return

    index = int(choice)
    if index == 0:
        print("  -> 삭제를 취소했습니다.")
        return
    if not (1 <= index <= len(sources)):
        print("  -> 잘못된 번호입니다. 삭제를 취소합니다.")
        return

    source_id, chunk_count = sources[index - 1]

    confirm = input(
        f"'{source_id}'의 {chunk_count}개 청크를 pgvector에서 삭제합니다. "
        f"원본 파일은 지워지지 않습니다. 계속할까요? (y/n)> "
    ).strip().lower()

    if confirm != "y":
        print("  -> 삭제를 취소했습니다.")
        return

    cur = conn.cursor()
    cur.execute(f"DELETE FROM {TABLE_NAME} WHERE source_id = %s;", (source_id,))
    deleted = cur.rowcount
    conn.commit()
    cur.close()

    print(f"  -> pgvector에서 {deleted}개 청크를 삭제했습니다. (원본 파일은 그대로 있습니다)")


def main():
    print("BGE-M3 모델 로드 중... (최초 실행 시 다운로드로 시간이 걸릴 수 있음)")
    model = SentenceTransformer(EMBEDDING_MODEL_NAME)

    conn = psycopg2.connect(**DB_CONFIG)
    register_vector(conn)

    print("\n질문을 입력하면 pgvector에 저장된 문장 중 가장 유사한 것을 찾아줍니다.")
    print(f"종료하려면 {', '.join(EXIT_COMMANDS)} 중 하나를,")
    print(f"원본 파일은 그대로 두고 pgvector 데이터만 지우려면 "
          f"{', '.join(DELETE_COMMANDS)} 중 하나를 입력하세요.\n")

    try:
        while True:
            query = input("질문> ").strip()

            if not query:
                continue
            if query.lower() in EXIT_COMMANDS:
                break
            if query.lower() in DELETE_COMMANDS:
                delete_by_source(conn)
                print("\n" + "=" * 60)
                continue

            results = search_most_similar(model, conn, query)
            print_results(query, results)
            print("\n" + "=" * 60)
    finally:
        conn.close()

    print("검색을 종료합니다.")


if __name__ == "__main__":
    main()
