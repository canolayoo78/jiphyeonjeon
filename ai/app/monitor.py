"""stt:{room}:{engine} Redis Stream 3개를 브라우저에서 나란히 비교하는 초경량 모니터 페이지.

Redis 원본 데이터는 절대 건드리지 않는다("초기화" 버튼도 XDEL/XTRIM을 쓰지 않음) —
브라우저(localStorage)에 엔진별 "초기화 시점까지 본 seq"만 저장해서 화면에서만 그
이후 항목을 보여준다.
"""
from fastapi import APIRouter, HTTPException
from fastapi.responses import HTMLResponse, JSONResponse

import redis

from app.config import settings

router = APIRouter()

_client = redis.Redis.from_url(settings.redis_url, decode_responses=True)

# ENGINE_ID는 각 SttEngine 구현체(app/stt/nemotron.py 등)의 클래스 속성과 반드시 일치해야
# 한다 — 발행 쪽과 조회 쪽이 서로 다른 모듈이라 문자열로만 연결되어 있다.
_ENGINES = [
    ("nemotron", "Nemotron"),
    ("clova", "CLOVA Speech"),
    ("gpt_realtime", "GPT Realtime"),
]
_ENGINE_IDS = {engine_id for engine_id, _ in _ENGINES}


def _stream_key(engine_id: str) -> str:
    return f"{settings.redis_stream_key_prefix}:{settings.stt_room}:{engine_id}"


_COLUMNS_HTML = "".join(
    f"""
  <section class="col">
    <h2>{label}</h2>
    <div class="status" id="status-{engine_id}">연결 대기 중...</div>
    <div class="list" id="list-{engine_id}"></div>
  </section>"""
    for engine_id, label in _ENGINES
)

_INDEX_HTML = """<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<title>STT Quality Test</title>
<style>
  :root {{ color-scheme: light dark; }}
  body {{
    margin: 0; font-family: -apple-system, "Segoe UI", sans-serif;
    background: #0f1115; color: #e4e6eb;
    display: flex; flex-direction: column; height: 100vh;
  }}
  header {{
    display: flex; align-items: center; justify-content: space-between;
    padding: 14px 20px; border-bottom: 1px solid #262a33; flex-shrink: 0;
  }}
  header h1 {{ font-size: 16px; margin: 0; font-weight: 600; }}
  header .sub {{ font-size: 12px; color: #8a8f98; margin-top: 2px; }}
  #resetBtn {{
    background: #d64545; color: white; border: none; border-radius: 6px;
    padding: 8px 16px; font-size: 13px; cursor: pointer; font-weight: 600;
  }}
  #resetBtn:hover {{ background: #b93a3a; }}
  #columns {{ flex: 1; display: flex; overflow: hidden; }}
  .col {{
    flex: 1; display: flex; flex-direction: column; min-width: 0;
    border-right: 1px solid #262a33;
  }}
  .col:last-child {{ border-right: none; }}
  .col h2 {{
    font-size: 13px; margin: 0; padding: 10px 16px; color: #cfd3db;
    border-bottom: 1px solid #262a33; flex-shrink: 0;
  }}
  .status {{ font-size: 12px; color: #8a8f98; padding: 8px 16px; flex-shrink: 0; }}
  .list {{ flex: 1; overflow-y: auto; padding: 4px 16px 16px; }}
  .row {{
    display: flex; gap: 10px; padding: 8px 6px; border-radius: 6px;
    align-items: baseline; animation: fadeIn 0.25s ease;
  }}
  .row:hover {{ background: #1a1d24; }}
  .time {{
    font-variant-numeric: tabular-nums; color: #6ea8fe; font-size: 11px;
    flex-shrink: 0; width: 78px;
  }}
  .text {{ font-size: 13px; line-height: 1.5; }}
  .row.partial .text {{ color: #a9afba; }}
  .empty {{ color: #6b7078; font-size: 13px; padding: 24px 6px; text-align: center; }}
  @keyframes fadeIn {{ from {{ opacity: 0; }} to {{ opacity: 1; }} }}
</style>
</head>
<body>
<header>
  <div>
    <h1>STT 3종 비교 모니터</h1>
    <div class="sub">room: {room}</div>
  </div>
  <button id="resetBtn">전체 초기화</button>
</header>
<div id="columns">{columns_html}</div>
<script>
const POLL_MS = 300;
const ENGINE_IDS = {engine_ids_json};

// engine별로 완전히 독립된 상태(초기화 seq, 누적 발화, DOM 행 캐시)를 갖는다.
const engineState = new Map();
for (const id of ENGINE_IDS) {{
  engineState.set(id, {{
    resetSeq: parseInt(localStorage.getItem('sttResetSeq:' + id) || '0', 10),
    bySeq: new Map(),
    rowsByKey: new Map(),
  }});
}}

function fmt(ms) {{
  const s = Math.floor(ms / 1000);
  const m = Math.floor(s / 60);
  const sec = s % 60;
  return String(m) + ':' + String(sec).padStart(2, '0');
}}

function mergeEntries(state, entries) {{
  for (const e of entries) state.bySeq.set(e.seq, e);
}}

function splitSentences(text) {{
  const parts = text.split(/(?<=[.?!])\\s+/).map((s) => s.trim()).filter((s) => s.length > 0);
  return parts.length > 0 ? parts : [text];
}}

function render(id, state) {{
  const visible = Array.from(state.bySeq.values())
    .filter((e) => e.seq > state.resetSeq)
    .sort((a, b) => a.seq - b.seq);
  const list = document.getElementById('list-' + id);
  const nearBottom = list.scrollTop + list.clientHeight >= list.scrollHeight - 40;

  const emptyEl = list.querySelector('.empty');
  if (visible.length === 0) {{
    if (!emptyEl) list.innerHTML = '<div class="empty">아직 표시할 자막이 없습니다.</div>';
    document.getElementById('status-' + id).textContent = '표시 중 0개';
    return;
  }}
  if (emptyEl) emptyEl.remove();

  let sentenceCount = 0;
  const seenKeys = new Set();

  for (const e of visible) {{
    const parts = splitSentences(e.text);
    parts.forEach((part, i) => {{
      const isLastPart = i === parts.length - 1;
      const endsWithPunctuation = /[.?!]$/.test(part);
      const isPartial = isLastPart && (!e.is_final || !endsWithPunctuation);
      const key = e.seq + '-' + i;
      seenKeys.add(key);
      sentenceCount += 1;

      let entry = state.rowsByKey.get(key);
      if (!entry) {{
        const row = document.createElement('div');
        const time = document.createElement('span');
        time.className = 'time';
        const text = document.createElement('span');
        text.className = 'text';
        row.appendChild(time);
        row.appendChild(text);
        list.appendChild(row);
        entry = {{ row: row, time: time, text: text, lastText: null, lastPartial: null }};
        state.rowsByKey.set(key, entry);
      }}
      const timeLabel = fmt(e.start_ms) + '~' + fmt(e.end_ms);
      if (entry.time.textContent !== timeLabel) entry.time.textContent = timeLabel;
      if (entry.lastText !== part) {{
        entry.text.textContent = part;
        entry.lastText = part;
      }}
      if (entry.lastPartial !== isPartial) {{
        entry.row.className = 'row' + (isPartial ? ' partial' : '');
        entry.lastPartial = isPartial;
      }}
    }});
  }}

  for (const [key, entry] of state.rowsByKey) {{
    if (!seenKeys.has(key)) {{
      entry.row.remove();
      state.rowsByKey.delete(key);
    }}
  }}

  if (nearBottom) list.scrollTop = list.scrollHeight;
  document.getElementById('status-' + id).textContent =
    '표시 중 ' + sentenceCount + '개 (전체 발화 ' + visible.length + '개)';
}}

async function pollEngine(id) {{
  const state = engineState.get(id);
  try {{
    const res = await fetch('/api/entries?engine=' + encodeURIComponent(id));
    const entries = await res.json();
    mergeEntries(state, entries);
    render(id, state);
  }} catch (e) {{
    document.getElementById('status-' + id).textContent = '서버 연결 실패 — 재시도 중...';
  }}
}}

function pollAll() {{
  for (const id of ENGINE_IDS) pollEngine(id);
}}

document.getElementById('resetBtn').addEventListener('click', () => {{
  for (const id of ENGINE_IDS) {{
    const state = engineState.get(id);
    for (const seq of state.bySeq.keys()) state.resetSeq = Math.max(state.resetSeq, seq);
    localStorage.setItem('sttResetSeq:' + id, String(state.resetSeq));
    render(id, state);
  }}
}});

pollAll();
setInterval(pollAll, POLL_MS);
</script>
</body>
</html>
"""


@router.get("/", response_class=HTMLResponse)
async def monitor_page():
    return _INDEX_HTML.format(
        room=settings.stt_room,
        columns_html=_COLUMNS_HTML,
        engine_ids_json=[engine_id for engine_id, _ in _ENGINES],
    )


_MAX_ENTRIES = 500


@router.get("/api/entries")
async def monitor_entries(engine: str):
    if engine not in _ENGINE_IDS:
        raise HTTPException(status_code=400, detail=f"unknown engine: {engine}")

    # 스트림 전체를 매번 긁으면 시간이 갈수록 느려지고, 재시작 이전(seq 카운터가 지금과
    # 다르던 시절)의 낡은 항목까지 같이 내려간다 — 최근 것만 본다.
    entries = list(reversed(_client.xrevrange(_stream_key(engine), "+", "-", count=_MAX_ENTRIES)))
    data = [
        {
            "id": entry_id,
            "seq": int(fields.get("seq", 0)),
            "text": fields.get("text", ""),
            "start_ms": int(fields.get("start_ms", 0)),
            "end_ms": int(fields.get("end_ms", 0)),
            "is_final": fields.get("is_final") == "true",
        }
        for entry_id, fields in entries
    ]
    return JSONResponse(data)
