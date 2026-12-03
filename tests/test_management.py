"""Проверки сохранения копии и удаления фотографии из архива."""

from pathlib import Path

import pytest
from PIL import Image

from photoarchiver.storage import ArchiveStore


def make_archive(tmp_path: Path):
    original = tmp_path / "Снимок.png"
    Image.new("RGB", (40, 30), "teal").save(original)
    store = ArchiveStore(tmp_path / "archive")
    assert store.import_files([original]).added == 1
    return store, original, store.list_photos()[0]


def test_export_creates_copy_and_preserves_original(tmp_path: Path):
    store, original, photo = make_archive(tmp_path)
    destination = tmp_path / "Копия.png"
    exported = store.export_photo(photo.id, destination)
    assert exported == destination
    assert destination.read_bytes() == original.read_bytes()
    assert original.exists()
    assert store.photo_path(photo).exists()


def test_export_does_not_replace_existing_file(tmp_path: Path):
    store, _, photo = make_archive(tmp_path)
    destination = tmp_path / "Копия.png"
    destination.write_text("existing", encoding="utf-8")
    with pytest.raises(FileExistsError):
        store.export_photo(photo.id, destination)
    assert destination.read_text(encoding="utf-8") == "existing"


def test_export_to_directory_uses_original_name(tmp_path: Path):
    store, original, photo = make_archive(tmp_path)
    destination_dir = tmp_path / "output"
    destination_dir.mkdir()
    result = store.export_photo(photo.id, destination_dir)
    assert result.name == original.name
    assert result.read_bytes() == original.read_bytes()


def test_delete_removes_archive_copy_but_keeps_original(tmp_path: Path):
    store, original, photo = make_archive(tmp_path)
    archive_copy = store.photo_path(photo)
    store.delete_photo(photo.id)
    assert original.exists()
    assert not archive_copy.exists()
    assert store.list_photos() == []
    with pytest.raises(LookupError):
        store.delete_photo(photo.id)
