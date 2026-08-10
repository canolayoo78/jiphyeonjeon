--
-- PostgreSQL database dump
--

\restrict 36x2RZebyidyafGgOYChS7wOOmel1gtdcIen8Ffbv8ySfpKslawDszDe2FncDQd

-- Dumped from database version 16.14 (Debian 16.14-1.pgdg12+1)
-- Dumped by pg_dump version 16.14 (Debian 16.14-1.pgdg12+1)

SET statement_timeout = 0;
SET lock_timeout = 0;
SET idle_in_transaction_session_timeout = 0;
SET client_encoding = 'UTF8';
SET standard_conforming_strings = on;
SELECT pg_catalog.set_config('search_path', '', false);
SET check_function_bodies = false;
SET xmloption = content;
SET client_min_messages = warning;
SET row_security = off;

--
-- Name: ai; Type: SCHEMA; Schema: -; Owner: -
--

CREATE SCHEMA ai;


--
-- Name: SCHEMA ai; Type: COMMENT; Schema: -; Owner: -
--

COMMENT ON SCHEMA ai IS 'Python 단독 쓰기 — 후보/원본 (ADR-0006)';


--
-- Name: core; Type: SCHEMA; Schema: -; Owner: -
--

CREATE SCHEMA core;


--
-- Name: SCHEMA core; Type: COMMENT; Schema: -; Owner: -
--

COMMENT ON SCHEMA core IS 'Spring 단독 쓰기 — 공식 read model (ADR-0006)';


--
-- Name: ko_kr; Type: COLLATION; Schema: core; Owner: -
--

CREATE COLLATION core.ko_kr (provider = icu, locale = 'ko-KR');


--
-- Name: vector; Type: EXTENSION; Schema: -; Owner: -
--

CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA public;


--
-- Name: EXTENSION vector; Type: COMMENT; Schema: -; Owner: -
--

COMMENT ON EXTENSION vector IS 'vector data type and ivfflat and hnsw access methods';


--
-- Name: reject_lesson_delivery_type_change(); Type: FUNCTION; Schema: core; Owner: -
--

CREATE FUNCTION core.reject_lesson_delivery_type_change() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
BEGIN
  IF NEW.delivery_type IS DISTINCT FROM OLD.delivery_type THEN
    RAISE EXCEPTION 'lesson delivery_type is immutable'
      USING ERRCODE = '23514', CONSTRAINT = 'lesson_delivery_type_immutable';
  END IF;
  RETURN NEW;
END;
$$;


--
-- Name: require_live_lesson_type(); Type: FUNCTION; Schema: core; Owner: -
--

CREATE FUNCTION core.require_live_lesson_type() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
BEGIN
  IF NOT EXISTS (
    SELECT 1 FROM core.lesson l
    WHERE l.id = NEW.lesson_id AND l.delivery_type = 'LIVE'
  ) THEN
    RAISE EXCEPTION 'live_session requires a LIVE lesson'
      USING ERRCODE = '23514', CONSTRAINT = 'live_session_lesson_type_check';
  END IF;
  RETURN NEW;
END;
$$;


--
-- Name: require_recorded_lesson_type(); Type: FUNCTION; Schema: core; Owner: -
--

CREATE FUNCTION core.require_recorded_lesson_type() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
BEGIN
  IF NOT EXISTS (
    SELECT 1 FROM core.lesson l
    WHERE l.id = NEW.lesson_id AND l.delivery_type = 'RECORDED'
  ) THEN
    RAISE EXCEPTION 'recorded_video requires a RECORDED lesson'
      USING ERRCODE = '23514', CONSTRAINT = 'recorded_video_lesson_type_check';
  END IF;
  RETURN NEW;
END;
$$;


--
-- Name: trg_lesson_count(); Type: FUNCTION; Schema: core; Owner: -
--

CREATE FUNCTION core.trg_lesson_count() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
DECLARE cur_id uuid;
BEGIN
  IF TG_OP = 'INSERT' THEN
    SELECT curriculum_id INTO cur_id FROM core.section WHERE id = NEW.section_id;
    UPDATE core.curriculum
      SET lesson_count = lesson_count + 1,
          published_lesson_count = published_lesson_count + (CASE WHEN NEW.status = 'PUBLISHED' THEN 1 ELSE 0 END)
      WHERE id = cur_id;
  ELSIF TG_OP = 'DELETE' THEN
    SELECT curriculum_id INTO cur_id FROM core.section WHERE id = OLD.section_id;
    IF cur_id IS NOT NULL THEN
      UPDATE core.curriculum
        SET lesson_count = lesson_count - 1,
            published_lesson_count = published_lesson_count - (CASE WHEN OLD.status = 'PUBLISHED' THEN 1 ELSE 0 END)
        WHERE id = cur_id;
    END IF;
  ELSIF TG_OP = 'UPDATE' THEN
    IF NEW.status IS DISTINCT FROM OLD.status THEN
      SELECT curriculum_id INTO cur_id FROM core.section WHERE id = NEW.section_id;
      UPDATE core.curriculum
        SET published_lesson_count = published_lesson_count
              + (CASE WHEN NEW.status = 'PUBLISHED' THEN 1 ELSE 0 END)
              - (CASE WHEN OLD.status = 'PUBLISHED' THEN 1 ELSE 0 END)
        WHERE id = cur_id;
    END IF;
  END IF;
  RETURN NULL;
END $$;


--
-- Name: trg_section_count(); Type: FUNCTION; Schema: core; Owner: -
--

CREATE FUNCTION core.trg_section_count() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
BEGIN
  IF TG_OP = 'INSERT' THEN
    UPDATE core.curriculum SET section_count = section_count + 1 WHERE id = NEW.curriculum_id;
  ELSIF TG_OP = 'DELETE' THEN
    UPDATE core.curriculum SET section_count = section_count - 1 WHERE id = OLD.curriculum_id;
  END IF;
  RETURN NULL;
END $$;


SET default_tablespace = '';

SET default_table_access_method = heap;

--
-- Name: annotation_highlight; Type: TABLE; Schema: ai; Owner: -
--

CREATE TABLE ai.annotation_highlight (
    id bigint NOT NULL,
    highlight_id uuid NOT NULL,
    curriculum_id uuid NOT NULL,
    lesson_id uuid NOT NULL,
    session_id uuid NOT NULL,
    session_ms bigint NOT NULL,
    captured_at timestamp with time zone NOT NULL,
    text text NOT NULL,
    embedding public.vector(1024) NOT NULL,
    state character varying(16) NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    search_vector tsvector GENERATED ALWAYS AS (to_tsvector('simple'::regconfig, text)) STORED,
    CONSTRAINT annotation_highlight_session_ms_check CHECK ((session_ms >= 0)),
    CONSTRAINT annotation_highlight_state_check CHECK (((state)::text = ANY ((ARRAY['ACTIVE'::character varying, 'DELETED'::character varying])::text[]))),
    CONSTRAINT annotation_highlight_text_check CHECK ((length(btrim(text)) > 0))
);


--
-- Name: annotation_highlight_id_seq; Type: SEQUENCE; Schema: ai; Owner: -
--

ALTER TABLE ai.annotation_highlight ALTER COLUMN id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME ai.annotation_highlight_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: chunk_embedding; Type: TABLE; Schema: ai; Owner: -
--

CREATE TABLE ai.chunk_embedding (
    chunk_id bigint NOT NULL,
    model_run_id bigint NOT NULL,
    model_name character varying(200) NOT NULL,
    model_revision character varying(200) NOT NULL,
    dimensions integer DEFAULT 1024 NOT NULL,
    embedding public.vector(1024) NOT NULL,
    normalized boolean DEFAULT true NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT chunk_embedding_dimensions_check CHECK ((dimensions = 1024)),
    CONSTRAINT chunk_embedding_normalized_check CHECK (normalized)
);


--
-- Name: document_chunk; Type: TABLE; Schema: ai; Owner: -
--

CREATE TABLE ai.document_chunk (
    id bigint NOT NULL,
    material_version_id bigint NOT NULL,
    chunk_index integer NOT NULL,
    page integer NOT NULL,
    text text NOT NULL,
    content_hash character varying(128) NOT NULL,
    search_vector tsvector GENERATED ALWAYS AS (to_tsvector('simple'::regconfig, text)) STORED,
    metadata_json jsonb DEFAULT '{}'::jsonb NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT document_chunk_chunk_index_check CHECK ((chunk_index >= 0)),
    CONSTRAINT document_chunk_page_check CHECK ((page > 0)),
    CONSTRAINT document_chunk_text_check CHECK ((length(text) > 0))
);


--
-- Name: document_chunk_id_seq; Type: SEQUENCE; Schema: ai; Owner: -
--

ALTER TABLE ai.document_chunk ALTER COLUMN id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME ai.document_chunk_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: job_run; Type: TABLE; Schema: ai; Owner: -
--

CREATE TABLE ai.job_run (
    id bigint NOT NULL,
    job_id character varying(128) NOT NULL,
    idempotency_key character varying(256) NOT NULL,
    task_type character varying(32) NOT NULL,
    tenant_id character varying(128) NOT NULL,
    curriculum_id uuid NOT NULL,
    lesson_id uuid,
    material_id uuid NOT NULL,
    material_version integer NOT NULL,
    status character varying(16) NOT NULL,
    correlation_id character varying(128) NOT NULL,
    error_code character varying(128),
    error_message character varying(1000),
    error_retryable boolean,
    callback_delivered_at timestamp with time zone,
    started_at timestamp with time zone DEFAULT now() NOT NULL,
    ended_at timestamp with time zone,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT job_run_check CHECK ((((status)::text = 'FAILED'::text) = (error_code IS NOT NULL))),
    CONSTRAINT job_run_check1 CHECK (((error_code IS NULL) OR ((error_message IS NOT NULL) AND (error_retryable IS NOT NULL)))),
    CONSTRAINT job_run_check2 CHECK ((((status)::text = 'RUNNING'::text) = (ended_at IS NULL))),
    CONSTRAINT job_run_material_version_check CHECK ((material_version > 0)),
    CONSTRAINT job_run_status_check CHECK (((status)::text = ANY ((ARRAY['RUNNING'::character varying, 'SUCCEEDED'::character varying, 'FAILED'::character varying, 'CANCELLED'::character varying])::text[]))),
    CONSTRAINT job_run_task_type_check CHECK (((task_type)::text = ANY ((ARRAY['MATERIAL_INDEX'::character varying, 'MATERIAL_DELETE'::character varying])::text[])))
);


--
-- Name: job_run_id_seq; Type: SEQUENCE; Schema: ai; Owner: -
--

ALTER TABLE ai.job_run ALTER COLUMN id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME ai.job_run_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: material_key_term; Type: TABLE; Schema: ai; Owner: -
--

CREATE TABLE ai.material_key_term (
    material_version_id bigint NOT NULL,
    term text NOT NULL,
    definition text NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT material_key_term_definition_check CHECK ((length(btrim(definition)) > 0)),
    CONSTRAINT material_key_term_term_check CHECK ((length(btrim(term)) > 0))
);


--
-- Name: material_version; Type: TABLE; Schema: ai; Owner: -
--

CREATE TABLE ai.material_version (
    id bigint NOT NULL,
    tenant_id character varying(128) NOT NULL,
    curriculum_id uuid NOT NULL,
    lesson_id uuid,
    material_id uuid NOT NULL,
    material_version integer NOT NULL,
    state character varying(16) NOT NULL,
    source_bucket character varying(255) NOT NULL,
    source_object_key character varying(1024) NOT NULL,
    chunk_strategy character varying(100) NOT NULL,
    input_fingerprint character varying(64) NOT NULL,
    job_run_id bigint NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    activated_at timestamp with time zone,
    retired_at timestamp with time zone,
    key_term_status character varying(20) DEFAULT 'NOT_REQUESTED'::character varying NOT NULL,
    key_term_count integer DEFAULT 0 NOT NULL,
    key_term_truncated boolean DEFAULT false NOT NULL,
    key_term_failure_code character varying(128),
    CONSTRAINT ck_material_version_key_term_result CHECK (((((key_term_status)::text = 'READY'::text) AND (key_term_count > 0) AND (key_term_failure_code IS NULL)) OR (((key_term_status)::text = ANY ((ARRAY['NOT_REQUESTED'::character varying, 'PENDING'::character varying, 'EMPTY'::character varying])::text[])) AND (key_term_count = 0) AND (key_term_failure_code IS NULL)) OR (((key_term_status)::text = 'FAILED'::text) AND (key_term_count = 0) AND (key_term_failure_code IS NOT NULL)))),
    CONSTRAINT material_version_input_fingerprint_check CHECK (((input_fingerprint)::text ~ '^[0-9a-f]{64}$'::text)),
    CONSTRAINT material_version_key_term_count_check CHECK ((key_term_count >= 0)),
    CONSTRAINT material_version_key_term_status_check CHECK (((key_term_status)::text = ANY ((ARRAY['NOT_REQUESTED'::character varying, 'PENDING'::character varying, 'READY'::character varying, 'EMPTY'::character varying, 'FAILED'::character varying])::text[]))),
    CONSTRAINT material_version_material_version_check CHECK ((material_version > 0)),
    CONSTRAINT material_version_state_check CHECK (((state)::text = ANY ((ARRAY['BUILDING'::character varying, 'ACTIVE'::character varying, 'RETIRED'::character varying, 'FAILED'::character varying])::text[])))
);


--
-- Name: material_version_id_seq; Type: SEQUENCE; Schema: ai; Owner: -
--

ALTER TABLE ai.material_version ALTER COLUMN id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME ai.material_version_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: model_run; Type: TABLE; Schema: ai; Owner: -
--

CREATE TABLE ai.model_run (
    id bigint NOT NULL,
    task_type character varying(32) NOT NULL,
    provider character varying(100) NOT NULL,
    model_name character varying(200) NOT NULL,
    model_revision character varying(200) NOT NULL,
    dimensions integer,
    prompt_version character varying(100),
    parameters_json jsonb DEFAULT '{}'::jsonb NOT NULL,
    status character varying(16) NOT NULL,
    correlation_id character varying(128) NOT NULL,
    started_at timestamp with time zone DEFAULT now() NOT NULL,
    ended_at timestamp with time zone,
    error_code character varying(128),
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT model_run_check CHECK ((((status)::text = 'RUNNING'::text) = (ended_at IS NULL))),
    CONSTRAINT model_run_dimensions_check CHECK (((dimensions IS NULL) OR (dimensions > 0))),
    CONSTRAINT model_run_status_check CHECK (((status)::text = ANY ((ARRAY['RUNNING'::character varying, 'SUCCEEDED'::character varying, 'FAILED'::character varying, 'CANCELLED'::character varying])::text[]))),
    CONSTRAINT model_run_task_type_check CHECK (((task_type)::text = ANY ((ARRAY['EMBED'::character varying, 'ANSWER'::character varying])::text[])))
);


--
-- Name: model_run_id_seq; Type: SEQUENCE; Schema: ai; Owner: -
--

ALTER TABLE ai.model_run ALTER COLUMN id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME ai.model_run_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: annotation_highlight; Type: TABLE; Schema: core; Owner: -
--

CREATE TABLE core.annotation_highlight (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    live_session_id uuid NOT NULL,
    lesson_id uuid NOT NULL,
    curriculum_id uuid NOT NULL,
    asset_id uuid NOT NULL,
    session_ms bigint NOT NULL,
    interpreted_text text,
    index_status character varying(20) DEFAULT 'PENDING'::character varying NOT NULL,
    removed_at timestamp with time zone,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    attempt_count integer DEFAULT 0 NOT NULL,
    next_attempt_at timestamp with time zone,
    last_error text,
    CONSTRAINT annotation_highlight_index_status_check CHECK (((index_status)::text = ANY ((ARRAY['PENDING'::character varying, 'PROCESSING'::character varying, 'READY'::character varying, 'FAILED'::character varying])::text[])))
);


--
-- Name: TABLE annotation_highlight; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON TABLE core.annotation_highlight IS '강조 판서 스냅샷(화면+판서 합성 크롭). 영실이 근거의 원본. 강조 스트로크와 수명이 분리된다.';


--
-- Name: COLUMN annotation_highlight.session_ms; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.annotation_highlight.session_ms IS '라이브 시작 기준 경과 ms. 다시보기 근거 앵커.';


--
-- Name: COLUMN annotation_highlight.interpreted_text; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.annotation_highlight.interpreted_text IS '강사가 확인한 해석 텍스트. 없을 수 있다.';


--
-- Name: COLUMN annotation_highlight.index_status; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.annotation_highlight.index_status IS 'AI 색인 상태. PENDING/PROCESSING/READY/FAILED.';


--
-- Name: COLUMN annotation_highlight.removed_at; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.annotation_highlight.removed_at IS '강사가 근거에서 뺀 시각(소프트 삭제).';


--
-- Name: COLUMN annotation_highlight.attempt_count; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.annotation_highlight.attempt_count IS '비전 설명 시도 횟수. 상한을 넘으면 FAILED로 내린다.';


--
-- Name: COLUMN annotation_highlight.next_attempt_at; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.annotation_highlight.next_attempt_at IS '이 시각 이후에 다시 시도한다(지수 백오프). null이면 즉시 대상.';


--
-- Name: COLUMN annotation_highlight.last_error; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.annotation_highlight.last_error IS '마지막 실패 사유. 왜 근거가 안 붙었는지 사람이 확인할 유일한 흔적이다.';


--
-- Name: app_user; Type: TABLE; Schema: core; Owner: -
--

CREATE TABLE core.app_user (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    email character varying(320) NOT NULL,
    password_hash text NOT NULL,
    display_name character varying(100) NOT NULL,
    role character varying(20) NOT NULL,
    status character varying(20) DEFAULT 'PENDING'::character varying NOT NULL,
    profile_image_asset_id uuid,
    withdrawn_at timestamp with time zone,
    last_login_at timestamp with time zone,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT app_user_role_check CHECK (((role)::text = ANY ((ARRAY['STUDENT'::character varying, 'INSTRUCTOR'::character varying, 'OPERATOR'::character varying])::text[]))),
    CONSTRAINT app_user_status_check CHECK (((status)::text = ANY ((ARRAY['PENDING'::character varying, 'ACTIVE'::character varying, 'SUSPENDED'::character varying, 'WITHDRAWN'::character varying])::text[])))
);


--
-- Name: TABLE app_user; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON TABLE core.app_user IS '서비스 사용자(학생·강사·운영자) 계정. 인증·신원의 정본.';


--
-- Name: COLUMN app_user.id; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.app_user.id IS 'app_user 고유 식별자.';


--
-- Name: COLUMN app_user.email; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.app_user.email IS '로그인 수단(이메일). 유니크. 불변 신원은 id가 담당하며 이메일은 재인증으로 변경 가능.';


--
-- Name: COLUMN app_user.password_hash; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.app_user.password_hash IS '단방향 해시 비밀번호. 응답 DTO에 절대 노출 안 함. 소셜 로그인 도입 시 nullable로 완화.';


--
-- Name: COLUMN app_user.display_name; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.app_user.display_name IS '화면에 표시할 사용자 이름(가변).';


--
-- Name: COLUMN app_user.role; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.app_user.role IS '전역 역할. 가입 경로로는 STUDENT/INSTRUCTOR만 생성, OPERATOR는 별도.';


--
-- Name: COLUMN app_user.status; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.app_user.status IS '계정 상태. PENDING=이메일 미인증, ACTIVE=정상, SUSPENDED=관리자 정지, WITHDRAWN=탈퇴.';


--
-- Name: COLUMN app_user.profile_image_asset_id; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.app_user.profile_image_asset_id IS '프로필 이미지 파일(asset) 참조. 없으면 NULL.';


--
-- Name: COLUMN app_user.withdrawn_at; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.app_user.withdrawn_at IS '탈퇴 시각. updated_at은 어떤 수정에도 바뀌므로 탈퇴 시점 보존을 위한 전용 컬럼(보존정책·감사용).';


--
-- Name: COLUMN app_user.last_login_at; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.app_user.last_login_at IS '마지막 로그인 성공 시각.';


--
-- Name: COLUMN app_user.created_at; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.app_user.created_at IS '행 생성 시각.';


--
-- Name: COLUMN app_user.updated_at; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.app_user.updated_at IS '행 마지막 수정 시각.';


--
-- Name: asset; Type: TABLE; Schema: core; Owner: -
--

CREATE TABLE core.asset (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    kind character varying(30) NOT NULL,
    bucket character varying(255) NOT NULL,
    object_key text NOT NULL,
    original_filename character varying(500),
    content_type character varying(255),
    size_bytes bigint,
    checksum character varying(128),
    status character varying(20) DEFAULT 'PENDING'::character varying NOT NULL,
    uploaded_by uuid,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT asset_kind_check CHECK (((kind)::text = ANY ((ARRAY['PROFILE_IMAGE'::character varying, 'THUMBNAIL'::character varying, 'MATERIAL'::character varying, 'RECORDED_VIDEO_SOURCE'::character varying, 'ANNOTATION_SNAPSHOT'::character varying])::text[]))),
    CONSTRAINT asset_status_check CHECK (((status)::text = ANY ((ARRAY['PENDING'::character varying, 'UPLOADED'::character varying, 'FAILED'::character varying, 'DELETED'::character varying])::text[])))
);


--
-- Name: TABLE asset; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON TABLE core.asset IS '업로드 파일(presigned 방식)의 저장·상태 레코드. video(Egress 산출)는 제외하고 자체 테이블.';


--
-- Name: COLUMN asset.id; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.asset.id IS 'asset 고유 식별자.';


--
-- Name: COLUMN asset.kind; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.asset.kind IS '파일 용도. PROFILE_IMAGE/THUMBNAIL/MATERIAL/RECORDED_VIDEO_SOURCE/ANNOTATION_SNAPSHOT.';


--
-- Name: COLUMN asset.bucket; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.asset.bucket IS '객체 저장소 버킷.';


--
-- Name: COLUMN asset.object_key; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.asset.object_key IS '버킷 내 비공개 파일 키. 사용자에게 노출 안 하고 URL은 온디맨드 발급.';


--
-- Name: COLUMN asset.original_filename; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.asset.original_filename IS '업로드 당시 원본 파일명(표시용).';


--
-- Name: COLUMN asset.content_type; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.asset.content_type IS '파일 MIME 타입.';


--
-- Name: COLUMN asset.size_bytes; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.asset.size_bytes IS '파일 크기(바이트).';


--
-- Name: COLUMN asset.checksum; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.asset.checksum IS '무결성·내용 확인용 체크섬. (내용 중복 dedup은 MVP 미적용)';


--
-- Name: COLUMN asset.status; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.asset.status IS 'presigned 업로드 상태. PENDING=URL 발급·대기, UPLOADED=검증 완료, FAILED, DELETED.';


--
-- Name: COLUMN asset.uploaded_by; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.asset.uploaded_by IS '업로드한 사용자.';


--
-- Name: COLUMN asset.created_at; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.asset.created_at IS '행 생성 시각.';


--
-- Name: COLUMN asset.updated_at; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.asset.updated_at IS '행 마지막 수정 시각.';


--
-- Name: chat_message; Type: TABLE; Schema: core; Owner: -
--

CREATE TABLE core.chat_message (
    id bigint NOT NULL,
    live_session_id uuid NOT NULL,
    lesson_id uuid NOT NULL,
    user_id uuid NOT NULL,
    is_anonymous boolean DEFAULT false NOT NULL,
    sender_name character varying(100) NOT NULL,
    session_ms bigint NOT NULL,
    text text NOT NULL,
    is_question boolean DEFAULT false NOT NULL,
    client_message_id character varying(64) NOT NULL,
    deleted_at timestamp with time zone,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: TABLE chat_message; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON TABLE core.chat_message IS '라이브 채팅(고빈도 append). 유튜브 라이브식 실시간. 익명 선택 가능, 삭제는 관리자/강사만.';


--
-- Name: COLUMN chat_message.id; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.chat_message.id IS 'chat_message 고유 식별자.';


--
-- Name: COLUMN chat_message.live_session_id; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.chat_message.live_session_id IS '연결된 라이브 세션.';


--
-- Name: COLUMN chat_message.lesson_id; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.chat_message.lesson_id IS '연결된 레슨(비정규화).';


--
-- Name: COLUMN chat_message.user_id; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.chat_message.user_id IS '작성자. 제재·신고용으로 저장하되 응답에는 절대 노출 안 함.';


--
-- Name: COLUMN chat_message.is_anonymous; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.chat_message.is_anonymous IS '학생의 익명 선택 여부.';


--
-- Name: COLUMN chat_message.sender_name; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.chat_message.sender_name IS '화면 표시명 스냅샷(익명이면 별명, 아니면 그 시점 display_name). 이름 변경에 안 흔들리게 스냅샷.';


--
-- Name: COLUMN chat_message.session_ms; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.chat_message.session_ms IS '서버 수신 세션 상대 시각(리플레이 정렬 기준).';


--
-- Name: COLUMN chat_message.text; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.chat_message.text IS '메시지 본문.';


--
-- Name: COLUMN chat_message.is_question; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.chat_message.is_question IS '질문으로 등록된 채팅(강사용 질문 핀 집계 소스).';


--
-- Name: COLUMN chat_message.client_message_id; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.chat_message.client_message_id IS '멱등 발송 키. UNIQUE로 더블 전송 차단.';


--
-- Name: COLUMN chat_message.deleted_at; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.chat_message.deleted_at IS '관리자/강사 삭제(소프트). 리플레이에서 제외.';


--
-- Name: COLUMN chat_message.created_at; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.chat_message.created_at IS '행 생성 시각.';


--
-- Name: COLUMN chat_message.updated_at; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.chat_message.updated_at IS '행 마지막 수정 시각.';


--
-- Name: chat_message_id_seq; Type: SEQUENCE; Schema: core; Owner: -
--

ALTER TABLE core.chat_message ALTER COLUMN id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME core.chat_message_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: curriculum; Type: TABLE; Schema: core; Owner: -
--

CREATE TABLE core.curriculum (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    instructor_id uuid NOT NULL,
    title character varying(200) NOT NULL COLLATE core.ko_kr,
    summary character varying(500),
    description text,
    thumbnail_asset_id uuid,
    lifecycle_status character varying(20) DEFAULT 'DRAFT'::character varying NOT NULL,
    starts_at timestamp with time zone,
    ends_at timestamp with time zone,
    enrollment_type character varying(20) DEFAULT 'IMMEDIATE'::character varying NOT NULL,
    enrollment_opens_at timestamp with time zone,
    enrollment_closes_at timestamp with time zone,
    structure_version integer DEFAULT 0 NOT NULL,
    section_count integer DEFAULT 0 NOT NULL,
    lesson_count integer DEFAULT 0 NOT NULL,
    published_lesson_count integer DEFAULT 0 NOT NULL,
    published_at timestamp with time zone,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT curriculum_enrollment_type_check CHECK (((enrollment_type)::text = ANY ((ARRAY['IMMEDIATE'::character varying, 'APPROVAL_REQUIRED'::character varying, 'INVITATION_ONLY'::character varying])::text[]))),
    CONSTRAINT curriculum_lifecycle_status_check CHECK (((lifecycle_status)::text = ANY ((ARRAY['DRAFT'::character varying, 'PUBLISHED'::character varying, 'ARCHIVED'::character varying])::text[])))
);


--
-- Name: TABLE curriculum; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON TABLE core.curriculum IS '강의 묶음(FE 표기 "커리큘럼"). curriculum→section→lesson 트리의 루트, 강사 소유.';


--
-- Name: COLUMN curriculum.id; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.curriculum.id IS 'curriculum 고유 식별자.';


--
-- Name: COLUMN curriculum.instructor_id; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.curriculum.instructor_id IS '소유 강사.';


--
-- Name: COLUMN curriculum.title; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.curriculum.title IS '커리큘럼 제목. 이름순은 core.ko_kr(ko-KR ICU)로 정렬하며 한글·영문 제목을 모두 허용한다.';


--
-- Name: COLUMN curriculum.summary; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.curriculum.summary IS '카드용 짧은 소개.';


--
-- Name: COLUMN curriculum.description; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.curriculum.description IS '상세 설명.';


--
-- Name: COLUMN curriculum.thumbnail_asset_id; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.curriculum.thumbnail_asset_id IS '썸네일 이미지 asset 참조.';


--
-- Name: COLUMN curriculum.lifecycle_status; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.curriculum.lifecycle_status IS '게시 생명주기. DRAFT=작성중, PUBLISHED=카탈로그 노출, ARCHIVED=보관. 수강 개폐(OPEN/NOT_OPEN)와는 다른 축.';


--
-- Name: COLUMN curriculum.starts_at; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.curriculum.starts_at IS '수강 기간 시작(nullable).';


--
-- Name: COLUMN curriculum.ends_at; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.curriculum.ends_at IS '수강 기간 종료(nullable).';


--
-- Name: COLUMN curriculum.enrollment_type; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.curriculum.enrollment_type IS '수강 정책. IMMEDIATE=즉시, APPROVAL_REQUIRED=승인, INVITATION_ONLY=초대.';


--
-- Name: COLUMN curriculum.enrollment_opens_at; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.curriculum.enrollment_opens_at IS '수강 신청 시작. OPEN/NOT_OPEN은 이 창+현재시각으로 파생(저장 안 함).';


--
-- Name: COLUMN curriculum.enrollment_closes_at; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.curriculum.enrollment_closes_at IS '수강 신청 마감(nullable).';


--
-- Name: COLUMN curriculum.structure_version; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.curriculum.structure_version IS '섹션/레슨 재정렬 낙관적 잠금 버전. 구조 변경마다 증가.';


--
-- Name: COLUMN curriculum.section_count; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.curriculum.section_count IS '섹션 수(트리거 유지, 리스트 조회 최적화용 비정규화).';


--
-- Name: COLUMN curriculum.lesson_count; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.curriculum.lesson_count IS '레슨 수(트리거 유지).';


--
-- Name: COLUMN curriculum.published_lesson_count; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.curriculum.published_lesson_count IS '게시된 레슨 수(트리거 유지). 레슨이 생성 즉시 게시되므로 lesson_count와 같은 값이 된다.';


--
-- Name: COLUMN curriculum.published_at; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.curriculum.published_at IS '게시 시각(카탈로그 정렬용).';


--
-- Name: COLUMN curriculum.created_at; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.curriculum.created_at IS '행 생성 시각.';


--
-- Name: COLUMN curriculum.updated_at; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.curriculum.updated_at IS '행 마지막 수정 시각.';


--
-- Name: enrollment; Type: TABLE; Schema: core; Owner: -
--

CREATE TABLE core.enrollment (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    curriculum_id uuid NOT NULL,
    user_id uuid NOT NULL,
    status character varying(20) NOT NULL,
    requested_at timestamp with time zone DEFAULT now() NOT NULL,
    decided_at timestamp with time zone,
    enrolled_at timestamp with time zone,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    version bigint DEFAULT 0 NOT NULL,
    CONSTRAINT enrollment_status_check CHECK (((status)::text = ANY ((ARRAY['PENDING'::character varying, 'ACTIVE'::character varying, 'REJECTED'::character varying, 'REVOKED'::character varying, 'CANCELLED'::character varying])::text[])))
);


--
-- Name: TABLE enrollment; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON TABLE core.enrollment IS '학생↔커리큘럼 수강 관계. 접근 권한의 근거이자 강사 수강생명단·학생 내학습 목록의 원천.';


--
-- Name: COLUMN enrollment.id; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.enrollment.id IS 'enrollment 고유 식별자.';


--
-- Name: COLUMN enrollment.curriculum_id; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.enrollment.curriculum_id IS '수강 대상 커리큘럼.';


--
-- Name: COLUMN enrollment.user_id; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.enrollment.user_id IS '수강 학생.';


--
-- Name: COLUMN enrollment.status; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.enrollment.status IS '수강 상태. PENDING(승인 대기)/ACTIVE/REJECTED/REVOKED(강퇴)/CANCELLED(학생 취소). 초깃값은 커리큘럼 정책에 따라 앱이 세팅.';


--
-- Name: COLUMN enrollment.requested_at; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.enrollment.requested_at IS '수강 신청 시각.';


--
-- Name: COLUMN enrollment.decided_at; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.enrollment.decided_at IS '승인/거절 결정 시각.';


--
-- Name: COLUMN enrollment.enrolled_at; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.enrollment.enrolled_at IS 'ACTIVE가 된 시각.';


--
-- Name: COLUMN enrollment.created_at; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.enrollment.created_at IS '행 생성 시각.';


--
-- Name: COLUMN enrollment.updated_at; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.enrollment.updated_at IS '행 마지막 수정 시각.';


--
-- Name: COLUMN enrollment.version; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.enrollment.version IS '낙관적 잠금 버전(@Version). 동시 상태전이 lost-update 방지.';


--
-- Name: external_event_inbox; Type: TABLE; Schema: core; Owner: -
--

CREATE TABLE core.external_event_inbox (
    source character varying(100) NOT NULL,
    source_event_id character varying(255) NOT NULL,
    event_type character varying(150) NOT NULL,
    aggregate_ref character varying(255),
    payload_json jsonb NOT NULL,
    status character varying(20) DEFAULT 'RECEIVED'::character varying NOT NULL,
    received_at timestamp with time zone DEFAULT now() NOT NULL,
    processed_at timestamp with time zone,
    error_detail text,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT external_event_inbox_status_check CHECK (((status)::text = ANY ((ARRAY['RECEIVED'::character varying, 'PROCESSED'::character varying, 'FAILED'::character varying])::text[])))
);


--
-- Name: TABLE external_event_inbox; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON TABLE core.external_event_inbox IS '외부(ai-worker)→Spring 멱등 수신. 복합 PK로 같은 이벤트 재수신 시 한 번만 처리. CP2부터 활성.';


--
-- Name: COLUMN external_event_inbox.source; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.external_event_inbox.source IS '발신 시스템(예: ai-worker).';


--
-- Name: COLUMN external_event_inbox.source_event_id; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.external_event_inbox.source_event_id IS '발신측 이벤트 id. (source,이 값)이 멱등키 겸 PK.';


--
-- Name: COLUMN external_event_inbox.event_type; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.external_event_inbox.event_type IS '이벤트 타입.';


--
-- Name: COLUMN external_event_inbox.aggregate_ref; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.external_event_inbox.aggregate_ref IS '연관 애그리거트 참조(논리, FK 없음).';


--
-- Name: COLUMN external_event_inbox.payload_json; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.external_event_inbox.payload_json IS '이벤트 페이로드(JSON).';


--
-- Name: COLUMN external_event_inbox.status; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.external_event_inbox.status IS '처리 상태. RECEIVED→PROCESSED/FAILED.';


--
-- Name: COLUMN external_event_inbox.received_at; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.external_event_inbox.received_at IS '수신 시각.';


--
-- Name: COLUMN external_event_inbox.processed_at; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.external_event_inbox.processed_at IS '처리 완료 시각.';


--
-- Name: COLUMN external_event_inbox.error_detail; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.external_event_inbox.error_detail IS '처리 실패 상세.';


--
-- Name: COLUMN external_event_inbox.created_at; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.external_event_inbox.created_at IS '행 생성 시각.';


--
-- Name: COLUMN external_event_inbox.updated_at; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.external_event_inbox.updated_at IS '행 마지막 수정 시각.';


--
-- Name: flyway_schema_history; Type: TABLE; Schema: core; Owner: -
--

CREATE TABLE core.flyway_schema_history (
    installed_rank integer NOT NULL,
    version character varying(50),
    description character varying(200) NOT NULL,
    type character varying(20) NOT NULL,
    script character varying(1000) NOT NULL,
    checksum integer,
    installed_by character varying(100) NOT NULL,
    installed_on timestamp without time zone DEFAULT now() NOT NULL,
    execution_time integer NOT NULL,
    success boolean NOT NULL
);


--
-- Name: instructor_profile; Type: TABLE; Schema: core; Owner: -
--

CREATE TABLE core.instructor_profile (
    user_id uuid NOT NULL,
    bio text,
    expertise text[] DEFAULT '{}'::text[] NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: TABLE instructor_profile; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON TABLE core.instructor_profile IS '강사 전용 공개 프로필(1:1). 학생에겐 없어 별도 테이블로 분리.';


--
-- Name: COLUMN instructor_profile.user_id; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.instructor_profile.user_id IS 'app_user 참조(1:1, PK 겸 FK).';


--
-- Name: COLUMN instructor_profile.bio; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.instructor_profile.bio IS '강사 자기소개.';


--
-- Name: COLUMN instructor_profile.expertise; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.instructor_profile.expertise IS '전문분야 태그 목록(단순 표시용 text[]).';


--
-- Name: COLUMN instructor_profile.created_at; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.instructor_profile.created_at IS '행 생성 시각.';


--
-- Name: COLUMN instructor_profile.updated_at; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.instructor_profile.updated_at IS '행 마지막 수정 시각.';


--
-- Name: learning_progress; Type: TABLE; Schema: core; Owner: -
--

CREATE TABLE core.learning_progress (
    id bigint NOT NULL,
    user_id uuid NOT NULL,
    lesson_id uuid NOT NULL,
    last_position_ms bigint DEFAULT 0 NOT NULL,
    progress_percent integer DEFAULT 0 NOT NULL,
    watched_ranges jsonb DEFAULT '[]'::jsonb NOT NULL,
    completed_at timestamp with time zone,
    client_updated_at timestamp with time zone,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: TABLE learning_progress; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON TABLE core.learning_progress IS '학생별·레슨별 진도(user,lesson 1:1). 이어보기 위치와 90% 완료 판정용 시청구간.';


--
-- Name: COLUMN learning_progress.id; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.learning_progress.id IS 'learning_progress 고유 식별자.';


--
-- Name: COLUMN learning_progress.user_id; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.learning_progress.user_id IS '학습자.';


--
-- Name: COLUMN learning_progress.lesson_id; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.learning_progress.lesson_id IS '진도 대상 레슨.';


--
-- Name: COLUMN learning_progress.last_position_ms; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.learning_progress.last_position_ms IS '마지막 재생 위치(이어보기용).';


--
-- Name: COLUMN learning_progress.progress_percent; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.learning_progress.progress_percent IS '서버 계산 진도율 0~100.';


--
-- Name: COLUMN learning_progress.watched_ranges; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.learning_progress.watched_ranges IS '병합된 시청 구간 [{startMs,endMs}...]. 유효 시청량(90% 완료) 계산 + "이미 봤음" 판정(되감기 감지)에 사용.';


--
-- Name: COLUMN learning_progress.completed_at; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.learning_progress.completed_at IS '완료(90% 돌파) 시각. sticky. completed 여부는 이 값으로 파생.';


--
-- Name: COLUMN learning_progress.client_updated_at; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.learning_progress.client_updated_at IS '순서역전 방어. 들어온 값이 저장값보다 클 때만 반영(진도 후퇴 방지).';


--
-- Name: COLUMN learning_progress.created_at; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.learning_progress.created_at IS '행 생성 시각.';


--
-- Name: COLUMN learning_progress.updated_at; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.learning_progress.updated_at IS '행 마지막 수정 시각.';


--
-- Name: learning_progress_id_seq; Type: SEQUENCE; Schema: core; Owner: -
--

ALTER TABLE core.learning_progress ALTER COLUMN id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME core.learning_progress_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: lesson; Type: TABLE; Schema: core; Owner: -
--

CREATE TABLE core.lesson (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    section_id uuid NOT NULL,
    title character varying(200) NOT NULL,
    description text,
    order_index integer NOT NULL,
    status character varying(20) DEFAULT 'PUBLISHED'::character varying NOT NULL,
    ai_ready_at timestamp with time zone,
    published_at timestamp with time zone,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    delivery_type character varying(20) DEFAULT 'LIVE'::character varying NOT NULL,
    CONSTRAINT lesson_delivery_type_check CHECK (((delivery_type)::text = ANY ((ARRAY['LIVE'::character varying, 'RECORDED'::character varying])::text[]))),
    CONSTRAINT lesson_status_check CHECK (((status)::text = 'PUBLISHED'::text))
);


--
-- Name: TABLE lesson; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON TABLE core.lesson IS '학습 최소 단위(한 차시). 라이브·자료·녹화·AI콘텐츠·진도·채팅이 모두 이 레슨에 붙는 중심 엔티티.';


--
-- Name: COLUMN lesson.id; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.lesson.id IS 'lesson 고유 식별자.';


--
-- Name: COLUMN lesson.section_id; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.lesson.section_id IS '소속 섹션.';


--
-- Name: COLUMN lesson.title; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.lesson.title IS '레슨 제목.';


--
-- Name: COLUMN lesson.description; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.lesson.description IS '레슨 설명.';


--
-- Name: COLUMN lesson.order_index; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.lesson.order_index IS '섹션 내 순서. 재정렬은 커리큘럼 구조 API(STRUCTURE-01), 같은 커리큘럼 안에서만 이동.';


--
-- Name: COLUMN lesson.status; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.lesson.status IS '작성 생명주기. 값은 PUBLISHED 하나 — 레슨에는 초안이 없다(ADR-0005). 외부 공개 여부는 curriculum.lifecycle_status가 결정한다.';


--
-- Name: COLUMN lesson.ai_ready_at; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.lesson.ai_ready_at IS 'AI 콘텐츠 처리가 준비된 시각.';


--
-- Name: COLUMN lesson.published_at; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.lesson.published_at IS '레슨을 만든 시각(= 게시 시각). 레슨은 생성 즉시 게시된다.';


--
-- Name: COLUMN lesson.created_at; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.lesson.created_at IS '행 생성 시각.';


--
-- Name: COLUMN lesson.updated_at; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.lesson.updated_at IS '행 마지막 수정 시각.';


--
-- Name: COLUMN lesson.delivery_type; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.lesson.delivery_type IS '강의 전달 방식. LIVE=실시간 강의, RECORDED=MP4 업로드 녹화강의. 생성 후 변경 불가.';


--
-- Name: lesson_glossary_override; Type: TABLE; Schema: core; Owner: -
--

CREATE TABLE core.lesson_glossary_override (
    lesson_id uuid NOT NULL,
    term character varying(200) NOT NULL,
    definition text NOT NULL,
    updated_by uuid NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    deleted_at timestamp with time zone
);


--
-- Name: TABLE lesson_glossary_override; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON TABLE core.lesson_glossary_override IS '강사가 고치거나 더한 용어. ai.material_key_term을 베이스로 읽을 때 덮어쓴다.';


--
-- Name: COLUMN lesson_glossary_override.deleted_at; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.lesson_glossary_override.deleted_at IS '강사가 이 용어를 지운 시각. NULL이면 살아 있는 덮어쓰기다. 같은 용어를 다시 등록하면 NULL로 되돌아간다.';


--
-- Name: live_agent_job; Type: TABLE; Schema: core; Owner: -
--

CREATE TABLE core.live_agent_job (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    live_start_attempt_id uuid NOT NULL,
    live_session_id uuid NOT NULL,
    dispatch_id character varying(128),
    agent_name character varying(128) NOT NULL,
    metadata_json text NOT NULL,
    status character varying(32) NOT NULL,
    job_id character varying(128),
    worker_id character varying(128),
    participant_identity character varying(128),
    stt_session_id character varying(128),
    ready_at timestamp with time zone,
    failure_code character varying(64),
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT live_agent_job_status_check CHECK (((status)::text = ANY ((ARRAY['DISABLED'::character varying, 'DISPATCHED'::character varying, 'ASSUMED_RUNNING'::character varying, 'READY'::character varying, 'FAILED'::character varying, 'DELETED'::character varying])::text[])))
);


--
-- Name: TABLE live_agent_job; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON TABLE core.live_agent_job IS 'start attempt에 귀속된 explicit named AgentDispatch와 STT readiness 상태.';


--
-- Name: COLUMN live_agent_job.status; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.live_agent_job.status IS 'Phase 4a는 ASSUMED_RUNNING, Phase 4b는 실제 job/READY 상태를 기록한다.';


--
-- Name: live_ai_answer; Type: TABLE; Schema: core; Owner: -
--

CREATE TABLE core.live_ai_answer (
    id bigint NOT NULL,
    request_id character varying(128) NOT NULL,
    session_id uuid NOT NULL,
    lesson_id uuid NOT NULL,
    user_id uuid NOT NULL,
    question text NOT NULL,
    answer text DEFAULT ''::text NOT NULL,
    sources jsonb DEFAULT '[]'::jsonb NOT NULL,
    status character varying(16) NOT NULL,
    failure_code character varying(64),
    asked_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT live_ai_answer_status_check CHECK (((status)::text = ANY ((ARRAY['DONE'::character varying, 'INSUFFICIENT'::character varying, 'ERROR'::character varying])::text[])))
);


--
-- Name: TABLE live_ai_answer; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON TABLE core.live_ai_answer IS '라이브 AI 질의응답 기록(개인). 새로고침·재접속 복구용이며 질문자 본인에게만 보인다.';


--
-- Name: live_ai_answer_id_seq; Type: SEQUENCE; Schema: core; Owner: -
--

ALTER TABLE core.live_ai_answer ALTER COLUMN id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME core.live_ai_answer_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: live_annotation_op; Type: TABLE; Schema: core; Owner: -
--

CREATE TABLE core.live_annotation_op (
    id bigint NOT NULL,
    session_id uuid NOT NULL,
    revision bigint NOT NULL,
    op_type text NOT NULL,
    payload jsonb NOT NULL,
    session_ms bigint,
    occurred_at timestamp with time zone NOT NULL,
    received_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT ck_live_annotation_op_type CHECK ((op_type = ANY (ARRAY['snapshot'::text, 'upsert'::text, 'delete'::text, 'clear'::text])))
);


--
-- Name: TABLE live_annotation_op; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON TABLE core.live_annotation_op IS '강사 판서 op append-only 로그(ADR-0051, CONTRACT §3-6b). 라이브 전달은 LiveKit 데이터 채널이 하고 이 테이블은 복원·앵커용 기록이다.';


--
-- Name: COLUMN live_annotation_op.revision; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.live_annotation_op.revision IS '세션 안에서 단조 증가하는 op 번호. 강사가 채번하며 (session_id, revision) UNIQUE로 중복 적재를 막는다.';


--
-- Name: COLUMN live_annotation_op.op_type; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.live_annotation_op.op_type IS 'snapshot(전체 상태) · upsert(요소 추가·수정) · delete(요소 제거) · clear(전체 비움).';


--
-- Name: COLUMN live_annotation_op.payload; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.live_annotation_op.payload IS 'op 본문(camelCase). upsert·snapshot은 elements 배열, delete는 ids 배열, clear는 빈 객체. Excalidraw 요소 JSON을 그대로 담는다.';


--
-- Name: COLUMN live_annotation_op.session_ms; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.live_annotation_op.session_ms IS '세션 상대 ms(근사, ADR-0045와 같은 축). clockOriginAt이 없으면 NULL. 다시보기에서 강조 시점으로 이동하는 앵커다.';


--
-- Name: COLUMN live_annotation_op.occurred_at; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.live_annotation_op.occurred_at IS '강사 브라우저가 op를 만든 시각.';


--
-- Name: COLUMN live_annotation_op.received_at; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.live_annotation_op.received_at IS '서버가 적재한 시각.';


--
-- Name: live_annotation_op_id_seq; Type: SEQUENCE; Schema: core; Owner: -
--

CREATE SEQUENCE core.live_annotation_op_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: live_annotation_op_id_seq; Type: SEQUENCE OWNED BY; Schema: core; Owner: -
--

ALTER SEQUENCE core.live_annotation_op_id_seq OWNED BY core.live_annotation_op.id;


--
-- Name: live_annotation_snapshot; Type: TABLE; Schema: core; Owner: -
--

CREATE TABLE core.live_annotation_snapshot (
    session_id uuid NOT NULL,
    revision bigint NOT NULL,
    payload jsonb NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: TABLE live_annotation_snapshot; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON TABLE core.live_annotation_snapshot IS '판서 복원 체크포인트(ADR-0057). 세션당 한 행이며 새 것이 오면 덮어쓴다.';


--
-- Name: COLUMN live_annotation_snapshot.revision; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.live_annotation_snapshot.revision IS '이 체크포인트가 반영한 마지막 op 번호. 복원은 이보다 큰 op만 얹는다.';


--
-- Name: live_caption; Type: TABLE; Schema: core; Owner: -
--

CREATE TABLE core.live_caption (
    id bigint NOT NULL,
    event_id character varying(128) NOT NULL,
    event_type character varying(32) NOT NULL,
    session_id uuid NOT NULL,
    lesson_id uuid NOT NULL,
    stt_session_id character varying(128) NOT NULL,
    sequence bigint,
    last_sequence bigint,
    stream_elapsed_ms bigint,
    text text,
    reason character varying(32),
    occurred_at timestamp with time zone NOT NULL,
    received_at timestamp with time zone DEFAULT now() NOT NULL,
    audio_started_at timestamp with time zone,
    segment_index bigint,
    start_stream_elapsed_ms bigint,
    end_stream_elapsed_ms bigint,
    boundary_reason character varying(16),
    started_at timestamp with time zone,
    ended_at timestamp with time zone,
    CONSTRAINT live_caption_boundary_reason_check CHECK (((boundary_reason IS NULL) OR ((boundary_reason)::text = ANY ((ARRAY['SILENCE'::character varying, 'MAX_DURATION'::character varying, 'STREAM_END'::character varying])::text[])))),
    CONSTRAINT live_caption_event_type_check CHECK (((event_type)::text = ANY ((ARRAY['caption.delta'::character varying, 'caption.stream.completed'::character varying, 'caption.stream.started'::character varying, 'caption.segment.final'::character varying])::text[])))
);


--
-- Name: TABLE live_caption; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON TABLE core.live_caption IS '라이브 자막 소비 append-only 적재(ADR-0043, CONTRACT §3-4). realtime-agent→Redis Stream 델타를 Spring consumer가 멱등(eventId) 저장.';


--
-- Name: COLUMN live_caption.id; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.live_caption.id IS 'live_caption 고유 식별자(수신 순서).';


--
-- Name: COLUMN live_caption.event_id; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.live_caption.event_id IS 'AI 스트림 이벤트 ID(safeIdentifier). at-least-once write의 유일한 멱등키 — UNIQUE.';


--
-- Name: COLUMN live_caption.event_type; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.live_caption.event_type IS 'caption.delta(증분 자막) 또는 caption.stream.completed(스트림 종료 마커).';


--
-- Name: COLUMN live_caption.session_id; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.live_caption.session_id IS '라이브 세션 ID(FK 없음 — 외부 스트림 raw ingest).';


--
-- Name: COLUMN live_caption.lesson_id; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.live_caption.lesson_id IS '레슨 ID(비정규화, FK 없음).';


--
-- Name: COLUMN live_caption.stt_session_id; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.live_caption.stt_session_id IS 'STT job attempt 식별자(safeIdentifier). retry 시 새 값 → sequence 리셋. sequence 접기 범위.';


--
-- Name: COLUMN live_caption.sequence; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.live_caption.sequence IS 'delta의 attempt-local 순번(양의 정수). completed에는 없어 NULL.';


--
-- Name: COLUMN live_caption.last_sequence; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.live_caption.last_sequence IS 'completed가 보고한 마지막 sequence(0 이상). delta에는 없어 NULL.';


--
-- Name: COLUMN live_caption.stream_elapsed_ms; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.live_caption.stream_elapsed_ms IS 'agent 첫 오디오 프레임=0 기준 attempt-local ms(raw). delta·completed만 채우며 started·segment.final엔 NULL. 세션 상대 ms 아님 — 변환 금지(CONTRACT §3-4).';


--
-- Name: COLUMN live_caption.text; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.live_caption.text IS 'delta 자막 본문. completed에는 없어 NULL.';


--
-- Name: COLUMN live_caption.reason; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.live_caption.reason IS 'completed 종료 사유(ROOM_DELETED). delta에는 없어 NULL.';


--
-- Name: COLUMN live_caption.occurred_at; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.live_caption.occurred_at IS 'agent가 이벤트를 만든 시각(스트림 필드 occurredAt).';


--
-- Name: COLUMN live_caption.received_at; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.live_caption.received_at IS 'Spring consumer가 적재한 시각.';


--
-- Name: COLUMN live_caption.audio_started_at; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.live_caption.audio_started_at IS 'caption.stream.started의 절대 시간 앵커(streamElapsedMs=0의 UTC, ADR-0052). 그 외 type엔 NULL.';


--
-- Name: COLUMN live_caption.segment_index; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.live_caption.segment_index IS 'caption.segment.final의 attempt 내 0-based 세그먼트 순번(ADR-0052). 그 외 type엔 NULL.';


--
-- Name: COLUMN live_caption.start_stream_elapsed_ms; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.live_caption.start_stream_elapsed_ms IS 'caption.segment.final 세그먼트 시작 raw attempt-local ms(ADR-0052). 그 외 type엔 NULL.';


--
-- Name: COLUMN live_caption.end_stream_elapsed_ms; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.live_caption.end_stream_elapsed_ms IS 'caption.segment.final 세그먼트 끝 raw attempt-local ms(ADR-0052). 그 외 type엔 NULL.';


--
-- Name: COLUMN live_caption.boundary_reason; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.live_caption.boundary_reason IS 'caption.segment.final 경계 사유(SILENCE·MAX_DURATION·STREAM_END, ADR-0052). 그 외 type엔 NULL.';


--
-- Name: COLUMN live_caption.started_at; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.live_caption.started_at IS '발화 시작 UTC 벽시계(caption.segment.final 전용, nullable). stream_elapsed_ms와 달리 무음을 포함한다.';


--
-- Name: COLUMN live_caption.ended_at; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.live_caption.ended_at IS '발화 종료 UTC 벽시계(caption.segment.final 전용, nullable).';


--
-- Name: live_caption_id_seq; Type: SEQUENCE; Schema: core; Owner: -
--

ALTER TABLE core.live_caption ALTER COLUMN id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME core.live_caption_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: live_lecture_note; Type: TABLE; Schema: core; Owner: -
--

CREATE TABLE core.live_lecture_note (
    session_id uuid NOT NULL,
    lesson_id uuid NOT NULL,
    covered_through_sequence bigint DEFAULT 0 NOT NULL,
    topics jsonb DEFAULT '[]'::jsonb NOT NULL,
    markdown text DEFAULT ''::text NOT NULL,
    status character varying(16) DEFAULT 'CAPTURING'::character varying NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    last_chunk_sequence bigint DEFAULT 0 NOT NULL,
    CONSTRAINT live_lecture_note_status_check CHECK (((status)::text = ANY ((ARRAY['CAPTURING'::character varying, 'COMPLETED'::character varying, 'REFINED'::character varying])::text[])))
);


--
-- Name: TABLE live_lecture_note; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON TABLE core.live_lecture_note IS '라이브 강의 노트 read model(세션당 1행). 소비 방식과 무관하게 화면이 쓸 결과만 담는다.';


--
-- Name: COLUMN live_lecture_note.last_chunk_sequence; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.live_lecture_note.last_chunk_sequence IS '마지막으로 반영한 조각 번호. 갭 판정과 capture.completed 검증에 쓴다(자막 진행도와 다른 축).';


--
-- Name: live_session; Type: TABLE; Schema: core; Owner: -
--

CREATE TABLE core.live_session (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    lesson_id uuid NOT NULL,
    instructor_id uuid NOT NULL,
    status character varying(20) DEFAULT 'DRAFT'::character varying NOT NULL,
    scheduled_at timestamp with time zone,
    entry_window_minutes integer,
    expected_duration_minutes integer,
    room_sid character varying(255),
    started_at timestamp with time zone,
    clock_origin_at timestamp with time zone,
    ended_at timestamp with time zone,
    started_by uuid,
    recording_enabled boolean DEFAULT true NOT NULL,
    caption_enabled boolean DEFAULT true NOT NULL,
    chat_enabled boolean DEFAULT true NOT NULL,
    ai_qna_enabled boolean DEFAULT true NOT NULL,
    version bigint DEFAULT 0 NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    curriculum_id uuid NOT NULL,
    annotation_visible boolean DEFAULT false NOT NULL,
    CONSTRAINT live_session_status_check CHECK (((status)::text = ANY ((ARRAY['DRAFT'::character varying, 'SCHEDULED'::character varying, 'OPEN'::character varying, 'STARTING'::character varying, 'LIVE'::character varying, 'ENDING'::character varying, 'ENDED'::character varying, 'CANCELLED'::character varying, 'FAILED'::character varying])::text[])))
);


--
-- Name: TABLE live_session; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON TABLE core.live_session IS '레슨을 실시간 방송한 한 회차(1:1). LiveKit 방·녹화를 연결하고 모든 시간의 원점(started_at=t0)을 소유.';


--
-- Name: COLUMN live_session.id; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.live_session.id IS 'live_session 고유 식별자.';


--
-- Name: COLUMN live_session.lesson_id; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.live_session.lesson_id IS '방송하는 레슨(1:1).';


--
-- Name: COLUMN live_session.instructor_id; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.live_session.instructor_id IS '소유 강사(일정 충돌 검사용 비정규화. lesson→curriculum 조인 회피, 불변).';


--
-- Name: COLUMN live_session.status; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.live_session.status IS '방송 생명주기. DRAFT/SCHEDULED/OPEN(입장창)/STARTING/LIVE/ENDING/ENDED/CANCELLED/FAILED.';


--
-- Name: COLUMN live_session.scheduled_at; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.live_session.scheduled_at IS '라이브 예정 시각.';


--
-- Name: COLUMN live_session.entry_window_minutes; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.live_session.entry_window_minutes IS '입장 가능 창(분). entry_opens_at은 scheduled_at−이 값으로 파생.';


--
-- Name: COLUMN live_session.expected_duration_minutes; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.live_session.expected_duration_minutes IS '예상 진행 시간(분).';


--
-- Name: COLUMN live_session.room_sid; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.live_session.room_sid IS 'LiveKit이 발급한 방 식별자. 방 이름(room_name)은 id에서 파생하므로 저장 안 함.';


--
-- Name: COLUMN live_session.started_at; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.live_session.started_at IS 'status가 LIVE로 전이한 시각(강사 시작).';


--
-- Name: COLUMN live_session.clock_origin_at; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.live_session.clock_origin_at IS '세션 상대 ms(session_ms=0)의 기준 t0 = 강사 오디오 첫 발행. 자막·채팅·VOD 정렬의 앵커.';


--
-- Name: COLUMN live_session.ended_at; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.live_session.ended_at IS '실제 종료 시각.';


--
-- Name: COLUMN live_session.started_by; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.live_session.started_by IS '라이브를 시작한 사용자.';


--
-- Name: COLUMN live_session.recording_enabled; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.live_session.recording_enabled IS '이 세션 녹화(→VOD) 여부.';


--
-- Name: COLUMN live_session.caption_enabled; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.live_session.caption_enabled IS '실시간 자막(STT) 여부.';


--
-- Name: COLUMN live_session.chat_enabled; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.live_session.chat_enabled IS '채팅 허용 여부.';


--
-- Name: COLUMN live_session.ai_qna_enabled; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.live_session.ai_qna_enabled IS '라이브 AI Q&A 허용 여부. (용어·퀴즈 등 enrichment는 레슨 후처리라 별개)';


--
-- Name: COLUMN live_session.version; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.live_session.version IS '상태 전이 동시성(이중 시작) 방지 낙관적 잠금.';


--
-- Name: COLUMN live_session.created_at; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.live_session.created_at IS '행 생성 시각.';


--
-- Name: COLUMN live_session.updated_at; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.live_session.updated_at IS '행 마지막 수정 시각.';


--
-- Name: COLUMN live_session.curriculum_id; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.live_session.curriculum_id IS '소속 커리큘럼(비정규화). 수강 기반 접근 게이팅용 — session→enrollment.isActive를 사이클 없이.';


--
-- Name: COLUMN live_session.annotation_visible; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.live_session.annotation_visible IS '판서를 수강생 화면에 표시 중인가(ADR-0056). 문서 내용이 아니라 표시 상태다.';


--
-- Name: live_start_attempt; Type: TABLE; Schema: core; Owner: -
--

CREATE TABLE core.live_start_attempt (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    live_session_id uuid NOT NULL,
    operation_id uuid NOT NULL,
    correlation_id character varying(128) NOT NULL,
    status character varying(20) NOT NULL,
    step character varying(32) DEFAULT 'ACCEPTED'::character varying NOT NULL,
    attempt_count integer DEFAULT 0 NOT NULL,
    next_attempt_at timestamp with time zone DEFAULT now() NOT NULL,
    lease_owner character varying(128),
    lease_until timestamp with time zone,
    failure_code character varying(64),
    failure_message character varying(500),
    completed_at timestamp with time zone,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT live_start_attempt_status_check CHECK (((status)::text = ANY ((ARRAY['IN_PROGRESS'::character varying, 'SUCCEEDED'::character varying, 'FAILED'::character varying])::text[]))),
    CONSTRAINT live_start_attempt_step_check CHECK (((step)::text = ANY ((ARRAY['ACCEPTED'::character varying, 'STT_DISPATCHED'::character varying, 'EGRESS_STARTING'::character varying, 'EGRESS_READY'::character varying, 'PUBLISHER_RECHECK'::character varying, 'LIVE'::character varying, 'FAILED'::character varying])::text[])))
);


--
-- Name: TABLE live_start_attempt; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON TABLE core.live_start_attempt IS '라이브 시작 시도 1건(ADR-0002). STARTING 구간의 진행·실패 이력을 소유한다.';


--
-- Name: COLUMN live_start_attempt.operation_id; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.live_start_attempt.operation_id IS 'FE에 돌려주는 시작 오퍼레이션 ID(202 응답·상태 폴링 키).';


--
-- Name: COLUMN live_start_attempt.correlation_id; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.live_start_attempt.correlation_id IS 'AgentDispatch metadata·로그 상관관계 ID. CONTRACT §3-3 규칙([A-Za-z0-9][A-Za-z0-9._:-]{0,127})을 만족한다.';


--
-- Name: COLUMN live_start_attempt.status; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.live_start_attempt.status IS 'IN_PROGRESS(게이트 진행 중)/SUCCEEDED(LIVE 전환)/FAILED(시작 실패, 세션은 OPEN 복귀).';


--
-- Name: COLUMN live_start_attempt.failure_code; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.live_start_attempt.failure_code IS '실패 시 안정적인 오류 code(EGRESS_START_FAILED 등). 강사 재시도 UI가 이 값을 쓴다.';


--
-- Name: COLUMN live_start_attempt.failure_message; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.live_start_attempt.failure_message IS '실패 사유(사람이 읽는 요약).';


--
-- Name: COLUMN live_start_attempt.created_at; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.live_start_attempt.created_at IS '행 생성 시각.';


--
-- Name: COLUMN live_start_attempt.updated_at; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.live_start_attempt.updated_at IS '행 마지막 수정 시각.';


--
-- Name: material_asset; Type: TABLE; Schema: core; Owner: -
--

CREATE TABLE core.material_asset (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    lesson_id uuid,
    asset_id uuid NOT NULL,
    status character varying(20) DEFAULT 'ACTIVE'::character varying NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    embedding_status character varying(20) DEFAULT 'READY'::character varying NOT NULL,
    curriculum_id uuid,
    key_term_status character varying(20) DEFAULT 'NOT_REQUESTED'::character varying NOT NULL,
    CONSTRAINT ck_material_scope CHECK (((lesson_id IS NOT NULL) <> (curriculum_id IS NOT NULL))),
    CONSTRAINT material_asset_embedding_status_check CHECK (((embedding_status)::text = ANY ((ARRAY['PENDING'::character varying, 'PROCESSING'::character varying, 'READY'::character varying, 'FAILED'::character varying])::text[]))),
    CONSTRAINT material_asset_key_term_status_check CHECK (((key_term_status)::text = ANY ((ARRAY['NOT_REQUESTED'::character varying, 'PENDING'::character varying, 'PROCESSING'::character varying, 'READY'::character varying, 'EMPTY'::character varying, 'FAILED'::character varying])::text[]))),
    CONSTRAINT material_asset_status_check CHECK (((status)::text = ANY ((ARRAY['ACTIVE'::character varying, 'DELETING'::character varying, 'DELETED'::character varying])::text[])))
);


--
-- Name: TABLE material_asset; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON TABLE core.material_asset IS '레슨의 강의 자료(PPTX) 레코드. 파일 저장은 asset, AI 처리상태는 ai job_run(CP2), 여기엔 자료 생명주기만.';


--
-- Name: COLUMN material_asset.id; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.material_asset.id IS 'material_asset 고유 식별자.';


--
-- Name: COLUMN material_asset.lesson_id; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.material_asset.lesson_id IS '레슨-레벨 자료가 속한 레슨(ADR-0035). curriculum_id와 상호배타. 커리큘럼 자료면 NULL.';


--
-- Name: COLUMN material_asset.asset_id; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.material_asset.asset_id IS 'PPTX 파일(asset, kind=MATERIAL) 참조.';


--
-- Name: COLUMN material_asset.status; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.material_asset.status IS '자료 생명주기. ACTIVE/DELETING(임베딩 정리중)/DELETED. (커리큘럼-레벨 자료는 CP2 RAG와 함께 확장)';


--
-- Name: COLUMN material_asset.created_at; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.material_asset.created_at IS '행 생성 시각.';


--
-- Name: COLUMN material_asset.updated_at; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.material_asset.updated_at IS '행 마지막 수정 시각.';


--
-- Name: COLUMN material_asset.embedding_status; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.material_asset.embedding_status IS '자료 임베딩 파이프라인 상태(ADR-0036). PENDING→PROCESSING→READY/FAILED. 연결 상태(status)와 별개.';


--
-- Name: COLUMN material_asset.curriculum_id; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.material_asset.curriculum_id IS '커리큘럼-레벨 자료가 속한 커리큘럼(ADR-0042). lesson_id와 상호배타(ck_material_scope). 레슨 자료면 NULL.';


--
-- Name: COLUMN material_asset.key_term_status; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.material_asset.key_term_status IS 'PPTX 핵심 용어 추출 상태(ADR-0010). NOT_REQUESTED/PENDING/PROCESSING/READY/EMPTY/FAILED.';


--
-- Name: media_transcode_job; Type: TABLE; Schema: core; Owner: -
--

CREATE TABLE core.media_transcode_job (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    recorded_video_id uuid NOT NULL,
    attempt_no integer NOT NULL,
    status character varying(20) DEFAULT 'PENDING'::character varying NOT NULL,
    idempotency_key character varying(255) NOT NULL,
    publish_attempt_count integer DEFAULT 0 NOT NULL,
    next_publish_at timestamp with time zone DEFAULT now() NOT NULL,
    published_at timestamp with time zone,
    started_at timestamp with time zone,
    finished_at timestamp with time zone,
    last_error text,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT media_transcode_job_attempt_no_check CHECK ((attempt_no > 0)),
    CONSTRAINT media_transcode_job_status_check CHECK (((status)::text = ANY ((ARRAY['PENDING'::character varying, 'DISPATCHED'::character varying, 'RUNNING'::character varying, 'SUCCEEDED'::character varying, 'FAILED'::character varying])::text[])))
);


--
-- Name: TABLE media_transcode_job; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON TABLE core.media_transcode_job IS '녹화강의 MP4->HLS 변환 시도 이력이며 RabbitMQ durable dispatch source.';


--
-- Name: notification; Type: TABLE; Schema: core; Owner: -
--

CREATE TABLE core.notification (
    id uuid NOT NULL,
    recipient_id uuid NOT NULL,
    type character varying(32) NOT NULL,
    read_status character varying(8) DEFAULT 'UNREAD'::character varying NOT NULL,
    action_status character varying(16) DEFAULT 'INFO'::character varying NOT NULL,
    severity character varying(8) DEFAULT 'NORMAL'::character varying NOT NULL,
    title text NOT NULL,
    message text NOT NULL,
    targets jsonb DEFAULT '{}'::jsonb NOT NULL,
    group_key character varying(200) NOT NULL,
    dedupe_key character varying(300) NOT NULL,
    previous_starts_at timestamp with time zone,
    next_starts_at timestamp with time zone,
    created_at timestamp with time zone DEFAULT clock_timestamp() NOT NULL,
    read_at timestamp with time zone,
    completed_at timestamp with time zone,
    CONSTRAINT notification_action_status_check CHECK (((action_status)::text = ANY ((ARRAY['INFO'::character varying, 'ACTION_REQUIRED'::character varying, 'COMPLETED'::character varying, 'EXPIRED'::character varying])::text[]))),
    CONSTRAINT notification_read_status_check CHECK (((read_status)::text = ANY ((ARRAY['UNREAD'::character varying, 'READ'::character varying])::text[]))),
    CONSTRAINT notification_severity_check CHECK (((severity)::text = ANY ((ARRAY['NORMAL'::character varying, 'HIGH'::character varying, 'ERROR'::character varying])::text[])))
);


--
-- Name: TABLE notification; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON TABLE core.notification IS '알림 한 건(수신자별 1행). 읽음 축과 처리 축을 따로 둔다. dedupe_key로 같은 사건의 중복을 막는다.';


--
-- Name: notification_preference; Type: TABLE; Schema: core; Owner: -
--

CREATE TABLE core.notification_preference (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    user_id uuid NOT NULL,
    curriculum_id uuid NOT NULL,
    lesson_id uuid,
    enabled boolean DEFAULT true NOT NULL,
    lead_minutes integer DEFAULT 10 NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT notification_preference_lead_minutes_check CHECK ((lead_minutes = ANY (ARRAY[5, 10, 30, 60, 180, 1440])))
);


--
-- Name: TABLE notification_preference; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON TABLE core.notification_preference IS '곧 시작 알림의 리드타임. lesson_id가 NULL이면 커리큘럼 전체, 값이 있으면 그 강의만 덮어쓴다.';


--
-- Name: notification_schedule; Type: TABLE; Schema: core; Owner: -
--

CREATE TABLE core.notification_schedule (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    live_session_id uuid NOT NULL,
    lead_minutes integer NOT NULL,
    starts_at timestamp with time zone NOT NULL,
    fire_at timestamp with time zone NOT NULL,
    fired_at timestamp with time zone,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: TABLE notification_schedule; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON TABLE core.notification_schedule IS '라이브 곧 시작 알림의 발화 예정. 수신자는 담지 않는다 — 명단은 발화 시점의 수강 상태가 정한다.';


--
-- Name: outbox_events; Type: TABLE; Schema: core; Owner: -
--

CREATE TABLE core.outbox_events (
    id bigint NOT NULL,
    aggregate_type character varying(100) NOT NULL,
    aggregate_id character varying(64) NOT NULL,
    event_type character varying(150) NOT NULL,
    payload_json jsonb NOT NULL,
    status character varying(20) DEFAULT 'PENDING'::character varying NOT NULL,
    idempotency_key character varying(255) NOT NULL,
    correlation_id character varying(128),
    attempt_count integer DEFAULT 0 NOT NULL,
    next_attempt_at timestamp with time zone DEFAULT now() NOT NULL,
    locked_at timestamp with time zone,
    locked_by character varying(128),
    last_error text,
    published_at timestamp with time zone,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    destination text NOT NULL,
    CONSTRAINT outbox_events_status_check CHECK (((status)::text = ANY ((ARRAY['PENDING'::character varying, 'PUBLISHED'::character varying, 'FAILED'::character varying])::text[])))
);


--
-- Name: TABLE outbox_events; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON TABLE core.outbox_events IS 'Spring→큐(RabbitMQ) 발행 신뢰성(transactional outbox). 도메인 변경과 한 트랜잭션에 쓰고 릴레이가 발행. CP2부터 활성.';


--
-- Name: COLUMN outbox_events.id; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.outbox_events.id IS 'outbox_events 고유 식별자.';


--
-- Name: COLUMN outbox_events.aggregate_type; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.outbox_events.aggregate_type IS '이벤트 발생 애그리거트 종류(예: lesson, material_asset).';


--
-- Name: COLUMN outbox_events.aggregate_id; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.outbox_events.aggregate_id IS '애그리거트 id(문자열; uuid/bigint 무관. 로그라 FK 없음).';


--
-- Name: COLUMN outbox_events.event_type; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.outbox_events.event_type IS '이벤트 타입(예: LESSON_AI_REQUESTED).';


--
-- Name: COLUMN outbox_events.payload_json; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.outbox_events.payload_json IS '이벤트 페이로드(JSON).';


--
-- Name: COLUMN outbox_events.status; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.outbox_events.status IS '발행 상태. PENDING→PUBLISHED/FAILED.';


--
-- Name: COLUMN outbox_events.idempotency_key; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.outbox_events.idempotency_key IS '중복 발행 방지 키(UNIQUE). outbox의 존재 이유.';


--
-- Name: COLUMN outbox_events.correlation_id; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.outbox_events.correlation_id IS '서비스 간 요청 추적(React→Spring→AI→Worker).';


--
-- Name: COLUMN outbox_events.attempt_count; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.outbox_events.attempt_count IS '발행 시도 횟수.';


--
-- Name: COLUMN outbox_events.next_attempt_at; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.outbox_events.next_attempt_at IS '다음 발행 시도 시각. (status, next_attempt_at) 인덱스로 릴레이가 폴링.';


--
-- Name: COLUMN outbox_events.locked_at; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.outbox_events.locked_at IS '릴레이가 선점한 시각.';


--
-- Name: COLUMN outbox_events.locked_by; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.outbox_events.locked_by IS '다중 릴레이가 SELECT ... FOR UPDATE SKIP LOCKED로 선점한 흔적.';


--
-- Name: COLUMN outbox_events.last_error; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.outbox_events.last_error IS '마지막 발행 오류.';


--
-- Name: COLUMN outbox_events.published_at; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.outbox_events.published_at IS '발행 완료 시각.';


--
-- Name: COLUMN outbox_events.created_at; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.outbox_events.created_at IS '행 생성 시각.';


--
-- Name: COLUMN outbox_events.updated_at; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.outbox_events.updated_at IS '행 마지막 수정 시각.';


--
-- Name: outbox_events_id_seq; Type: SEQUENCE; Schema: core; Owner: -
--

ALTER TABLE core.outbox_events ALTER COLUMN id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME core.outbox_events_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: push_subscription; Type: TABLE; Schema: core; Owner: -
--

CREATE TABLE core.push_subscription (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    user_id uuid NOT NULL,
    endpoint text NOT NULL,
    p256dh text NOT NULL,
    auth text NOT NULL,
    user_agent text,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    last_success_at timestamp with time zone
);


--
-- Name: TABLE push_subscription; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON TABLE core.push_subscription IS 'Web Push 구독. 기기(브라우저)당 한 행이며 p256dh·auth는 비밀이라 응답에 나가지 않는다.';


--
-- Name: recorded_caption_segment; Type: TABLE; Schema: core; Owner: -
--

CREATE TABLE core.recorded_caption_segment (
    id bigint NOT NULL,
    track_id uuid NOT NULL,
    job_id uuid NOT NULL,
    chunk_index integer NOT NULL,
    local_segment_index integer NOT NULL,
    start_ms bigint NOT NULL,
    end_ms bigint NOT NULL,
    text text NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT recorded_caption_segment_check CHECK ((end_ms > start_ms)),
    CONSTRAINT recorded_caption_segment_chunk_index_check CHECK ((chunk_index >= 0)),
    CONSTRAINT recorded_caption_segment_local_segment_index_check CHECK ((local_segment_index >= 0)),
    CONSTRAINT recorded_caption_segment_start_ms_check CHECK ((start_ms >= 0)),
    CONSTRAINT recorded_caption_segment_text_check CHECK (((char_length(text) >= 1) AND (char_length(text) <= 4000)))
);


--
-- Name: TABLE recorded_caption_segment; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON TABLE core.recorded_caption_segment IS '원본 MP4의 0ms 상대 시간축으로 저장한 녹화강의 자막 후보.';


--
-- Name: recorded_caption_segment_id_seq; Type: SEQUENCE; Schema: core; Owner: -
--

ALTER TABLE core.recorded_caption_segment ALTER COLUMN id ADD GENERATED BY DEFAULT AS IDENTITY (
    SEQUENCE NAME core.recorded_caption_segment_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: recorded_caption_track; Type: TABLE; Schema: core; Owner: -
--

CREATE TABLE core.recorded_caption_track (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    recorded_video_id uuid NOT NULL,
    status character varying(20) DEFAULT 'NOT_REQUESTED'::character varying NOT NULL,
    publication_status character varying(20) DEFAULT 'NOT_AVAILABLE'::character varying NOT NULL,
    active_job_id uuid,
    model character varying(100),
    language character varying(20),
    duration_ms bigint,
    segment_count integer DEFAULT 0 NOT NULL,
    failure_code character varying(100),
    started_at timestamp with time zone,
    ready_at timestamp with time zone,
    published_at timestamp with time zone,
    version bigint DEFAULT 0 NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT recorded_caption_track_duration_ms_check CHECK (((duration_ms IS NULL) OR (duration_ms >= 0))),
    CONSTRAINT recorded_caption_track_publication_status_check CHECK (((publication_status)::text = ANY ((ARRAY['NOT_AVAILABLE'::character varying, 'DRAFT'::character varying, 'PUBLISHED'::character varying])::text[]))),
    CONSTRAINT recorded_caption_track_segment_count_check CHECK ((segment_count >= 0)),
    CONSTRAINT recorded_caption_track_status_check CHECK (((status)::text = ANY ((ARRAY['NOT_REQUESTED'::character varying, 'PENDING'::character varying, 'PROCESSING'::character varying, 'READY'::character varying, 'EMPTY'::character varying, 'FAILED'::character varying])::text[])))
);


--
-- Name: TABLE recorded_caption_track; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON TABLE core.recorded_caption_track IS '녹화강의 자막 처리/게시 상태. READY는 재생 패키지 자동 게시와 함께 PUBLISHED가 된다.';


--
-- Name: recorded_stt_chunk; Type: TABLE; Schema: core; Owner: -
--

CREATE TABLE core.recorded_stt_chunk (
    id bigint NOT NULL,
    job_id uuid NOT NULL,
    chunk_index integer NOT NULL,
    source_start_ms bigint NOT NULL,
    source_end_ms bigint NOT NULL,
    source_sha256 character varying(64) NOT NULL,
    payload_sha256 character varying(64) NOT NULL,
    segment_count integer NOT NULL,
    received_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT recorded_stt_chunk_check CHECK ((source_end_ms > source_start_ms)),
    CONSTRAINT recorded_stt_chunk_chunk_index_check CHECK ((chunk_index >= 0)),
    CONSTRAINT recorded_stt_chunk_payload_sha256_check CHECK (((payload_sha256)::text ~ '^[0-9a-f]{64}$'::text)),
    CONSTRAINT recorded_stt_chunk_segment_count_check CHECK ((segment_count >= 0)),
    CONSTRAINT recorded_stt_chunk_source_sha256_check CHECK (((source_sha256)::text ~ '^[0-9a-f]{64}$'::text)),
    CONSTRAINT recorded_stt_chunk_source_start_ms_check CHECK ((source_start_ms >= 0))
);


--
-- Name: TABLE recorded_stt_chunk; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON TABLE core.recorded_stt_chunk IS 'worker가 멱등 전송한 청크 receipt와 원본/본문 checksum.';


--
-- Name: recorded_stt_chunk_id_seq; Type: SEQUENCE; Schema: core; Owner: -
--

ALTER TABLE core.recorded_stt_chunk ALTER COLUMN id ADD GENERATED BY DEFAULT AS IDENTITY (
    SEQUENCE NAME core.recorded_stt_chunk_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: recorded_stt_job; Type: TABLE; Schema: core; Owner: -
--

CREATE TABLE core.recorded_stt_job (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    recorded_video_id uuid NOT NULL,
    source_asset_id uuid NOT NULL,
    attempt_no integer NOT NULL,
    status character varying(20) DEFAULT 'PENDING'::character varying NOT NULL,
    idempotency_key character varying(255) NOT NULL,
    publish_attempt_count integer DEFAULT 0 NOT NULL,
    next_publish_at timestamp with time zone DEFAULT now() NOT NULL,
    published_at timestamp with time zone,
    total_chunk_count integer,
    processed_chunk_count integer DEFAULT 0 NOT NULL,
    model character varying(100) NOT NULL,
    language character varying(20) NOT NULL,
    failure_code character varying(100),
    last_error text,
    started_at timestamp with time zone,
    finished_at timestamp with time zone,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT recorded_stt_job_attempt_no_check CHECK ((attempt_no > 0)),
    CONSTRAINT recorded_stt_job_processed_chunk_count_check CHECK ((processed_chunk_count >= 0)),
    CONSTRAINT recorded_stt_job_status_check CHECK (((status)::text = ANY ((ARRAY['PENDING'::character varying, 'DISPATCHED'::character varying, 'RUNNING'::character varying, 'SUCCEEDED'::character varying, 'FAILED'::character varying])::text[]))),
    CONSTRAINT recorded_stt_job_total_chunk_count_check CHECK (((total_chunk_count IS NULL) OR (total_chunk_count >= 0)))
);


--
-- Name: TABLE recorded_stt_job; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON TABLE core.recorded_stt_job IS '녹화강의 원본 MP4 batch STT 시도 이력이며 ingestion.transcribe dispatch source.';


--
-- Name: recorded_video; Type: TABLE; Schema: core; Owner: -
--

CREATE TABLE core.recorded_video (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    lesson_id uuid NOT NULL,
    client_request_id uuid NOT NULL,
    source_asset_id uuid,
    status character varying(30) DEFAULT 'AWAITING_UPLOAD'::character varying NOT NULL,
    output_bucket character varying(255),
    hls_manifest_key text,
    duration_ms bigint,
    size_bytes bigint,
    segment_count integer,
    failure_code character varying(100),
    ready_at timestamp with time zone,
    version bigint DEFAULT 0 NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    publication_status character varying(20) DEFAULT 'DRAFT'::character varying NOT NULL,
    published_at timestamp with time zone,
    CONSTRAINT recorded_video_duration_ms_check CHECK (((duration_ms IS NULL) OR (duration_ms > 0))),
    CONSTRAINT recorded_video_publication_fields CHECK (((((publication_status)::text = 'DRAFT'::text) AND (published_at IS NULL)) OR (((publication_status)::text = 'PUBLISHED'::text) AND (published_at IS NOT NULL)))),
    CONSTRAINT recorded_video_publication_status_check CHECK (((publication_status)::text = ANY ((ARRAY['DRAFT'::character varying, 'PUBLISHED'::character varying])::text[]))),
    CONSTRAINT recorded_video_ready_fields CHECK ((((status)::text <> 'READY'::text) OR ((output_bucket IS NOT NULL) AND (hls_manifest_key IS NOT NULL) AND (duration_ms IS NOT NULL) AND (size_bytes IS NOT NULL) AND (segment_count IS NOT NULL) AND (ready_at IS NOT NULL) AND (failure_code IS NULL)))),
    CONSTRAINT recorded_video_segment_count_check CHECK (((segment_count IS NULL) OR (segment_count > 0))),
    CONSTRAINT recorded_video_size_bytes_check CHECK (((size_bytes IS NULL) OR (size_bytes >= 0))),
    CONSTRAINT recorded_video_status_check CHECK (((status)::text = ANY ((ARRAY['AWAITING_UPLOAD'::character varying, 'QUEUED'::character varying, 'TRANSCODING'::character varying, 'VERIFYING'::character varying, 'READY'::character varying, 'FAILED'::character varying])::text[])))
);


--
-- Name: TABLE recorded_video; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON TABLE core.recorded_video IS 'MP4 업로드 녹화강의의 원본 연결, HLS 처리 상태와 최종 재생 메타데이터.';


--
-- Name: COLUMN recorded_video.publication_status; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.recorded_video.publication_status IS 'HLS+batch STT 재생 패키지 공개 상태. 새 업로드는 DRAFT, READY+READY|EMPTY에서 PUBLISHED.';


--
-- Name: COLUMN recorded_video.published_at; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.recorded_video.published_at IS '재생 패키지가 최초 자동 게시된 시각. PUBLISHED에서만 존재한다.';


--
-- Name: section; Type: TABLE; Schema: core; Owner: -
--

CREATE TABLE core.section (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    curriculum_id uuid NOT NULL,
    title character varying(200) NOT NULL,
    description text,
    order_index integer NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: TABLE section; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON TABLE core.section IS '커리큘럼의 단원(섹션). 레슨을 묶는 중간 계층.';


--
-- Name: COLUMN section.id; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.section.id IS 'section 고유 식별자.';


--
-- Name: COLUMN section.curriculum_id; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.section.curriculum_id IS '소속 커리큘럼.';


--
-- Name: COLUMN section.title; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.section.title IS '섹션 제목.';


--
-- Name: COLUMN section.description; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.section.description IS '섹션 설명.';


--
-- Name: COLUMN section.order_index; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.section.order_index IS '커리큘럼 내 순서(1-based). 재정렬은 DEFERRABLE UNIQUE로 트랜잭션 내 스왑 허용.';


--
-- Name: COLUMN section.created_at; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.section.created_at IS '행 생성 시각.';


--
-- Name: COLUMN section.updated_at; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.section.updated_at IS '행 마지막 수정 시각.';


--
-- Name: video_asset; Type: TABLE; Schema: core; Owner: -
--

CREATE TABLE core.video_asset (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    live_session_id uuid NOT NULL,
    lesson_id uuid NOT NULL,
    egress_id character varying(255),
    status character varying(20) NOT NULL,
    replay_status character varying(20) DEFAULT 'DRAFT'::character varying NOT NULL,
    bucket character varying(255),
    hls_manifest_key text,
    duration_ms bigint,
    size_bytes bigint,
    segment_count integer,
    session_offset_ms bigint,
    recording_started_at timestamp with time zone,
    recording_ended_at timestamp with time zone,
    ready_at timestamp with time zone,
    failure_code character varying(100),
    published_by uuid,
    published_at timestamp with time zone,
    withdraw_reason text,
    retention_until timestamp with time zone,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT video_asset_replay_status_check CHECK (((replay_status)::text = ANY ((ARRAY['DRAFT'::character varying, 'READY_FOR_REVIEW'::character varying, 'PUBLISHED'::character varying, 'WITHDRAWN'::character varying])::text[]))),
    CONSTRAINT video_asset_status_check CHECK (((status)::text = ANY ((ARRAY['STARTING'::character varying, 'RECORDING'::character varying, 'FINALIZING'::character varying, 'VERIFYING'::character varying, 'READY'::character varying, 'FAILED'::character varying])::text[])))
);


--
-- Name: TABLE video_asset; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON TABLE core.video_asset IS '라이브 녹화 → VOD(1:0..1 live_session). 기술 녹화 상태와 공개 상태를 독립 축으로 관리.';


--
-- Name: COLUMN video_asset.id; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.video_asset.id IS 'video_asset 고유 식별자.';


--
-- Name: COLUMN video_asset.live_session_id; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.video_asset.live_session_id IS '녹화된 라이브 세션(1:1).';


--
-- Name: COLUMN video_asset.lesson_id; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.video_asset.lesson_id IS '소속 레슨(비정규화, VOD 직접 조회용. 불변).';


--
-- Name: COLUMN video_asset.egress_id; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.video_asset.egress_id IS 'LiveKit Egress 작업 식별자.';


--
-- Name: COLUMN video_asset.status; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.video_asset.status IS '기술 녹화 상태(시스템). STARTING→RECORDING→FINALIZING→VERIFYING→READY/FAILED.';


--
-- Name: COLUMN video_asset.replay_status; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.video_asset.replay_status IS '다시보기 공개 상태(강사 결정). DRAFT→READY_FOR_REVIEW→PUBLISHED→WITHDRAWN. 기술 status와 독립.';


--
-- Name: COLUMN video_asset.bucket; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.video_asset.bucket IS 'HLS 녹화본 저장 버킷.';


--
-- Name: COLUMN video_asset.hls_manifest_key; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.video_asset.hls_manifest_key IS 'HLS 매니페스트 객체 키. 세그먼트는 스토리지 파일이고 DB엔 이 키+개수만.';


--
-- Name: COLUMN video_asset.duration_ms; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.video_asset.duration_ms IS '녹화 길이(ms).';


--
-- Name: COLUMN video_asset.size_bytes; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.video_asset.size_bytes IS '녹화 자산 크기(바이트).';


--
-- Name: COLUMN video_asset.segment_count; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.video_asset.segment_count IS 'HLS 세그먼트 개수.';


--
-- Name: COLUMN video_asset.session_offset_ms; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.video_asset.session_offset_ms IS 'HLS 0초와 세션 t0의 차이(ms). 자막·채팅을 VOD에 정렬할 때 보정.';


--
-- Name: COLUMN video_asset.recording_started_at; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.video_asset.recording_started_at IS 'Egress 녹화 시작 시각.';


--
-- Name: COLUMN video_asset.recording_ended_at; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.video_asset.recording_ended_at IS 'Egress 녹화 종료 시각.';


--
-- Name: COLUMN video_asset.ready_at; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.video_asset.ready_at IS '검증 완료·재생 가능해진 시각.';


--
-- Name: COLUMN video_asset.failure_code; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.video_asset.failure_code IS '녹화/검증 실패 코드.';


--
-- Name: COLUMN video_asset.published_by; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.video_asset.published_by IS '다시보기를 게시한 사용자.';


--
-- Name: COLUMN video_asset.published_at; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.video_asset.published_at IS '다시보기 게시 시각.';


--
-- Name: COLUMN video_asset.withdraw_reason; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.video_asset.withdraw_reason IS '게시 철회 사유.';


--
-- Name: COLUMN video_asset.retention_until; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.video_asset.retention_until IS '녹화본 보존 기한.';


--
-- Name: COLUMN video_asset.created_at; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.video_asset.created_at IS '행 생성 시각.';


--
-- Name: COLUMN video_asset.updated_at; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.video_asset.updated_at IS '행 마지막 수정 시각.';


--
-- Name: watch_bucket; Type: TABLE; Schema: core; Owner: -
--

CREATE TABLE core.watch_bucket (
    lesson_id uuid NOT NULL,
    user_id uuid NOT NULL,
    bucket_index integer NOT NULL,
    play_count integer DEFAULT 1 NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT watch_bucket_play_count_check CHECK ((play_count > 0))
);


--
-- Name: TABLE watch_bucket; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON TABLE core.watch_bucket IS '구간별 시청 횟수(세션 상대 ms를 10초 칸으로). 재시청 그래프와 칸 기준 학습률의 원본.';


--
-- Name: COLUMN watch_bucket.play_count; Type: COMMENT; Schema: core; Owner: -
--

COMMENT ON COLUMN core.watch_bucket.play_count IS '재생 횟수. 2 이상이 재시청이다. 클라이언트가 누적 절대값을 보내고 서버는 큰 쪽을 남긴다(재전송 안전).';


--
-- Name: alembic_version; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.alembic_version (
    version_num character varying(32) NOT NULL
);


--
-- Name: live_annotation_op id; Type: DEFAULT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.live_annotation_op ALTER COLUMN id SET DEFAULT nextval('core.live_annotation_op_id_seq'::regclass);


--
-- Name: annotation_highlight annotation_highlight_highlight_id_key; Type: CONSTRAINT; Schema: ai; Owner: -
--

ALTER TABLE ONLY ai.annotation_highlight
    ADD CONSTRAINT annotation_highlight_highlight_id_key UNIQUE (highlight_id);


--
-- Name: annotation_highlight annotation_highlight_pkey; Type: CONSTRAINT; Schema: ai; Owner: -
--

ALTER TABLE ONLY ai.annotation_highlight
    ADD CONSTRAINT annotation_highlight_pkey PRIMARY KEY (id);


--
-- Name: chunk_embedding chunk_embedding_pkey; Type: CONSTRAINT; Schema: ai; Owner: -
--

ALTER TABLE ONLY ai.chunk_embedding
    ADD CONSTRAINT chunk_embedding_pkey PRIMARY KEY (chunk_id);


--
-- Name: document_chunk document_chunk_material_version_id_chunk_index_key; Type: CONSTRAINT; Schema: ai; Owner: -
--

ALTER TABLE ONLY ai.document_chunk
    ADD CONSTRAINT document_chunk_material_version_id_chunk_index_key UNIQUE (material_version_id, chunk_index);


--
-- Name: document_chunk document_chunk_pkey; Type: CONSTRAINT; Schema: ai; Owner: -
--

ALTER TABLE ONLY ai.document_chunk
    ADD CONSTRAINT document_chunk_pkey PRIMARY KEY (id);


--
-- Name: job_run job_run_idempotency_key_key; Type: CONSTRAINT; Schema: ai; Owner: -
--

ALTER TABLE ONLY ai.job_run
    ADD CONSTRAINT job_run_idempotency_key_key UNIQUE (idempotency_key);


--
-- Name: job_run job_run_job_id_key; Type: CONSTRAINT; Schema: ai; Owner: -
--

ALTER TABLE ONLY ai.job_run
    ADD CONSTRAINT job_run_job_id_key UNIQUE (job_id);


--
-- Name: job_run job_run_pkey; Type: CONSTRAINT; Schema: ai; Owner: -
--

ALTER TABLE ONLY ai.job_run
    ADD CONSTRAINT job_run_pkey PRIMARY KEY (id);


--
-- Name: material_key_term material_key_term_pkey; Type: CONSTRAINT; Schema: ai; Owner: -
--

ALTER TABLE ONLY ai.material_key_term
    ADD CONSTRAINT material_key_term_pkey PRIMARY KEY (material_version_id, term);


--
-- Name: material_version material_version_pkey; Type: CONSTRAINT; Schema: ai; Owner: -
--

ALTER TABLE ONLY ai.material_version
    ADD CONSTRAINT material_version_pkey PRIMARY KEY (id);


--
-- Name: material_version material_version_tenant_id_material_id_material_version_key; Type: CONSTRAINT; Schema: ai; Owner: -
--

ALTER TABLE ONLY ai.material_version
    ADD CONSTRAINT material_version_tenant_id_material_id_material_version_key UNIQUE (tenant_id, material_id, material_version);


--
-- Name: model_run model_run_pkey; Type: CONSTRAINT; Schema: ai; Owner: -
--

ALTER TABLE ONLY ai.model_run
    ADD CONSTRAINT model_run_pkey PRIMARY KEY (id);


--
-- Name: annotation_highlight annotation_highlight_pkey; Type: CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.annotation_highlight
    ADD CONSTRAINT annotation_highlight_pkey PRIMARY KEY (id);


--
-- Name: app_user app_user_email_key; Type: CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.app_user
    ADD CONSTRAINT app_user_email_key UNIQUE (email);


--
-- Name: app_user app_user_pkey; Type: CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.app_user
    ADD CONSTRAINT app_user_pkey PRIMARY KEY (id);


--
-- Name: asset asset_bucket_object_key_key; Type: CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.asset
    ADD CONSTRAINT asset_bucket_object_key_key UNIQUE (bucket, object_key);


--
-- Name: asset asset_pkey; Type: CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.asset
    ADD CONSTRAINT asset_pkey PRIMARY KEY (id);


--
-- Name: chat_message chat_message_live_session_id_client_message_id_key; Type: CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.chat_message
    ADD CONSTRAINT chat_message_live_session_id_client_message_id_key UNIQUE (live_session_id, client_message_id);


--
-- Name: chat_message chat_message_pkey; Type: CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.chat_message
    ADD CONSTRAINT chat_message_pkey PRIMARY KEY (id);


--
-- Name: curriculum curriculum_pkey; Type: CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.curriculum
    ADD CONSTRAINT curriculum_pkey PRIMARY KEY (id);


--
-- Name: enrollment enrollment_curriculum_id_user_id_key; Type: CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.enrollment
    ADD CONSTRAINT enrollment_curriculum_id_user_id_key UNIQUE (curriculum_id, user_id);


--
-- Name: enrollment enrollment_pkey; Type: CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.enrollment
    ADD CONSTRAINT enrollment_pkey PRIMARY KEY (id);


--
-- Name: external_event_inbox external_event_inbox_pkey; Type: CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.external_event_inbox
    ADD CONSTRAINT external_event_inbox_pkey PRIMARY KEY (source, source_event_id);


--
-- Name: flyway_schema_history flyway_schema_history_pk; Type: CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.flyway_schema_history
    ADD CONSTRAINT flyway_schema_history_pk PRIMARY KEY (installed_rank);


--
-- Name: instructor_profile instructor_profile_pkey; Type: CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.instructor_profile
    ADD CONSTRAINT instructor_profile_pkey PRIMARY KEY (user_id);


--
-- Name: learning_progress learning_progress_pkey; Type: CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.learning_progress
    ADD CONSTRAINT learning_progress_pkey PRIMARY KEY (id);


--
-- Name: learning_progress learning_progress_user_id_lesson_id_key; Type: CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.learning_progress
    ADD CONSTRAINT learning_progress_user_id_lesson_id_key UNIQUE (user_id, lesson_id);


--
-- Name: lesson_glossary_override lesson_glossary_override_pkey; Type: CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.lesson_glossary_override
    ADD CONSTRAINT lesson_glossary_override_pkey PRIMARY KEY (lesson_id, term);


--
-- Name: lesson lesson_pkey; Type: CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.lesson
    ADD CONSTRAINT lesson_pkey PRIMARY KEY (id);


--
-- Name: live_agent_job live_agent_job_live_start_attempt_id_key; Type: CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.live_agent_job
    ADD CONSTRAINT live_agent_job_live_start_attempt_id_key UNIQUE (live_start_attempt_id);


--
-- Name: live_agent_job live_agent_job_pkey; Type: CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.live_agent_job
    ADD CONSTRAINT live_agent_job_pkey PRIMARY KEY (id);


--
-- Name: live_ai_answer live_ai_answer_pkey; Type: CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.live_ai_answer
    ADD CONSTRAINT live_ai_answer_pkey PRIMARY KEY (id);


--
-- Name: live_ai_answer live_ai_answer_request_id_key; Type: CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.live_ai_answer
    ADD CONSTRAINT live_ai_answer_request_id_key UNIQUE (request_id);


--
-- Name: live_annotation_op live_annotation_op_pkey; Type: CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.live_annotation_op
    ADD CONSTRAINT live_annotation_op_pkey PRIMARY KEY (id);


--
-- Name: live_annotation_snapshot live_annotation_snapshot_pkey; Type: CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.live_annotation_snapshot
    ADD CONSTRAINT live_annotation_snapshot_pkey PRIMARY KEY (session_id);


--
-- Name: live_caption live_caption_event_id_key; Type: CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.live_caption
    ADD CONSTRAINT live_caption_event_id_key UNIQUE (event_id);


--
-- Name: live_caption live_caption_pkey; Type: CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.live_caption
    ADD CONSTRAINT live_caption_pkey PRIMARY KEY (id);


--
-- Name: live_lecture_note live_lecture_note_pkey; Type: CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.live_lecture_note
    ADD CONSTRAINT live_lecture_note_pkey PRIMARY KEY (session_id);


--
-- Name: live_session live_session_lesson_id_key; Type: CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.live_session
    ADD CONSTRAINT live_session_lesson_id_key UNIQUE (lesson_id);


--
-- Name: live_session live_session_pkey; Type: CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.live_session
    ADD CONSTRAINT live_session_pkey PRIMARY KEY (id);


--
-- Name: live_start_attempt live_start_attempt_operation_id_key; Type: CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.live_start_attempt
    ADD CONSTRAINT live_start_attempt_operation_id_key UNIQUE (operation_id);


--
-- Name: live_start_attempt live_start_attempt_pkey; Type: CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.live_start_attempt
    ADD CONSTRAINT live_start_attempt_pkey PRIMARY KEY (id);


--
-- Name: material_asset material_asset_pkey; Type: CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.material_asset
    ADD CONSTRAINT material_asset_pkey PRIMARY KEY (id);


--
-- Name: media_transcode_job media_transcode_job_idempotency_key_key; Type: CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.media_transcode_job
    ADD CONSTRAINT media_transcode_job_idempotency_key_key UNIQUE (idempotency_key);


--
-- Name: media_transcode_job media_transcode_job_pkey; Type: CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.media_transcode_job
    ADD CONSTRAINT media_transcode_job_pkey PRIMARY KEY (id);


--
-- Name: media_transcode_job media_transcode_job_recorded_video_id_attempt_no_key; Type: CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.media_transcode_job
    ADD CONSTRAINT media_transcode_job_recorded_video_id_attempt_no_key UNIQUE (recorded_video_id, attempt_no);


--
-- Name: notification notification_pkey; Type: CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.notification
    ADD CONSTRAINT notification_pkey PRIMARY KEY (id);


--
-- Name: notification_preference notification_preference_pkey; Type: CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.notification_preference
    ADD CONSTRAINT notification_preference_pkey PRIMARY KEY (id);


--
-- Name: notification_schedule notification_schedule_live_session_id_lead_minutes_key; Type: CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.notification_schedule
    ADD CONSTRAINT notification_schedule_live_session_id_lead_minutes_key UNIQUE (live_session_id, lead_minutes);


--
-- Name: notification_schedule notification_schedule_pkey; Type: CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.notification_schedule
    ADD CONSTRAINT notification_schedule_pkey PRIMARY KEY (id);


--
-- Name: outbox_events outbox_events_idempotency_key_key; Type: CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.outbox_events
    ADD CONSTRAINT outbox_events_idempotency_key_key UNIQUE (idempotency_key);


--
-- Name: outbox_events outbox_events_pkey; Type: CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.outbox_events
    ADD CONSTRAINT outbox_events_pkey PRIMARY KEY (id);


--
-- Name: push_subscription push_subscription_endpoint_key; Type: CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.push_subscription
    ADD CONSTRAINT push_subscription_endpoint_key UNIQUE (endpoint);


--
-- Name: push_subscription push_subscription_pkey; Type: CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.push_subscription
    ADD CONSTRAINT push_subscription_pkey PRIMARY KEY (id);


--
-- Name: recorded_caption_segment recorded_caption_segment_job_id_chunk_index_local_segment_i_key; Type: CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.recorded_caption_segment
    ADD CONSTRAINT recorded_caption_segment_job_id_chunk_index_local_segment_i_key UNIQUE (job_id, chunk_index, local_segment_index);


--
-- Name: recorded_caption_segment recorded_caption_segment_pkey; Type: CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.recorded_caption_segment
    ADD CONSTRAINT recorded_caption_segment_pkey PRIMARY KEY (id);


--
-- Name: recorded_caption_track recorded_caption_track_pkey; Type: CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.recorded_caption_track
    ADD CONSTRAINT recorded_caption_track_pkey PRIMARY KEY (id);


--
-- Name: recorded_caption_track recorded_caption_track_recorded_video_id_key; Type: CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.recorded_caption_track
    ADD CONSTRAINT recorded_caption_track_recorded_video_id_key UNIQUE (recorded_video_id);


--
-- Name: recorded_stt_chunk recorded_stt_chunk_job_id_chunk_index_key; Type: CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.recorded_stt_chunk
    ADD CONSTRAINT recorded_stt_chunk_job_id_chunk_index_key UNIQUE (job_id, chunk_index);


--
-- Name: recorded_stt_chunk recorded_stt_chunk_pkey; Type: CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.recorded_stt_chunk
    ADD CONSTRAINT recorded_stt_chunk_pkey PRIMARY KEY (id);


--
-- Name: recorded_stt_job recorded_stt_job_idempotency_key_key; Type: CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.recorded_stt_job
    ADD CONSTRAINT recorded_stt_job_idempotency_key_key UNIQUE (idempotency_key);


--
-- Name: recorded_stt_job recorded_stt_job_pkey; Type: CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.recorded_stt_job
    ADD CONSTRAINT recorded_stt_job_pkey PRIMARY KEY (id);


--
-- Name: recorded_stt_job recorded_stt_job_recorded_video_id_attempt_no_key; Type: CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.recorded_stt_job
    ADD CONSTRAINT recorded_stt_job_recorded_video_id_attempt_no_key UNIQUE (recorded_video_id, attempt_no);


--
-- Name: recorded_video recorded_video_client_request_id_key; Type: CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.recorded_video
    ADD CONSTRAINT recorded_video_client_request_id_key UNIQUE (client_request_id);


--
-- Name: recorded_video recorded_video_lesson_id_key; Type: CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.recorded_video
    ADD CONSTRAINT recorded_video_lesson_id_key UNIQUE (lesson_id);


--
-- Name: recorded_video recorded_video_output_bucket_hls_manifest_key_key; Type: CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.recorded_video
    ADD CONSTRAINT recorded_video_output_bucket_hls_manifest_key_key UNIQUE (output_bucket, hls_manifest_key);


--
-- Name: recorded_video recorded_video_pkey; Type: CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.recorded_video
    ADD CONSTRAINT recorded_video_pkey PRIMARY KEY (id);


--
-- Name: recorded_video recorded_video_source_asset_id_key; Type: CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.recorded_video
    ADD CONSTRAINT recorded_video_source_asset_id_key UNIQUE (source_asset_id);


--
-- Name: section section_pkey; Type: CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.section
    ADD CONSTRAINT section_pkey PRIMARY KEY (id);


--
-- Name: lesson uq_lesson_order; Type: CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.lesson
    ADD CONSTRAINT uq_lesson_order UNIQUE (section_id, order_index) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: section uq_section_order; Type: CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.section
    ADD CONSTRAINT uq_section_order UNIQUE (curriculum_id, order_index) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: video_asset video_asset_live_session_id_key; Type: CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.video_asset
    ADD CONSTRAINT video_asset_live_session_id_key UNIQUE (live_session_id);


--
-- Name: video_asset video_asset_pkey; Type: CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.video_asset
    ADD CONSTRAINT video_asset_pkey PRIMARY KEY (id);


--
-- Name: watch_bucket watch_bucket_pkey; Type: CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.watch_bucket
    ADD CONSTRAINT watch_bucket_pkey PRIMARY KEY (lesson_id, user_id, bucket_index);


--
-- Name: alembic_version alembic_version_pkc; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.alembic_version
    ADD CONSTRAINT alembic_version_pkc PRIMARY KEY (version_num);


--
-- Name: ix_annotation_highlight_fts; Type: INDEX; Schema: ai; Owner: -
--

CREATE INDEX ix_annotation_highlight_fts ON ai.annotation_highlight USING gin (search_vector);


--
-- Name: ix_annotation_highlight_hnsw; Type: INDEX; Schema: ai; Owner: -
--

CREATE INDEX ix_annotation_highlight_hnsw ON ai.annotation_highlight USING hnsw (embedding public.vector_cosine_ops);


--
-- Name: ix_annotation_highlight_scope; Type: INDEX; Schema: ai; Owner: -
--

CREATE INDEX ix_annotation_highlight_scope ON ai.annotation_highlight USING btree (curriculum_id, state);


--
-- Name: ix_annotation_highlight_timeline; Type: INDEX; Schema: ai; Owner: -
--

CREATE INDEX ix_annotation_highlight_timeline ON ai.annotation_highlight USING btree (session_id, state, session_ms DESC);


--
-- Name: ix_chunk_embedding_hnsw; Type: INDEX; Schema: ai; Owner: -
--

CREATE INDEX ix_chunk_embedding_hnsw ON ai.chunk_embedding USING hnsw (embedding public.vector_cosine_ops);


--
-- Name: ix_document_chunk_fts; Type: INDEX; Schema: ai; Owner: -
--

CREATE INDEX ix_document_chunk_fts ON ai.document_chunk USING gin (search_vector);


--
-- Name: ix_job_run_material_order; Type: INDEX; Schema: ai; Owner: -
--

CREATE INDEX ix_job_run_material_order ON ai.job_run USING btree (tenant_id, material_id, task_type, status, material_version DESC);


--
-- Name: ix_material_scope; Type: INDEX; Schema: ai; Owner: -
--

CREATE INDEX ix_material_scope ON ai.material_version USING btree (tenant_id, curriculum_id, lesson_id, state);


--
-- Name: uq_material_one_active; Type: INDEX; Schema: ai; Owner: -
--

CREATE UNIQUE INDEX uq_material_one_active ON ai.material_version USING btree (tenant_id, material_id) WHERE ((state)::text = 'ACTIVE'::text);


--
-- Name: flyway_schema_history_s_idx; Type: INDEX; Schema: core; Owner: -
--

CREATE INDEX flyway_schema_history_s_idx ON core.flyway_schema_history USING btree (success);


--
-- Name: idx_live_ai_answer_session_user; Type: INDEX; Schema: core; Owner: -
--

CREATE INDEX idx_live_ai_answer_session_user ON core.live_ai_answer USING btree (session_id, user_id, asked_at);


--
-- Name: idx_live_lecture_note_lesson; Type: INDEX; Schema: core; Owner: -
--

CREATE INDEX idx_live_lecture_note_lesson ON core.live_lecture_note USING btree (lesson_id);


--
-- Name: idx_notification_action_required; Type: INDEX; Schema: core; Owner: -
--

CREATE INDEX idx_notification_action_required ON core.notification USING btree (recipient_id) WHERE ((action_status)::text = 'ACTION_REQUIRED'::text);


--
-- Name: idx_notification_pref_curriculum; Type: INDEX; Schema: core; Owner: -
--

CREATE INDEX idx_notification_pref_curriculum ON core.notification_preference USING btree (curriculum_id, user_id);


--
-- Name: idx_notification_recipient; Type: INDEX; Schema: core; Owner: -
--

CREATE INDEX idx_notification_recipient ON core.notification USING btree (recipient_id, created_at DESC);


--
-- Name: idx_notification_schedule_due; Type: INDEX; Schema: core; Owner: -
--

CREATE INDEX idx_notification_schedule_due ON core.notification_schedule USING btree (fire_at) WHERE (fired_at IS NULL);


--
-- Name: idx_notification_unread; Type: INDEX; Schema: core; Owner: -
--

CREATE INDEX idx_notification_unread ON core.notification USING btree (recipient_id) WHERE ((read_status)::text = 'UNREAD'::text);


--
-- Name: idx_outbox_pending_by_destination; Type: INDEX; Schema: core; Owner: -
--

CREATE INDEX idx_outbox_pending_by_destination ON core.outbox_events USING btree (destination, next_attempt_at, created_at) WHERE ((status)::text = 'PENDING'::text);


--
-- Name: idx_push_subscription_user; Type: INDEX; Schema: core; Owner: -
--

CREATE INDEX idx_push_subscription_user ON core.push_subscription USING btree (user_id);


--
-- Name: idx_watch_bucket_lesson; Type: INDEX; Schema: core; Owner: -
--

CREATE INDEX idx_watch_bucket_lesson ON core.watch_bucket USING btree (lesson_id, bucket_index);


--
-- Name: ix_annotation_highlight_pending; Type: INDEX; Schema: core; Owner: -
--

CREATE INDEX ix_annotation_highlight_pending ON core.annotation_highlight USING btree (index_status, next_attempt_at) WHERE (removed_at IS NULL);


--
-- Name: ix_annotation_highlight_session; Type: INDEX; Schema: core; Owner: -
--

CREATE INDEX ix_annotation_highlight_session ON core.annotation_highlight USING btree (live_session_id, session_ms);


--
-- Name: ix_chat_session_time; Type: INDEX; Schema: core; Owner: -
--

CREATE INDEX ix_chat_session_time ON core.chat_message USING btree (live_session_id, session_ms);


--
-- Name: ix_curriculum_catalog; Type: INDEX; Schema: core; Owner: -
--

CREATE INDEX ix_curriculum_catalog ON core.curriculum USING btree (lifecycle_status, published_at DESC);


--
-- Name: ix_curriculum_catalog_title; Type: INDEX; Schema: core; Owner: -
--

CREATE INDEX ix_curriculum_catalog_title ON core.curriculum USING btree (lifecycle_status, title, id);


--
-- Name: ix_curriculum_instructor; Type: INDEX; Schema: core; Owner: -
--

CREATE INDEX ix_curriculum_instructor ON core.curriculum USING btree (instructor_id);


--
-- Name: ix_enrollment_curriculum; Type: INDEX; Schema: core; Owner: -
--

CREATE INDEX ix_enrollment_curriculum ON core.enrollment USING btree (curriculum_id, status);


--
-- Name: ix_enrollment_curriculum_status_user; Type: INDEX; Schema: core; Owner: -
--

CREATE INDEX ix_enrollment_curriculum_status_user ON core.enrollment USING btree (curriculum_id, status, user_id);


--
-- Name: ix_enrollment_user; Type: INDEX; Schema: core; Owner: -
--

CREATE INDEX ix_enrollment_user ON core.enrollment USING btree (user_id, status);


--
-- Name: ix_lesson_section; Type: INDEX; Schema: core; Owner: -
--

CREATE INDEX ix_lesson_section ON core.lesson USING btree (section_id);


--
-- Name: ix_live_agent_job_session; Type: INDEX; Schema: core; Owner: -
--

CREATE INDEX ix_live_agent_job_session ON core.live_agent_job USING btree (live_session_id);


--
-- Name: ix_live_caption_session; Type: INDEX; Schema: core; Owner: -
--

CREATE INDEX ix_live_caption_session ON core.live_caption USING btree (session_id, id);


--
-- Name: ix_live_session_curriculum_scheduled; Type: INDEX; Schema: core; Owner: -
--

CREATE INDEX ix_live_session_curriculum_scheduled ON core.live_session USING btree (curriculum_id, scheduled_at);


--
-- Name: ix_live_session_sched; Type: INDEX; Schema: core; Owner: -
--

CREATE INDEX ix_live_session_sched ON core.live_session USING btree (instructor_id, scheduled_at);


--
-- Name: ix_live_start_attempt_reconcile; Type: INDEX; Schema: core; Owner: -
--

CREATE INDEX ix_live_start_attempt_reconcile ON core.live_start_attempt USING btree (status, next_attempt_at, lease_until);


--
-- Name: ix_live_start_attempt_session_created; Type: INDEX; Schema: core; Owner: -
--

CREATE INDEX ix_live_start_attempt_session_created ON core.live_start_attempt USING btree (live_session_id, created_at DESC);


--
-- Name: ix_material_curriculum; Type: INDEX; Schema: core; Owner: -
--

CREATE INDEX ix_material_curriculum ON core.material_asset USING btree (curriculum_id);


--
-- Name: ix_material_lesson; Type: INDEX; Schema: core; Owner: -
--

CREATE INDEX ix_material_lesson ON core.material_asset USING btree (lesson_id);


--
-- Name: ix_media_transcode_dispatch; Type: INDEX; Schema: core; Owner: -
--

CREATE INDEX ix_media_transcode_dispatch ON core.media_transcode_job USING btree (status, next_publish_at);


--
-- Name: ix_outbox_poll; Type: INDEX; Schema: core; Owner: -
--

CREATE INDEX ix_outbox_poll ON core.outbox_events USING btree (status, next_attempt_at);


--
-- Name: ix_recorded_caption_segment_track_time; Type: INDEX; Schema: core; Owner: -
--

CREATE INDEX ix_recorded_caption_segment_track_time ON core.recorded_caption_segment USING btree (track_id, start_ms);


--
-- Name: ix_recorded_stt_dispatch; Type: INDEX; Schema: core; Owner: -
--

CREATE INDEX ix_recorded_stt_dispatch ON core.recorded_stt_job USING btree (status, next_publish_at);


--
-- Name: ix_recorded_video_draft_reconcile; Type: INDEX; Schema: core; Owner: -
--

CREATE INDEX ix_recorded_video_draft_reconcile ON core.recorded_video USING btree (updated_at) WHERE ((publication_status)::text = 'DRAFT'::text);


--
-- Name: ix_video_lesson; Type: INDEX; Schema: core; Owner: -
--

CREATE INDEX ix_video_lesson ON core.video_asset USING btree (lesson_id);


--
-- Name: uq_curriculum_material_active; Type: INDEX; Schema: core; Owner: -
--

CREATE UNIQUE INDEX uq_curriculum_material_active ON core.material_asset USING btree (curriculum_id, asset_id) WHERE ((status)::text = 'ACTIVE'::text);


--
-- Name: uq_material_active; Type: INDEX; Schema: core; Owner: -
--

CREATE UNIQUE INDEX uq_material_active ON core.material_asset USING btree (lesson_id, asset_id) WHERE ((status)::text = 'ACTIVE'::text);


--
-- Name: uq_media_transcode_active_job; Type: INDEX; Schema: core; Owner: -
--

CREATE UNIQUE INDEX uq_media_transcode_active_job ON core.media_transcode_job USING btree (recorded_video_id) WHERE ((status)::text = ANY ((ARRAY['PENDING'::character varying, 'DISPATCHED'::character varying, 'RUNNING'::character varying])::text[]));


--
-- Name: uq_notification_dedupe; Type: INDEX; Schema: core; Owner: -
--

CREATE UNIQUE INDEX uq_notification_dedupe ON core.notification USING btree (dedupe_key);


--
-- Name: uq_notification_pref_curriculum; Type: INDEX; Schema: core; Owner: -
--

CREATE UNIQUE INDEX uq_notification_pref_curriculum ON core.notification_preference USING btree (user_id, curriculum_id) WHERE (lesson_id IS NULL);


--
-- Name: uq_notification_pref_lesson; Type: INDEX; Schema: core; Owner: -
--

CREATE UNIQUE INDEX uq_notification_pref_lesson ON core.notification_preference USING btree (user_id, lesson_id) WHERE (lesson_id IS NOT NULL);


--
-- Name: uq_recorded_stt_active_job; Type: INDEX; Schema: core; Owner: -
--

CREATE UNIQUE INDEX uq_recorded_stt_active_job ON core.recorded_stt_job USING btree (recorded_video_id) WHERE ((status)::text = ANY ((ARRAY['PENDING'::character varying, 'DISPATCHED'::character varying, 'RUNNING'::character varying])::text[]));


--
-- Name: ux_live_annotation_op_session_revision; Type: INDEX; Schema: core; Owner: -
--

CREATE UNIQUE INDEX ux_live_annotation_op_session_revision ON core.live_annotation_op USING btree (session_id, revision);


--
-- Name: ux_live_start_attempt_active; Type: INDEX; Schema: core; Owner: -
--

CREATE UNIQUE INDEX ux_live_start_attempt_active ON core.live_start_attempt USING btree (live_session_id) WHERE ((status)::text = 'IN_PROGRESS'::text);


--
-- Name: lesson trg_lesson_count; Type: TRIGGER; Schema: core; Owner: -
--

CREATE TRIGGER trg_lesson_count AFTER INSERT OR DELETE OR UPDATE OF status ON core.lesson FOR EACH ROW EXECUTE FUNCTION core.trg_lesson_count();


--
-- Name: lesson trg_lesson_delivery_type_immutable; Type: TRIGGER; Schema: core; Owner: -
--

CREATE TRIGGER trg_lesson_delivery_type_immutable BEFORE UPDATE OF delivery_type ON core.lesson FOR EACH ROW EXECUTE FUNCTION core.reject_lesson_delivery_type_change();


--
-- Name: live_session trg_live_session_lesson_type; Type: TRIGGER; Schema: core; Owner: -
--

CREATE TRIGGER trg_live_session_lesson_type BEFORE INSERT OR UPDATE OF lesson_id ON core.live_session FOR EACH ROW EXECUTE FUNCTION core.require_live_lesson_type();


--
-- Name: recorded_video trg_recorded_video_lesson_type; Type: TRIGGER; Schema: core; Owner: -
--

CREATE TRIGGER trg_recorded_video_lesson_type BEFORE INSERT OR UPDATE OF lesson_id ON core.recorded_video FOR EACH ROW EXECUTE FUNCTION core.require_recorded_lesson_type();


--
-- Name: section trg_section_count; Type: TRIGGER; Schema: core; Owner: -
--

CREATE TRIGGER trg_section_count AFTER INSERT OR DELETE ON core.section FOR EACH ROW EXECUTE FUNCTION core.trg_section_count();


--
-- Name: chunk_embedding chunk_embedding_chunk_id_fkey; Type: FK CONSTRAINT; Schema: ai; Owner: -
--

ALTER TABLE ONLY ai.chunk_embedding
    ADD CONSTRAINT chunk_embedding_chunk_id_fkey FOREIGN KEY (chunk_id) REFERENCES ai.document_chunk(id) ON DELETE CASCADE;


--
-- Name: chunk_embedding chunk_embedding_model_run_id_fkey; Type: FK CONSTRAINT; Schema: ai; Owner: -
--

ALTER TABLE ONLY ai.chunk_embedding
    ADD CONSTRAINT chunk_embedding_model_run_id_fkey FOREIGN KEY (model_run_id) REFERENCES ai.model_run(id);


--
-- Name: document_chunk document_chunk_material_version_id_fkey; Type: FK CONSTRAINT; Schema: ai; Owner: -
--

ALTER TABLE ONLY ai.document_chunk
    ADD CONSTRAINT document_chunk_material_version_id_fkey FOREIGN KEY (material_version_id) REFERENCES ai.material_version(id) ON DELETE CASCADE;


--
-- Name: material_key_term material_key_term_material_version_id_fkey; Type: FK CONSTRAINT; Schema: ai; Owner: -
--

ALTER TABLE ONLY ai.material_key_term
    ADD CONSTRAINT material_key_term_material_version_id_fkey FOREIGN KEY (material_version_id) REFERENCES ai.material_version(id) ON DELETE CASCADE;


--
-- Name: material_version material_version_job_run_id_fkey; Type: FK CONSTRAINT; Schema: ai; Owner: -
--

ALTER TABLE ONLY ai.material_version
    ADD CONSTRAINT material_version_job_run_id_fkey FOREIGN KEY (job_run_id) REFERENCES ai.job_run(id);


--
-- Name: annotation_highlight annotation_highlight_asset_id_fkey; Type: FK CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.annotation_highlight
    ADD CONSTRAINT annotation_highlight_asset_id_fkey FOREIGN KEY (asset_id) REFERENCES core.asset(id);


--
-- Name: annotation_highlight annotation_highlight_curriculum_id_fkey; Type: FK CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.annotation_highlight
    ADD CONSTRAINT annotation_highlight_curriculum_id_fkey FOREIGN KEY (curriculum_id) REFERENCES core.curriculum(id) ON DELETE CASCADE;


--
-- Name: annotation_highlight annotation_highlight_lesson_id_fkey; Type: FK CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.annotation_highlight
    ADD CONSTRAINT annotation_highlight_lesson_id_fkey FOREIGN KEY (lesson_id) REFERENCES core.lesson(id) ON DELETE CASCADE;


--
-- Name: annotation_highlight annotation_highlight_live_session_id_fkey; Type: FK CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.annotation_highlight
    ADD CONSTRAINT annotation_highlight_live_session_id_fkey FOREIGN KEY (live_session_id) REFERENCES core.live_session(id) ON DELETE CASCADE;


--
-- Name: asset asset_uploaded_by_fkey; Type: FK CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.asset
    ADD CONSTRAINT asset_uploaded_by_fkey FOREIGN KEY (uploaded_by) REFERENCES core.app_user(id);


--
-- Name: chat_message chat_message_lesson_id_fkey; Type: FK CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.chat_message
    ADD CONSTRAINT chat_message_lesson_id_fkey FOREIGN KEY (lesson_id) REFERENCES core.lesson(id) ON DELETE CASCADE;


--
-- Name: chat_message chat_message_live_session_id_fkey; Type: FK CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.chat_message
    ADD CONSTRAINT chat_message_live_session_id_fkey FOREIGN KEY (live_session_id) REFERENCES core.live_session(id) ON DELETE CASCADE;


--
-- Name: chat_message chat_message_user_id_fkey; Type: FK CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.chat_message
    ADD CONSTRAINT chat_message_user_id_fkey FOREIGN KEY (user_id) REFERENCES core.app_user(id);


--
-- Name: curriculum curriculum_instructor_id_fkey; Type: FK CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.curriculum
    ADD CONSTRAINT curriculum_instructor_id_fkey FOREIGN KEY (instructor_id) REFERENCES core.app_user(id);


--
-- Name: curriculum curriculum_thumbnail_asset_id_fkey; Type: FK CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.curriculum
    ADD CONSTRAINT curriculum_thumbnail_asset_id_fkey FOREIGN KEY (thumbnail_asset_id) REFERENCES core.asset(id);


--
-- Name: enrollment enrollment_curriculum_id_fkey; Type: FK CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.enrollment
    ADD CONSTRAINT enrollment_curriculum_id_fkey FOREIGN KEY (curriculum_id) REFERENCES core.curriculum(id) ON DELETE CASCADE;


--
-- Name: enrollment enrollment_user_id_fkey; Type: FK CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.enrollment
    ADD CONSTRAINT enrollment_user_id_fkey FOREIGN KEY (user_id) REFERENCES core.app_user(id);


--
-- Name: app_user fk_app_user_profile_image; Type: FK CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.app_user
    ADD CONSTRAINT fk_app_user_profile_image FOREIGN KEY (profile_image_asset_id) REFERENCES core.asset(id);


--
-- Name: instructor_profile instructor_profile_user_id_fkey; Type: FK CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.instructor_profile
    ADD CONSTRAINT instructor_profile_user_id_fkey FOREIGN KEY (user_id) REFERENCES core.app_user(id) ON DELETE CASCADE;


--
-- Name: learning_progress learning_progress_lesson_id_fkey; Type: FK CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.learning_progress
    ADD CONSTRAINT learning_progress_lesson_id_fkey FOREIGN KEY (lesson_id) REFERENCES core.lesson(id) ON DELETE CASCADE;


--
-- Name: learning_progress learning_progress_user_id_fkey; Type: FK CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.learning_progress
    ADD CONSTRAINT learning_progress_user_id_fkey FOREIGN KEY (user_id) REFERENCES core.app_user(id);


--
-- Name: lesson lesson_section_id_fkey; Type: FK CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.lesson
    ADD CONSTRAINT lesson_section_id_fkey FOREIGN KEY (section_id) REFERENCES core.section(id) ON DELETE CASCADE;


--
-- Name: live_agent_job live_agent_job_live_session_id_fkey; Type: FK CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.live_agent_job
    ADD CONSTRAINT live_agent_job_live_session_id_fkey FOREIGN KEY (live_session_id) REFERENCES core.live_session(id) ON DELETE CASCADE;


--
-- Name: live_agent_job live_agent_job_live_start_attempt_id_fkey; Type: FK CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.live_agent_job
    ADD CONSTRAINT live_agent_job_live_start_attempt_id_fkey FOREIGN KEY (live_start_attempt_id) REFERENCES core.live_start_attempt(id) ON DELETE CASCADE;


--
-- Name: live_annotation_op live_annotation_op_session_id_fkey; Type: FK CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.live_annotation_op
    ADD CONSTRAINT live_annotation_op_session_id_fkey FOREIGN KEY (session_id) REFERENCES core.live_session(id) ON DELETE CASCADE;


--
-- Name: live_annotation_snapshot live_annotation_snapshot_session_id_fkey; Type: FK CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.live_annotation_snapshot
    ADD CONSTRAINT live_annotation_snapshot_session_id_fkey FOREIGN KEY (session_id) REFERENCES core.live_session(id) ON DELETE CASCADE;


--
-- Name: live_session live_session_curriculum_id_fkey; Type: FK CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.live_session
    ADD CONSTRAINT live_session_curriculum_id_fkey FOREIGN KEY (curriculum_id) REFERENCES core.curriculum(id) ON DELETE CASCADE;


--
-- Name: live_session live_session_instructor_id_fkey; Type: FK CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.live_session
    ADD CONSTRAINT live_session_instructor_id_fkey FOREIGN KEY (instructor_id) REFERENCES core.app_user(id);


--
-- Name: live_session live_session_lesson_id_fkey; Type: FK CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.live_session
    ADD CONSTRAINT live_session_lesson_id_fkey FOREIGN KEY (lesson_id) REFERENCES core.lesson(id) ON DELETE CASCADE;


--
-- Name: live_session live_session_started_by_fkey; Type: FK CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.live_session
    ADD CONSTRAINT live_session_started_by_fkey FOREIGN KEY (started_by) REFERENCES core.app_user(id);


--
-- Name: live_start_attempt live_start_attempt_live_session_id_fkey; Type: FK CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.live_start_attempt
    ADD CONSTRAINT live_start_attempt_live_session_id_fkey FOREIGN KEY (live_session_id) REFERENCES core.live_session(id) ON DELETE CASCADE;


--
-- Name: material_asset material_asset_asset_id_fkey; Type: FK CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.material_asset
    ADD CONSTRAINT material_asset_asset_id_fkey FOREIGN KEY (asset_id) REFERENCES core.asset(id);


--
-- Name: material_asset material_asset_curriculum_id_fkey; Type: FK CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.material_asset
    ADD CONSTRAINT material_asset_curriculum_id_fkey FOREIGN KEY (curriculum_id) REFERENCES core.curriculum(id) ON DELETE CASCADE;


--
-- Name: material_asset material_asset_lesson_id_fkey; Type: FK CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.material_asset
    ADD CONSTRAINT material_asset_lesson_id_fkey FOREIGN KEY (lesson_id) REFERENCES core.lesson(id) ON DELETE CASCADE;


--
-- Name: media_transcode_job media_transcode_job_recorded_video_id_fkey; Type: FK CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.media_transcode_job
    ADD CONSTRAINT media_transcode_job_recorded_video_id_fkey FOREIGN KEY (recorded_video_id) REFERENCES core.recorded_video(id) ON DELETE CASCADE;


--
-- Name: notification_preference notification_preference_curriculum_id_fkey; Type: FK CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.notification_preference
    ADD CONSTRAINT notification_preference_curriculum_id_fkey FOREIGN KEY (curriculum_id) REFERENCES core.curriculum(id) ON DELETE CASCADE;


--
-- Name: notification_preference notification_preference_lesson_id_fkey; Type: FK CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.notification_preference
    ADD CONSTRAINT notification_preference_lesson_id_fkey FOREIGN KEY (lesson_id) REFERENCES core.lesson(id) ON DELETE CASCADE;


--
-- Name: notification_preference notification_preference_user_id_fkey; Type: FK CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.notification_preference
    ADD CONSTRAINT notification_preference_user_id_fkey FOREIGN KEY (user_id) REFERENCES core.app_user(id) ON DELETE CASCADE;


--
-- Name: push_subscription push_subscription_user_id_fkey; Type: FK CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.push_subscription
    ADD CONSTRAINT push_subscription_user_id_fkey FOREIGN KEY (user_id) REFERENCES core.app_user(id) ON DELETE CASCADE;


--
-- Name: recorded_caption_segment recorded_caption_segment_job_id_fkey; Type: FK CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.recorded_caption_segment
    ADD CONSTRAINT recorded_caption_segment_job_id_fkey FOREIGN KEY (job_id) REFERENCES core.recorded_stt_job(id) ON DELETE CASCADE;


--
-- Name: recorded_caption_segment recorded_caption_segment_track_id_fkey; Type: FK CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.recorded_caption_segment
    ADD CONSTRAINT recorded_caption_segment_track_id_fkey FOREIGN KEY (track_id) REFERENCES core.recorded_caption_track(id) ON DELETE CASCADE;


--
-- Name: recorded_caption_track recorded_caption_track_active_job_id_fkey; Type: FK CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.recorded_caption_track
    ADD CONSTRAINT recorded_caption_track_active_job_id_fkey FOREIGN KEY (active_job_id) REFERENCES core.recorded_stt_job(id) ON DELETE SET NULL;


--
-- Name: recorded_caption_track recorded_caption_track_recorded_video_id_fkey; Type: FK CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.recorded_caption_track
    ADD CONSTRAINT recorded_caption_track_recorded_video_id_fkey FOREIGN KEY (recorded_video_id) REFERENCES core.recorded_video(id) ON DELETE CASCADE;


--
-- Name: recorded_stt_chunk recorded_stt_chunk_job_id_fkey; Type: FK CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.recorded_stt_chunk
    ADD CONSTRAINT recorded_stt_chunk_job_id_fkey FOREIGN KEY (job_id) REFERENCES core.recorded_stt_job(id) ON DELETE CASCADE;


--
-- Name: recorded_stt_job recorded_stt_job_recorded_video_id_fkey; Type: FK CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.recorded_stt_job
    ADD CONSTRAINT recorded_stt_job_recorded_video_id_fkey FOREIGN KEY (recorded_video_id) REFERENCES core.recorded_video(id) ON DELETE CASCADE;


--
-- Name: recorded_stt_job recorded_stt_job_source_asset_id_fkey; Type: FK CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.recorded_stt_job
    ADD CONSTRAINT recorded_stt_job_source_asset_id_fkey FOREIGN KEY (source_asset_id) REFERENCES core.asset(id);


--
-- Name: recorded_video recorded_video_lesson_id_fkey; Type: FK CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.recorded_video
    ADD CONSTRAINT recorded_video_lesson_id_fkey FOREIGN KEY (lesson_id) REFERENCES core.lesson(id) ON DELETE CASCADE;


--
-- Name: recorded_video recorded_video_source_asset_id_fkey; Type: FK CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.recorded_video
    ADD CONSTRAINT recorded_video_source_asset_id_fkey FOREIGN KEY (source_asset_id) REFERENCES core.asset(id);


--
-- Name: section section_curriculum_id_fkey; Type: FK CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.section
    ADD CONSTRAINT section_curriculum_id_fkey FOREIGN KEY (curriculum_id) REFERENCES core.curriculum(id) ON DELETE CASCADE;


--
-- Name: video_asset video_asset_lesson_id_fkey; Type: FK CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.video_asset
    ADD CONSTRAINT video_asset_lesson_id_fkey FOREIGN KEY (lesson_id) REFERENCES core.lesson(id);


--
-- Name: video_asset video_asset_live_session_id_fkey; Type: FK CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.video_asset
    ADD CONSTRAINT video_asset_live_session_id_fkey FOREIGN KEY (live_session_id) REFERENCES core.live_session(id) ON DELETE CASCADE;


--
-- Name: video_asset video_asset_published_by_fkey; Type: FK CONSTRAINT; Schema: core; Owner: -
--

ALTER TABLE ONLY core.video_asset
    ADD CONSTRAINT video_asset_published_by_fkey FOREIGN KEY (published_by) REFERENCES core.app_user(id);


--
-- PostgreSQL database dump complete
--

\unrestrict 36x2RZebyidyafGgOYChS7wOOmel1gtdcIen8Ffbv8ySfpKslawDszDe2FncDQd

