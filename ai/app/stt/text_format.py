"""여러 STT 엔진이 공유하는 자막 후처리(문장부호 기준 줄바꿈)."""
import re

# 문장 끝 구두점(.!? 연속 포함, 예: "...", "?!") 뒤에서 줄바꿈.
_SENTENCE_BOUNDARY_RE = re.compile(r"[.!?]+")


def split_into_lines(text: str) -> str:
    """완성된 문장은 한 줄로 확정하고, 아직 구두점이 안 붙은 나머지는 마지막 줄로 남긴다."""
    text = text.strip()
    if not text:
        return text

    lines: list[str] = []
    start = 0
    for match in _SENTENCE_BOUNDARY_RE.finditer(text):
        end = match.end()
        line = text[start:end].strip()
        if line:
            lines.append(line)
        start = end

    remainder = text[start:].strip()
    if remainder:
        lines.append(remainder)

    return "\n".join(lines)
