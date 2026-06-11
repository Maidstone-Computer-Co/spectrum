"""Tests for session state management."""

import tempfile
from pathlib import Path
from unittest.mock import patch

import pytest

from spectrum.utils.session import SessionState


@pytest.fixture
def temp_session_file(monkeypatch):
    """Create a temporary session file."""
    with tempfile.TemporaryDirectory() as tmpdir:
        session_file = Path(tmpdir) / "session.json"
        # Mock the _get_config_file method to return our temp file
        monkeypatch.setattr(SessionState, "_get_config_file", classmethod(lambda cls: session_file))
        yield session_file


class TestSessionState:
    """Session state persistence tests."""

    def test_load_nonexistent(self, temp_session_file):
        """Loading nonexistent session should return empty dict."""
        state = SessionState.load()
        assert state == {}

    def test_save_and_load(self, temp_session_file):
        """Save and load state should round-trip."""
        state = {"key": "value", "nested": {"a": 1}}
        SessionState.save(state)

        loaded = SessionState.load()
        assert loaded == state

    def test_last_project_save_and_get(self, temp_session_file):
        """Save and get last project path."""
        project_path = "/path/to/project/.spectrum"
        SessionState.set_last_project(project_path)

        retrieved = SessionState.get_last_project()
        assert retrieved == project_path

    def test_last_project_nonexistent(self, temp_session_file):
        """Getting nonexistent last project should return None."""
        result = SessionState.get_last_project()
        assert result is None

    def test_last_image_in_project(self, temp_session_file):
        """Save and get last image in project."""
        project_path = "/path/to/project/.spectrum"
        image_path = "/path/to/image.jpg"

        SessionState.set_last_image_in_project(project_path, image_path)
        retrieved = SessionState.get_last_image_in_project(project_path)

        assert retrieved == image_path

    def test_multiple_projects(self, temp_session_file):
        """Different projects should have separate last images."""
        project1 = "/path/to/project1/.spectrum"
        project2 = "/path/to/project2/.spectrum"
        image1 = "/path/to/image1.jpg"
        image2 = "/path/to/image2.jpg"

        SessionState.set_last_image_in_project(project1, image1)
        SessionState.set_last_image_in_project(project2, image2)

        assert SessionState.get_last_image_in_project(project1) == image1
        assert SessionState.get_last_image_in_project(project2) == image2

    def test_overwrite_last_image(self, temp_session_file):
        """Setting last image again should overwrite."""
        project_path = "/path/to/project/.spectrum"
        image1 = "/path/to/image1.jpg"
        image2 = "/path/to/image2.jpg"

        SessionState.set_last_image_in_project(project_path, image1)
        SessionState.set_last_image_in_project(project_path, image2)

        retrieved = SessionState.get_last_image_in_project(project_path)
        assert retrieved == image2

    def test_get_nonexistent_image_in_project(self, temp_session_file):
        """Getting nonexistent image in project should return None."""
        result = SessionState.get_last_image_in_project("/fake/project/.spectrum")
        assert result is None

    def test_last_image_global(self, temp_session_file):
        """Save and get the global last image path."""
        image_path = "/path/to/global-image.jpg"

        SessionState.set_last_image(image_path)

        assert SessionState.get_last_image() == image_path

    def test_last_folder_save_and_get(self, temp_session_file):
        """Save and get last folder path."""
        folder_path = "/path/to/photos"
        SessionState.set_last_folder(folder_path)

        retrieved = SessionState.get_last_folder()
        assert retrieved == folder_path

    def test_last_folder_nonexistent(self, temp_session_file):
        """Getting nonexistent last folder should return None."""
        result = SessionState.get_last_folder()
        assert result is None

    def test_overwrite_last_folder(self, temp_session_file):
        """Setting last folder again should overwrite."""
        folder1 = "/path/to/photos1"
        folder2 = "/path/to/photos2"

        SessionState.set_last_folder(folder1)
        SessionState.set_last_folder(folder2)

        retrieved = SessionState.get_last_folder()
        assert retrieved == folder2

    def test_workspace_context_round_trips_and_merges(self, temp_session_file):
        """Workspace context should persist without clobbering existing keys."""
        SessionState.set_workspace_context(
            mode="edit",
            filters={"pick_status": "picked", "min_rating": 3},
        )
        SessionState.set_workspace_context(filmstrip_scroll=42)

        context = SessionState.get_workspace_context()

        assert context["mode"] == "edit"
        assert context["filters"] == {"pick_status": "picked", "min_rating": 3}
        assert context["filmstrip_scroll"] == 42


class TestSessionCrossPlatform:
    """Cross-platform config directory tests."""

    def test_config_dir_macos_linux(self, temp_session_file):
        """Config dir should use ~/.spectrum on macOS/Linux."""
        with patch("platform.system", return_value="Darwin"):
            config_dir = SessionState._get_config_dir()
            assert config_dir == Path.home() / ".spectrum"

    def test_config_dir_linux(self, temp_session_file):
        """Config dir should use ~/.spectrum on Linux."""
        with patch("platform.system", return_value="Linux"):
            config_dir = SessionState._get_config_dir()
            assert config_dir == Path.home() / ".spectrum"

    def test_config_dir_windows(self, temp_session_file):
        """Config dir should use %APPDATA%\\.spectrum on Windows."""
        with patch("platform.system", return_value="Windows"):
            config_dir = SessionState._get_config_dir()
            expected = Path.home() / "AppData" / "Roaming" / ".spectrum"
            assert config_dir == expected

    def test_config_file_path_correct(self, temp_session_file):
        """Config file path should be config_dir/session.json."""
        config_file = SessionState._get_config_file()
        assert config_file.name == "session.json"
        # The file should exist in the temp directory via the fixture
        assert config_file == temp_session_file
