import os
import psycopg2
from pptx import Presentation
from sentence_transformers import SentenceTransformer
from pgvector.psycopg2 import register_vector

# sample.pptx가 documents/ 폴더로 옮겨졌으므로, 이 파일(test/) 기준으로
# 경로를 계산해서 실행 위치(cwd)와 무관하게 항상 찾도록 한다.
_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
_PPTX_PATH = os.path.join(os.path.dirname(_THIS_DIR), "documents", "sample.pptx")

# 설정
model = SentenceTransformer('all-MiniLM-L6-v2')
conn = psycopg2.connect("dbname=postgres user=postgres password=password host=localhost port=5432")
register_vector(conn)
cur = conn.cursor()

def extract_text_from_pptx(file_path):
    prs = Presentation(file_path)
    text_chunks = []
    for slide in prs.slides:
        slide_text = "\n".join([shape.text for shape in slide.shapes if hasattr(shape, "text")])
        if slide_text.strip(): text_chunks.append(slide_text.strip())
    return text_chunks

# 테이블 초기화 및 데이터 저장
cur.execute("DROP TABLE IF EXISTS ppt_docs;")
cur.execute("CREATE TABLE ppt_docs (id serial PRIMARY KEY, content text, embedding vector(384));")
chunks = extract_text_from_pptx(_PPTX_PATH)

for chunk in chunks:
    embedding = model.encode(chunk).tolist()
    cur.execute("INSERT INTO ppt_docs (content, embedding) VALUES (%s, %s);", (chunk, embedding))

conn.commit()
cur.close()
conn.close()
print(f"저장 완료: {len(chunks)}개 슬라이드")