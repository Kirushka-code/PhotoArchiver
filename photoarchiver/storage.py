"""Импорт фотографий и учёт файлов в локальной базе SQLite."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
import hashlib
from pathlib import Path
import shutil
import sqlite3
from typing import Iterable
from uuid import uuid4

from PIL import Image, UnidentifiedImageError


SUPPORTED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp", ".gif", ".webp", ".tif", ".tiff"}


@dataclass(frozen=True)
class Photo:
    id: int
    original_name: str
    stored_name: str
    size_bytes: int
    added_at: str
    album: str


@dataclass
class ImportSummary:
    added: int = 0
    skipped: int = 0
    errors: list[str] = field(default_factory=list)


class ArchiveStore:
    """Хранит копии фотографий и информацию о них отдельно от оригиналов."""

    def __init__(self, root: Path | None = None):
        self.root = Path(root) if root is not None else Path.home() / ".photoarchiver"
        self.images_dir = self.root / "images"
        self.db_path = self.root / "archive.sqlite3"
        self.images_dir.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.db_path)
        connection.row_factory = sqlite3.Row
        connection.create_function("unicode_casefold", 1, lambda value: value.casefold(), deterministic=True)
        connection.create_collation("UNICODE_NOCASE", lambda a, b: (a.casefold() > b.casefold()) - (a.casefold() < b.casefold()))
        return connection

    def _initialize(self) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS photos (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    original_name TEXT NOT NULL,
                    stored_name TEXT NOT NULL UNIQUE,
                    sha256 TEXT NOT NULL UNIQUE,
                    size_bytes INTEGER NOT NULL,
                    added_at TEXT NOT NULL,
                    album TEXT NOT NULL DEFAULT 'Без альбома'
                )
                """
            )

    @staticmethod
    def _digest_file(path: Path) -> str:
        digest = hashlib.sha256()
        with path.open("rb") as source:
            for block in iter(lambda: source.read(1024 * 1024), b""):
                digest.update(block)
        return digest.hexdigest()

    def import_files(self, paths: Iterable[str | Path]) -> ImportSummary:
        """Копирует корректные изображения в архив, исключая точные дубликаты."""
        result = ImportSummary()
        for path_like in paths:
            path = Path(path_like)
            if not path.is_file():
                result.errors.append(f"{path.name}: файл не найден")
                continue
            if path.suffix.lower() not in SUPPORTED_EXTENSIONS:
                result.errors.append(f"{path.name}: неподдерживаемый формат")
                continue

            try:
                with Image.open(path) as image:
                    image.verify()
                digest = self._digest_file(path)
                with self._connect() as connection:
                    if connection.execute(
                        "SELECT 1 FROM photos WHERE sha256 = ?", (digest,)
                    ).fetchone():
                        result.skipped += 1
                        continue

                    stored_name = f"{uuid4().hex}{path.suffix.lower()}"
                    target = self.images_dir / stored_name
                    temp_target = self.images_dir / f".{stored_name}.part"
                    try:
                        shutil.copy2(path, temp_target)
                        if self._digest_file(temp_target) != digest:
                            raise ValueError("файл изменился во время импорта")
                        temp_target.replace(target)
                        connection.execute(
                            """INSERT INTO photos
                               (original_name, stored_name, sha256, size_bytes, added_at)
                               VALUES (?, ?, ?, ?, ?)""",
                            (
                                path.name,
                                stored_name,
                                digest,
                                path.stat().st_size,
                                datetime.now().astimezone().isoformat(timespec="seconds"),
                            ),
                        )
                    except Exception:
                        temp_target.unlink(missing_ok=True)
                        target.unlink(missing_ok=True)
                        raise
                    result.added += 1
            except (OSError, ValueError, UnidentifiedImageError, sqlite3.Error) as exc:
                result.errors.append(f"{path.name}: {exc}")
        return result

    def list_photos(self, query: str = "", album: str | None = None, sort: str = "newest") -> list[Photo]:
        orders = {"newest": "julianday(added_at) DESC, id DESC",
                  "oldest": "julianday(added_at) ASC, id ASC",
                  "name": "original_name COLLATE UNICODE_NOCASE ASC, id DESC",
                  "name_desc": "original_name COLLATE UNICODE_NOCASE DESC, id DESC"}
        if sort not in orders:
            raise ValueError("Неизвестный порядок сортировки")
        clauses, params = [], []
        if query.strip():
            clauses.append("instr(unicode_casefold(original_name), unicode_casefold(?)) > 0")
            params.append(query.strip())
        if album and album != "Все альбомы":
            if album not in self.albums():
                raise LookupError("Альбом не найден")
            clauses.append("album = ?")
            params.append(album)
        where = " WHERE " + " AND ".join(clauses) if clauses else ""
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT id, original_name, stored_name, size_bytes, added_at, album FROM photos"
                + where + " ORDER BY " + orders[sort], params).fetchall()
        return [Photo(**dict(row)) for row in rows]

    def albums(self) -> list[str]:
        with self._connect() as connection:
            rows = connection.execute("SELECT DISTINCT album FROM photos ORDER BY album COLLATE UNICODE_NOCASE").fetchall()
        return ["Без альбома"] + [row[0] for row in rows if row[0] != "Без альбома"]

    def set_album(self, photo_id: int, album: str) -> None:
        album = album.strip() or "Без альбома"
        if len(album) > 80 or album.casefold() == "все альбомы":
            raise ValueError("Недопустимое название альбома")
        with self._connect() as connection:
            if not connection.execute("UPDATE photos SET album = ? WHERE id = ?", (album, photo_id)).rowcount:
                raise LookupError("Фотография не найдена")

    def photo_path(self, photo: Photo) -> Path:
        """Возвращает путь к копии, хранимой в архиве."""
        return self.images_dir / photo.stored_name

    def get_photo(self, photo_id: int) -> Photo:
        """Возвращает запись о выбранной фотографии или сообщает об ошибке."""
        with self._connect() as connection:
            row = connection.execute(
                """SELECT id, original_name, stored_name, size_bytes, added_at, album
                   FROM photos WHERE id = ?""",
                (photo_id,),
            ).fetchone()
        if row is None:
            raise LookupError("Фотография не найдена")
        return Photo(**dict(row))

    def export_photo(self, photo_id: int, destination: str | Path) -> Path:
        """Сохраняет отдельную копию, не заменяя существующие файлы."""
        photo = self.get_photo(photo_id)
        source = self.photo_path(photo)
        if not source.is_file():
            raise FileNotFoundError("Файл фотографии отсутствует в архиве")
        target = Path(destination)
        if target.is_dir():
            target = target / photo.original_name
        if target.exists():
            raise FileExistsError("Файл с таким именем уже существует")
        if source.resolve() == target.resolve():
            raise ValueError("Нельзя копировать фотографию на саму себя")
        shutil.copy2(source, target)
        return target

    def delete_photo(self, photo_id: int) -> None:
        """Удаляет архивную копию и её запись, не трогая исходную фотографию."""
        photo = self.get_photo(photo_id)
        target = self.photo_path(photo)
        target.unlink(missing_ok=True)
        with self._connect() as connection:
            connection.execute("DELETE FROM photos WHERE id = ?", (photo_id,))
