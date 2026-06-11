"""Session state management — remembers last opened project and image."""

import json
import platform
from pathlib import Path
from typing import Optional


class SessionState:
    """Simple session storage for app state."""

    @classmethod
    def _get_config_dir(cls) -> Path:
        r"""
        Get platform-specific config directory.
        
        - macOS/Linux: ~/.spectrum/
        - Windows: %APPDATA%\.spectrum\
        """
        if platform.system() == "Windows":
            # Use APPDATA on Windows
            app_data = Path.home() / "AppData" / "Roaming"
            return app_data / ".spectrum"
        else:
            # Use home directory on macOS/Linux
            return Path.home() / ".spectrum"

    @classmethod
    def _get_config_file(cls) -> Path:
        """Get full path to session.json config file."""
        return cls._get_config_dir() / "session.json"

    @classmethod
    def load(cls) -> dict:
        """Load session state from disk."""
        config_file = cls._get_config_file()
        if not config_file.exists():
            return {}

        try:
            with open(config_file, "r") as f:
                return json.load(f)
        except Exception:
            return {}

    @classmethod
    def save(cls, state: dict) -> None:
        """Save session state to disk."""
        config_file = cls._get_config_file()
        config_file.parent.mkdir(parents=True, exist_ok=True)

        try:
            with open(config_file, "w") as f:
                json.dump(state, f, indent=2)
        except Exception:
            pass  # Silent fail on write errors

    @classmethod
    def get_last_project(cls) -> Optional[str]:
        """Get path to last opened project."""
        state = cls.load()
        return state.get("last_project_path")

    @classmethod
    def set_last_project(cls, project_path: str) -> None:
        """Save last project path."""
        state = cls.load()
        state["last_project_path"] = project_path
        cls.save(state)

    @classmethod
    def get_last_image_in_project(cls, project_path: str) -> Optional[str]:
        """Get last opened image in a project."""
        state = cls.load()
        projects = state.get("projects", {})
        return projects.get(project_path, {}).get("last_image_path")

    @classmethod
    def set_last_image_in_project(cls, project_path: str, image_path: str) -> None:
        """Save last image path for a project."""
        state = cls.load()
        if "projects" not in state:
            state["projects"] = {}
        if project_path not in state["projects"]:
            state["projects"][project_path] = {}
        state["projects"][project_path]["last_image_path"] = image_path
        cls.save(state)

    @classmethod
    def get_last_image(cls) -> Optional[str]:
        """Get last opened image in the global library."""
        state = cls.load()
        return state.get("last_image_path")

    @classmethod
    def set_last_image(cls, image_path: str) -> None:
        """Save last opened image in the global library."""
        state = cls.load()
        state["last_image_path"] = image_path
        cls.save(state)

    @classmethod
    def get_last_folder(cls) -> Optional[str]:
        """Get last browsed folder path."""
        state = cls.load()
        return state.get("last_folder_path")

    @classmethod
    def set_last_folder(cls, folder_path: str) -> None:
        """Save last browsed folder path."""
        state = cls.load()
        state["last_folder_path"] = folder_path
        cls.save(state)

    @classmethod
    def get_workspace_context(cls) -> dict:
        """Get last UI workflow context."""
        state = cls.load()
        context = state.get("workspace_context", {})
        return context if isinstance(context, dict) else {}

    @classmethod
    def set_workspace_context(cls, **updates: object) -> None:
        """Merge UI workflow context into the session state."""
        state = cls.load()
        context = state.get("workspace_context", {})
        if not isinstance(context, dict):
            context = {}
        context.update({key: value for key, value in updates.items() if value is not None})
        state["workspace_context"] = context
        cls.save(state)
