"""GitHub release update checks for SpectrumEditor."""

from __future__ import annotations

from dataclasses import dataclass
import json
import platform
import re
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


GITHUB_API_HOST = "https://api.github.com"
GITHUB_REPOSITORY = "Maidstone-Computer-Co/spectrum"


@dataclass(frozen=True)
class UpdateInfo:
    """Details for a newer app release."""

    version: str
    title: str
    release_url: str
    download_url: str | None = None
    notes: str | None = None


class UpdateCheckError(RuntimeError):
    """Raised when the release feed cannot be checked."""


def check_for_update(
    current_version: str,
    *,
    repository: str = GITHUB_REPOSITORY,
    api_host: str = GITHUB_API_HOST,
    timeout: float = 8.0,
) -> UpdateInfo | None:
    """Return release details when GitHub has a newer release."""

    release = _fetch_latest_release(repository, api_host, timeout)
    latest_version = _normalise_version(str(release.get("tag_name") or ""))
    if not latest_version:
        return None

    if _version_key(latest_version) <= _version_key(current_version):
        return None

    release_url = str(release.get("html_url") or release.get("url") or "")
    download_url = _select_download_url(release)

    return UpdateInfo(
        version=latest_version,
        title=str(release.get("name") or f"SpectrumEditor {latest_version}"),
        release_url=release_url,
        download_url=download_url,
        notes=release.get("body"),
    )


def _fetch_latest_release(
    repository: str,
    api_host: str,
    timeout: float,
) -> dict[str, Any]:
    url = f"{api_host.rstrip('/')}/repos/{repository}/releases/latest"
    request = Request(url, headers={"Accept": "application/json", "User-Agent": "SpectrumEditor"})

    try:
        with urlopen(request, timeout=timeout) as response:
            payload = response.read().decode("utf-8")
    except HTTPError as exc:
        if exc.code == 404:
            return {}
        raise UpdateCheckError(f"GitHub returned HTTP {exc.code}") from exc
    except (OSError, URLError) as exc:
        raise UpdateCheckError("Could not reach GitHub releases") from exc

    try:
        data = json.loads(payload)
    except json.JSONDecodeError as exc:
        raise UpdateCheckError("GitHub returned invalid release metadata") from exc

    if not isinstance(data, dict):
        raise UpdateCheckError("GitHub returned unexpected release metadata")
    return data


def _select_download_url(release: dict[str, Any]) -> str | None:
    """Pick the most likely release asset for the current platform."""

    assets = release.get("assets", [])
    if not isinstance(assets, list):
        return None

    system = platform.system().lower()
    platform_terms = {
        "darwin": ("mac", "macos", "darwin", "dmg", "app"),
        "windows": ("win", "windows", "exe", "msi"),
        "linux": ("linux", "appimage", "tar", "gz"),
    }.get(system, (system,))

    fallback: str | None = None
    for asset in assets:
        if not isinstance(asset, dict):
            continue

        url = asset.get("browser_download_url") or asset.get("url")
        if not isinstance(url, str) or not url:
            continue

        fallback = fallback or url
        name = str(asset.get("name") or url).lower()
        if any(term in name for term in platform_terms):
            return url

    return fallback


def _normalise_version(version: str) -> str:
    return version.strip().removeprefix("v").removeprefix("V")


def _version_key(version: str) -> tuple[int, int, int, tuple[str, ...]]:
    """Return a stable key for simple SemVer-style version comparisons."""

    cleaned = _normalise_version(version)
    match = re.match(r"^(\d+)(?:\.(\d+))?(?:\.(\d+))?(?:[-+.]?(.+))?$", cleaned)
    if not match:
        return (0, 0, 0, (cleaned,))

    major, minor, patch, suffix = match.groups()
    suffix_parts = tuple(re.split(r"[-.+]", suffix)) if suffix else ()
    return (int(major), int(minor or 0), int(patch or 0), suffix_parts)
