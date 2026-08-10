# DB 스키마 · 덤프

## 먼저 — **포팅에 덤프는 필요 없다**

빈 DB로 백엔드를 띄우면 **Flyway가 `core` 스키마를 처음부터 만든다**
(`backend/src/main/resources/db/migration/V*.sql`, 현재 V39까지). `ai` 스키마도 ai-worker가 같은
방식으로 만든다.

그래서 새 환경을 세우는 절차는 이렇다.

```
빈 PostgreSQL 기동 → 백엔드 기동 → 스키마 자동 생성 → 끝
```

덤프가 필요한 경우는 **운영 데이터를 그대로 옮길 때**뿐이다.

## 이 폴더의 파일

| 파일 | 내용 |
|---|---|
| `liveclass-schema.sql` | **운영 DB 스키마 덤프**(2026-08-10 기준, PostgreSQL 16.14) — 테이블 43개, `core`·`ai` 두 스키마. **데이터는 0행이다** |

데이터를 넣지 않은 이유는 위와 같고(포팅에 필요 없다), 하나 더 있다 — 전체 덤프에는 **가입자
이메일·표시 이름**이 들어간다. 저장소에 영구히 남을 파일에 그것을 넣지 않는다.

## 구성

운영 DB는 **PostgreSQL 16 + pgvector** 한 인스턴스이고, 스키마가 둘로 나뉜다.

| 스키마 | 소유 | 마이그레이션 |
|---|---|---|
| `core` | 백엔드(Spring) | `backend/src/main/resources/db/migration/V*.sql` — 부팅 시 Flyway가 적용 |
| `ai` | ai-worker | AI 쪽 마이그레이션이 적용 (백엔드는 **읽기만** 한다) |

> 백엔드는 `ai` 스키마를 **복사하지 않는다.** 두 벌이 되면 갈라지기 때문이다.

## 덤프 만들기

```bash
# 운영 서버(EC2)에서
docker exec liveclass-postgres-prod \
  pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" \
  --no-owner --no-privileges \
  > liveclass-$(date +%Y%m%d).sql

# 스키마만
docker exec liveclass-postgres-prod \
  pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" --schema-only \
  --no-owner --no-privileges > liveclass-schema.sql
```

## 복원

```bash
# 빈 DB에
psql -U <user> -d <db> -f liveclass-<날짜>.sql
```

**pgvector 확장이 먼저 있어야 한다.** `pgvector/pgvector:pg16` 이미지를 쓰면 함께 들어 있다.

```sql
CREATE EXTENSION IF NOT EXISTS vector;
```

## 주의

덤프에는 **가입한 사용자의 이메일·표시 이름**이 들어 있다(비밀번호는 해시). 저장소에 올릴 때는
그 사실을 알고 올린다.
