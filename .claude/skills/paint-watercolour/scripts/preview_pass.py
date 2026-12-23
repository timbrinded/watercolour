"""Draw the strokes of one or more passes over the reference, at the width each brush will paint.

Pen lines (`pen`) are drawn in their ink at the width the pen draws them, and pencil in grey. Masking fluid (`mask`) is
drawn in yellow at the width it is laid, so a mask can be checked against the shape it must keep white before it goes
down. Fixative (`fix`) cannot be seen and is not drawn; nor is what a `blot`, `unmask` or `erase` takes away.

Usage: preview_pass.py <reference> <output> --sheet W,H [--origin x,y] [--region x0,y0,x1,y1]
                       [--zoom 2] [--alpha 120] pass.json [pass.json ...]

--origin is the full-sheet coordinate of the pass's own origin (for a study pass on a cropped sheet).
--alpha is how opaque each mark is drawn, from 0 to 255.
The overlay reads the head and hair definitions embedded in the skill’s original brush-shapes.png.
Use a trial on the rig to see gaps between tufts, dry-brush skips, wet spread and changes of colour.
"""

import argparse
import json
import math
from functools import cache
from itertools import pairwise
from pathlib import Path

from PIL import Image, ImageDraw

CORNERS = ((-1, -1), (1, -1), (1, 1), (-1, 1))
OVAL = tuple((math.cos(i * math.tau / 24), math.sin(i * math.tau / 24)) for i in range(24))

MASK_COLOUR = (255, 214, 0)
MASK_LIGHTEST_SHARE = 0.15  # the harness lays a mask line at no pressure this share of its full width
PEN_LIGHTEST_SHARE = 0.15  # and draws a pen line at no pressure this share of its full width, but never under a pixel
PENCIL_COLOUR = (90, 90, 90)
PENCIL_RADIUS = 0.9  # the harness's pencil line at full pressure, unless the action gives a radius
STICK_LIGHTEST_SHARE = 0.5  # and a pencil or dry-stick line at no pressure this share of its full width
CLEAR_WATER = (0, 220, 255)
TINT = {
    "french_ultramarine": (60, 60, 200),
    "cobalt_blue": (40, 110, 200),
    "burnt_sienna": (190, 90, 30),
    "cadmium_red": (220, 50, 20),
    "yellow_ochre": (210, 170, 40),
    "burnt_umber": (80, 45, 25),
    "opaque_white": (255, 255, 255),
    "ivory_black": (20, 20, 20),
}


@cache
def brush_definitions() -> tuple[dict, dict]:
    """Use the same dimensions that produced the skill's reference, including alternate hairs."""
    path = Path(__file__).resolve().parents[1] / "references" / "figures" / "brush-shapes.png"
    try:
        with Image.open(path) as sheet:
            study = json.loads(sheet.info["watercolor"])
        return study["heads"], study["hairs"]
    except (OSError, KeyError, ValueError, TypeError) as error:
        raise SystemExit(f"Restore the original brush sheet at {path} to preview brush widths") from error


def painted_width(brush: str, size: float, pressure: float, hair: str = "") -> float:
    """Estimate the span of a broadside pull, including the spaces between tufts."""
    heads, hairs = brush_definitions()
    if brush not in heads:
        raise SystemExit(f"no painted width is known for the {brush!r} head")
    head = heads[brush]
    hair = hair or head["hair"]
    if hair not in hairs:
        raise SystemExit(f"unknown hair {hair!r}")
    taper = min(0.95, head["taper"] * hairs[hair]["point"])
    width = 2 * size * (1 - taper * (1 - pressure))
    # Half a gap at each outer edge is outside the painted span.
    if pitch := head["tuft_pitch"]:
        width *= 1 - head["gaps"] / max(3, round(2 * size / pitch))
    return width


def tint(name: str) -> tuple[int, int, int]:
    """A colour to draw a paint in: a fixed one where given above, otherwise the paint as a middling wash."""
    if name not in TINT:
        try:
            from watercolor.pigments import PIGMENTS

            red, green, blue = (round(250 * math.exp(-1.3 * channel)) for channel in PIGMENTS[name].absorption)
            TINT[name] = (red, green, blue)
        except (ImportError, KeyError):
            TINT[name] = (120, 120, 120)
    return TINT[name]


def mixed_tint(pigments: dict[str, float]) -> tuple[int, int, int]:
    """The colour to draw a mix in: its paints' tints weighted by amount, or cyan for clear water."""
    total = sum(pigments.values())
    if not total:
        return CLEAR_WATER
    red, green, blue = (
        round(sum(tint(name)[k] * amount for name, amount in pigments.items()) / total) for k in range(3)
    )
    return red, green, blue


def half_width(action: dict, brush: str, size: float, pressure: float, hair: str = "") -> float:
    """Half the width of the mark an action leaves at this pressure: a stroke's is the brush in hand's."""
    kind = action["action"]
    if kind == "stroke":
        return painted_width(brush, size, pressure, hair) / 2
    if kind == "pen":
        return max(0.5, action["width"] * (PEN_LIGHTEST_SHARE + (1 - PEN_LIGHTEST_SHARE) * pressure) / 2)
    if kind == "mask":
        return action["radius"] * (MASK_LIGHTEST_SHARE + (1 - MASK_LIGHTEST_SHARE) * pressure)
    return action.get("radius", PENCIL_RADIUS) * (STICK_LIGHTEST_SHARE + (1 - STICK_LIGHTEST_SHARE) * pressure)


def catmull_rom(points, steps=8):
    if len(points) < 3:
        return points
    padded = [points[0]] + points + [points[-1]]
    curve = []
    for index in range(1, len(padded) - 2):
        p0, p1, p2, p3 = padded[index - 1 : index + 3]
        for step in range(steps):
            t = step / steps
            if p1[:2] == p2[:2]:
                curve.append(tuple(a + t * (b - a) for a, b in zip(p1, p2, strict=True)))
                continue
            curve.append(
                tuple(
                    0.5
                    * (
                        (2 * p1[k])
                        + (-p0[k] + p2[k]) * t
                        + (2 * p0[k] - 5 * p1[k] + 4 * p2[k] - p3[k]) * t * t
                        + (-p0[k] + 3 * p1[k] - 3 * p2[k] + p3[k]) * t * t * t
                    )
                    for k in range(len(p1))
                )
            )
    curve.append(points[-1])
    return curve


def held_points(action: dict, default_pressure: float, smooth: bool) -> list[tuple[float, float, float, float, float]]:
    points = []
    for point in action["path"]:
        if isinstance(point, dict):
            twist = point.get("twist", 0)
            if not isinstance(twist, (int, float)) or not -90 <= twist <= 90:
                raise SystemExit("twist must be between -90 and 90 degrees")
            points.append(
                (
                    point["x"],
                    point["y"],
                    point.get("pressure", default_pressure),
                    point.get("angle", 45),
                    twist,
                )
            )
        else:
            points.append((point[0], point[1], point[2] if len(point) > 2 else default_pressure, 45, 0))
    if action.get("smooth", smooth):
        # A spline can overshoot between valid controls. Bound it before counting the steps of a turn.
        return [(x, y, p, a, max(-90, min(90, t))) for x, y, p, a, t in catmull_rom(points)]
    return points


def path_points(action: dict, default_pressure: float, smooth: bool) -> list[tuple[float, float, float]]:
    return [(x, y, p) for x, y, p, _, _ in held_points(action, default_pressure, smooth)]


def trail(view, centres, fill, brush):
    """Sweep the head over the path. A resting blade keeps the last direction of travel."""
    if not centres:
        return view
    layer = Image.new("RGBA", view.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    heading = math.pi / 2
    head = brush_definitions()[0][brush] if brush else None
    if len(centres) == 1:
        centres = centres * 2
    for start, end in pairwise(centres):
        dx, dy = end[0] - start[0], end[1] - start[1]
        if dx or dy:
            heading = math.atan2(dy, dx)
        steps = max(1, math.ceil(math.hypot(dx, dy)), math.ceil(abs(start[4] - end[4]) / 5))
        for step in range(steps + 1):
            t = step / steps
            x, y, radius, angle, twist = (a + (b - a) * t for a, b in zip(start, end, strict=True))
            lean = max(-1, min(1, (angle - 45) / 45))
            if head is None or head["tip"] == 1:
                if head:
                    radius *= 1 + (0.42 * head["length"] if lean > 0 else 0.3) * lean
                draw.ellipse((x - radius, y - radius, x + radius, y + radius), fill=fill)
                continue
            tip, slant, rounded = head["tip"], head["slant"], head["rounded"]
            tip = (tip + (1 - tip) * max(0, lean)) * (1 + 0.4 * min(0, lean))
            turn = heading + math.radians(twist)
            u, v = radius * math.cos(turn), radius * math.sin(turn)
            outline = [
                (x - edge * v + (depth * tip - edge * slant) * u, y + edge * u + (depth * tip - edge * slant) * v)
                for edge, depth in (OVAL if rounded else CORNERS)
            ]
            draw.polygon(outline, fill=fill)
    return Image.alpha_composite(view, layer)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("reference")
    parser.add_argument("output")
    parser.add_argument("passes", nargs="+")
    parser.add_argument("--sheet", required=True)
    parser.add_argument("--origin", default="0,0")
    parser.add_argument("--region", default=None)
    parser.add_argument("--zoom", type=float, default=2.0)
    parser.add_argument("--alpha", type=int, default=120)
    arguments = parser.parse_args()

    sheet_width, sheet_height = (int(value) for value in arguments.sheet.split(","))
    origin_x, origin_y = (int(value) for value in arguments.origin.split(","))
    x0, y0, x1, y1 = (
        (int(value) for value in arguments.region.split(",")) if arguments.region else (0, 0, sheet_width, sheet_height)
    )
    zoom = arguments.zoom

    reference = (
        Image.open(arguments.reference).convert("RGB").resize((sheet_width, sheet_height), Image.Resampling.LANCZOS)
    )
    view = (
        reference.crop((x0, y0, x1, y1))
        .resize((round((x1 - x0) * zoom), round((y1 - y0) * zoom)), Image.Resampling.LANCZOS)
        .convert("RGBA")
    )

    count = 0
    brush, size, hair, colour = "round", 8, "", (0, 0, 0)
    for path in arguments.passes:
        with open(path) as handle:
            actions = json.load(handle)
        for action in actions:
            kind = action["action"]
            if kind == "load":
                brush, size, hair = action["brush"], action["size"], action.get("hair", "")
                colour = mixed_tint(action.get("pigments") or {})
                continue
            if kind not in ("stroke", "pen", "mask", "pencil", "draw") or action.get("sheet") == "scrap":
                continue
            count += 1
            if kind == "stroke":
                fill = colour
            elif kind == "pen":
                fill = mixed_tint(action["ink"])
            elif kind == "draw":
                fill = mixed_tint(action["pigments"])
            else:
                fill = MASK_COLOUR if kind == "mask" else PENCIL_COLOUR
            # a path point with no pressure is laid at 0.7 by a brush or a dry stick and at full pressure by the others
            default_pressure = 0.7 if kind in ("stroke", "draw") else 1.0
            # A pencil or dry stick lifted to pressure 0 marks nothing, so one action can hold several separate lines.
            lifts = kind in ("pencil", "draw")
            runs: list[list[tuple[float, float, float, float, float]]] = [[]]
            for x, y, pressure, angle, twist in held_points(action, default_pressure, smooth=kind != "draw"):
                if lifts and pressure <= 0:
                    runs.append([])
                    continue
                runs[-1].append(
                    (
                        (x + origin_x - x0) * zoom,
                        (y + origin_y - y0) * zoom,
                        half_width(action, brush, size, max(0, min(1, pressure)), hair) * zoom,
                        angle,
                        twist,
                    )
                )
            for centres in runs:
                view = trail(view, centres, fill + (arguments.alpha,), brush if kind == "stroke" else "")

    view.convert("RGB").save(arguments.output)
    print(f"{arguments.output}: {count} marks drawn over region {x0},{y0},{x1},{y1}")


if __name__ == "__main__":
    main()
