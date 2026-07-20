import os

from dotenv import load_dotenv

_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(_THIS_DIR, ".env"))

# GMS LLM API 설정 - 실제 값은 web/.env 파일에 채워 넣으세요
GMS_API_KEY = os.getenv("GMS_API_KEY", "")
GMS_API_URL = os.getenv("GMS_API_URL", "")
GMS_MODEL   = os.getenv("GMS_MODEL", "")

# 유사도 검색 상위 K개
TOP_K = 3
