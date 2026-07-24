import hashlib
import hmac
import json
from copy import deepcopy
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator, FormatChecker
from jsonschema.exceptions import ValidationError


CONTRACTS_DIR = Path(__file__).parents[2] / "contracts"


def load_json(relative_path: str) -> dict:
    return json.loads((CONTRACTS_DIR / relative_path).read_text(encoding="utf-8"))


def validate(schema_name: str, payload: dict) -> None:
    schema = load_json(f"schemas/{schema_name}")
    Draft202012Validator(schema, format_checker=FormatChecker()).validate(payload)


def test_all_shared_schemas_match_json_schema_meta_schema() -> None:
    for schema_path in (CONTRACTS_DIR / "schemas").glob("*.json"):
        Draft202012Validator.check_schema(load_json(f"schemas/{schema_path.name}"))


@pytest.mark.parametrize(
    "fixture_name",
    ["material-index.valid.json", "material-delete.valid.json"],
)
def test_material_job_fixtures_match_shared_schema(fixture_name: str) -> None:
    validate("material-job.schema.json", load_json(f"fixtures/{fixture_name}"))


def test_delete_job_requires_original_object_location() -> None:
    payload = load_json("fixtures/material-delete.valid.json")
    payload.pop("inputRef")

    with pytest.raises(ValidationError):
        validate("material-job.schema.json", payload)


@pytest.mark.parametrize(
    ("schema_name", "fixture_name", "field_name"),
    [
        ("material-job.schema.json", "material-index.valid.json", "courseId"),
        ("material-job.schema.json", "material-index.valid.json", "lessonId"),
        ("material-job.schema.json", "material-index.valid.json", "materialId"),
        ("ai-job-status.schema.json", "ai-job-status-succeeded.valid.json", "lessonId"),
        ("ai-job-status.schema.json", "ai-job-status-succeeded.valid.json", "materialId"),
    ],
)
@pytest.mark.parametrize("invalid_id", [1, "not-a-uuid"])
def test_domain_ids_require_uuid_strings(
    schema_name: str, fixture_name: str, field_name: str, invalid_id: object
) -> None:
    payload = load_json(f"fixtures/{fixture_name}")
    payload[field_name] = invalid_id

    with pytest.raises(ValidationError):
        validate(schema_name, payload)


@pytest.mark.parametrize(
    "fixture_name",
    ["ai-job-status-succeeded.valid.json", "ai-job-status-failed.valid.json"],
)
def test_status_fixtures_match_shared_schema(fixture_name: str) -> None:
    validate("ai-job-status.schema.json", load_json(f"fixtures/{fixture_name}"))


def test_success_status_rejects_error_body() -> None:
    payload = load_json("fixtures/ai-job-status-succeeded.valid.json")
    payload["error"] = {"code": "UNEXPECTED", "message": "must be absent", "retryable": False}

    with pytest.raises(ValidationError):
        validate("ai-job-status.schema.json", payload)


def test_failed_status_requires_error_body() -> None:
    payload = deepcopy(load_json("fixtures/ai-job-status-failed.valid.json"))
    payload.pop("error")

    with pytest.raises(ValidationError):
        validate("ai-job-status.schema.json", payload)


def test_status_callback_hmac_fixture_uses_exact_raw_body() -> None:
    fixture = load_json("fixtures/ai-job-status-signing.valid.json")
    payload = json.loads(fixture["rawBody"])
    validate("ai-job-status.schema.json", payload)
    assert payload == load_json("fixtures/ai-job-status-succeeded.valid.json")
    signing_input = f"{fixture['timestamp']}.{fixture['rawBody']}".encode()
    digest = hmac.new(fixture["secret"].encode(), signing_input, hashlib.sha256).hexdigest()

    assert f"v1={digest}" == fixture["expectedSignature"]
