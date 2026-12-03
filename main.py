"""Точка входа настольного приложения «Фото-архиватор»."""

from photoarchiver.storage import ArchiveStore
from photoarchiver.ui import PhotoArchiverApp


def main() -> None:
    store = ArchiveStore()
    app = PhotoArchiverApp(store)
    app.mainloop()


if __name__ == "__main__":
    main()
