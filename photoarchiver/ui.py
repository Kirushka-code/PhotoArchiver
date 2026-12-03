"""Минималистичный интерфейс первого этапа разработки."""

from __future__ import annotations

import os
import subprocess
import sys
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from photoarchiver.storage import ArchiveStore, Photo


class PhotoArchiverApp(tk.Tk):
    def __init__(self, store: ArchiveStore):
        super().__init__()
        self.store = store
        self._photos: dict[str, Photo] = {}
        self.title("Фото-архиватор")
        self.geometry("920x570")
        self.minsize(680, 430)
        self.configure(background="#f5f6f8")
        self._create_widgets()
        self._refresh()

    def _create_widgets(self) -> None:
        style = ttk.Style(self)
        if "clam" in style.theme_names():
            style.theme_use("clam")
        style.configure("Photos.Treeview", font=("Segoe UI", 10), rowheight=32)
        style.configure("Photos.Treeview.Heading", font=("Segoe UI", 10, "bold"))

        header = tk.Frame(self, bg="#f5f6f8")
        header.pack(fill="x", padx=24, pady=(22, 16))
        tk.Label(
            header, text="Мой фотоархив", bg="#f5f6f8", fg="#253046",
            font=("Segoe UI", 20, "bold")
        ).pack(side="left")
        ttk.Button(header, text="+ Добавить фотографии", command=self._import).pack(side="right", pady=5)

        container = tk.Frame(self, bg="white", highlightbackground="#dfe3eb", highlightthickness=1)
        container.pack(fill="both", expand=True, padx=24, pady=(0, 12))
        tk.Label(
            container, text="Фотографии в архиве", bg="white", fg="#253046",
            font=("Segoe UI", 12, "bold")
        ).pack(anchor="w", padx=18, pady=(18, 12))

        list_frame = tk.Frame(container, bg="white")
        list_frame.pack(fill="both", expand=True, padx=18, pady=(0, 14))
        self.tree = ttk.Treeview(
            list_frame,
            columns=("name", "album", "size", "added"),
            show="headings", selectmode="browse", style="Photos.Treeview"
        )
        for key, title, width in (
            ("name", "Название", 350),
            ("album", "Альбом", 140),
            ("size", "Размер", 90),
            ("added", "Добавлено", 145),
        ):
            self.tree.heading(key, text=title)
            self.tree.column(key, width=width, minwidth=70, stretch=key == "name")
        scroll = ttk.Scrollbar(list_frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        self.tree.bind("<Double-1>", self._open_selected)

        self.status = tk.StringVar(value="")
        tk.Label(
            self, textvariable=self.status, anchor="w", bg="#f5f6f8",
            fg="#546176", font=("Segoe UI", 9)
        ).pack(fill="x", padx=26, pady=(0, 14))

    def _refresh(self) -> None:
        for item in self.tree.get_children():
            self.tree.delete(item)
        self._photos.clear()
        for photo in self.store.list_photos():
            item = self.tree.insert(
                "", "end", values=(
                    photo.original_name,
                    photo.album,
                    f"{photo.size_bytes / 1024:.1f} КБ",
                    photo.added_at[:16].replace("T", " "),
                )
            )
            self._photos[item] = photo
        count = len(self._photos)
        self.status.set(f"В архиве фотографий: {count}. Дважды щёлкните строку, чтобы открыть файл.")

    def _import(self) -> None:
        file_paths = filedialog.askopenfilenames(
            parent=self, title="Выберите фотографии",
            filetypes=[
                ("Изображения", "*.jpg *.jpeg *.png *.bmp *.gif *.webp *.tif *.tiff"),
                ("Все файлы", "*.*"),
            ],
        )
        if not file_paths:
            return
        summary = self.store.import_files(file_paths)
        self._refresh()
        message = f"Добавлено: {summary.added}. Пропущено дубликатов: {summary.skipped}."
        if summary.errors:
            message += "\nНе удалось обработать:\n" + "\n".join(summary.errors[:6])
            if len(summary.errors) > 6:
                message += f"\nИ ещё: {len(summary.errors) - 6}."
            messagebox.showwarning("Результат импорта", message, parent=self)
        else:
            messagebox.showinfo("Результат импорта", message, parent=self)

    def _open_selected(self, _event: tk.Event) -> None:
        selected = self.tree.selection()
        if not selected:
            return
        photo = self._photos[selected[0]]
        target = self.store.photo_path(photo)
        if not target.is_file():
            messagebox.showerror("Ошибка", "Файл фотографии отсутствует в архиве.", parent=self)
            return
        try:
            if sys.platform == "win32":
                os.startfile(str(target))  # type: ignore[attr-defined]
            elif sys.platform == "darwin":
                subprocess.Popen(["open", str(target)])
            else:
                subprocess.Popen(["xdg-open", str(target)])
        except OSError as exc:
            messagebox.showerror("Ошибка", f"Не удалось открыть фотографию: {exc}", parent=self)
