"""Copy project snapshots without changing the library or source files."""
import re
import shutil
from pathlib import Path

from PySide6.QtCore import QThread, Signal


def safe_name(name):
    name = re.sub(r'[\s<>:"/\\|?*\x00-\x1f]', '_', name)
    name = name[:100].rstrip('. ') or '项目'
    if re.fullmatch(r'(CON|PRN|AUX|NUL|COM[1-9¹²³]|LPT[1-9¹²³])', name.split('.')[0], re.I):
        name = '_' + name
    return name


def unique_directory(root, name):
    base = safe_name(name)
    index = 0
    while True:
        target = Path(root) / (base if index == 0 else f'{base}_{index}')
        try:
            target.mkdir()
            return target
        except FileExistsError:
            index += 1


def copy_unique(source, folder):
    source = Path(source)
    suffix = source.suffix[:20]
    base = safe_name(source.stem)
    index = 0
    while True:
        target = folder / (base + (f'_{index}' if index else '') + suffix)
        try:
            output = target.open('xb')
            break
        except FileExistsError:
            index += 1
    try:
        with output, source.open('rb') as original:
            shutil.copyfileobj(original, output, length=1024 * 1024)
    except Exception:
        target.unlink(missing_ok=True)
        raise


class ExportWorker(QThread):
    progress = Signal(int, int)

    def __init__(self, root, name, paths, parent=None):
        super().__init__(parent)
        self.root, self.name = root, name
        self.paths = list(dict.fromkeys(paths))
        self.folder = None
        self.copied = 0
        self.errors = []

    def run(self):
        try:
            self.folder = unique_directory(self.root, self.name)
            for index, path in enumerate(self.paths):
                try:
                    copy_unique(path, self.folder)
                    self.copied += 1
                except Exception as exc:
                    self.errors.append(f'{path}\n{exc}')
                self.progress.emit(index + 1, len(self.paths))
        except Exception as exc:
            self.errors.append(str(exc))
