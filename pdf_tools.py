"""PDF operations. Sources stay intact and output is committed atomically."""
from pathlib import Path
import re
from time import monotonic

from archive_engine import ArchiveError, Cancelled, Result, check_cancel, commit_output, unique_path
from photo_pdf import pdf_filename

MAX_INPUT = 512 * 1024 ** 2
MAX_PAGES = 2000
MAX_FILES = 100


def selected_pages(spec, count, *, reorder=False):
    """Parse one-based page numbers in the order entered."""
    if len(spec) > 20_000:
        raise ArchiveError("頁碼範圍過長。")
    tokens = re.split(r"[,，、]", spec.strip())
    selected = {}
    for token in tokens:
        match = re.fullmatch(r"([0-9]{1,8})\s*(?:[-–]\s*([0-9]{1,8}))?", token.strip())
        if not match:
            raise ArchiveError("請輸入頁碼，例如 2,4-6。")
        first = int(match[1])
        last = int(match[2] or match[1])
        if not (1 <= first <= count and 1 <= last <= count):
            raise ArchiveError(f"頁碼必須介於 1 和 {count} 之間。")
        if first > last and not reorder:
            raise ArchiveError("頁碼範圍須由小到大，例如 2-5。")
        if abs(last - first) >= MAX_PAGES:
            raise ArchiveError(f"每次最多選取 {MAX_PAGES:,} 頁。")
        step = -1 if first > last else 1
        indices = range(first - 1, last - 1 + step, step)
        if reorder and any(index in selected for index in indices):
            raise ArchiveError("重排時，每個頁碼只能出現一次。")
        selected.update(dict.fromkeys(indices))
        if len(selected) > MAX_PAGES:
            raise ArchiveError(f"每次最多選取 {MAX_PAGES:,} 頁。")
    return selected.keys()


def page_indices(page_spec, count, action):
    if page_spec is None:
        return range(count)
    indices = selected_pages(page_spec, count, reorder=action == "reorder")
    if action == "remove":
        remaining = count - len(indices)
        if not remaining:
            raise ArchiveError("請至少保留一頁。")
        if remaining > MAX_PAGES:
            raise ArchiveError(f"每次最多輸出 {MAX_PAGES:,} 頁。")
        return [index for index in range(count) if index not in indices]
    if action == "reorder" and len(indices) != count:
        raise ArchiveError(f"重排時，請包含原文件的全部 {count:,} 頁，每頁一次。")
    return indices


def read_pdf(stream):
    from pypdf import PdfReader

    reader = PdfReader(stream, strict=False)
    if reader.is_encrypted:
        raise ArchiveError("此 PDF 已加密，請先解除密碼再處理。")
    count = len(reader.pages)
    if not count:
        raise ArchiveError("此 PDF 沒有頁面。")
    return reader, count


def pdf_page_count(path):
    path = Path(path)
    if path.stat().st_size > MAX_INPUT:
        raise ArchiveError("PDF 原檔大小上限為 512 MB。")
    with path.open("rb") as stream:
        _, count = read_pdf(stream)
        return count


def write_pdf(paths, output_dir, name, *, page_spec=None, rotation=None, page_action="select",
              progress=None, cancel=None):
    from pypdf import PdfWriter

    check_cancel(cancel)
    sources = [Path(path) for path in paths]
    if page_action not in ("select", "remove", "reorder"):
        raise ArchiveError("無法辨識 PDF 頁面操作。")
    if page_action != "select" and (len(sources) != 1 or not page_spec or rotation is not None):
        raise ArchiveError("請選擇一份 PDF 並輸入頁碼。")
    if rotation is not None:
        if type(rotation) is not int or rotation not in (90, 180, -90):
            raise ArchiveError("請選擇向右 90 度、向左 90 度或旋轉 180 度。")
        if len(sources) != 1:
            raise ArchiveError("旋轉頁面時請選擇一份 PDF。")
    elif page_spec is None and not 2 <= len(sources) <= MAX_FILES:
        raise ArchiveError(f"請選擇 2 至 {MAX_FILES} 份 PDF。")
    elif page_spec is not None and len(sources) != 1:
        raise ArchiveError("擷取頁面時請選擇一份 PDF。")
    filename = pdf_filename(name)
    started = monotonic()
    emit = progress or (lambda *args: None)
    total = 0
    for source in sources:
        check_cancel(cancel)
        if source.suffix.casefold() != ".pdf" or not source.is_file():
            raise ArchiveError("請選擇 PDF 檔案：" + source.name)
        total += source.stat().st_size
        if total > MAX_INPUT:
            raise ArchiveError("PDF 原檔總大小上限為 512 MB，請分批處理。")

    writer = PdfWriter()
    pages_written = 0
    for index, source in enumerate(sources):
        check_cancel(cancel)
        emit(.95 * index / len(sources), source.name, index, len(sources))
        try:
            with source.open("rb") as stream:
                reader, count = read_pdf(stream)
                indices = page_indices(page_spec, count, page_action)
                output_count = count if rotation is not None else len(indices)
                if pages_written + output_count > MAX_PAGES:
                    raise ArchiveError(f"每次最多輸出 {MAX_PAGES:,} 頁。")
                if rotation is not None:
                    check_cancel(cancel)
                    writer.clone_document_from_reader(reader)
                for offset, page in enumerate(indices, start=1):
                    check_cancel(cancel)
                    if rotation is None:
                        writer.add_page(reader.pages[page], excluded_keys=("/Annots", "/AA", "/B"))
                    else:
                        rotated_page = writer.pages[page]
                        rotated_page.rotation += rotation
                    if offset % 8 == 0 or offset == len(indices):
                        emit(.95 * (index + offset / len(indices)) / len(sources),
                             source.name, offset, len(indices))
                pages_written += output_count
        except Cancelled:
            raise
        except Exception as exc:
            raise ArchiveError(f"無法處理「{source.name}」\n{str(exc) or type(exc).__name__}") from exc

    check_cancel(cancel)
    folder = Path(output_dir).resolve()
    folder.mkdir(parents=True, exist_ok=True)
    output = unique_path(folder, filename)
    partial = unique_path(folder, output.name + ".partial")
    try:
        with partial.open("xb") as stream:
            writer.write(stream)
        check_cancel(cancel)
        if output.exists():
            output = unique_path(folder, filename)
        commit_output(partial, output, cancel)
    except Exception as exc:
        suffix = f"\n未完成檔案：{partial}" if partial.exists() else ""
        kind = Cancelled if isinstance(exc, Cancelled) else ArchiveError
        raise kind((str(exc) or type(exc).__name__) + suffix) from exc
    emit(1.0, output.name, pages_written, pages_written)
    return Result(output, pages_written, total, output.stat().st_size, monotonic() - started)
