"""
pgvector에 저장된 데이터를 확인하는 스크립트
==========================================

bge_m3_langgraph_pipeline.py로 저장한 bge_m3_docs 테이블의 내용을
콘솔에서 확인하기 위한 스크립트. 벡터는 1024차원이라 전체를 다 찍으면
너무 길기 때문에, 앞부분 5개 값만 미리보기로 보여준다.
"""

import psycopg2
from pgvector.psycopg2 import register_vector

TABLE_NAME = "bge_m3_docs"
DB_CONFIG = dict(
    dbname="postgres",
    user="postgres",
    password="password",
    host="localhost",
    port="5432",
)


def main():
    conn = psycopg2.connect(**DB_CONFIG)
    register_vector(conn)
    cur = conn.cursor()

    # 전체 행 개수 확인
    cur.execute(f"SELECT count(*) FROM {TABLE_NAME};")
    total = cur.fetchone()[0]
    print(f"테이블: {TABLE_NAME}  (총 {total}개 행)\n")

    # id, 원본 파일(source_id), 내용, 벡터 차원, 벡터 앞 5개 값을 함께 조회
    cur.execute(f"""
        SELECT id, source_id, content, vector_dims(embedding), embedding
        FROM {TABLE_NAME}
        ORDER BY source_id, id;
    """)

    for row_id, source_id, content, dims, embedding in cur.fetchall():
        preview = embedding.to_list()[:5]
        preview_str = ", ".join(f"{v:.4f}" for v in preview)

        print(f"[id={row_id}] (차원={dims})  출처: {source_id}")
        print(f"  내용: {content}")
        print(f"  벡터 미리보기: [{preview_str}, ...]")
        print("-" * 60)

    cur.close()
    conn.close()


if __name__ == "__main__":
    main()
