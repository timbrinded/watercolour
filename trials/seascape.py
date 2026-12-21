"""Write watercolour passes for an original seascape at study or exhibition scale.

    uv run python trials/seascape.py breaker paintings/breaker --scale 0.25

The output directory contains a new sheet and numbered passes to paint in order.
Inspect each pass with watercolor look, then close the sheet with watercolor finish.
"""

import argparse
import json
from collections.abc import Sequence
from importlib import import_module
from pathlib import Path

from watercolor.session import Configuration, Session

PathPoints = Sequence[Sequence[float]]


class Sheet:
    def __init__(self, directory: Path, scale: float = 1.0):
        self.directory = directory
        self.scale = scale
        self.actions: list[dict[str, object]] = []
        self.passes: list[Path] = []

    def _points(self, path: PathPoints) -> list[list[float]]:
        return [[round(x * self.scale, 2), round(y * self.scale, 2), *pressure] for x, y, *pressure in path]

    def stroke(
        self,
        size: float,
        mix: dict[str, float],
        path: PathPoints,
        water: float = 0.94,
        speed: float = 320,
        brush: str = "round",
        smooth: bool = True,
        angle: float = 45,
    ) -> None:
        self.actions.append(
            {
                "action": "load",
                "brush": brush,
                "size": max(0.5, round(size * self.scale, 2)),
                "pigments": mix,
                "water": water,
            }
        )
        self.sweep(path, speed, smooth, angle)

    def sweep(self, path: PathPoints, speed: float, smooth: bool = True, angle: float = 45) -> None:
        """Continue with the colour and water left in the brush."""
        points = self._points(path)
        if angle == 45:
            self.actions.append({"action": "stroke", "path": points, "speed": speed, "smooth": smooth})
        else:
            inclined = [{"x": p[0], "y": p[1], "pressure": p[2] if len(p) > 2 else 0.7, "angle": angle} for p in points]
            self.actions.append({"action": "stroke", "path": inclined, "speed": speed, "smooth": smooth})

    def mask(self, radius: float, path: PathPoints, smooth: bool = True) -> None:
        self.actions.append(
            {
                "action": "mask",
                "radius": max(0.5, round(radius * self.scale, 2)),
                "path": self._points(path),
                "smooth": smooth,
            }
        )

    def pen(self, width: float, mix: dict[str, float], path: PathPoints, smooth: bool = True) -> None:
        self.actions.append(
            {
                "action": "pen",
                "width": max(0.25, round(width * self.scale, 2)),
                "ink": mix,
                "path": self._points(path),
                "smooth": smooth,
                "speed": 370,
            }
        )

    def unmask(self) -> None:
        self.actions.append({"action": "unmask"})

    def dry(self) -> None:
        self.actions.append({"action": "dry"})

    def end_pass(self, name: str) -> None:
        target = self.directory / f"{len(self.passes) + 1:02d}_{name}.json"
        with target.open("x") as stream:
            json.dump(self.actions, stream, indent=1)
        print(target, len(self.actions), "actions")
        self.passes.append(target)
        self.actions.clear()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "composition", choices=("breaker", "estuary", "sea_stack", "galleon", "broaching", "lee_shore", "rescue")
    )
    parser.add_argument("directory", type=Path)
    parser.add_argument("--scale", type=float, default=1.0)
    args = parser.parse_args()
    painting = import_module(args.composition)
    width, height = round(painting.WIDTH * args.scale), round(painting.HEIGHT * args.scale)
    if not (128 <= min(width, height) and args.scale <= 1):
        parser.error("choose a scale between a study 128 pixels on the short side and full size")
    plan = Sheet(args.directory / "passes", args.scale)
    plan.directory.mkdir(parents=True, exist_ok=False)
    painting.compose(plan)
    if plan.actions:
        raise ValueError("unfinished pass")
    config = Configuration(
        prompt=painting.PROMPT,
        size=width,
        height=height,
        seed=painting.SEED,
        palette=painting.PALETTE,
        stroke_budget=None,
        scrap_allowed=False,
        pencil_allowed=False,
    )
    Session.create(args.directory / "sheet", config)


if __name__ == "__main__":
    main()
