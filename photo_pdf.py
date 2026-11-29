"""Export a photo queue as a single PDF, writing one page at a time."""

from contextlib import closing
from io import BytesIO
from pathlib import Path
from time import monotonic
from typing import NamedTuple

from PIL import Image

from archive_engine import ArchiveError, Cancelled, Result, check_cancel, commit_output, safe_name, unique_path
from photo_engine import MAX_FILES, Options, Preview, _load


# A4 in PDF points. Limit the embedded image to the pixels needed for 300 dpi
# at A4's longest edge. Smaller photos retain their source pixel dimensions.
A4 = (595.276, 841.89)
PAPER_SIZES = {"a4": A4, "letter": (612, 792)}
MARGINS = {"none": 0, "small": 24, "large": 48}
ORIENTATIONS = ("auto", "portrait", "landscape")
PHOTO_OPTIONS = Options(max_edge=3508)
MAX_XREF_OFFSET = 9_999_999_999


def pdf_filename(name):
    """Normalize a user-provided filename while keeping it inside the output folder."""
    name = name.strip()
    if name.lower().endswith(".pdf"):
        name = name[:-4]
    if not name or any(separator in name for separator in ("/", "\\")):
        raise ArchiveError("請輸入 PDF 檔名，不要包含資料夾路徑。")
    name = safe_name(name)
    if not name:
        raise ArchiveError("請輸入 PDF 檔名。")
    return name + ".pdf"


class _Placement(NamedTuple):
    page_width: float
    page_height: float
    x: float
    y: float
    width: float
    height: float


def _validate_layout(page_size, orientation, margin):
    if page_size not in (*PAPER_SIZES, "fit") or orientation not in ORIENTATIONS or margin not in MARGINS:
        raise ArchiveError("請選擇有效的 PDF 紙張尺寸、方向與邊界。")


def _place_photo(pixels, page_size, orientation, margin):
    width, height = pixels
    padding = MARGINS[margin]
    if page_size == "fit":
        # Fit has the photo's natural orientation. Its longest edge (including
        # margins) stays at A4's long edge, regardless of image resolution.
        scale = (A4[1] - 2 * padding) / max(pixels)
        drawn_width, drawn_height = max(.001, width * scale), max(.001, height * scale)
        page_width = max(3, drawn_width + 2 * padding)
        page_height = max(3, drawn_height + 2 * padding)
    else:
        page_width, page_height = PAPER_SIZES[page_size]
        if orientation == "landscape" or (orientation == "auto" and width > height):
            page_width, page_height = page_height, page_width
        scale = min((page_width - 2 * padding) / width, (page_height - 2 * padding) / height)
        drawn_width, drawn_height = max(.001, width * scale), max(.001, height * scale)
    return _Placement(page_width, page_height, (page_width - drawn_width) / 2,
                      (page_height - drawn_height) / 2, drawn_width, drawn_height)


def preview_pdf_page(path, *, page_size="a4", orientation="auto", margin="small", cancel=None):
    """Render the PDF page geometry and transparency treatment for the UI."""
    check_cancel(cancel)
    _validate_layout(page_size, orientation, margin)
    prepared, _, original_size = _load(path, Options(format="PNG", max_edge=560))
    with closing(prepared):
        check_cancel(cancel)
        before = prepared.convert("RGBA")
        before.thumbnail((560, 360), Image.Resampling.LANCZOS)
        placement = _place_photo(original_size, page_size, orientation, margin)
        scale = min(560 / placement.page_width, 360 / placement.page_height)
        after = Image.new("RGBA", (max(1, round(placement.page_width * scale)),
                                   max(1, round(placement.page_height * scale))), "white")
        size = (max(1, round(placement.width * scale)), max(1, round(placement.height * scale)))
        position = (round(placement.x * scale),
                    round((placement.page_height - placement.y - placement.height) * scale))
        with prepared.convert("RGBA") as rgba:
            with rgba.resize(size, Image.Resampling.LANCZOS) as resized:
                after.paste(resized, position, resized.getchannel("A"))
    check_cancel(cancel)
    return Preview(before, after, original_size, after.size, Path(path).stat().st_size, 0)


class _PhotoDocument:
    """PDF 1.4 subset containing only an ordered page tree and JPEG images.

    Only offsets and page IDs are kept across pages. No source filenames or
    other user-provided text enter the PDF object syntax.
    """

    def __init__(self, output):
        self.output = output
        self.offsets = [0, 0, 0]  # The catalog and page tree are written last.
        self.pages = []
        self.output.write(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")

    def _object(self, object_id, dictionary, data=None):
        offset = self.output.tell()
        if offset > MAX_XREF_OFFSET:
            raise ArchiveError("PDF 已達單檔大小上限，請將照片分成兩份 PDF。")
        self.offsets[object_id] = offset
        self.output.write(f"{object_id} 0 obj\n{dictionary}\n".encode("ascii"))
        if data is not None:
            self.output.write(b"stream\n")
            self.output.write(data)
            self.output.write(b"\nendstream\n")
        self.output.write(b"endobj\n")

    def add_page(self, pixels, jpeg, placement):
        width, height = pixels
        page_width, page_height, x, y, drawn_width, drawn_height = placement
        page_id = len(self.offsets)
        content_id, image_id = page_id + 1, page_id + 2
        self.offsets.extend((0, 0, 0))
        self.pages.append(page_id)
        self._object(page_id, (
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {page_width:.3f} {page_height:.3f}] "
            f"/Resources << /XObject << /Photo {image_id} 0 R >> >> /Contents {content_id} 0 R >>"
        ))
        placement = f"q\n{drawn_width:.3f} 0 0 {drawn_height:.3f} {x:.3f} {y:.3f} cm\n/Photo Do\nQ\n".encode("ascii")
        self._object(content_id, f"<< /Length {len(placement)} >>", placement)
        self._object(image_id, (
            f"<< /Type /XObject /Subtype /Image /Width {width} /Height {height} "
            f"/ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode /Length {len(jpeg)} >>"
        ), jpeg)

    def finish(self):
        self._object(1, "<< /Type /Catalog /Pages 2 0 R >>")
        page_refs = " ".join(f"{page_id} 0 R" for page_id in self.pages)
        self._object(2, f"<< /Type /Pages /Count {len(self.pages)} /Kids [{page_refs}] >>")
        start = self.output.tell()
        count = len(self.offsets)
        self.output.write(f"xref\n0 {count}\n0000000000 65535 f \n".encode("ascii"))
        for offset in self.offsets[1:]:
            self.output.write(f"{offset:010d} 00000 n \n".encode("ascii"))
        self.output.write(f"trailer\n<< /Size {count} /Root 1 0 R >>\nstartxref\n{start}\n%%EOF\n".encode("ascii"))


def export_pdf(sources, output_dir, name, *, page_size="a4", orientation="auto", margin="small",
               progress=None, cancel=None):
    """Export one page per photo in the supplied order, or raise on failure."""
    if not sources:
        raise ArchiveError("請先加入照片。")
    if len(sources) > MAX_FILES:
        raise ArchiveError("一份 PDF 最多包含 10,000 張照片，請分批匯出。")
    check_cancel(cancel)
    filename = pdf_filename(name)
    _validate_layout(page_size, orientation, margin)
    started = monotonic()
    output_dir = Path(output_dir).resolve()
    sizes = []
    for source in sources:
        check_cancel(cancel)
        try:
            sizes.append(source.path.stat().st_size)
        except OSError as exc:
            raise ArchiveError("無法讀取照片：" + str(source.path)) from exc
    total = sum(sizes)
    done = 0
    output_dir.mkdir(parents=True, exist_ok=True)
    final = unique_path(output_dir, filename)
    partial = unique_path(output_dir, final.name + ".partial")
    try:
        with partial.open("xb") as output:
            document = _PhotoDocument(output)
            for index, (source, size) in enumerate(zip(sources, sizes)):
                check_cancel(cancel)
                if progress:
                    progress(index / len(sources), source.path.name, done, total)
                check_cancel(cancel)
                try:
                    photo, settings, original_size = _load(source.path, PHOTO_OPTIONS)
                    with closing(photo), BytesIO() as encoded:
                        check_cancel(cancel)
                        settings["progressive"] = False
                        photo.save(encoded, "JPEG", **settings)
                        check_cancel(cancel)
                        placement = _place_photo(original_size, page_size, orientation, margin)
                        with encoded.getbuffer() as data:
                            document.add_page(photo.size, data, placement)
                except Cancelled:
                    raise
                except Exception as exc:
                    reason = str(exc) or type(exc).__name__
                    raise ArchiveError(f"第 {index + 1} 頁「{source.path.name}」無法匯出：{reason}") from exc
                done += size
            check_cancel(cancel)
            document.finish()
        check_cancel(cancel)
        if final.exists():
            final = unique_path(output_dir, filename)
        commit_output(partial, final, cancel)
    except Exception as exc:
        reason = str(exc) or type(exc).__name__
        if partial.exists():
            reason += "\n未完成檔案：" + str(partial)
        error = Cancelled if isinstance(exc, Cancelled) else ArchiveError
        raise error(reason) from exc
    if progress:
        progress(1.0, "完成", done, total)
    return Result(final, len(sources), total, final.stat().st_size, monotonic() - started)
