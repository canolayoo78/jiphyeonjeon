"""
BGE-M3 pgvector 임베딩 시각화 스크립트
======================================

bge_m3_langgraph_pipeline.py로 저장해둔 bge_m3_docs 테이블의 임베딩 벡터를
t-SNE로 2차원으로 축소한 뒤 산점도(scatter plot)로 그려서, 의미가 비슷한
청크끼리 벡터 공간에서 가까이 모이는지 눈으로 확인하는 스크립트다.

(test/visualize_pgvector.py와 동일한 방식이며, 대상 테이블만
 ppt_docs(384차원) -> bge_m3_docs(1024차원)로 바뀐 버전이다.)

동작 순서
---------
1. pgvector에서 (content, embedding) 전체를 가져온다.
2. embedding은 벡터 그대로 받으면 파싱이 번거로우므로, ::text로 캐스팅해서
   '[0.1, 0.2, ...]' 형태의 문자열로 받은 뒤 파이썬 float 리스트로 직접 파싱한다.
   (가장 라이브러리 의존성이 적고 안전한 방법)
3. t-SNE(t-distributed Stochastic Neighbor Embedding)로 1024차원 벡터를
   2차원으로 축소한다. 사람이 눈으로 볼 수 있는 건 2~3차원뿐이기 때문에,
   고차원 임베딩을 그대로 볼 수는 없고 이렇게 차원 축소가 필요하다.
4. matplotlib으로 산점도를 그리고, 각 점 옆에 원문 첫 줄(일부)을 라벨로 붙인다.
"""

import psycopg2
import numpy as np
import matplotlib.pyplot as plt
from sklearn.manifold import TSNE
from pgvector.psycopg2 import register_vector

TABLE_NAME = "bge_m3_docs"
DB_CONFIG = dict(
    dbname="postgres",
    user="postgres",
    password="password",
    host="localhost",
    port="5432",
)


def load_embeddings():
    """pgvector 테이블에서 (content, embedding) 목록을 읽어온다."""
    conn = psycopg2.connect(**DB_CONFIG)
    register_vector(conn)
    cur = conn.cursor()

    # 벡터를 텍스트로 캐스팅해서 가져오는 것이 가장 안전하다.
    # (Vector 객체를 바로 받아도 되지만, 문자열 파싱 방식은 어떤 환경에서도 동작한다.)
    cur.execute(f"SELECT content, embedding::text FROM {TABLE_NAME};")
    rows = cur.fetchall()

    cur.close()
    conn.close()

    contents = [row[0] for row in rows]

    embeddings = []
    for _, embedding_text in rows:
        # embedding_text는 '[0.1, 0.2, ...]' 형태의 문자열이다.
        # 대괄호를 제거하고 쉼표로 나눠서 float 리스트로 변환한다.
        vec_str = embedding_text.strip("[]")
        vec_list = [float(x) for x in vec_str.split(",")]
        embeddings.append(vec_list)

    return contents, np.array(embeddings)


def visualize(contents, embeddings):
    """t-SNE로 2차원 축소 후 산점도를 그린다."""
    n_samples = len(embeddings)
    if n_samples < 2:
        print("시각화하려면 최소 2개 이상의 벡터가 필요합니다.")
        return

    # perplexity는 t-SNE가 각 점의 "이웃"을 몇 개 정도로 볼지 정하는 값인데,
    # 데이터 개수보다 커지면 에러가 나므로 표본 수에 맞춰 자동으로 줄인다.
    perplexity = min(n_samples - 1, 5)

    tsne = TSNE(n_components=2, perplexity=perplexity, random_state=42)
    reduced = tsne.fit_transform(embeddings)

    plt.figure(figsize=(10, 6))
    plt.scatter(reduced[:, 0], reduced[:, 1], c="blue", alpha=0.6)

    for i, text in enumerate(contents):
        # 청크 내용이 길기 때문에, 첫 줄만 잘라서 라벨로 표시한다.
        label = text.split("\n")[0][:15] + "..."
        plt.annotate(label, (reduced[i, 0], reduced[i, 1]), fontsize=9)

    plt.title(f"BGE-M3 Embeddings Visualization ({TABLE_NAME}, t-SNE)")
    plt.grid(True)
    plt.show()


def main():
    contents, embeddings = load_embeddings()
    print(f"{len(contents)}개의 청크를 불러왔습니다. (벡터 차원: {embeddings.shape[1]})")
    visualize(contents, embeddings)


if __name__ == "__main__":
    main()
