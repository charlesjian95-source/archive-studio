"""Verify launch routing against the packaged executable, not the source interpreter."""
from pathlib import Path
import json
import subprocess
import sys
import time
import archive_engine as engine
from PIL import Image, ImageDraw
import photo_engine
import video_engine

base = Path(__file__).parent
manifest = json.loads((base / "dist" / "latest.json").read_text(encoding="utf-8"))
exe = manifest["exe"]
folder = base / ".test-runs" / ("packaged-launch-" + str(time.time_ns()))
folder.mkdir(parents=True)
source = folder / "中文 資料夾 & 測試"
source.mkdir()
(source / "作業.txt").write_text("資料保留\n" * 100, encoding="utf-8")
archive = engine.compress([source], folder, "作業 壓縮包").path
cases = [("compress", ["--compress"], source), ("extract", ["--extract"], archive),
         ("convert", ["--convert"], archive), ("extract", [], archive)]
photo = folder / "iPhone 中文照片.heic"
photo.write_bytes((base / "testdata" / "heic-sample.heic").read_bytes())
cases.extend([("photos", ["--photos"], photo), ("photos", [], photo)])
for index, (mode, flags, path) in enumerate(cases):
    report = folder / ("%s-%s.json" % (index, mode))
    completed = subprocess.run([exe, "--diagnostic", str(report), *flags, "--", str(path)],
                               timeout=20, creationflags=subprocess.CREATE_NO_WINDOW)
    assert completed.returncode == 0
    data = json.loads(report.read_text(encoding="utf-8"))
    assert data["mode"] == mode, data
    assert data["paths"] == [str(path)], data
    assert data["rows"][0][0] == path.name, data
    assert data["start_button_visible"], data
    print("Packaged EXE:", mode, "imported", path.name, "scale", data["scale"])
print("Packaged Unicode and spaced-path launch checks: OK")
report = folder / "tool-home.json"
completed = subprocess.run([exe, "--diagnostic", str(report)], timeout=20,
                           creationflags=subprocess.CREATE_NO_WINDOW)
assert completed.returncode == 0
data = json.loads(report.read_text(encoding="utf-8"))
assert data["mode"] == "home" and not data["start_button_visible"], data
assert data["home_tools"] == ["compress", "extract", "convert", "photos", "pdf", "video", "pdf_merge", "pdf_extract",
                              "pdf_rotate", "pdf_remove", "pdf_reorder"], data
print("Packaged EXE: eleven-tool home on normal launch")

report = folder / "photo-actual-conversion.json"
completed = subprocess.run([exe, "--diagnostic", str(report), "--diagnostic-run", "--photos", "--", str(photo)],
                           timeout=30, creationflags=subprocess.CREATE_NO_WINDOW)
assert completed.returncode == 0
data = json.loads(report.read_text(encoding="utf-8"))
assert data["files"] == 1 and not data["failures"], data
assert "AVIF" in data["codecs"], data
with Image.open(next(Path(data["result"]).glob("*.jpg"))) as converted:
    assert converted.size == (120, 80)
print("Packaged EXE: real HEIC -> JPEG conversion OK")

wide = folder / "30 橫向透明.png"
with Image.new("RGBA", (600, 320), (0, 0, 0, 0)) as image:
    draw = ImageDraw.Draw(image)
    draw.rectangle((110, 55, 490, 265), fill="#176447")
    draw.rectangle((145, 90, 225, 230), fill="#f3ae3d")
    image.save(wide)
rotated = folder / "10 依EXIF轉直向.jpg"
with Image.new("RGB", (600, 360), "#553570") as image:
    ImageDraw.Draw(image).rectangle((0, 0, 299, 359), fill="#e8bf54")
    exif = image.getexif()
    exif[274] = 6
    image.save(rotated, exif=exif.tobytes(), quality=92)
report = folder / "photos-to-pdf.json"
completed = subprocess.run(
    [exe, "--diagnostic", str(report), "--diagnostic-run", "--diagnostic-pdf",
     "--photos", "--", str(wide), str(rotated), str(photo)],
    timeout=35, creationflags=subprocess.CREATE_NO_WINDOW,
)
assert completed.returncode == 0
data = json.loads(report.read_text(encoding="utf-8"))
assert data["mode"] == "photos" and data["files"] == 3 and data["result"], data
pdf = Path(data["result"])
assert pdf.suffix.lower() == ".pdf" and pdf.read_bytes().startswith(b"%PDF-")
assert pdf.name == wide.stem + "－照片合併.pdf"
assert [row[0] for row in data["rows"]] == [wide.name, rotated.name, photo.name], data
print("Packaged EXE: three mixed-format photos in one PDF")

from pypdf import PdfReader, PdfWriter
second = folder / "補充頁.pdf"
pdf_writer = PdfWriter()
pdf_writer.add_blank_page(200, 300)
pdf_writer.write(second)
merge_report = folder / "merged-pdf.json"
subprocess.run([exe, "--diagnostic", str(merge_report), "--diagnostic-run", "--pdf-merge", "--",
                str(pdf), str(second)], timeout=30, check=True, creationflags=subprocess.CREATE_NO_WINDOW)
merge_data = json.loads(merge_report.read_text(encoding="utf-8"))
assert merge_data["mode"] == "pdf_merge" and merge_data["files"] == 4, merge_data
assert Path(merge_data["result"]).name == pdf.stem + "－合併.pdf"
extract_report = folder / "extracted-pdf.json"
subprocess.run([exe, "--diagnostic", str(extract_report), "--diagnostic-run", "--diagnostic-pages", "4,2",
                "--", merge_data["result"]], timeout=30, check=True, creationflags=subprocess.CREATE_NO_WINDOW)
extract_data = json.loads(extract_report.read_text(encoding="utf-8"))
assert extract_data["mode"] == "pdf_extract" and extract_data["files"] == 2, extract_data
assert Path(extract_data["result"]).name == Path(merge_data["result"]).stem + "－擷取.pdf"
with PdfReader(extract_data["result"]) as reader:
    assert len(reader.pages) == 2 and float(reader.pages[0].mediabox.width) == 200
    assert float(reader.pages[1].mediabox.width) > 590
print("Packaged EXE: PDF merge and ordered page extraction")

rotation_report = folder / "rotated-pdf.json"
subprocess.run([exe, "--diagnostic", str(rotation_report), "--diagnostic-drop", "--diagnostic-run", "--pdf-rotate",
                "--diagnostic-rotation", "-90", "--diagnostic-pages", "2,4", "--", merge_data["result"]],
               timeout=30, check=True, creationflags=subprocess.CREATE_NO_WINDOW)
rotation_data = json.loads(rotation_report.read_text(encoding="utf-8"))
assert rotation_data["mode"] == "pdf_rotate" and rotation_data["files"] == 4, rotation_data
assert Path(rotation_data["result"]).name == Path(merge_data["result"]).stem + "－旋轉.pdf"
with PdfReader(rotation_data["result"]) as reader:
    assert [page.rotation for page in reader.pages] == [0, 270, 0, 270]
print("Packaged EXE: native PDF drop and rotation of selected pages")

with PdfReader(merge_data["result"]) as reader:
    sizes = [tuple(page.mediabox) for page in reader.pages]
for mode, suffix, spec, indices in (("remove", "移除頁面", "2,4", (0, 2)),
                                    ("reorder", "重排", "4-3,1-2", (3, 2, 0, 1))):
    report = folder / f"pdf-{mode}.json"
    subprocess.run([exe, "--diagnostic", str(report), "--diagnostic-drop", "--diagnostic-run", f"--pdf-{mode}",
                    "--diagnostic-pages", spec, "--", merge_data["result"]],
                   timeout=30, check=True, creationflags=subprocess.CREATE_NO_WINDOW)
    data = json.loads(report.read_text(encoding="utf-8"))
    assert data["mode"] == f"pdf_{mode}" and data["files"] == len(indices), data
    assert Path(data["result"]).name == Path(merge_data["result"]).stem + f"－{suffix}.pdf"
    with PdfReader(data["result"]) as reader:
        assert [tuple(page.mediabox) for page in reader.pages] == [sizes[index] for index in indices]
print("Packaged EXE: native PDF drops, removal, and reordered exports")

rar = folder / "中文 RAR 壓縮包.rar"
rar.write_bytes((base / "testdata" / "rar" / "rar5-solid.rar").read_bytes())
for mode, flags in (("extract", []), ("convert", ["--convert"])):
    report = folder / ("rar-" + mode + ".json")
    completed = subprocess.run([exe, "--diagnostic", str(report), "--diagnostic-run", *flags, "--", str(rar)],
                               timeout=30, creationflags=subprocess.CREATE_NO_WINDOW)
    assert completed.returncode == 0
    data = json.loads(report.read_text(encoding="utf-8"))
    assert data["mode"] == mode and data["files"] == 2 and data["result"], data
    assert data["rar_header_crypto"], data
    expected = engine.extract(rar, folder / "expected").path
    actual = Path(data["result"]) if mode == "extract" else engine.extract(data["result"], folder / "actual").path
    for member in expected.rglob("*"):
        if member.is_file():
            assert (actual / member.relative_to(expected)).read_bytes() == member.read_bytes()
    print("Packaged EXE: real RAR", mode, "and encrypted-header crypto OK")

broken_rar = folder / "不完整.rar"
broken_rar.write_bytes(b"truncated")

drop_cases = [
    ("compress", [], [source, source / "作業.txt"]),
    ("extract", ["--extract"], [rar, archive]),
    ("photos", [], [wide, photo]),
    ("pdf_merge", [], [pdf, second]),
    ("pdf_extract", [], [second]),
]
for mode, flags, paths in drop_cases:
    report = folder / ("native-drop-" + mode + ".json")
    subprocess.run([exe, "--diagnostic", str(report), "--diagnostic-drop", *flags,
                    "--", *map(str, paths)], check=True, timeout=20,
                   creationflags=subprocess.CREATE_NO_WINDOW)
    data = json.loads(report.read_text(encoding="utf-8"))
    assert data["mode"] == mode, data
    assert data["paths"] == list(map(str, paths)), data
    filename_column = 1 if mode.startswith("pdf_") else 0
    assert [row[filename_column] for row in data["rows"]] == [path.name for path in paths], data
print("Packaged EXE: native Windows drops added files and folders in five tool modes")

for mode, flags in (("extract", ["--extract"]), ("convert", ["--convert"])):
    report = folder / ("batch-" + mode + ".json")
    completed = subprocess.run(
        [exe, "--diagnostic", str(report), "--diagnostic-run", *flags, "--",
         str(rar), str(broken_rar), str(archive)],
        timeout=30, creationflags=subprocess.CREATE_NO_WINDOW,
    )
    assert completed.returncode == 0
    data = json.loads(report.read_text(encoding="utf-8"))
    assert data["mode"] == mode and data["files"] == 3 and data["failures"] == 1, data
    assert [item["status"] for item in data["batch_items"]] == ["done", "error", "done"], data
    output = Path(data["batch_items"][2]["output"])
    if mode == "convert":
        output = engine.extract(output, folder / "batch-converted-check").path
    assert (output / source.name / "作業.txt").read_bytes() == (source / "作業.txt").read_bytes()
    print("Packaged EXE: mixed RAR/ZIP batch", mode, "continued past a corrupt archive")

video_tools = video_engine.find_tools()
if video_tools:
    ffmpeg, ffprobe = video_tools
    sample = folder / "中文 有聲影片.mpg"
    subprocess.run([
        ffmpeg, "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=160x120:r=25:d=1",
        "-f", "lavfi", "-i", "sine=duration=1", "-c:v", "mpeg2video", "-c:a", "mp2",
        "-f", "mpeg", sample,
    ], check=True, capture_output=True, timeout=20)
    report = folder / "video-to-mp4.json"
    completed = subprocess.run(
        [exe, "--diagnostic", str(report), "--diagnostic-drop", "--diagnostic-run", "--", str(sample)],
        timeout=35, creationflags=subprocess.CREATE_NO_WINDOW,
    )
    assert completed.returncode == 0
    data = json.loads(report.read_text(encoding="utf-8"))
    assert data["mode"] == "video" and data["files"] == 1 and not data["failures"], data
    result = Path(data["batch_items"][0]["output"])
    assert result.suffix == ".mp4"
    streams = json.loads(subprocess.check_output(
        [ffprobe, "-v", "error", "-show_entries", "stream=codec_name", "-of", "json", result],
        timeout=15,
    ))
    assert [stream["codec_name"] for stream in streams["streams"]] == ["h264", "aac"], streams
    print("Packaged EXE: native MPG drop with audio -> H.264/AAC MP4")
