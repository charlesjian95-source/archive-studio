"""Convert local MPEG video to H.264/AAC MP4 using an external FFmpeg."""
from collections import deque
import json
import math
import os
from pathlib import Path
from queue import Empty, SimpleQueue
import subprocess
import sys
import threading

from archive_batch import BatchItem, BatchProgress, BatchResult
from archive_engine import ArchiveError, Cancelled, check_cancel, commit_output, safe_name, unique_path

EXTENSIONS = (".mpg", ".mpeg")
DOWNLOAD_PAGE = "https://ffmpeg.org/download.html#build-windows"
SETTINGS = {"fast": ("veryfast", "23"), "standard": ("medium", "20"), "small": ("slow", "26")}
LOCAL_DIR = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "ArchiveStudio"
TOOLS = ("ffmpeg.exe", "ffprobe.exe") if sys.platform == "win32" else ("ffmpeg", "ffprobe")
LOCAL_INPUT = ["-protocol_whitelist", "file", "-format_whitelist", "mpeg,mpegts,mpegvideo"]


def tools_in(folder):
    ffmpeg, ffprobe = (Path(folder) / filename for filename in TOOLS)
    return (ffmpeg, ffprobe) if ffmpeg.is_file() and ffprobe.is_file() else None


def find_tools():
    binary_dir = Path(sys.executable if getattr(sys, "frozen", False) else __file__).resolve().parent
    try:
        chosen = Path((LOCAL_DIR / "video-toolchain.txt").read_text(encoding="utf-8").strip())
    except (OSError, UnicodeError):
        chosen = None
    folders = [chosen, LOCAL_DIR / "ffmpeg" / "bin", binary_dir / "ffmpeg" / "bin"]
    folders.extend(Path(folder.strip('"')) for folder in os.get_exec_path() if folder)
    for folder in folders:
        if folder and folder.is_absolute():
            tools = tools_in(folder)
            if tools:
                return tools
    return None


def save_tools(selected):
    folder = Path(selected).resolve().parent
    tools = tools_in(folder)
    if not tools:
        raise ArchiveError("請選擇 FFmpeg 的 bin 資料夾內的 ffmpeg.exe。ffprobe.exe 也要在同一資料夾。")
    LOCAL_DIR.mkdir(parents=True, exist_ok=True)
    (LOCAL_DIR / "video-toolchain.txt").write_text(str(folder), encoding="utf-8")
    return tools


def _launch(command, **pipes):
    return subprocess.Popen(
        [str(arg) for arg in command], stdin=subprocess.DEVNULL,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), **pipes,
    )


def _duration(ffprobe, source, cancel):
    command = [ffprobe, "-v", "error", *LOCAL_INPUT, "-show_entries",
               "format=duration:stream=codec_type", "-of", "json", "-i", source]
    with _launch(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as process:
        try:
            while True:
                check_cancel(cancel)
                try:
                    raw, _ = process.communicate(timeout=.15)
                    break
                except subprocess.TimeoutExpired:
                    continue
        finally:
            if process.poll() is None:
                process.kill()
                process.communicate()
    if process.returncode:
        raise ArchiveError("無法讀取 MPEG 影片，請確認檔案格式與內容。")
    data = json.loads(raw)
    if not any(item.get("codec_type") == "video" for item in data.get("streams", [])):
        raise ArchiveError("這個檔案沒有可轉換的視訊。")
    try:
        duration = float(data.get("format", {}).get("duration", "nan"))
    except (TypeError, ValueError):
        return None
    return duration if math.isfinite(duration) and duration > 0 else None


def _encode(ffmpeg, source, partial, quality, duration, progress, cancel):
    preset, crf = SETTINGS[quality]
    command = [ffmpeg, "-hide_banner", "-nostdin", "-loglevel", "error", "-n", "-xerror",
               "-progress", "pipe:1", "-nostats", *LOCAL_INPUT, "-i", source,
               "-map", "0:v:0", "-map", "0:a?", "-map_metadata", "-1",
               "-vf", "yadif=deint=interlaced,pad=ceil(iw/2)*2:ceil(ih/2)*2",
               "-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", preset, "-crf", crf,
               "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", "-f", "mp4", partial]
    with _launch(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT) as process:
        updates = SimpleQueue()
        messages = deque(maxlen=5)

        def read_pipe():
            try:
                for raw in iter(process.stdout.readline, b""):
                    updates.put(raw.decode("utf-8", errors="replace").strip())
            finally:
                updates.put(None)

        reader = threading.Thread(target=read_pipe, daemon=True)
        reader.start()
        try:
            fraction = 0.0
            while True:
                check_cancel(cancel)
                try:
                    line = updates.get(timeout=.12)
                except Empty:
                    continue
                if line is None:
                    break
                key, _, value = line.partition("=")
                if key == "out_time_us" and duration and value.lstrip("-").isdigit():
                    fraction = max(fraction, min(.99, int(value) / (duration * 1_000_000)))
                    progress(fraction)
                elif line and key not in {"frame", "fps", "stream_0_0_q", "bitrate", "total_size",
                                          "out_time_us", "out_time_ms", "out_time", "dup_frames",
                                          "drop_frames", "speed", "progress"}:
                    messages.append(line[:300])
            if process.wait():
                if any("libx264" in line and "encoder" in line.lower() for line in messages):
                    raise ArchiveError("目前的 FFmpeg 缺少 H.264 編碼器，請選用含 libx264 的 Windows 版本。")
                raise ArchiveError("影片轉換失敗。" + ("\n" + "\n".join(messages) if messages else ""))
        finally:
            if process.poll() is None:
                process.kill()
            reader.join()


def mp4_filename(source):
    return safe_name(Path(source).stem) + ".mp4"


def convert_videos(paths, output_dir, tools, quality="standard", *, progress=None, cancel=None):
    output = Path(output_dir).resolve()
    items = []
    sources = tuple(Path(path).resolve() for path in paths)
    cancelled = False
    ffmpeg, ffprobe = tools
    for index, source in enumerate(sources):
        partial = None

        def report(fraction):
            if progress:
                progress(BatchProgress((index + fraction) / len(sources),
                                       index + 1, len(sources), source))

        try:
            check_cancel(cancel)
            report(0.0)
            if source.suffix.lower() not in EXTENSIONS or not source.is_file():
                raise ArchiveError("請選擇 MPG 或 MPEG 影片。")
            duration = _duration(ffprobe, source, cancel)
            output.mkdir(parents=True, exist_ok=True)
            final = unique_path(output, mp4_filename(source))
            partial = unique_path(output, final.name + ".partial")
            _encode(ffmpeg, source, partial, quality, duration, report, cancel)
            check_cancel(cancel)
            if not partial.is_file() or partial.stat().st_size == 0:
                raise ArchiveError("沒有產生可用的 MP4 內容。")
            if final.exists():
                final = unique_path(output, final.name)
            commit_output(partial, final, cancel)
            items.append(BatchItem(source, "done", final))
        except (ArchiveError, OSError, ValueError) as exc:
            cancelled = isinstance(exc, Cancelled)
            if cancelled and partial is None:
                break
            note = f"\n未完成的檔案已保留在：\n{partial}" if partial and partial.exists() else ""
            items.append(BatchItem(source, "cancelled" if cancelled else "error", message=str(exc) + note))
            if cancelled:
                break
        report(1.0)
    items.extend(BatchItem(source, "pending") for source in sources[len(items):])
    return BatchResult(output, tuple(items), sum(item.status == "done" for item in items), cancelled)
