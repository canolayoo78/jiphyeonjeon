import asyncio
import os
from collections.abc import Mapping
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from app.adapters.pgvector_material_retrieval import PgvectorActiveMaterialRepository
from app.retrieval import ActiveMaterialRetrievalService


DATABASE_URL = os.getenv("AI_API_TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not DATABASE_URL, reason="integration database is not configured")


class FixedEmbedding:
    async def embed_query(self, text: str) -> list[float]:
        return [1.0, *([0.0] * 1023)]


def _vector(first: float, second: float = 0.0) -> str:
    return "[" + ",".join([str(first), str(second), *(["0"] * 1022)]) + "]"


async def _create_schema(engine: AsyncEngine) -> None:
    async with engine.begin() as connection:
        occupied = await connection.scalar(
            text("SELECT count(*) FROM pg_namespace WHERE nspname = 'ai'")
        )
        assert occupied == 0, "integration database must not contain an ai schema"
        await connection.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        await connection.execute(
            text(
                """
                DO $$ BEGIN
                  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'ai_app') THEN
                    CREATE ROLE ai_app NOLOGIN;
                  END IF;
                END $$
                """
            )
        )
        await connection.execute(text("CREATE SCHEMA ai"))
        await connection.execute(
            text(
                """
                CREATE TABLE ai.material_version (
                  id bigint PRIMARY KEY,
                  lesson_id uuid NOT NULL,
                  material_id uuid NOT NULL,
                  material_version integer NOT NULL,
                  state varchar(16) NOT NULL
                )
                """
            )
        )
        await connection.execute(
            text(
                """
                CREATE TABLE ai.document_chunk (
                  id bigint PRIMARY KEY,
                  material_version_id bigint NOT NULL REFERENCES ai.material_version(id),
                  chunk_index integer NOT NULL,
                  page integer NOT NULL,
                  text text NOT NULL,
                  search_vector tsvector GENERATED ALWAYS AS (
                    to_tsvector('simple', text)
                  ) STORED
                )
                """
            )
        )
        await connection.execute(
            text(
                """
                CREATE TABLE ai.chunk_embedding (
                  chunk_id bigint PRIMARY KEY REFERENCES ai.document_chunk(id),
                  embedding vector(1024) NOT NULL
                )
                """
            )
        )
        await connection.execute(text("GRANT USAGE ON SCHEMA ai TO ai_app"))
        await connection.execute(text("GRANT SELECT ON ALL TABLES IN SCHEMA ai TO ai_app"))


async def _insert_chunk(
    engine: AsyncEngine,
    *,
    row_id: int,
    lesson_id,
    material_id,
    state: str,
    content: str,
    embedding: str,
) -> None:
    values: Mapping[str, object] = {
        "id": row_id,
        "lesson_id": str(lesson_id),
        "material_id": str(material_id),
        "state": state,
        "content": content,
        "embedding": embedding,
    }
    async with engine.begin() as connection:
        await connection.execute(
            text(
                """
                INSERT INTO ai.material_version (
                  id, lesson_id, material_id, material_version, state
                ) VALUES (:id, CAST(:lesson_id AS uuid), CAST(:material_id AS uuid), 1, :state)
                """
            ),
            values,
        )
        await connection.execute(
            text(
                """
                INSERT INTO ai.document_chunk (
                  id, material_version_id, chunk_index, page, text
                ) VALUES (:id, :id, 0, 1, :content)
                """
            ),
            values,
        )
        await connection.execute(
            text(
                """
                INSERT INTO ai.chunk_embedding (chunk_id, embedding)
                VALUES (:id, CAST(:embedding AS vector))
                """
            ),
            values,
        )


def test_real_postgres_returns_only_active_chunks_from_requested_lesson() -> None:
    assert DATABASE_URL is not None
    assert make_url(DATABASE_URL).database.endswith("_test"), "integration DB must end in _test"
    assert os.getenv("AI_API_ALLOW_DESTRUCTIVE_TEST_DB") == "1", (
        "set AI_API_ALLOW_DESTRUCTIVE_TEST_DB=1 for a disposable empty database"
    )

    async def scenario() -> None:
        engine = create_async_engine(DATABASE_URL)
        lesson_id = uuid4()
        other_lesson_id = uuid4()
        active_material_id = uuid4()
        created_schema = False
        try:
            await _create_schema(engine)
            created_schema = True
            await _insert_chunk(
                engine,
                row_id=1,
                lesson_id=lesson_id,
                material_id=active_material_id,
                state="ACTIVE",
                content="target active material",
                embedding=_vector(1.0),
            )
            await _insert_chunk(
                engine,
                row_id=2,
                lesson_id=lesson_id,
                material_id=uuid4(),
                state="RETIRED",
                content="target retired material",
                embedding=_vector(1.0),
            )
            await _insert_chunk(
                engine,
                row_id=3,
                lesson_id=other_lesson_id,
                material_id=uuid4(),
                state="ACTIVE",
                content="target other lesson",
                embedding=_vector(1.0),
            )

            service = ActiveMaterialRetrievalService(
                FixedEmbedding(), PgvectorActiveMaterialRepository(engine)
            )
            hits = await service.retrieve(
                lesson_id=lesson_id,
                query_text="target",
                top_k=10,
            )

            assert [hit.material_id for hit in hits] == [active_material_id]
            assert [hit.text for hit in hits] == ["target active material"]
        finally:
            try:
                if created_schema:
                    async with engine.begin() as connection:
                        await connection.execute(text("DROP SCHEMA ai CASCADE"))
            finally:
                await engine.dispose()

    asyncio.run(scenario())
