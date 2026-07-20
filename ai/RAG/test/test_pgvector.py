import psycopg2
from pgvector.psycopg2 import register_vector

# DB 연결 설정
conn = psycopg2.connect(
    dbname="postgres",
    user="postgres",
    password="password",
    host="localhost",
    port="5432"
)

# pgvector 확장 등록
cur = conn.cursor()
cur.execute("CREATE EXTENSION IF NOT EXISTS vector;")
register_vector(conn)

# 테이블 생성 테스트
cur.execute("DROP TABLE IF EXISTS items;")
cur.execute("CREATE TABLE items (id serial PRIMARY KEY, embedding vector(3));")

# 데이터 삽입 테스트
cur.execute("INSERT INTO items (embedding) VALUES ('[1, 2, 3]'), ('[4, 5, 6]');")
conn.commit()

# 데이터 조회 테스트
cur.execute("SELECT * FROM items ORDER BY embedding <-> '[1, 2, 3]' LIMIT 5;")
print(cur.fetchall())

cur.close()
conn.close()
print("성공적으로 연결되어 벡터 데이터가 처리되었습니다!")