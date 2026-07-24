import json
import logging

from app.logging_config import JsonFormatter, configure_logging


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


def test_debug_mode_does_not_enable_provider_request_logging() -> None:
    root = logging.getLogger()
    original_handlers = list(root.handlers)
    original_root_level = root.level
    provider_loggers = [logging.getLogger(name) for name in ("openai", "httpx", "httpcore")]
    original_provider_levels = [logger.level for logger in provider_loggers]
    try:
        configure_logging("ai-api", "DEBUG")

        assert logging.getLogger("openai._base_client").isEnabledFor(logging.DEBUG) is False
        assert logging.getLogger("httpx").isEnabledFor(logging.DEBUG) is False
        assert logging.getLogger("httpcore").isEnabledFor(logging.DEBUG) is False
    finally:
        root.handlers.clear()
        root.handlers.extend(original_handlers)
        root.setLevel(original_root_level)
        for logger, level in zip(provider_loggers, original_provider_levels, strict=True):
            logger.setLevel(level)
