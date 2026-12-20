"""Persistent per-project and UI settings for the alarm XML tool."""

from __future__ import annotations

import base64
import json
import os
import tempfile
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

from PySide6.QtCore import QStandardPaths


PathLike = Union[str, os.PathLike]
_UNSET = object()


class ProjectSettings:
    """Store recent projects, per-project options, and main-window state."""

    VERSION = 1
    MAX_RECENT_PROJECTS = 10
    DEFAULT_FILENAME = "project_settings.json"
    PROJECT_FIELDS = (
        "alarm_h",
        "iodefine_h",
        "output",
        "output_is_auto",
        "axis_count",
        "ml_id_base",
        "merge",
        "prune_orphans",
        "no_backup",
    )

    def __init__(self, config_dir: Optional[PathLike] = None,
                 filename: str = DEFAULT_FILENAME) -> None:
        if config_dir is None:
            location = QStandardPaths.writableLocation(
                QStandardPaths.StandardLocation.AppConfigLocation)
            if not location:
                raise RuntimeError("无法确定应用配置目录")
            config_dir = location
        if not filename or Path(filename).name != filename:
            raise ValueError("filename 必须是不含目录的文件名")

        self._path = Path(config_dir).expanduser() / filename
        self._lock = threading.RLock()

    @property
    def path(self) -> Path:
        """Return the JSON configuration path."""
        return self._path

    @staticmethod
    def normalize_project_root(project_root: PathLike) -> str:
        """Return the stable lookup key used for a project root."""
        value = os.fspath(project_root).strip()
        if not value:
            raise ValueError("项目根目录不能为空")
        return os.path.normcase(os.path.normpath(os.path.abspath(
            os.path.expanduser(value))))

    @staticmethod
    def display_project_root(project_root: PathLike) -> str:
        """Return an absolute path while preserving user-visible casing."""
        value = os.fspath(project_root).strip()
        if not value:
            raise ValueError("项目根目录不能为空")
        return os.path.normpath(os.path.abspath(os.path.expanduser(value)))

    def get_recent_projects(self) -> List[str]:
        """Return recent project roots, newest first."""
        with self._lock:
            data = self._read()
            return list(data["recent_projects"])

    def add_recent_project(self, project_root: PathLike) -> None:
        """Move a project to the head of the recent-project list."""
        root = self.display_project_root(project_root)
        with self._lock:
            data = self._read()
            self._touch_recent(data, root)
            self._write(data)

    def save_project(self, project_root: PathLike, **settings: Any) -> None:
        """Update supported settings for a project and mark it as recent."""
        unknown = set(settings) - set(self.PROJECT_FIELDS)
        if unknown:
            names = ", ".join(sorted(unknown))
            raise ValueError(f"不支持的项目配置项: {names}")

        root = self.normalize_project_root(project_root)
        display_root = self.display_project_root(project_root)
        clean_settings = self._validate_project_settings(settings)
        with self._lock:
            data = self._read()
            project = data["projects"].get(
                root, {"project_root": display_root})
            project.update(clean_settings)
            project["project_root"] = display_root
            data["projects"][root] = project
            self._touch_recent(data, display_root)
            self._write(data)

    def get_project(self, project_root: PathLike) -> Optional[Dict[str, Any]]:
        """Return saved project settings without checking path existence."""
        root = self.normalize_project_root(project_root)
        with self._lock:
            project = self._read()["projects"].get(root)
            return dict(project) if isinstance(project, dict) else None

    def save_ui_state(
            self, *, window_geometry: Any = _UNSET,
            window_state: Any = _UNSET,
            advanced_panel_expanded: Any = _UNSET) -> None:
        """Persist Qt window bytes and the advanced-panel expanded state."""
        updates: Dict[str, Any] = {}
        if window_geometry is not _UNSET:
            updates["window_geometry"] = self._encode_bytes(window_geometry)
        if window_state is not _UNSET:
            updates["window_state"] = self._encode_bytes(window_state)
        if advanced_panel_expanded is not _UNSET:
            if not isinstance(advanced_panel_expanded, bool):
                raise TypeError("advanced_panel_expanded 必须是 bool")
            updates["advanced_panel_expanded"] = advanced_panel_expanded

        if not updates:
            return
        with self._lock:
            data = self._read()
            data["ui"].update(updates)
            self._write(data)

    def get_ui_state(self) -> Dict[str, Any]:
        """Return decoded UI state; malformed byte fields become ``None``."""
        with self._lock:
            ui = self._read()["ui"]
            return {
                "window_geometry": self._decode_bytes(
                    ui.get("window_geometry")),
                "window_state": self._decode_bytes(ui.get("window_state")),
                "advanced_panel_expanded": ui.get(
                    "advanced_panel_expanded", False)
                if isinstance(ui.get("advanced_panel_expanded", False), bool)
                else False,
            }

    @classmethod
    def _empty_data(cls) -> Dict[str, Any]:
        return {
            "version": cls.VERSION,
            "recent_projects": [],
            "projects": {},
            "ui": {},
        }

    def _read(self) -> Dict[str, Any]:
        try:
            with self._path.open("r", encoding="utf-8") as handle:
                raw = json.load(handle)
        except (OSError, UnicodeError, json.JSONDecodeError):
            return self._empty_data()

        if not isinstance(raw, dict):
            return self._empty_data()

        data = self._empty_data()
        projects = raw.get("projects")
        if isinstance(projects, dict):
            data["projects"] = {
                key: value for key, value in projects.items()
                if isinstance(key, str) and isinstance(value, dict)
            }

        recent = raw.get("recent_projects")
        if isinstance(recent, list):
            seen = set()
            for item in recent:
                if not isinstance(item, str) or not item:
                    continue
                key = os.path.normcase(os.path.normpath(item))
                if key in seen:
                    continue
                seen.add(key)
                data["recent_projects"].append(item)
                if len(data["recent_projects"]) >= self.MAX_RECENT_PROJECTS:
                    break

        ui = raw.get("ui")
        if isinstance(ui, dict):
            data["ui"] = dict(ui)
        return data

    def _write(self, data: Dict[str, Any]) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        temp_path: Optional[Path] = None
        try:
            with tempfile.NamedTemporaryFile(
                    mode="w", encoding="utf-8", newline="\n",
                    dir=self._path.parent, prefix=f".{self._path.name}.",
                    suffix=".tmp", delete=False) as handle:
                temp_path = Path(handle.name)
                json.dump(data, handle, ensure_ascii=False, indent=2)
                handle.write("\n")
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temp_path, self._path)
        finally:
            if temp_path is not None and temp_path.exists():
                try:
                    temp_path.unlink()
                except OSError:
                    pass

    def _touch_recent(self, data: Dict[str, Any], root: str) -> None:
        root_key = os.path.normcase(os.path.normpath(root))
        recent = [
            item for item in data["recent_projects"]
            if os.path.normcase(os.path.normpath(item)) != root_key
        ]
        data["recent_projects"] = [root] + recent[:self.MAX_RECENT_PROJECTS - 1]

    @classmethod
    def _validate_project_settings(cls, settings: Dict[str, Any]) -> Dict[str, Any]:
        result = dict(settings)
        for name in ("output_is_auto", "merge", "prune_orphans",
                     "no_backup"):
            if name in result and not isinstance(result[name], bool):
                raise TypeError(f"{name} 必须是 bool")
        for name in ("axis_count", "ml_id_base"):
            if name in result:
                value = result[name]
                if isinstance(value, bool) or not isinstance(value, int):
                    raise TypeError(f"{name} 必须是整数")
                if value < 0:
                    raise ValueError(f"{name} 不能小于 0")
        for name in ("alarm_h", "iodefine_h", "output"):
            if name in result and not isinstance(result[name], str):
                raise TypeError(f"{name} 必须是字符串")
        return result

    @staticmethod
    def _encode_bytes(value: Any) -> Optional[str]:
        if value is None:
            return None
        try:
            raw = bytes(value)
        except (TypeError, ValueError) as exc:
            raise TypeError("窗口状态必须是 bytes、QByteArray 或 None") from exc
        return base64.b64encode(raw).decode("ascii")

    @staticmethod
    def _decode_bytes(value: Any) -> Optional[bytes]:
        if value is None:
            return None
        if not isinstance(value, str):
            return None
        try:
            return base64.b64decode(value.encode("ascii"), validate=True)
        except (ValueError, UnicodeError):
            return None
