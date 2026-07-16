from __future__ import annotations

from pathlib import Path, PureWindowsPath

import pytest

import spotify_public_exporter.extractor as extractor
from spotify_public_exporter.exporters._atomic import atomic_output_path
from spotify_public_exporter.extractor import ExtractionOptions, extract_playlist
from spotify_public_exporter.filenames import playlist_stem, sanitize_filename, unique_path


@pytest.mark.parametrize(
    "name",
    ["CON", "con.txt", "PRN", "AUX", "NUL", "COM1", "com9.log", "LPT1", "lpt9.csv"],
)
def test_windows_reserved_filenames(name: str) -> None:
    result = sanitize_filename(name)
    assert result.startswith("_")


@pytest.mark.parametrize("name", ["name. ", "trailing...", "space   "])
def test_trailing_dots_and_spaces(name: str) -> None:
    result = sanitize_filename(name)
    assert not result.endswith((".", " "))


def test_windows_invalid_characters_and_windows_path_semantics() -> None:
    result = sanitize_filename('a<b>c:d"e/f\\g|h?i*j')
    component = PureWindowsPath(result)
    assert component.name == result
    assert not any(character in result for character in '<>:"/\\|?*')


def test_unicode_filename_and_stable_id_suffix() -> None:
    result = playlist_stem("Türkçe 日本語 🎶", "4ANVDtJVtVMVc2Nk79VU1M")
    assert "Türkçe" in result
    assert "日本語" in result
    assert result.endswith("4ANVDtJVtVMVc2Nk79VU1M")


def test_long_playlist_name_is_bounded() -> None:
    result = playlist_stem("x" * 500, "4ANVDtJVtVMVc2Nk79VU1M")
    assert len(result) <= 80 + 1 + 22


def test_case_insensitive_duplicate_collision_on_linux_filesystem(tmp_path: Path) -> None:
    (tmp_path / "Playlist-ID.json").write_text("first", encoding="utf-8")
    result = unique_path(tmp_path, "playlist-id", ".JSON")
    assert result.name == "playlist-id-2.JSON"


def test_linux_style_output_path(tmp_path: Path) -> None:
    nested = tmp_path / "linux" / "style"
    result = unique_path(nested, "playlist-id", ".json")
    assert result.parent == nested
    assert result.name == "playlist-id.json"


def test_atomic_temporary_output_cleanup_on_interrupt(tmp_path: Path) -> None:
    target = tmp_path / "result.json"
    with pytest.raises(KeyboardInterrupt):
        with atomic_output_path(target) as temporary:
            temporary.write_text("partial", encoding="utf-8")
            raise KeyboardInterrupt
    assert not target.exists()
    assert not list(tmp_path.glob("*.part"))


class FakeBrowser:
    def __init__(self) -> None:
        self.closed = False

    def close(self) -> None:
        self.closed = True


class FakeChromium:
    def __init__(self, browser: FakeBrowser) -> None:
        self.browser = browser
        self.launch_arguments: dict | None = None

    def launch(self, **kwargs: object) -> FakeBrowser:
        self.launch_arguments = kwargs
        return self.browser


class FakePlaywrightManager:
    def __init__(self, chromium: FakeChromium) -> None:
        self.chromium = chromium

    def __enter__(self) -> "FakePlaywrightManager":
        return self

    def __exit__(self, *args: object) -> None:
        return None


def test_browser_discovery_uses_playwright_managed_browser_without_hardcoded_path(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    browser = FakeBrowser()
    chromium = FakeChromium(browser)
    monkeypatch.setattr(extractor, "sync_playwright", lambda: FakePlaywrightManager(chromium))
    sentinel = object()
    monkeypatch.setattr(extractor, "_extract_with_browser", lambda *args: sentinel)
    result = extract_playlist(
        "spotify:playlist:4ANVDtJVtVMVc2Nk79VU1M",
        ExtractionOptions(headed=False),
    )
    assert result is sentinel
    assert chromium.launch_arguments == {"headless": True}
    assert browser.closed is True

