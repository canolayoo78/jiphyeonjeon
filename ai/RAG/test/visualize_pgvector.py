import psycopg2
import numpy as np
import matplotlib.pyplot as plt
from sklearn.manifold import TSNE
from pgvector.psycopg2 import register_vector
import json

# DB 연결
conn = psycopg2.connect("dbname=postgres user=postgres password=password host=localhost port=5432")
register_vector(conn)
cur = conn.cursor()

# 1. 데이터를 가져올 때 벡터를 텍스트로 변환해서 가져오기 (가장 안전)
cur.execute("SELECT content, embedding::text FROM ppt_docs;")
rows = cur.fetchall()

contents = [row[0] for row in rows]

# 2. 텍스트 형태의 벡터를 [0.1, 0.2, ...] 리스트로 파싱
embeddings = []
for row in rows:
    # row[1]은 '[0.1, 0.2, ...]' 형태의 문자열입니다.
    # 괄호를 제거하고 쉼표로 분리하여 float 리스트로 변환
    vec_str = row[1].strip('[]')
    vec_list = [float(x) for x in vec_str.split(',')]
    embeddings.append(vec_list)

embeddings = np.array(embeddings)

# 3. t-SNE 시각화
n_samples = len(embeddings)
perp = min(n_samples - 1, 5) if n_samples > 1 else 1
tsne = TSNE(n_components=2, perplexity=perp, random_state=42)
reduced = tsne.fit_transform(embeddings)

# 4. 그래프 출력
plt.figure(figsize=(10, 6))
plt.scatter(reduced[:, 0], reduced[:, 1], c='blue', alpha=0.6)
for i, txt in enumerate(contents):
    label = txt.split('\n')[0][:15] + "..."
    plt.annotate(label, (reduced[i, 0], reduced[i, 1]), fontsize=9)

plt.title("Financial Management Topics Visualization")
plt.grid(True)
plt.show()

cur.close()
conn.close()