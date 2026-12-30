"""Local-filesystem storage adapter — **test-only** (ENV-034/ADR-018). A production
deployment with STORAGE_BACKEND=local is rejected at startup by Settings (ENV-036)."""

import shutil
from pathlib import Path
from typing import BinaryIO

from app.storage.base import StorageError

# SEC-028: files carry no execute permission; the application user cannot execute them.
_FILE_MODE = 0o640
_DIR_MODE = 0o750


class LocalStorage:
    def __init__(self, root: str) -> None:
        self._root = Path(root)

    def _path(self, key: str) -> Path:
        path = (self._root / key).resolve()
        if self._root.resolve() not in path.parents and path != self._root.resolve():
            raise StorageError(f"key resolves outside storage root: {key!r}")
        return path

    def put(self, key: str, stream: BinaryIO) -> None:
        path = self._path(key)
        try:
            path.parent.mkdir(parents=True, exist_ok=True, mode=_DIR_MODE)
            with path.open("wb") as dest:
                shutil.copyfileobj(stream, dest)
            path.chmod(_FILE_MODE)
        except OSError as exc:
            raise StorageError(str(exc)) from exc

    def get(self, key: str) -> BinaryIO:
        try:
            return self._path(key).open("rb")
        except OSError as exc:
            raise StorageError(str(exc)) from exc

    def delete(self, key: str) -> None:
        try:
            self._path(key).unlink(missing_ok=True)
        except OSError as exc:
            raise StorageError(str(exc)) from exc

    def exists(self, key: str) -> bool:
        return self._path(key).is_file()
