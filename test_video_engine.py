"""Exercise real MPEG-to-MP4 conversion and validate the delivered streams."""
import json
from pathlib import Path
import subprocess
import threading
import unittest
from uuid import uuid4

from archive_studio import parse_launch
from video_engine import convert_videos, find_tools


class VideoTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(__file__).parent / ".test-runs" / ("video-" + uuid4().hex)
        self.folder.mkdir(parents=True)

    def test_video_routes_from_a_filename(self):
        source = self.folder / "測試.MPG"
        source.touch()
        self.assertEqual(parse_launch([str(source)])[1], ("video", [str(source)]))
        self.assertEqual(parse_launch(["--compress", str(source)])[1], ("compress", [str(source)]))

    @unittest.skipUnless(find_tools(), "FFmpeg and FFprobe are required for video integration tests")
    def test_sound_silent_corrupt_and_same_name(self):
        ffmpeg, ffprobe = find_tools()
        sound = self.folder / "老影片 樣本.mpg"
        silent = self.folder / "無聲.mpeg"
        broken = self.folder / "損壞.mpg"
        broken.write_bytes(b"not a video")
        for path, audio in ((sound, True), (silent, False)):
            command = [ffmpeg, "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=160x120:r=25:d=1"]
            if audio:
                command += ["-f", "lavfi", "-i", "sine=duration=1", "-c:a", "mp2"]
            subprocess.run([*command, "-c:v", "mpeg2video", "-f", "mpeg", path],
                           check=True, capture_output=True, timeout=15)
        output = self.folder / "輸出"
        output.mkdir()
        original_mp4 = output / (sound.stem + ".mp4")
        original_mp4.write_bytes(b"keep this")
        originals = [source.read_bytes() for source in (sound, broken, silent)]
        events = []
        result = convert_videos([sound, broken, silent], output, (ffmpeg, ffprobe), progress=events.append)
        self.assertEqual([item.status for item in result.items], ["done", "error", "done"])
        self.assertEqual(result.completed, 2)
        self.assertEqual(result.items[0].output.name, sound.stem + " (1).mp4")
        self.assertEqual(original_mp4.read_bytes(), b"keep this")
        self.assertEqual(originals, [source.read_bytes() for source in (sound, broken, silent)])
        self.assertEqual(events[-1].fraction, 1.0)
        for index, codecs in ((0, ["h264", "aac"]), (2, ["h264"])):
            data = json.loads(subprocess.check_output([
                ffprobe, "-v", "error", "-show_entries", "stream=codec_name,width,height",
                "-of", "json", result.items[index].output,
            ], timeout=15))
            self.assertEqual([stream["codec_name"] for stream in data["streams"]], codecs)
            self.assertEqual((data["streams"][0]["width"], data["streams"][0]["height"]), (160, 120))
        cancel = threading.Event()
        cancel.set()
        result = convert_videos([sound], output, (ffmpeg, ffprobe), cancel=cancel)
        self.assertTrue(result.cancelled)
        self.assertEqual(result.items[0].status, "pending")


if __name__ == "__main__":
    unittest.main()
