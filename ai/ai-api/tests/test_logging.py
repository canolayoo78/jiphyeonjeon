import json
import logging

from app.logging_config import JsonFormatter


def test_json_log_contains_common_context_without_secrets() -> None:
    record = logging.LogRecord("test", logging.INFO, __file__, 1, "ignored", (), None)
    record.event = "request.completed"
    record.correlation_id = "corr-1"
    record.duration_ms = 12
    record.api_key = "must-not-appear"

    rendered = JsonFormatter("ai-api").format(record)
    payload = json.loads(rendered)

    assert payload["service"] == "ai-api"
    assert payload["event"] == "request.completed"
    assert payload["correlation_id"] == "corr-1"
    assert payload["duration_ms"] == 12
    assert "must-not-appear" not in rendered
