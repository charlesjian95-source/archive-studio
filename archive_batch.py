"""Process independent archives in order and keep the outcome of each input."""

from pathlib import Path
import time
from typing import NamedTuple

import archive_engine as engine


class BatchItem(NamedTuple):
    source: Path
    status: str
    output: Path | None = None
    message: str = ""


class BatchResult(NamedTuple):
    path: Path
    items: tuple[BatchItem, ...]
    files: int
    cancelled: bool

    @property
    def completed(self):
        return sum(item.status == "done" for item in self.items)

    @property
    def failures(self):
        return sum(item.status == "error" for item in self.items)

    @property
    def skipped(self):
        return sum(item.status == "skipped" for item in self.items)


class BatchProgress(NamedTuple):
    fraction: float
    index: int
    count: int
    source: Path
    current: str = ""
    done: int = 0
    total: int = 0


def run_batch(paths, output, mode, format_name="ZIP", level=6, *,
              progress=None, request_password=None, cancel=None):
    sources = [Path(path) for path in paths]
    output = Path(output).resolve()
    items = []
    files = 0
    cancelled = False

    def emit(fraction, current="", done=0, total=0):
        if progress:
            progress(BatchProgress((index + fraction) / len(sources), index + 1,
                                   len(sources), source, current, done, total))

    for index, source in enumerate(sources):
        if cancel is not None and cancel.is_set():
            cancelled = True
            break

        furthest = 0.0

        def report(fraction, current, done, total):
            # A password retry may restart this archive from zero.
            nonlocal furthest
            furthest = max(furthest, min(fraction, .99))
            emit(furthest, current, done, total)

        emit(0)
        password = None
        try:
            while True:
                engine.check_cancel(cancel)
                try:
                    if mode == "extract":
                        result = engine.extract(source, output, report, cancel, password=password)
                    else:
                        stem = engine.archive_stem(source) or "我的壓縮包"
                        name = stem + engine.FORMATS[format_name]
                        result = engine.convert(source, output, name,
                                                format_name, level, report, cancel, password=password)
                    items.append(BatchItem(source, "done", result.path))
                    files += result.files
                    break
                except engine.PasswordRequired as exc:
                    if request_password is None:
                        raise
                    password = request_password(source, str(exc))
                    if password is None:
                        items.append(BatchItem(source, "skipped", message="未輸入密碼。\n" + str(exc)))
                        break
        except engine.Cancelled as exc:
            cancelled = True
            items.append(BatchItem(source, "cancelled", message=str(exc)))
            break
        except Exception as exc:
            items.append(BatchItem(source, "error", message=str(exc) or type(exc).__name__))
        emit(1)

    items.extend(BatchItem(source, "pending") for source in sources[len(items):])
    return BatchResult(output, tuple(items), files, cancelled)
