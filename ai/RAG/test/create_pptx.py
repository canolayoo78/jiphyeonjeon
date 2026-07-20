from pptx import Presentation

# 프레젠테이션 객체 생성
prs = Presentation()

# 슬라이드 구성 (제목, 내용)
slides_content = [
    (""),
    (""),
    (""),
    (""),
    (""),
    (""),
    (""),
    (""),
    (""),
    ("")
]

for title_text, content_text in slides_content:
    slide = prs.slides.add_slide(prs.slide_layouts[1])
    slide.shapes.title.text = title_text
    slide.placeholders[1].text = content_text

# 파일 저장
prs.save('sample.pptx')
print("PPT가 생성되었습니다!")