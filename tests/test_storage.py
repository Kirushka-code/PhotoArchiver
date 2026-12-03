"""Проверки первого этапа: локальное хранение и импорт фотографий."""

from pathlib import Path

from PIL import Image

from photoarchiver.storage import ArchiveStore


def make_photo(path: Path, color: str = "#d65b42") -> Path:
    Image.new("RGB", (12, 8), color=color).save(path)
    return path


def test_new_archive_is_empty(tmp_path: Path) -> None:
    store = ArchiveStore(tmp_path / "archive")
    assert store.list_photos() == []
    assert store.db_path.exists()
    assert store.images_dir.is_dir()


def test_import_copies_image_without_changing_original(tmp_path: Path) -> None:
    original = make_photo(tmp_path / "отпуск.png")
    before = original.read_bytes()
    store = ArchiveStore(tmp_path / "archive")

    result = store.import_files([original])

    assert result.added == 1
    assert result.skipped == 0
    assert result.errors == []
    records = store.list_photos()
    assert len(records) == 1
    assert records[0].original_name == "отпуск.png"
    assert records[0].album == "Без альбома"
    assert store.photo_path(records[0]).read_bytes() == before
    assert original.read_bytes() == before


def test_repeated_import_skips_identical_files(tmp_path: Path) -> None:
    original = make_photo(tmp_path / "photo.png")
    copy = tmp_path / "duplicate.png"
    copy.write_bytes(original.read_bytes())
    store = ArchiveStore(tmp_path / "archive")

    result = store.import_files([original, copy])

    assert (result.added, result.skipped, result.errors) == (1, 1, [])
    assert len(store.list_photos()) == 1


def test_invalid_and_missing_files_are_reported(tmp_path: Path) -> None:
    fake = tmp_path / "fake.png"
    fake.write_text("not an image", encoding="utf-8")
    unknown = tmp_path / "notes.txt"
    unknown.write_text("text", encoding="utf-8")
    store = ArchiveStore(tmp_path / "archive")

    result = store.import_files([fake, unknown, tmp_path / "missing.png"])

    assert result.added == 0
    assert len(result.errors) == 3
    assert store.list_photos() == []


def test_archive_persists_between_instances(tmp_path: Path) -> None:
    root = tmp_path / "archive"
    original = make_photo(tmp_path / "image.png")
    first = ArchiveStore(root)
    assert first.import_files([original]).added == 1

    second = ArchiveStore(root)
    assert len(second.list_photos()) == 1
    assert second.photo_path(second.list_photos()[0]).exists()
