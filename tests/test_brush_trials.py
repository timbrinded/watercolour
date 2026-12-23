"""Installed brush sheets should remain reproducible as the rig changes."""

import json
import subprocess
import sys
from pathlib import Path

import pytest
from brush_trials import MANUAL_IMAGES, PLATES, reference
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".claude" / "skills" / "paint-watercolour"
REFERENCES = SKILL / "references"


@pytest.mark.parametrize("name", PLATES)
def test_brush_sheet_matches_the_current_heads_hairs_and_passes(name: str) -> None:
    plate = PLATES[name]()
    figure = REFERENCES / "figures" / f"{plate.name}.png"
    with Image.open(figure) as image:
        recorded = json.loads(image.info["watercolor"])
    assert recorded == reference(plate, seed=0), f"Run uv run python trials/brush_trials.py {name} --update-reference"
    if plate.name in MANUAL_IMAGES:
        assert (ROOT / "docs" / "images" / MANUAL_IMAGES[plate.name]).read_bytes() == figure.read_bytes()


def test_installed_example_replays_the_sword_turn() -> None:
    result = subprocess.run(
        [sys.executable, SKILL / "scripts" / "brush_pass.py", REFERENCES / "figures" / "brush-turns.png", "6", "3"],
        capture_output=True,
        check=True,
        text=True,
    )
    assert json.loads(result.stdout) == json.loads((REFERENCES / "brush-turn.json").read_text())
