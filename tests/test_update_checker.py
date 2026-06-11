"""Tests for GitHub release update checks."""

from spectrum.utils.update_checker import _select_download_url, _version_key, check_for_update


def test_version_key_handles_v_prefix_and_missing_patch():
    assert _version_key("v1.2") == (1, 2, 0, ())
    assert _version_key("1.2.3") > _version_key("1.2.2")


def test_check_for_update_returns_none_for_current_release(monkeypatch):
    monkeypatch.setattr(
        "spectrum.utils.update_checker._fetch_latest_release",
        lambda *args: {"tag_name": "v0.3.0", "html_url": "https://github.com/release"},
    )

    assert check_for_update("0.3.0") is None


def test_check_for_update_returns_update_info(monkeypatch):
    monkeypatch.setattr(
        "spectrum.utils.update_checker._fetch_latest_release",
        lambda *args: {
            "tag_name": "v0.4.0",
            "name": "SpectrumEditor 0.4.0",
            "html_url": "https://github.com/release",
            "body": "New tools",
            "assets": [{"name": "SpectrumEditor-macOS.dmg", "browser_download_url": "https://dl"}],
        },
    )

    update = check_for_update("0.3.0")

    assert update is not None
    assert update.version == "0.4.0"
    assert update.download_url == "https://dl"


def test_select_download_url_uses_platform_match(monkeypatch):
    monkeypatch.setattr("platform.system", lambda: "Windows")
    release = {
        "assets": [
            {"name": "SpectrumEditor-macOS.dmg", "browser_download_url": "https://mac"},
            {"name": "SpectrumEditor-Windows.exe", "browser_download_url": "https://windows"},
        ]
    }

    assert _select_download_url(release) == "https://windows"
