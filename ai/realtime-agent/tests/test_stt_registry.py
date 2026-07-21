import pytest

from app.stt.registry import SttEngineRegistry, UnknownSttProviderError


def test_creates_selected_provider_without_entrypoint_branching() -> None:
    marker = object()
    registry = SttEngineRegistry()
    registry.register("stub", lambda: marker)  # type: ignore[arg-type,return-value]

    assert registry.create(" STUB ") is marker


def test_unknown_provider_fails_fast_with_supported_names() -> None:
    registry = SttEngineRegistry()
    registry.register("stub", lambda: object())  # type: ignore[arg-type,return-value]

    with pytest.raises(UnknownSttProviderError, match="supported: stub"):
        registry.create("missing")
