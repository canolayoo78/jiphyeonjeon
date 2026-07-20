"""
RAG Pipeline Visualizer - FastAPI 서버
실행: uvicorn main:app --reload  (web/ 폴더에서)
"""
import sys
import os
import json
import asyncio
import shutil
from contextlib import asynccontextmanager

from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import StreamingResponse, FileResponse

_WEB_DIR = os.path.dirname(os.path.abspath(__file__))
_PROJECT_ROOT = os.path.dirname(_WEB_DIR)
sys.path.insert(0, _WEB_DIR)

import rag

DOCUMENT_DIR = os.path.join(_PROJECT_ROOT, "documents")
_STATIC_DIR = os.path.join(_WEB_DIR, "static")


@asynccontextmanager
async def lifespan(app: FastAPI):
    print("BGE-M3 모델 로드 중... (처음 실행 시 다운로드 필요)")
    try:
        await asyncio.to_thread(rag.get_model)
        print("모델 로드 완료. 서버 준비됨 → http://127.0.0.1:8000")
    except Exception as e:
        print(f"모델 로드 실패: {e}")
    yield


app = FastAPI(title="RAG Pipeline Visualizer", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=_STATIC_DIR), name="static")


@app.get("/")
async def root():
    return FileResponse(os.path.join(_STATIC_DIR, "index.html"))


# ── 인덱싱 파이프라인 SSE ─────────────────────────────────────────────────────

@app.get("/api/index-stream")
async def index_stream():
    """인덱싱 파이프라인 단계별 진행 상황을 SSE로 스트리밍."""
    async def generator():
        try:
            async for event in rag.run_indexing_async():
                yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"
        except Exception as e:
            yield f"data: {json.dumps({'step': 'error', 'status': 'error', 'message': str(e)}, ensure_ascii=False)}\n\n"
        finally:
            yield f"data: {json.dumps({'step': '__end__', 'status': 'done', 'message': ''})}\n\n"

    return StreamingResponse(
        generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


# ── 유사도 검색 파이프라인 SSE ─────────────────────────────────────────────────

@app.get("/api/similarity-stream")
async def similarity_stream(q: str):
    """LLM 답변 생성 없이, 가장 유사한 청크(문장)만 찾아 SSE로 스트리밍."""
    async def generator():
        try:
            yield f"data: {json.dumps({'step': 'query_received', 'status': 'done', 'message': f'질문 수신: {q}'}, ensure_ascii=False)}\n\n"

            yield f"data: {json.dumps({'step': 'embed_query', 'status': 'loading', 'message': '쿼리 임베딩 중...'}, ensure_ascii=False)}\n\n"
            model = rag.get_model()
            embedding = await asyncio.to_thread(
                lambda: model.encode(q, normalize_embeddings=True).tolist()
            )
            yield f"data: {json.dumps({'step': 'embed_query', 'status': 'done', 'message': '1024차원 dense 벡터 생성 완료'}, ensure_ascii=False)}\n\n"

            yield f"data: {json.dumps({'step': 'vector_search', 'status': 'loading', 'message': 'pgvector 코사인 유사도 검색 중...'}, ensure_ascii=False)}\n\n"
            chunks = await asyncio.to_thread(rag.search_with_embedding, embedding)
            yield f"data: {json.dumps({'step': 'vector_search', 'status': 'done', 'message': f'{len(chunks)}개 청크 검색 완료', 'chunks': chunks}, ensure_ascii=False)}\n\n"

        except Exception as e:
            yield f"data: {json.dumps({'step': 'error', 'status': 'error', 'message': str(e)}, ensure_ascii=False)}\n\n"
        finally:
            yield f"data: {json.dumps({'step': '__end__', 'status': 'done', 'message': ''})}\n\n"

    return StreamingResponse(
        generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


# ── 쿼리 파이프라인 SSE ───────────────────────────────────────────────────────

@app.get("/api/query-stream")
async def query_stream(q: str):
    """RAG 쿼리 파이프라인 단계별 진행 상황을 SSE로 스트리밍."""
    async def generator():
        try:
            # Step 1: 질문 수신
            yield f"data: {json.dumps({'step': 'query_received', 'status': 'done', 'message': f'질문 수신: {q}'}, ensure_ascii=False)}\n\n"

            # Step 2: 쿼리 임베딩
            yield f"data: {json.dumps({'step': 'embed_query', 'status': 'loading', 'message': '쿼리 임베딩 중...'}, ensure_ascii=False)}\n\n"
            model = rag.get_model()
            embedding = await asyncio.to_thread(
                lambda: model.encode(q, normalize_embeddings=True).tolist()
            )
            yield f"data: {json.dumps({'step': 'embed_query', 'status': 'done', 'message': '1024차원 dense 벡터 생성 완료'}, ensure_ascii=False)}\n\n"

            # Step 3: 벡터 검색
            yield f"data: {json.dumps({'step': 'vector_search', 'status': 'loading', 'message': 'pgvector 코사인 유사도 검색 중...'}, ensure_ascii=False)}\n\n"
            chunks = await asyncio.to_thread(rag.search_with_embedding, embedding)
            yield f"data: {json.dumps({'step': 'vector_search', 'status': 'done', 'message': f'{len(chunks)}개 청크 검색 완료', 'chunks': chunks}, ensure_ascii=False)}\n\n"

            # Step 4: 컨텍스트 조립
            yield f"data: {json.dumps({'step': 'assemble_context', 'status': 'done', 'message': f'{len(chunks)}개 청크로 프롬프트 구성 완료'}, ensure_ascii=False)}\n\n"

            # Step 5: LLM 답변 생성
            yield f"data: {json.dumps({'step': 'generate', 'status': 'loading', 'message': 'LLM 답변 생성 중...'}, ensure_ascii=False)}\n\n"
            answer = await asyncio.to_thread(rag.generate_answer_sync, q, chunks)
            yield f"data: {json.dumps({'step': 'generate', 'status': 'done', 'message': '답변 생성 완료', 'answer': answer}, ensure_ascii=False)}\n\n"

        except Exception as e:
            yield f"data: {json.dumps({'step': 'error', 'status': 'error', 'message': str(e)}, ensure_ascii=False)}\n\n"
        finally:
            yield f"data: {json.dumps({'step': '__end__', 'status': 'done', 'message': ''})}\n\n"

    return StreamingResponse(
        generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


# ── 소스 관리 ─────────────────────────────────────────────────────────────────

@app.get("/api/sources")
async def get_sources():
    """DB에 저장된 소스 파일 목록 반환."""
    sources = await asyncio.to_thread(rag.get_stored_sources)
    return {"sources": sources}


@app.post("/api/upload")
async def upload_file(file: UploadFile = File(...)):
    """txt/pptx 파일을 documents/ 폴더에 저장."""
    if not file.filename.endswith((".txt", ".pptx")):
        return {"success": False, "error": ".txt 또는 .pptx 파일만 업로드 가능합니다"}

    os.makedirs(DOCUMENT_DIR, exist_ok=True)
    dest = os.path.join(DOCUMENT_DIR, file.filename)
    content = await file.read()
    with open(dest, "wb") as f:
        f.write(content)

    return {"success": True, "filename": file.filename}


@app.delete("/api/sources/{filename}")
async def delete_source(filename: str):
    """pgvector에서 청크를 삭제하고 documents/ 파일도 삭제."""
    result = await asyncio.to_thread(rag.delete_source, filename)
    if not result["success"]:
        raise HTTPException(status_code=500, detail="삭제 실패")
    return result
