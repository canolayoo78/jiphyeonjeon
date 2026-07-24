from app.ingestion import ContentBlock, ParsedPresentation, chunk_presentation


def _presentation() -> ParsedPresentation:
    return ParsedPresentation(
        page_count=2,
        blocks=(
            ContentBlock(page=2, order=0, kind="text", text="page two"),
            ContentBlock(page=1, order=1, kind="notes", text="speaker note"),
            ContentBlock(page=1, order=0, kind="text", text="page   one"),
        ),
    )


def test_chunks_are_page_aware_ordered_and_deterministic() -> None:
    first = chunk_presentation(_presentation(), max_chars=30)
    second = chunk_presentation(_presentation(), max_chars=30)

    assert first == second
    assert [(chunk.chunk_index, chunk.page, chunk.text) for chunk in first] == [
        (0, 1, "page one\nspeaker note"),
        (1, 2, "page two"),
    ]
    assert len(first[0].content_hash) == 64
    assert first[0].content_hash != first[1].content_hash


def test_splits_long_text_at_word_boundaries_and_never_exceeds_limit() -> None:
    presentation = ParsedPresentation(
        page_count=1,
        blocks=(ContentBlock(page=1, order=0, kind="text", text="alpha beta gamma"),),
    )

    chunks = chunk_presentation(presentation, max_chars=10)

    assert [chunk.text for chunk in chunks] == ["alpha beta", "gamma"]
    assert all(len(chunk.text) <= 10 for chunk in chunks)


def test_hard_splits_a_single_token_and_rejects_invalid_limit() -> None:
    presentation = ParsedPresentation(
        page_count=1,
        blocks=(ContentBlock(page=1, order=0, kind="text", text="abcdefgh"),),
    )

    assert [chunk.text for chunk in chunk_presentation(presentation, max_chars=3)] == [
        "abc",
        "def",
        "gh",
    ]
    try:
        chunk_presentation(presentation, max_chars=0)
    except ValueError as exc:
        assert "positive" in str(exc)
    else:
        raise AssertionError("expected max_chars validation")


def test_hash_includes_page_to_preserve_citation_identity() -> None:
    presentation = ParsedPresentation(
        page_count=2,
        blocks=(
            ContentBlock(page=1, order=0, kind="text", text="same"),
            ContentBlock(page=2, order=0, kind="text", text="same"),
        ),
    )

    chunks = chunk_presentation(presentation)

    assert chunks[0].content_hash != chunks[1].content_hash
