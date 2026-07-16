from __future__ import annotations

import pytest

import spotify_public_exporter.extractor as extractor
from spotify_public_exporter.extractor import ExtractionOptions, PaginationState, _build_export, _extract_with_browser
from spotify_public_exporter.input import parse_playlist_reference


REFERENCE = parse_playlist_reference("spotify:playlist:4ANVDtJVtVMVc2Nk79VU1M")


class FakeContext:
    def __init__(self) -> None:
        self.closed = False

    def new_page(self) -> object:
        return object()

    def close(self) -> None:
        self.closed = True


class FakeBrowser:
    def __init__(self) -> None:
        self.contexts: list[FakeContext] = []

    def new_context(self) -> FakeContext:
        context = FakeContext()
        self.contexts.append(context)
        return context


def result_with_revisions(revisions: set[str]):
    node = {"name": "Fixture", "revisionId": next(iter(revisions)), "content": {}, "images": {"items": []}}
    return _build_export(
        REFERENCE,
        node,
        PaginationState(expected_count=0, observed_revisions=revisions),
        "ZZ",
    )


def test_revision_change_retries_complete_extraction_once(monkeypatch: pytest.MonkeyPatch) -> None:
    results = iter([result_with_revisions({"a", "b"}), result_with_revisions({"c"})])
    monkeypatch.setattr(extractor, "_extract_once", lambda *args: next(results))
    browser = FakeBrowser()
    result = _extract_with_browser(browser, REFERENCE, ExtractionOptions())
    assert result.completeness.revision_consistent is True
    assert len(browser.contexts) == 2
    assert all(context.closed for context in browser.contexts)


def test_second_revision_change_is_saved_as_inconsistent(monkeypatch: pytest.MonkeyPatch) -> None:
    results = iter([result_with_revisions({"a", "b"}), result_with_revisions({"c", "d"})])
    monkeypatch.setattr(extractor, "_extract_once", lambda *args: next(results))
    result = _extract_with_browser(FakeBrowser(), REFERENCE, ExtractionOptions())
    assert result.completeness.is_complete is False
    assert "changed during both extraction attempts" in result.completeness.warnings[-1]

