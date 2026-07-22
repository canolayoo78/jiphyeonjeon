<<<<<<< HEAD
"""stt:{room}:{engine} Redis Stream 3개를 브라우저에서 나란히 비교하는 초경량 모니터 페이지.

Redis 원본 데이터는 절대 건드리지 않는다("초기화" 버튼도 XDEL/XTRIM을 쓰지 않음) —
브라우저(localStorage)에 엔진별 "초기화 시점까지 본 seq"만 저장해서 화면에서만 그
이후 항목을 보여준다.
"""
from fastapi import APIRouter, HTTPException
=======
"""stt:{room} Redis Stream을 브라우저에서 바로 보는 초경량 모니터 페이지.

Redis 원본 데이터는 절대 건드리지 않는다("초기화" 버튼도 XDEL/XTRIM을 쓰지 않음) —
브라우저(localStorage)에 "초기화 시점까지 본 개수"만 저장해서 화면에서만 그 이후 항목을 보여준다.
realtime-agent v0 프로토타입의 monitor_server.py를 이 FastAPI 앱의 라우트로 옮긴 것.
"""
from fastapi import APIRouter
>>>>>>> df565f4701f43b2e34c42aa62f19a904c658f331
from fastapi.responses import HTMLResponse, JSONResponse

import redis

from app.config import settings

router = APIRouter()

_client = redis.Redis.from_url(settings.redis_url, decode_responses=True)
<<<<<<< HEAD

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
=======
_stream_key = f"{settings.redis_stream_key_prefix}:{settings.stt_room}"
>>>>>>> df565f4701f43b2e34c42aa62f19a904c658f331

_INDEX_HTML = """<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<<<<<<< HEAD
<title>STT Quality Test</title>
=======
<title>STT 모니터 - {stream_key}</title>
>>>>>>> df565f4701f43b2e34c42aa62f19a904c658f331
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
<<<<<<< HEAD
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
=======
  #status {{ font-size: 12px; color: #8a8f98; padding: 8px 20px; flex-shrink: 0; }}
  #list {{ flex: 1; overflow-y: auto; padding: 8px 20px 20px; }}
  .row {{
    display: flex; gap: 12px; padding: 8px 10px; border-radius: 6px;
>>>>>>> df565f4701f43b2e34c42aa62f19a904c658f331
    align-items: baseline; animation: fadeIn 0.25s ease;
  }}
  .row:hover {{ background: #1a1d24; }}
  .time {{
<<<<<<< HEAD
    font-variant-numeric: tabular-nums; color: #6ea8fe; font-size: 11px;
    flex-shrink: 0; width: 78px;
  }}
  .text {{ font-size: 13px; line-height: 1.5; }}
  .row.partial .text {{ color: #a9afba; }}
  .empty {{ color: #6b7078; font-size: 13px; padding: 24px 6px; text-align: center; }}
=======
    font-variant-numeric: tabular-nums; color: #6ea8fe; font-size: 12px;
    flex-shrink: 0; width: 90px;
  }}
  .text {{ font-size: 14px; line-height: 1.5; }}
  .row.partial .text {{ color: #a9afba; }}
  .empty {{ color: #6b7078; font-size: 13px; padding: 24px 10px; text-align: center; }}
>>>>>>> df565f4701f43b2e34c42aa62f19a904c658f331
  @keyframes fadeIn {{ from {{ opacity: 0; }} to {{ opacity: 1; }} }}
</style>
</head>
<body>
<header>
  <div>
<<<<<<< HEAD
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
=======
    <h1>STT 실시간 자막 모니터</h1>
    <div class="sub">room: {room} / stream: {stream_key}</div>
  </div>
  <button id="resetBtn">초기화</button>
</header>
<div id="status">연결 대기 중...</div>
<div id="list"></div>
<script>
const POLL_MS = 300;
// index가 아니라 seq 값으로 저장한다 — dedup 결과 배열 길이는 나중에 로직이 바뀌면
// 언제든 달라질 수 있는데, 낡은 index가 새 배열 길이보다 커지면 영원히 빈 화면만 보인다.
let resetSeq = parseInt(localStorage.getItem('sttResetSeq') || '0', 10);
// 서버는 최근 것만 내려주므로(무한정 다 긁으면 느려짐), 한 번이라도 본 발화는 여기 계속
// 쌓아두고 "초기화" 누르기 전까진 화면에서 안 사라지게 한다.
const bySeq = new Map(); // seq -> 그 발화의 최신 entry
const rowsByKey = new Map(); // "seq-문장인덱스" -> 그 줄의 DOM 엘리먼트(재사용, 재생성 안 함)
>>>>>>> df565f4701f43b2e34c42aa62f19a904c658f331

function fmt(ms) {{
  const s = Math.floor(ms / 1000);
  const m = Math.floor(s / 60);
  const sec = s % 60;
  return String(m) + ':' + String(sec).padStart(2, '0');
}}

<<<<<<< HEAD
function mergeEntries(state, entries) {{
  for (const e of entries) state.bySeq.set(e.seq, e);
}}

=======
// 새로 받은 entry들을 누적 저장소에 병합한다 — 서버가 이번엔 안 내려준 옛날 발화도
// bySeq엔 그대로 남아있으니 화면에서 안 사라진다. 같은 seq는 뒤에 온(=revision이 큰)
// 걸로 덮어쓴다.
function mergeEntries(entries) {{
  for (const e of entries) bySeq.set(e.seq, e);
}}

// 구두점(.?!) 뒤에서 문장을 나눈다 — 구두점은 앞 문장에 붙여둔다.
// 아직 구두점으로 안 끝난 마지막 조각은 "아직 쓰는 중"인 문장으로 본다.
>>>>>>> df565f4701f43b2e34c42aa62f19a904c658f331
function splitSentences(text) {{
  const parts = text.split(/(?<=[.?!])\\s+/).map((s) => s.trim()).filter((s) => s.length > 0);
  return parts.length > 0 ? parts : [text];
}}

<<<<<<< HEAD
function render(id, state) {{
  const visible = Array.from(state.bySeq.values())
    .filter((e) => e.seq > state.resetSeq)
    .sort((a, b) => a.seq - b.seq);
  const list = document.getElementById('list-' + id);
=======
// 매번 목록을 통째로 다시 그리면 안 바뀐 줄까지 매번 다시 생성돼서 깜빡여 보인다.
// 그래서 줄(엘리먼트)은 한 번만 만들고, 내용이 실제로 바뀐 줄만 텍스트를 갱신한다.
function render() {{
  const visible = Array.from(bySeq.values())
    .filter((e) => e.seq > resetSeq)
    .sort((a, b) => a.seq - b.seq);
  const list = document.getElementById('list');
>>>>>>> df565f4701f43b2e34c42aa62f19a904c658f331
  const nearBottom = list.scrollTop + list.clientHeight >= list.scrollHeight - 40;

  const emptyEl = list.querySelector('.empty');
  if (visible.length === 0) {{
    if (!emptyEl) list.innerHTML = '<div class="empty">아직 표시할 자막이 없습니다.</div>';
<<<<<<< HEAD
    document.getElementById('status-' + id).textContent = '표시 중 0개';
=======
    document.getElementById('status').textContent = '표시 중 0개';
>>>>>>> df565f4701f43b2e34c42aa62f19a904c658f331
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

<<<<<<< HEAD
      let entry = state.rowsByKey.get(key);
=======
      let entry = rowsByKey.get(key);
>>>>>>> df565f4701f43b2e34c42aa62f19a904c658f331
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
<<<<<<< HEAD
        state.rowsByKey.set(key, entry);
=======
        rowsByKey.set(key, entry);
>>>>>>> df565f4701f43b2e34c42aa62f19a904c658f331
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

<<<<<<< HEAD
  for (const [key, entry] of state.rowsByKey) {{
    if (!seenKeys.has(key)) {{
      entry.row.remove();
      state.rowsByKey.delete(key);
=======
  // 초기화 등으로 더 이상 보이면 안 되는 줄만 정리한다.
  for (const [key, entry] of rowsByKey) {{
    if (!seenKeys.has(key)) {{
      entry.row.remove();
      rowsByKey.delete(key);
>>>>>>> df565f4701f43b2e34c42aa62f19a904c658f331
    }}
  }}

  if (nearBottom) list.scrollTop = list.scrollHeight;
<<<<<<< HEAD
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
=======
  document.getElementById('status').textContent =
    '표시 중 ' + sentenceCount + '개 (전체 발화 ' + visible.length + '개)';
}}

async function poll() {{
  try {{
    const res = await fetch('/api/entries');
    const entries = await res.json();
    mergeEntries(entries);
    render();
  }} catch (e) {{
    document.getElementById('status').textContent = '서버 연결 실패 — 재시도 중...';
  }}
}}

document.getElementById('resetBtn').addEventListener('click', () => {{
  for (const seq of bySeq.keys()) resetSeq = Math.max(resetSeq, seq);
  localStorage.setItem('sttResetSeq', String(resetSeq));
  render();
}});

poll();
setInterval(poll, POLL_MS);
>>>>>>> df565f4701f43b2e34c42aa62f19a904c658f331
</script>
</body>
</html>
"""


@router.get("/", response_class=HTMLResponse)
async def monitor_page():
<<<<<<< HEAD
    return _INDEX_HTML.format(
        room=settings.stt_room,
        columns_html=_COLUMNS_HTML,
        engine_ids_json=[engine_id for engine_id, _ in _ENGINES],
    )
=======
    return _INDEX_HTML.format(stream_key=_stream_key, room=settings.stt_room)
>>>>>>> df565f4701f43b2e34c42aa62f19a904c658f331


_MAX_ENTRIES = 500


@router.get("/api/entries")
<<<<<<< HEAD
async def monitor_entries(engine: str):
    if engine not in _ENGINE_IDS:
        raise HTTPException(status_code=400, detail=f"unknown engine: {engine}")

    # 스트림 전체를 매번 긁으면 시간이 갈수록 느려지고, 재시작 이전(seq 카운터가 지금과
    # 다르던 시절)의 낡은 항목까지 같이 내려간다 — 최근 것만 본다.
    entries = list(reversed(_client.xrevrange(_stream_key(engine), "+", "-", count=_MAX_ENTRIES)))
=======
async def monitor_entries():
    # 스트림 전체를 매번 긁으면 시간이 갈수록 느려지고, 재시작 이전(seq 카운터가 지금과
    # 다르던 시절)의 낡은 항목까지 같이 내려간다 — 최근 것만 본다.
    entries = list(reversed(_client.xrevrange(_stream_key, "+", "-", count=_MAX_ENTRIES)))
>>>>>>> df565f4701f43b2e34c42aa62f19a904c658f331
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
