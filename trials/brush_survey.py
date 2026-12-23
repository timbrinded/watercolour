"""Measure wet contact or calibrate planning widths against dry strokes.

    uv run python trials/brush_survey.py [--widths] [output.csv]

Use one CPU thread. The contact trials sample the middle 50 columns of a fresh
stroke between two rows of cells. The width trials let four separate pulls dry.
"""

import argparse
import csv
from collections.abc import Iterator
from itertools import product
from pathlib import Path
from typing import NamedTuple

import torch

from watercolor.brushes import BRUSH_TYPES, HAIRS
from watercolor.pigments import PIGMENTS
from watercolor.simulation import SUPPORTS, support_sheet
from watercolor.studio import Studio

SEEDS = (6, 13, 27)
SIZES = (0.5, 1, 2, 4, 8, 16)
PRESSURES = (0.1, 0.4, 0.7, 1)


class Trial(NamedTuple):
    head: str
    hair: str
    support: str
    seed: int
    size: float
    pressure: float
    twist: int
    speed: int


def cases() -> Iterator[Trial]:
    """Cross every head, hair and support. Then check normal and edge-on contact at six sizes."""
    for name, hair, paper, seed in product(BRUSH_TYPES, HAIRS, SUPPORTS, SEEDS):
        yield Trial(name, hair, paper, seed, 12, 0.9, 0, 120)
    for name, head in BRUSH_TYPES.items():
        turns = [0]
        if head.tip < 1:
            turns.append(90)
        if head.slant:
            turns.append(round(head.edge_twist))
        for size, pressure, twist, seed in product(SIZES, (0.3, 1), turns, SEEDS):
            yield Trial(name, head.hair, "cold_press", seed, size, pressure, twist, 160)


def measure(trial: Trial) -> tuple[int, float, float, float]:
    sheet = support_sheet(SUPPORTS[trial.support], 128, 128, trial.seed, torch.device("cpu"), [PIGMENTS["cobalt_blue"]])
    studio = Studio({"painting": sheet}, ["cobalt_blue"], seed=trial.seed)
    studio.load_brush(trial.head, trial.size, {"cobalt_blue": 2}, 1, hair=trial.hair)
    path = [{"x": x, "y": 64.5, "pressure": trial.pressure, "twist": trial.twist} for x in (26, 102)]
    studio.stroke("painting", path, trial.speed, smooth=False)
    paint = (sheet.suspended[0] + sheet.deposited[0])[:, 39:89]
    visible = paint > 0.02
    tracks = (visible[1:] & ~visible[:-1]).sum(0) + visible[0]
    brush = studio.brush
    assert brush is not None
    return int((tracks == 0).sum()), float(tracks.float().mean()), float(paint.sum(0).min()), brush.fullness


def dry_span(pigment: torch.Tensor) -> int:
    """Median width of a dry stroke, including gaps between tufts. An empty column measures zero."""
    visible = pigment > 0.02
    ends = visible.int()
    span = len(ends) - ends.argmax(0) - ends.flip(0).argmax(0)
    return int((span * visible.any(0)).median())


def widths(head: str, size: int, seed: int) -> Iterator[tuple[float, int]]:
    """One fresh load at each pressure, with enough space between the four pulls to keep them apart."""
    pitch = 2 * size + 20
    sheet = support_sheet(
        SUPPORTS["cold_press"], pitch * len(PRESSURES), 160, seed, torch.device("cpu"), [PIGMENTS["cobalt_blue"]]
    )
    studio = Studio({"painting": sheet}, ["cobalt_blue"], seed=seed)
    for row, pressure in enumerate(PRESSURES):
        y = (row + 0.5) * pitch
        studio.load_brush(head, size, {"cobalt_blue": 2.2}, 1)
        studio.stroke("painting", [[30, y, pressure], [130, y, pressure]], 165, smooth=False)
    studio.dry()
    if sheet.is_drying():
        raise RuntimeError(f"{head} size {size} did not dry completely")
    pigment = sheet.deposited[0] + sheet.buried[0]
    for row, pressure in enumerate(PRESSURES):
        yield pressure, dry_span(pigment[row * pitch : (row + 1) * pitch, 63:97])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", nargs="?", type=Path)
    parser.add_argument("--widths", action="store_true", help="measure dry spans at sizes 6 and 24")
    args = parser.parse_args()
    path = args.output or Path(__file__).parent / "output" / "brushes" / (
        "widths.csv" if args.widths else "contact.csv"
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    torch.set_num_threads(1)
    with path.open("w", newline="") as file:
        writer = csv.writer(file)
        if args.widths:
            writer.writerow(("head", "size", "seed", "pressure", "span"))
            for seed, size, head in product(SEEDS, (6, 24), BRUSH_TYPES):
                for pressure, span in widths(head, size, seed):
                    writer.writerow((head, size, seed, pressure, span))
            return
        writer.writerow((*Trial._fields, "bare_columns", "mean_tracks", "least_pigment_per_column", "water_left"))
        for trial in cases():
            writer.writerow((*trial, *measure(trial)))


if __name__ == "__main__":
    main()
