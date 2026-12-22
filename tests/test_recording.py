"""The time-lapse keeps the painting all the way to the edge of the sheet."""

import subprocess
from pathlib import Path

import numpy as np
from PIL import Image

from watercolor.recording import FrameRecorder, encode_video


def test_odd_frame_dimensions_preserve_the_last_row_and_column(tmp_path: Path) -> None:
    recorder = FrameRecorder(tmp_path / "frames")
    recorder.capture(Image.new("RGB", (129, 131), "white"))
    video = tmp_path / "timelapse.mp4"
    encode_video(recorder.directory, video)
    frame = subprocess.check_output([
        "ffmpeg", "-v", "error", "-i", str(video), "-frames:v", "1", "-pix_fmt", "gray", "-f", "rawvideo", "-"
    ])  # fmt: skip
    # H.264 is lossy. Classify each decoded pixel as paper or padding.
    paper = np.frombuffer(frame, np.uint8).reshape(132, 130) >= 128
    assert paper[:-1, :-1].all()
    assert not paper[-1].any()
    assert not paper[:, -1].any()
