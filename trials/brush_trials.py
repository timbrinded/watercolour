"""Paint the brush reference from replayable passes on separate, identically seeded sheets.

    uv run python trials/brush_trials.py [heads pressure controls turns groups detail hairs speed effects]

Each panel has its own pass in trials/output/brushes/. Use a fresh 192 x 128 sheet
with the reported seed and support to repeat one through the CLI.
"""

import argparse
import csv
import json
from dataclasses import asdict, dataclass
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory

import torch
from brush_survey import PRESSURES, dry_span
from PIL import Image, ImageDraw, ImageFont
from PIL.PngImagePlugin import PngInfo

from watercolor import ENGINE_VERSION
from watercolor.brushes import BRUSH_TYPES, HAIRS, Journey
from watercolor.rendering import render, to_image
from watercolor.session import Configuration, Session

OUTPUT = Path(__file__).parent / "output" / "brushes"
ROOT = Path(__file__).resolve().parents[1]
REFERENCES = ROOT / ".claude" / "skills" / "paint-watercolour" / "references"
# Keep the old image URLs in published copies of the manual usable.
MANUAL_IMAGES = {
    "brush-shapes": "brush_shapes.png",
    "brush-hairs": "brush_hairs.png",
    "brush-controls": "stroke_gestures.png",
    "brush-speed": "speed_by_shape.png",
}
WIDTH, HEIGHT = 192, 128
PALETTE = ["cobalt_blue", "burnt_sienna"]
BLUE = {"cobalt_blue": 2.2}
SWELL = [[30, 71, 0.08], [96, 56, 1.0], [162, 71, 0.08]]
DAB = [[96, 64, 1.0]]
DRY = {"action": "dry"}
type Pass = list[dict]


def load(head: str, size: float, water: float, pigments: dict[str, float], hair: str = "") -> dict:
    action = {"action": "load", "brush": head, "size": size, "water": water, "pigments": pigments}
    if hair:
        action["hair"] = hair
    return action


def stroke(path: Journey, speed: float = 165, smooth: bool = True) -> dict:
    return {"action": "stroke", "path": path, "speed": speed, "smooth": smooth}


def mark(
    head: str = "round",
    path: Journey | None = None,
    *,
    size: float = 12,
    hair: str = "",
    pressure: float = 0.9,
    angle: float = 45,
    twist: float = 0,
    water: float = 1,
    strength: float = 2.2,
    speed: float = 165,
    smooth: bool = True,
) -> Pass:
    if path is None:
        path = [{"x": x, "y": 64, "pressure": pressure, "angle": angle, "twist": twist} for x in (30, 162)]
    return [load(head, size, water, {"cobalt_blue": strength} if strength else {}, hair), stroke(path, speed, smooth)]


def bed(film: float | None, colour: dict[str, float] | None = None) -> Pass:
    wash = [
        load("mop", 32, 1, colour or {}),
        stroke([[0, 64, 1], [192, 64, 1]], 160),
    ]
    if film is None:
        # Match the load number (hence the hair distribution and mix) of the companion on a wash.
        return wash[:1]
    if film == 0:
        return [*wash, DRY]
    return [*wash, {"action": "wait", "at": [96, 64], "film": film, "seconds": 300}]


@dataclass
class Sample:
    name: str
    actions: Pass
    support: str = "cold_press"
    measure_span: bool = True

    @property
    def replay(self) -> Pass:
        return [*self.actions, DRY]


@dataclass
class Row:
    label: str
    note: str
    samples: list[Sample]


@dataclass
class Plate:
    name: str
    title: str
    conditions: str
    columns: list[tuple[str, str]]
    rows: list[Row]
    key: str = ""


def heads() -> Plate:
    rows = []
    for name, head in BRUSH_TYPES.items():
        turn = round(head.edge_twist)
        rows.append(
            Row(
                name,
                head.hair,
                [
                    Sample("press", mark(name, DAB)),
                    Sample("pull", mark(name)),
                    Sample("swell", bed(None) + mark(name, SWELL)),
                    Sample("edge", mark(name, angle=0, pressure=0.4, twist=turn)),
                    Sample("broken", mark(name, water=0.55, angle=65, strength=4, speed=240)),
                    Sample("wet", bed(0.45) + mark(name, SWELL)),
                ],
            )
        )
    return Plate(
        "brush-shapes",
        "Brush heads",
        "Size 12   /   cobalt blue 2.2   /   water 1   /   speed 165 px/s   /   pressure 0.9   /   angle 45°",
        [
            ("Press", "1.0 · 0.3 s"),
            ("Pull", "steady 0.9"),
            ("Swell", "0.08  /  1  /  0.08"),
            ("Point or edge", "upright · 0.4"),
            ("Broken stroke", "65° · water 0.55"),
            ("Wet paper", "swell · film 0.45"),
        ],
        rows,
        "Turn a flat to 90° for the edge (angular 63°, dagger 59°, sword 51°). Broken strokes use strength 4 at 240 px/s.",
    )


def hairs() -> Plate:
    rows = []
    for hair in HAIRS:
        actions = [load("round", 4, 1, BLUE, hair)]
        for y in range(14, 128, 20):
            actions.append(stroke([[24, y, 0.9], [168, y, 0.9]], 180))
        rows.append(Row(hair, "round", [Sample("reach", actions, measure_span=False)]))
    return Plate(
        "brush-hairs",
        "Hair and reach",
        "One load of cobalt blue 2.2   /   round 4   /   water 1   /   pressure 0.9   /   speed 180 px/s",
        [(f"Pull {i}", f"{i * 144} px") for i in range(1, 7)],
        rows,
    )


def speed() -> Plate:
    speeds = (50, 150, 300, 600, 900)
    return Plate(
        "brush-speed",
        "Speed and contact",
        "Size 12   /   cobalt blue 2.2   /   water 0.75   /   pressure 0.9   /   angle 45°",
        [(str(v), "px/s") for v in speeds],
        [
            Row(head, kind.hair, [Sample(str(v), mark(head, speed=v, water=0.75)) for v in speeds])
            for head, kind in BRUSH_TYPES.items()
        ],
    )


def pressure() -> Plate:
    return Plate(
        "brush-pressure",
        "Pressure and dry width",
        "Size 12   /   cobalt blue 2.2   /   water 1   /   speed 165 px/s   /   angle 45°   /   twist 0°",
        [],
        [
            Row(brush, head.hair, [Sample(str(p), mark(brush, pressure=p)) for p in PRESSURES])
            for brush, head in BRUSH_TYPES.items()
        ],
        "Each caption gives the pressure and the median dry span in pixels, including gaps between tufts.",
    )


def controls() -> Plate:
    rows = []
    for brush in ("round", "designer", "rigger", "flat", "filbert"):
        rows.append(Row(brush, "angle", [Sample(f"{a}°", mark(brush, angle=a)) for a in (0, 45, 70, 90)]))
    for brush in ("flat", "filbert", "angular", "dagger", "sword", "comber", "fan"):
        edge = round(BRUSH_TYPES[brush].edge_twist)
        turns = (0, 30, 60, 90) if edge == 90 else (-30, 0, edge, 90)
        rows.append(Row(brush, "twist", [Sample(f"{t}°", mark(brush, twist=t)) for t in turns]))
    for brush in ("round", "rigger"):
        middle = {"x": 96, "y": 64, "pressure": 0.9, "t": 0.4}
        start = {"x": 30, "y": 64, "pressure": 0.9, "t": 0}
        end = {"x": 162, "y": 64, "pressure": 0.9, "t": 0.8}
        rows.append(
            Row(
                brush,
                "timing",
                [
                    Sample("steady", mark(brush, [start, middle, end], smooth=False)),
                    Sample(
                        "pause 1 s", mark(brush, [start, middle, middle | {"t": 1.4}, end | {"t": 1.8}], smooth=False)
                    ),
                    Sample("accelerate", mark(brush, [start, middle, end | {"t": 0.55}], smooth=False)),
                    Sample("flick", mark(brush, [start, middle, end | {"t": 0.55, "pressure": 0.02}], smooth=False)),
                ],
            )
        )
    return Plate(
        "brush-controls",
        "Angle, twist and timing",
        "Size 12   /   cobalt blue 2.2   /   water 1   /   speed 165 px/s   /   pressure 0.9   /   angle 45°",
        [],
        rows,
        "The last two rows travel 66 px in 0.4 s, then 66 px in 0.4 s or 0.15 s. The flick ends at pressure 0.02.",
    )


def turns() -> Plate:
    rows = []
    for head in ("flat", "filbert", "cats_tongue", "angular", "dagger", "sword", "comber", "fan"):
        edge = round(BRUSH_TYPES[head].edge_twist)
        samples = []
        for change in ("steady", "pressure", "twist", "both"):
            path = [
                {
                    "x": x,
                    "y": y,
                    "pressure": pressure if change in ("pressure", "both") else 1,
                    "twist": edge if change in ("twist", "both") and x != 96 else 0,
                }
                for x, y, pressure in SWELL
            ]
            samples.append(Sample(change, mark(head, path)))
        rows.append(Row(head, f"edge at {edge}°", samples))
    return Plate(
        "brush-turns",
        "Shaping a stroke",
        "Size 12   /   cobalt blue 2.2   /   water 1   /   speed 165 px/s   /   angle 45°",
        [
            ("Steady", "pressure 1"),
            ("Pressure", "0.08 · 1 · 0.08"),
            ("Twist", "edge · face · edge"),
            ("Both", "lift and turn"),
        ],
        rows,
        "Each stroke follows the same arc. The brush meets the paper at full width and pressure in the middle.",
    )


def groups() -> Plate:
    """Compare marks that looked similar in isolation in the context of a short passage."""
    ripples = [
        [[25, 48, 0.15], [69, 44, 1], [118, 46, 0.4]],
        [[104, 48, 0.8], [146, 50, 0.55], [173, 48, 0.1]],
        [[59, 52, 0.5], [82, 54, 0.95], [112, 52, 0.2]],
        [[119, 65, 0.1], [150, 62, 0.7], [163, 63, 0.15]],
        [[32, 75, 0.2], [80, 72, 0.9], [148, 79, 0.1]],
        [[60, 75, 0.1], [77, 82, 0.8], [104, 86, 0.15]],
    ]
    tufts = [
        [[43, 45, 0.9], [39, 60, 0.75], [30, 68, 0.08]],
        [[45, 44, 0.8], [52, 67, 1], [50, 88, 0.05]],
        [[60, 55, 0.75], [65, 66, 1], [62, 78, 0.15]],
        [[86, 41, 0.8], [99, 68, 1], [98, 87, 0.1]],
        [[103, 45, 1], [118, 55, 0.9], [128, 81, 0.1]],
        [[108, 47, 0.7], [130, 51, 1], [162, 68, 0.1]],
    ]
    leaves = [
        [[66, 81, 0.1], [38, 75, 0.85], [19, 58, 0.03]],
        [[70, 79, 0.1], [58, 60, 0.92], [58, 37, 0.03]],
        [[66, 80, 0.1], [93, 85, 0.7], [114, 81, 0.03]],
        [[71, 79, 0.1], [89, 58, 0.92], [96, 34, 0.03]],
        [[88, 67, 0.1], [123, 63, 1], [160, 73, 0.03]],
        [[110, 59, 0.1], [136, 43, 0.78], [168, 39, 0.03]],
    ]
    rows = []
    for heads, size, repeated, grouped in (
        (("comber", "round"), 6, [(x, y, x + 58, y) for y in (46, 64, 82) for x in (30, 104)], ripples),
        (("fan", "designer"), 7, [(x, 43, x, 85) for x in range(36, 157, 24)], tufts),
        (("angular", "sword"), 8, [(x, 84, x + 22, 44) for x in range(25, 146, 24)], leaves),
    ):
        x, y, end_x, end_y = repeated[0]
        dx, dy = (end_x - x) / 2, (end_y - y) / 2
        single = stroke([[96 - dx, 64 - dy, 0.9], [96 + dx, 64 + dy, 0.9]])
        regular = [stroke([[x, y, 0.9], [end_x, end_y, 0.9]]) for x, y, end_x, end_y in repeated]
        cluster = [stroke(path) for path in grouped]
        separate = [action for line in cluster for action in (line, DRY)][:-1]
        for head in heads:
            start = load(head, size, 0.85, BLUE)
            samples = [
                Sample("one", [start, single], measure_span=False),
                Sample("repeated", [start, *regular], measure_span=False),
                Sample("grouped", [start, *cluster], measure_span=False),
                Sample("dry between", [start, *separate], measure_span=False),
            ]
            rows.append(Row(head, f"size {size}", samples))
    return Plate(
        "brush-groups",
        "Groups of strokes",
        "One load per panel   /   cobalt blue 2.2   /   water 0.85   /   speed 165 px/s   /   angle 45°",
        [
            ("One mark", "pressure 0.9"),
            ("Even spacing", "six repeats"),
            ("Grouped", "vary and overlap"),
            ("Dry between", "same group"),
        ],
        rows,
        "Each pair follows identical paths. The last two columns change only whether the marks meet wet or dry.",
    )


def detail() -> Plate:
    rows = []
    for head in ("spotter", "round", "designer", "rigger", "extended_point", "sword"):
        rows.append(Row(head, "taper", [Sample(f"size {s}", mark(head, SWELL, size=s)) for s in (0.5, 1, 2, 4)]))
    for head in ("comber", "fan"):
        for ground in ("paper", "dry wash"):
            under = bed(None) if ground == "paper" else bed(0, {"burnt_sienna": 0.8})
            rows.append(
                Row(
                    head,
                    ground,
                    [Sample(f"size {s}", under + mark(head, size=s, water=0.7, pressure=0.5)) for s in (3, 5, 8, 12)],
                )
            )
    for name, path in (("press", DAB), ("pull", None)):
        rows.append(
            Row("stippler", name, [Sample(f"size {s}", mark("stippler", path, size=s)) for s in (4, 8, 16, 24)])
        )
    return Plate(
        "brush-detail",
        "Fine lines and separate hairs",
        "Cobalt blue 2.2   /   water 1   /   speed 165 px/s   /   angle 45°   /   taper 0.08 to 1 to 0.08",
        [],
        rows,
        "Comber and fan use water 0.7 and pressure 0.5. The stippler presses at 1 and pulls at 0.9.",
    )


def effects() -> Plate:
    rows = []
    for head in ("round", "flat", "comber"):
        rows.append(Row(head, "water", [Sample(str(w), mark(head, water=w)) for w in (1, 0.7, 0.45, 0.25)]))
    for head in ("round", "mop"):
        rows.append(Row(head, "strength", [Sample(str(s), mark(head, strength=s)) for s in (0.3, 1, 3, 6)]))
    for support in ("hot_press", "cold_press", "rough"):
        rows.append(
            Row(
                support,
                "angle · dry brush",
                [Sample(f"{a}°", mark(angle=a, water=0.55, strength=4, speed=240), support) for a in (30, 45, 65, 85)],
            )
        )
    for name, action in [
        ("round 8", mark(path=SWELL, size=8, water=0.6)),
        ("comber 12", mark("comber", water=0.7)),
        ("clear dab 9", mark(path=DAB, size=9, strength=0)),
        ("damp pull 5", mark(size=5, water=0.2, strength=0)),
    ]:
        rows.append(
            Row(
                name,
                "film on sienna",
                [
                    Sample(str(film) if film else "dry", bed(film, {"burnt_sienna": 0.8}) + action)
                    for film in (0.7, 0.45, 0.12, 0)
                ],
            )
        )
    return Plate(
        "brush-effects",
        "Paint, water and paper",
        "Round 12 unless labelled   /   cobalt blue 2.2   /   water 1   /   pressure 0.9   /   speed 165 px/s",
        [],
        rows,
        "Dry brush uses water 0.55 and strength 4 at 240 px/s. The four film tests use water 0.6, 0.7, 1 and 0.2 in order.",
    )


PLATES = {
    "heads": heads,
    "pressure": pressure,
    "controls": controls,
    "turns": turns,
    "groups": groups,
    "detail": detail,
    "hairs": hairs,
    "speed": speed,
    "effects": effects,
}


def reference(plate: Plate, seed: int) -> dict:
    """Keep the passes with the image, even when only the skill is installed."""
    return {
        "size": WIDTH,
        "height": HEIGHT,
        "palette": PALETTE,
        "seed": seed,
        "title": plate.title,
        "conditions": plate.conditions,
        "columns": [list(column) for column in plate.columns],
        "labels": [[row.label, row.note] for row in plate.rows],
        "key": plate.key,
        "heads": {name: asdict(head) for name, head in BRUSH_TYPES.items()},
        "hairs": {name: asdict(hair) for name, hair in HAIRS.items()},
        "rows": [
            [{"name": sample.name, "support": sample.support, "actions": sample.replay} for sample in row.samples]
            for row in plate.rows
        ],
    }


def paint(sample: Sample, seed: int) -> tuple[Image.Image, float, int | None]:
    config = Configuration(sample.name, WIDTH, seed, PALETTE, None, False, True, height=HEIGHT, support=sample.support)
    with TemporaryDirectory() as directory:
        session = Session.create(Path(directory) / "study", config)
        session.paint(sample.replay)
        sheet = session.studio.sheets["painting"]
        if sheet.is_drying():
            raise RuntimeError(f"{sample.name} did not dry completely")
        brush = session.studio.brush
        assert brush is not None
        image = to_image(render(sheet))
        if not sample.measure_span or len(sample.actions[-1]["path"]) == 1 or not sample.actions[-2]["pigments"]:
            return image, brush.fullness, None
        # Median span of the dry blue mark through its central third, including gaps between tufts.
        pigment = (sheet.deposited[0] + sheet.buried[0])[:, 74:118]
        return image, brush.fullness, dry_span(pigment)


def draw_plate(plate: Plate, output: Path, seed: int) -> None:
    """Mount crops without resampling. Hair trials show successive rows of one sheet."""
    pulls = plate.name == "brush-hairs"
    show_span = plate.name == "brush-shapes"
    compact = bool(plate.columns)
    crop_height = 52 if plate.name == "brush-pressure" else 76
    pitch = 66 if pulls else crop_height + (4 if compact else 32)
    widths = [WIDTH] * (len(plate.columns) or len(plate.rows[0].samples))
    if show_span:
        widths[0] = 76
    margin, left = 32, 268 if show_span else 220
    top = 186 if compact else 136
    width = left + sum(widths) + margin
    end = top + pitch * len(plate.rows)
    height = end + (112 if plate.key else 78)
    paper, ink, blue = "#faf9f5", "#172d3c", "#275977"
    canvas = Image.new("RGB", (width, height), paper)
    draw = ImageDraw.Draw(canvas)

    def label(x: int, y: int, text: str, size: int = 17, colour: str = ink, anchor: str = "lm") -> None:
        draw.text((x, y), text, fill=colour, font=ImageFont.load_default(size), anchor=anchor)

    def rule(y: int, colour: str = "#d2d6d6") -> None:
        draw.line((margin, y, width - margin, y), fill=colour)

    label(margin, 46, plate.title, 38)
    label(width - margin, 46, f"WATERCOLOUR   /   {ENGINE_VERSION}", 16, blue, "rm")
    label(margin, 97, plate.conditions, 18)
    rule(126, blue)
    if compact:
        label(margin, 151, "Hair" if pulls else "Head", 18)
        label(
            margin,
            173,
            {"brush-hairs": "water left", "brush-turns": "twist", "brush-groups": "size"}.get(plate.name, "usual hair"),
            15,
            blue,
        )
        if show_span:
            label(left - 18, 151, "Span", 18, anchor="rm")
            label(left - 18, 173, "dry pull", 15, blue, "rm")
        x = left
        for (title, note), w in zip(plate.columns, widths, strict=True):
            label(x + w // 2, 151, title, 18, anchor="mm")
            label(x + w // 2, 173, note, 15, blue, "mm")
            x += w

    directory = output / plate.name
    directory.mkdir(parents=True, exist_ok=True)
    with (directory / "measurements.csv").open("w", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(("pass", "sample", "seed", "support", "water_left", "blue_span_px"))
        for index, row in enumerate(plate.rows, 1):
            y = top + pitch * (index - 1)
            if index > 1 or compact:
                rule(y)
            x = left
            label(margin, y + pitch // 2 - 10, row.label, 19)
            note = row.note
            for column, sample in enumerate(row.samples, 1):
                name = f"{index:02}-{column:02}-{row.label}".replace(" ", "-")
                print(plate.name, name, sample.name, flush=True)
                image, full, span = paint(sample, seed)
                (directory / f"{name}.json").write_text(json.dumps(sample.replay, indent=2) + "\n")
                writer.writerow((name, sample.name, seed, sample.support, f"{full:.4f}", span))
                if show_span and sample.name == "pull":
                    label(left - 18, y + pitch // 2, f"{span} px", 16, blue, "rm")
                if pulls:
                    note = f"{full:.0%} remaining"
                    for i in range(6):
                        strip = image.crop((0, 4 + 20 * i, WIDTH, 24 + 20 * i))
                        canvas.paste(strip, (left + WIDTH * i, y + pitch // 2 - 10))
                else:
                    w = widths[column - 1]
                    if not compact:
                        caption = sample.name
                        if span is not None and (plate.name == "brush-pressure" or row.note in ("angle", "twist")):
                            caption += f"   /   {span} px"
                        label(x + w // 2, y + 16, caption, 16, blue, "mm")
                    crop = image.crop(
                        ((WIDTH - w) // 2, (HEIGHT - crop_height) // 2, (WIDTH + w) // 2, (HEIGHT + crop_height) // 2)
                    )
                    canvas.paste(crop, (x, y + pitch - crop_height - 2))
                    x += w
            label(margin, y + pitch // 2 + 14, f"{index:02}   /   {note}", 15, blue)
    rule(end, blue)
    if plate.key:
        label(margin, end + 32, plate.key, 16)
    label(margin, height - 41, f"Dry marks   /   seed {seed}   /   cold press unless labelled", 16)
    x = width - margin - 100
    draw.line((x, height - 41, x + 100, height - 41), fill=ink, width=2)
    for offset in (0, 50, 100):
        draw.line((x + offset, height - 46, x + offset, height - 36), fill=ink, width=2)
    label(x - 15, height - 41, "100 sheet pixels", 16, ink, "rm")
    metadata = PngInfo()
    metadata.add_text("Software", f"watercolor {ENGINE_VERSION}")
    metadata.add_itxt("watercolor", json.dumps(reference(plate, seed)), zip=True)
    canvas.save(output / f"{plate.name}.png", pnginfo=metadata)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plates", nargs="*", choices=PLATES)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--update-reference", action="store_true", help="replace the skill and manual images")
    args = parser.parse_args()
    if args.update_reference and args.seed != 0:
        parser.error("the published reference uses seed 0")
    torch.set_num_threads(1)
    for name in args.plates or PLATES:
        plate = PLATES[name]()
        draw_plate(plate, args.output, args.seed)
        if args.update_reference:
            image = args.output / f"{plate.name}.png"
            copyfile(image, REFERENCES / "figures" / image.name)
            if plate.name in MANUAL_IMAGES:
                copyfile(image, ROOT / "docs" / "images" / MANUAL_IMAGES[plate.name])


if __name__ == "__main__":
    main()
