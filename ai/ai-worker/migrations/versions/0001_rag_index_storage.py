"""Create the Python-owned RAG index storage."""

from alembic import op


revision = "0001_rag_index_storage"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.execute("CREATE SCHEMA IF NOT EXISTS ai")
    op.execute(
        """
        DO $$ BEGIN
          IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'ai_app') THEN
            CREATE ROLE ai_app NOLOGIN;
          END IF;
        END $$
        """
    )
    op.execute(
        """
        DO $$ BEGIN
          IF EXISTS (SELECT 1 FROM pg_namespace WHERE nspname = 'core') THEN
            EXECUTE 'REVOKE ALL ON SCHEMA core FROM ai_app';
          END IF;
        END $$
        """
    )
    op.execute("REVOKE CREATE ON SCHEMA ai FROM ai_app")
    op.execute("GRANT USAGE ON SCHEMA ai TO ai_app")
    op.execute(
        """
        CREATE TABLE ai.job_run (
          id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
          job_id varchar(128) NOT NULL UNIQUE,
          idempotency_key varchar(256) NOT NULL UNIQUE,
          task_type varchar(32) NOT NULL CHECK (task_type IN ('MATERIAL_INDEX', 'MATERIAL_DELETE')),
          tenant_id varchar(128) NOT NULL,
          course_id bigint NOT NULL CHECK (course_id > 0),
          lesson_id bigint NOT NULL CHECK (lesson_id > 0),
          material_id bigint NOT NULL CHECK (material_id > 0),
          material_version integer NOT NULL CHECK (material_version > 0),
          status varchar(16) NOT NULL CHECK (status IN ('RUNNING', 'SUCCEEDED', 'FAILED')),
          correlation_id varchar(128) NOT NULL,
          error_code varchar(128),
          error_message varchar(1000),
          error_retryable boolean,
          callback_delivered_at timestamptz,
          started_at timestamptz NOT NULL DEFAULT now(),
          ended_at timestamptz,
          created_at timestamptz NOT NULL DEFAULT now(),
          updated_at timestamptz NOT NULL DEFAULT now(),
          CHECK ((status = 'FAILED') = (error_code IS NOT NULL)),
          CHECK (error_code IS NULL OR (error_message IS NOT NULL AND error_retryable IS NOT NULL)),
          CHECK ((status = 'RUNNING') = (ended_at IS NULL))
        )
        """
    )
    op.execute(
        """
        CREATE TABLE ai.model_run (
          id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
          task_type varchar(32) NOT NULL CHECK (task_type IN ('EMBED', 'ANSWER')),
          provider varchar(100) NOT NULL,
          model_name varchar(200) NOT NULL,
          model_revision varchar(200) NOT NULL,
          dimensions integer,
          prompt_version varchar(100),
          parameters_json jsonb NOT NULL DEFAULT '{}'::jsonb,
          status varchar(16) NOT NULL CHECK (status IN ('RUNNING', 'SUCCEEDED', 'FAILED', 'CANCELLED')),
          correlation_id varchar(128) NOT NULL,
          started_at timestamptz NOT NULL DEFAULT now(),
          ended_at timestamptz,
          error_code varchar(128),
          created_at timestamptz NOT NULL DEFAULT now(),
          CHECK (dimensions IS NULL OR dimensions > 0),
          CHECK ((status = 'RUNNING') = (ended_at IS NULL))
        )
        """
    )
    op.execute(
        """
        CREATE TABLE ai.material_version (
          id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
          tenant_id varchar(128) NOT NULL,
          course_id bigint NOT NULL CHECK (course_id > 0),
          lesson_id bigint NOT NULL CHECK (lesson_id > 0),
          material_id bigint NOT NULL CHECK (material_id > 0),
          material_version integer NOT NULL CHECK (material_version > 0),
          state varchar(16) NOT NULL CHECK (state IN ('BUILDING', 'ACTIVE', 'RETIRED', 'FAILED')),
          source_bucket varchar(255) NOT NULL,
          source_object_key varchar(1024) NOT NULL,
          chunk_strategy varchar(100) NOT NULL,
          job_run_id bigint NOT NULL REFERENCES ai.job_run(id),
          created_at timestamptz NOT NULL DEFAULT now(),
          activated_at timestamptz,
          retired_at timestamptz,
          UNIQUE (tenant_id, material_id, material_version)
        )
        """
    )
    op.execute(
        "CREATE UNIQUE INDEX uq_material_one_active ON ai.material_version (tenant_id, material_id) WHERE state = 'ACTIVE'"
    )
    op.execute(
        """
        CREATE TABLE ai.document_chunk (
          id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
          material_version_id bigint NOT NULL REFERENCES ai.material_version(id) ON DELETE CASCADE,
          chunk_index integer NOT NULL CHECK (chunk_index >= 0),
          page integer NOT NULL CHECK (page > 0),
          text text NOT NULL CHECK (length(text) > 0),
          content_hash varchar(128) NOT NULL,
          search_vector tsvector GENERATED ALWAYS AS (to_tsvector('simple', text)) STORED,
          metadata_json jsonb NOT NULL DEFAULT '{}'::jsonb,
          created_at timestamptz NOT NULL DEFAULT now(),
          UNIQUE (material_version_id, chunk_index)
        )
        """
    )
    op.execute("CREATE INDEX ix_document_chunk_fts ON ai.document_chunk USING gin (search_vector)")
    op.execute(
        """
        CREATE TABLE ai.chunk_embedding (
          chunk_id bigint PRIMARY KEY REFERENCES ai.document_chunk(id) ON DELETE CASCADE,
          model_run_id bigint NOT NULL REFERENCES ai.model_run(id),
          model_name varchar(200) NOT NULL,
          model_revision varchar(200) NOT NULL,
          dimensions integer NOT NULL DEFAULT 1024 CHECK (dimensions = 1024),
          embedding vector(1024) NOT NULL,
          normalized boolean NOT NULL DEFAULT true,
          created_at timestamptz NOT NULL DEFAULT now()
        )
        """
    )
    op.execute(
        "CREATE INDEX ix_chunk_embedding_hnsw ON ai.chunk_embedding USING hnsw (embedding vector_cosine_ops)"
    )
    op.execute("CREATE INDEX ix_material_scope ON ai.material_version (tenant_id, lesson_id, state)")
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA ai TO ai_app")
    op.execute("GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA ai TO ai_app")
    op.execute("ALTER DEFAULT PRIVILEGES IN SCHEMA ai GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO ai_app")
    op.execute("ALTER DEFAULT PRIVILEGES IN SCHEMA ai GRANT USAGE, SELECT ON SEQUENCES TO ai_app")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS ai.chunk_embedding")
    op.execute("DROP TABLE IF EXISTS ai.document_chunk")
    op.execute("DROP TABLE IF EXISTS ai.material_version")
    op.execute("DROP TABLE IF EXISTS ai.model_run")
    op.execute("DROP TABLE IF EXISTS ai.job_run")
    op.execute("DROP SCHEMA IF EXISTS ai")
