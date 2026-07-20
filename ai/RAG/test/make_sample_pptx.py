"""documents/ 폴더에 pptx 임베딩 테스트용 예시 파일 3개를 생성하는 일회성 스크립트."""
import os
from pptx import Presentation
from pptx.util import Inches, Pt

_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
_DOCUMENT_DIR = os.path.join(os.path.dirname(_THIS_DIR), "documents")

DECKS = [
    {
        "filename": "sample1.pptx",
        "slides": [
            ("벡터 데이터베이스란", [
                "벡터 데이터베이스는 텍스트, 이미지 등을 임베딩한 고차원 벡터를 저장하고,",
                "유사도(코사인 거리, 내적 등) 기준으로 가장 가까운 벡터를 빠르게 검색하는 데 특화된 저장소다.",
            ]),
            ("pgvector 확장", [
                "pgvector는 PostgreSQL에 벡터 타입과 유사도 검색 연산자를 추가하는 확장이다.",
                "기존 관계형 데이터와 벡터 데이터를 같은 테이블에서 함께 관리할 수 있다는 장점이 있다.",
                "인덱스로는 IVFFlat, HNSW 등을 지원하여 대규모 데이터에서도 빠른 근사 검색이 가능하다.",
            ]),
            ("임베딩 모델 선택", [
                "BGE-M3는 dense, sparse, multi-vector 임베딩을 동시에 지원하는 다국어 모델이다.",
                "한국어를 포함한 100개 이상의 언어를 지원하며, dense 벡터는 1024차원을 사용한다.",
            ]),
        ],
    },
    {
        "filename": "sample2.pptx",
        "slides": [
            ("야구의 기본 규칙", [
                "야구는 9명씩 두 팀이 공격과 수비를 번갈아 하며 점수를 겨루는 스포츠다.",
                "한 팀의 공격은 3아웃이 되면 종료되고, 공수가 교대된다.",
            ]),
            ("이닝과 경기 진행", [
                "정규 경기는 보통 9회(이닝)로 구성되며, 각 이닝마다 양 팀이 한 번씩 공격한다.",
                "9회까지 점수가 같으면 승부가 날 때까지 연장전을 치른다.",
            ]),
            ("스트라이크와 볼", [
                "투수가 스트라이크존을 통과하는 공을 던지면 스트라이크, 벗어나면 볼로 판정한다.",
                "스트라이크 3개면 삼진 아웃, 볼 4개면 타자는 1루로 걸어 나가는 포볼(사구)이 된다.",
            ]),
        ],
    },
    {
        "filename": "sample3.pptx",
        "slides": [
            ("OTT 스트리밍 서비스", [
                "OTT(Over-The-Top)는 인터넷을 통해 영상 콘텐츠를 제공하는 서비스를 뜻한다.",
                "기존 케이블 방송과 달리 셋톱박스 없이도 다양한 기기에서 시청할 수 있다.",
            ]),
            ("추천 알고리즘", [
                "OTT 서비스는 시청 기록, 평점, 검색 이력 등을 바탕으로 콘텐츠를 추천한다.",
                "협업 필터링과 콘텐츠 기반 필터링을 함께 사용하는 경우가 많다.",
            ]),
            ("구독 모델의 변화", [
                "초기에는 단순 정액 구독이 대부분이었지만, 최근에는 광고 포함 저가 요금제도 등장했다.",
                "여러 서비스를 묶어 제공하는 번들 요금제 역시 점점 늘어나는 추세다.",
            ]),
        ],
    },
]


def build_pptx(filename: str, slides: list[tuple[str, list[str]]]) -> None:
    prs = Presentation()
    layout = prs.slide_layouts[1]  # 제목 + 본문 레이아웃

    for title_text, bullet_lines in slides:
        slide = prs.slides.add_slide(layout)
        slide.shapes.title.text = title_text

        body = slide.placeholders[1].text_frame
        body.clear()
        for i, line in enumerate(bullet_lines):
            p = body.paragraphs[0] if i == 0 else body.add_paragraph()
            p.text = line
            p.font.size = Pt(18)

    out_path = os.path.join(_DOCUMENT_DIR, filename)
    prs.save(out_path)
    print(f"생성 완료: {out_path} ({len(slides)}개 슬라이드)")


if __name__ == "__main__":
    os.makedirs(_DOCUMENT_DIR, exist_ok=True)
    for deck in DECKS:
        build_pptx(deck["filename"], deck["slides"])
