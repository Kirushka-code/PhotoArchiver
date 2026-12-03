"""Галерея фотографий с миниатюрами и встроенным просмотром."""
from __future__ import annotations
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk
from PIL import Image, ImageOps, ImageTk
from photoarchiver.storage import ArchiveStore, Photo, SUPPORTED_EXTENSIONS


class PhotoArchiverApp(tk.Tk):
    def __init__(self, store: ArchiveStore):
        super().__init__()
        self.store = store
        self.title("Фото-архиватор")
        self.geometry("920x570")
        self.minsize(680, 430)
        self._thumbs = []
        self._photos = []
        header = ttk.Frame(self, padding=16)
        header.pack(fill="x")
        ttk.Label(header, text="Мой фотоархив", font=("Segoe UI", 20, "bold")).pack(side="left")
        ttk.Button(header, text="Добавить фотографии", command=self._import).pack(side="right")
        filters = ttk.Frame(self, padding=(12, 0))
        filters.pack(fill="x")
        self.search = tk.StringVar()
        self.album = tk.StringVar(value="Все альбомы")
        self.sort = tk.StringVar(value="Сначала новые")
        ttk.Label(filters, text="Поиск:").pack(side="left")
        ttk.Entry(filters, textvariable=self.search).pack(side="left", fill="x", expand=True, padx=8)
        self.album_box = ttk.Combobox(filters, textvariable=self.album, state="readonly", width=18)
        self.album_box.pack(side="left", padx=4)
        sort_box = ttk.Combobox(filters, textvariable=self.sort, state="readonly", width=20,
                               values=["Сначала новые", "Сначала старые", "По названию А–Я", "По названию Я–А"])
        sort_box.pack(side="left")
        self.album_box.bind("<<ComboboxSelected>>", lambda e: self._refresh())
        sort_box.bind("<<ComboboxSelected>>", lambda e: self._refresh())
        self.search.trace_add("write", lambda *_: self._refresh())
        body = ttk.Frame(self, padding=12)
        body.pack(fill="both", expand=True)
        self.canvas = tk.Canvas(body, bg="white", highlightthickness=0)
        scroll = ttk.Scrollbar(body, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.grid_frame = tk.Frame(self.canvas, bg="white")
        self.window = self.canvas.create_window((0, 0), window=self.grid_frame, anchor="nw")
        self.grid_frame.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", self._resize)
        self.status = tk.StringVar()
        ttk.Label(self, textvariable=self.status, padding=12).pack(anchor="w")
        self._columns = 0
        self._refresh()

    def _resize(self, event):
        self.canvas.itemconfigure(self.window, width=event.width)
        columns = max(1, event.width // 180)
        if columns != self._columns:
            self._columns = columns
            self._render()

    def _refresh(self):
        options = ["Все альбомы", *self.store.albums()]
        self.album_box.configure(values=options)
        if self.album.get() not in options:
            self.album.set("Все альбомы")
        order = {"Сначала новые": "newest", "Сначала старые": "oldest",
                 "По названию А–Я": "name", "По названию Я–А": "name_desc"}[self.sort.get()]
        self._photos = self.store.list_photos(self.search.get(), self.album.get(), order)
        self.status.set(f"Фотографий: {len(self._photos)}. Нажмите на снимок для просмотра.")
        self._render()

    def _render(self):
        for child in self.grid_frame.winfo_children():
            child.destroy()
        self._thumbs.clear()
        columns = max(1, self._columns)
        if not self._photos:
            ttk.Label(self.grid_frame, text="Нет фотографий. Добавьте снимки или измените фильтр.").grid(padx=20, pady=20)
        for i, photo in enumerate(self._photos):
            try:
                with Image.open(self.store.photo_path(photo)) as source:
                    image = ImageOps.exif_transpose(source).convert("RGB")
                    image.thumbnail((150, 120), Image.Resampling.LANCZOS)
            except (OSError, ValueError, Image.DecompressionBombError):
                image = Image.new("RGB", (150, 120), "#edf1f7")
            thumb = ImageTk.PhotoImage(image, master=self)
            self._thumbs.append(thumb)
            card = ttk.Button(self.grid_frame, image=thumb, compound="top",
                              text=photo.original_name[:22], command=lambda p=photo: self._preview(p))
            card.grid(row=i // columns, column=i % columns, padx=8, pady=8)

    def _import(self):
        paths = filedialog.askopenfilenames(parent=self, title="Выберите фотографии",
            filetypes=[("Изображения", " ".join("*" + ext for ext in sorted(SUPPORTED_EXTENSIONS))), ("Все файлы", "*.*")])
        if not paths:
            return
        summary = self.store.import_files(paths)
        self._refresh()
        message = f"Добавлено: {summary.added}. Дубликатов: {summary.skipped}."
        if summary.errors:
            messagebox.showwarning("Импорт", message + "\n" + "\n".join(summary.errors[:6]), parent=self)
        else:
            messagebox.showinfo("Импорт", message, parent=self)

    def _preview(self, photo: Photo):
        try:
            with Image.open(self.store.photo_path(photo)) as source:
                image = ImageOps.exif_transpose(source).convert("RGB")
        except (OSError, ValueError, Image.DecompressionBombError):
            messagebox.showerror("Ошибка", "Не удалось прочитать фотографию.", parent=self)
            return
        window = tk.Toplevel(self)
        window.title(photo.original_name)
        window.geometry("850x650")
        ttk.Label(window, text=f"{photo.original_name} — {image.width} × {image.height} пикс.").pack(pady=12)
        def move_album():
            name = simpledialog.askstring("Альбом", "Название альбома (пустое — без альбома):",
                                          initialvalue=photo.album, parent=window)
            if name is None:
                return
            try:
                self.store.set_album(photo.id, name)
            except (ValueError, LookupError) as exc:
                messagebox.showerror("Ошибка", str(exc), parent=window)
                return
            window.destroy()
            self._refresh()

        def save_copy():
            destination = filedialog.asksaveasfilename(
                parent=window, title="Сохранить копию фотографии",
                initialfile=photo.original_name
            )
            if not destination:
                return
            try:
                self.store.export_photo(photo.id, destination)
                messagebox.showinfo("Готово", "Копия фотографии сохранена.", parent=window)
            except (OSError, ValueError, LookupError) as exc:
                messagebox.showerror("Ошибка сохранения", str(exc), parent=window)

        def remove_from_archive():
            if not messagebox.askyesno(
                "Удаление фотографии",
                "Удалить фотографию из архива?\\nОригинал на компьютере сохранится.",
                parent=window,
            ):
                return
            try:
                self.store.delete_photo(photo.id)
            except (OSError, LookupError) as exc:
                messagebox.showerror("Ошибка удаления", str(exc), parent=window)
                return
            window.destroy()
            self._refresh()

        actions = ttk.Frame(window)
        actions.pack(pady=(4, 10))
        ttk.Button(actions, text="В альбом", command=move_album).pack(side="left", padx=4)
        ttk.Button(actions, text="Сохранить копию", command=save_copy).pack(side="left", padx=4)
        ttk.Button(actions, text="Удалить из архива", command=remove_from_archive).pack(side="left", padx=4)
        picture = tk.Label(window, bg="#1f2937")
        picture.pack(fill="both", expand=True)

        def resize(event):
            scaled = image.copy()
            scaled.thumbnail((max(1, event.width - 8), max(1, event.height - 8)), Image.Resampling.LANCZOS)
            picture.image = ImageTk.PhotoImage(scaled, master=window)
            picture.configure(image=picture.image)

        picture.bind("<Configure>", resize)
