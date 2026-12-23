"""Регрессионные проверки поиска, сортировки, альбомов и целостности архива."""

from pathlib import Path

import pytest
from PIL import Image

from photoarchiver.storage import ArchiveStore

DEFAULT_ALBUM = "Без альбома"


def make_photo(path: Path, color: str = "red") -> Path:
    Image.new("RGB", (25, 16), color).save(path)
    return path


def make_archive(tmp_path: Path) -> ArchiveStore:
    return ArchiveStore(tmp_path / "archive")


def test_search_by_substring_case_insensitive(tmp_path: Path) -> None:
    store = make_archive(tmp_path)
    store.import_files([make_photo(tmp_path / "Beach.png"), make_photo(tmp_path / "city.png", "blue")])
    assert [p.original_name for p in store.list_photos("beach")] == ["Beach.png"]


def test_literal_wildcards_in_search(tmp_path: Path) -> None:
    store = make_archive(tmp_path)
    store.import_files([make_photo(tmp_path / "100% sun.png"), make_photo(tmp_path / "100_ sea.png", "blue")])
    assert len(store.list_photos("%")) == 1
    assert len(store.list_photos("_")) == 1


def test_sort_ascending_and_descending(tmp_path: Path) -> None:
    store = make_archive(tmp_path)
    store.import_files([make_photo(tmp_path / "z.png"), make_photo(tmp_path / "a.png", "blue")])
    assert [p.original_name for p in store.list_photos(sort="name")] == ["a.png", "z.png"]
    assert [p.original_name for p in store.list_photos(sort="name_desc")] == ["z.png", "a.png"]
    with pytest.raises(ValueError):
        store.list_photos(sort="DROP TABLE photos")


def test_assign_and_filter_album(tmp_path: Path) -> None:
    store = make_archive(tmp_path)
    store.import_files([make_photo(tmp_path / "flower.png"), make_photo(tmp_path / "lake.png", "blue")])
    photo = store.list_photos()[0]
    store.set_album(photo.id, "Природа")
    assert "Природа" in store.albums()
    assert len(store.list_photos(album="Природа")) == 1
    assert len(store.list_photos(album=DEFAULT_ALBUM)) == 1
    store.set_album(photo.id, " ")
    assert store.get_photo(photo.id).album == DEFAULT_ALBUM


def test_album_name_validation(tmp_path: Path) -> None:
    store = make_archive(tmp_path)
    store.import_files([make_photo(tmp_path / "a.png")])
    with pytest.raises(ValueError):
        store.set_album(store.list_photos()[0].id, "x" * 81)
    with pytest.raises(LookupError):
        store.set_album(999, "Альбом")


def test_export_does_not_modify_original(tmp_path: Path) -> None:
    original = make_photo(tmp_path / "original.png")
    before = original.read_bytes()
    store = make_archive(tmp_path)
    store.import_files([original])
    destination = tmp_path / "export.png"
    result = store.export_photo(store.list_photos()[0].id, destination)
    assert result.read_bytes() == before
    assert original.read_bytes() == before
    with pytest.raises(FileExistsError):
        store.export_photo(store.list_photos()[0].id, destination)


def test_delete_removes_only_archive_copy(tmp_path: Path) -> None:
    original = make_photo(tmp_path / "original.png")
    store = make_archive(tmp_path)
    store.import_files([original])
    photo = store.list_photos()[0]
    copy = store.photo_path(photo)
    store.delete_photo(photo.id)
    assert not copy.exists()
    assert original.exists()
    assert store.list_photos() == []
    with pytest.raises(LookupError):
        store.delete_photo(photo.id)


def test_persists_album_between_runs(tmp_path: Path) -> None:
    root = tmp_path / "archive"
    store = ArchiveStore(root)
    store.import_files([make_photo(tmp_path / "test.png")])
    store.set_album(store.list_photos()[0].id, "Семья")
    restarted = ArchiveStore(root)
    assert restarted.list_photos()[0].album == "Семья"


def test_empty_import_and_search(tmp_path: Path) -> None:
    store = make_archive(tmp_path)
    assert store.import_files([]).added == 0
    assert store.list_photos(query="not found") == []


def test_unicode_search_is_case_insensitive(tmp_path: Path) -> None:
    store = make_archive(tmp_path)
    store.import_files([
        make_photo(tmp_path / "Отпуск.png"),
        make_photo(tmp_path / "СЕМЬЯ.png", "blue"),
    ])
    assert [p.original_name for p in store.list_photos("ОТПУСК")] == ["Отпуск.png"]
    assert [p.original_name for p in store.list_photos("семья")] == ["СЕМЬЯ.png"]


def test_unicode_sort_by_name(tmp_path: Path) -> None:
    store = make_archive(tmp_path)
    store.import_files([
        make_photo(tmp_path / "Яблоко.png"),
        make_photo(tmp_path / "Архив.png", "blue"),
        make_photo(tmp_path / "фото.png", "green"),
    ])
    assert [p.original_name for p in store.list_photos(sort="name")] == [
        "Архив.png", "фото.png", "Яблоко.png"
    ]


def test_reserved_album_filter_name_is_rejected(tmp_path: Path) -> None:
    store = make_archive(tmp_path)
    store.import_files([make_photo(tmp_path / "album.png")])
    with pytest.raises(ValueError):
        store.set_album(store.list_photos()[0].id, "ВСЕ АЛЬБОМЫ")


def test_import_does_not_save_modified_copy(tmp_path: Path, monkeypatch) -> None:
    from photoarchiver import storage as storage_module

    store = make_archive(tmp_path)
    original = make_photo(tmp_path / "Снимок.png")
    real_copy2 = storage_module.shutil.copy2

    def corrupt_copy(source, destination):
        result = real_copy2(source, destination)
        Path(destination).write_bytes(b"corrupt data")
        return result

    monkeypatch.setattr(storage_module.shutil, "copy2", corrupt_copy)
    summary = store.import_files([original])
    assert summary.added == 0
    assert len(summary.errors) == 1
    assert store.list_photos() == []
    assert list(store.images_dir.iterdir()) == []
    assert original.is_file()


def test_sort_by_import_time_not_id(tmp_path: Path) -> None:
    store = make_archive(tmp_path)
    store.import_files([
        make_photo(tmp_path / "first.png"),
        make_photo(tmp_path / "second.png", "blue"),
        make_photo(tmp_path / "third.png", "green"),
    ])
    # Задаём время, не совпадающее с порядком идентификаторов.
    # У второй и третьей фотографий один момент времени в разных поясах.
    with store._connect() as connection:
        connection.executemany(
            "UPDATE photos SET added_at = ? WHERE original_name = ?",
            [
                ("2026-12-03T14:00:00+03:00", "first.png"),
                ("2026-12-03T13:00:00+00:00", "second.png"),
                ("2026-12-03T16:00:00+03:00", "third.png"),
            ],
        )

    assert [p.original_name for p in store.list_photos(sort="newest")] == [
        "third.png", "second.png", "first.png"
    ]
    assert [p.original_name for p in store.list_photos(sort="oldest")] == [
        "first.png", "second.png", "third.png"
    ]
    # После изменения времени второй записи порядок должен отличаться от ID.
    with store._connect() as connection:
        connection.execute(
            "UPDATE photos SET added_at = ? WHERE original_name = ?",
            ("2026-12-03T17:00:00+03:00", "second.png"),
        )

    assert [p.original_name for p in store.list_photos(sort="newest")] == [
        "second.png", "third.png", "first.png"
    ]
    assert [p.original_name for p in store.list_photos(sort="oldest")] == [
        "first.png", "third.png", "second.png"
    ]


def test_missing_album_is_rejected(tmp_path: Path) -> None:
    store = make_archive(tmp_path)
    store.import_files([make_photo(tmp_path / "a.png")])
    photo = store.list_photos()[0]
    store.set_album(photo.id, "Семья")

    with pytest.raises(LookupError, match="Альбом не найден"):
        store.list_photos(album="Несуществующий альбом")

    assert store.list_photos(album="Семья") == [store.get_photo(photo.id)]
    assert store.albums() == [DEFAULT_ALBUM, "Семья"]
