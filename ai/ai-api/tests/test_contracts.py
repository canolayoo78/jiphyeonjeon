import json
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator, FormatChecker
from jsonschema.exceptions import ValidationError


CONTRACTS_DIR = Path(__file__).parents[2] / "contracts"


def load_json(relative_path: str) -> dict:
    return json.loads((CONTRACTS_DIR / relative_path).read_text(encoding="utf-8"))


def validate(schema_name: str, payload: dict) -> None:
    Draft202012Validator(
        load_json(f"schemas/{schema_name}"),
        format_checker=FormatChecker(),
    ).validate(payload)


def test_all_shared_schemas_match_json_schema_meta_schema() -> None:
    for schema_path in (CONTRACTS_DIR / "schemas").glob("*.json"):
        Draft202012Validator.check_schema(load_json(f"schemas/{schema_path.name}"))


def test_rag_request_fixture_matches_shared_schema() -> None:
    validate("rag-answer-request.schema.json", load_json("fixtures/rag-answer-request.valid.json"))


@pytest.mark.parametrize(
    "fixture_name",
    [
        "answer-delta.valid.json",
        "answer-done.valid.json",
        "answer-insufficient.valid.json",
        "answer-error.valid.json",
    ],
)
def test_rag_event_fixtures_match_shared_schema(fixture_name: str) -> None:
    validate("rag-answer-event.schema.json", load_json(f"fixtures/{fixture_name}"))


def test_rag_request_rejects_deferred_roi_input() -> None:
    payload = load_json("fixtures/rag-answer-request.valid.json")
    payload["roiImage"] = {"bucket": "chat-roi", "objectKey": "request-1.png"}

    with pytest.raises(ValidationError):
        validate("rag-answer-request.schema.json", payload)


@pytest.mark.parametrize("invalid_lesson_id", [20, "not-a-uuid"])
def test_rag_request_rejects_non_uuid_lesson_id(invalid_lesson_id: object) -> None:
    payload = load_json("fixtures/rag-answer-request.valid.json")
    payload["lessonId"] = invalid_lesson_id

    with pytest.raises(ValidationError):
        validate("rag-answer-request.schema.json", payload)


@pytest.mark.parametrize("invalid_material_id", [30, "not-a-uuid"])
def test_rag_done_rejects_non_uuid_material_id(invalid_material_id: object) -> None:
    payload = load_json("fixtures/answer-done.valid.json")
    payload["data"]["sources"][0]["materialId"] = invalid_material_id

    with pytest.raises(ValidationError):
        validate("rag-answer-event.schema.json", payload)


@pytest.mark.parametrize("invalid_session_id", [" ", "../unsafe", "한글", "a" * 129])
def test_rag_contract_rejects_invalid_session_id(invalid_session_id: str) -> None:
    request_payload = load_json("fixtures/rag-answer-request.valid.json")
    request_payload["sessionId"] = invalid_session_id
    done_payload = load_json("fixtures/answer-done.valid.json")
    done_payload["data"]["sources"][1]["sessionId"] = invalid_session_id

    with pytest.raises(ValidationError):
        validate("rag-answer-request.schema.json", request_payload)
    with pytest.raises(ValidationError):
        validate("rag-answer-event.schema.json", done_payload)


def test_error_event_requires_machine_readable_fields() -> None:
    payload = load_json("fixtures/answer-error.valid.json")
    payload["data"].pop("retryable")

    with pytest.raises(ValidationError):
        validate("rag-answer-event.schema.json", payload)


@pytest.mark.parametrize(
    "fixture_name",
    ["caption-delta.valid.json", "caption-completed.valid.json"],
)
def test_caption_redis_fixtures_match_shared_schema(fixture_name: str) -> None:
    validate("caption-stream-entry.schema.json", load_json(f"fixtures/{fixture_name}"))


def test_caption_redis_fields_remain_strings() -> None:
    payload = load_json("fixtures/caption-delta.valid.json")
    payload["sequence"] = 1

    with pytest.raises(ValidationError):
        validate("caption-stream-entry.schema.json", payload)


@pytest.mark.parametrize(
    ("fixture_name", "field_name"),
    [
        ("caption-delta.valid.json", "sequence"),
        ("caption-delta.valid.json", "audioEndMs"),
        ("caption-completed.valid.json", "lastSequence"),
        ("caption-completed.valid.json", "audioEndMs"),
    ],
)
def test_caption_numeric_strings_are_limited_to_eighteen_digits(
    fixture_name: str, field_name: str
) -> None:
    accepted = load_json(f"fixtures/{fixture_name}")
    accepted[field_name] = "9" * 18
    validate("caption-stream-entry.schema.json", accepted)

    rejected = load_json(f"fixtures/{fixture_name}")
    rejected[field_name] = "9" * 19
    with pytest.raises(ValidationError):
        validate("caption-stream-entry.schema.json", rejected)


@pytest.mark.parametrize("invalid_session_id", [" ", "한글", "a" * 129])
def test_caption_rejects_invalid_session_id(invalid_session_id: str) -> None:
    payload = load_json("fixtures/caption-delta.valid.json")
    payload["sessionId"] = invalid_session_id

    with pytest.raises(ValidationError):
        validate("caption-stream-entry.schema.json", payload)


def test_rag_event_rejects_oversized_request_id() -> None:
    payload = load_json("fixtures/answer-delta.valid.json")
    payload["data"]["requestId"] = "a" * 129

    with pytest.raises(ValidationError):
        validate("rag-answer-event.schema.json", payload)


def test_answer_delta_text_is_limited_to_ten_thousand_characters() -> None:
    accepted = load_json("fixtures/answer-delta.valid.json")
    accepted["data"]["text"] = "가" * 10_000
    validate("rag-answer-event.schema.json", accepted)

    rejected = load_json("fixtures/answer-delta.valid.json")
    rejected["data"]["text"] = "가" * 10_001
    with pytest.raises(ValidationError):
        validate("rag-answer-event.schema.json", rejected)
