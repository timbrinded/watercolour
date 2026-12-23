"""Physical invariants of the engine. Each of these was broken at some point during development."""

import dataclasses
import math
from copy import deepcopy

import pytest
import torch

from watercolor.brushes import journey_between, trace_journey
from watercolor.paper import generate_paper
from watercolor.pigments import PIGMENTS
from watercolor.simulation import MASK_SEALED, Sheet
from watercolor.studio import Studio

SIZE = 128
PALETTE = ["cadmium_red", "french_ultramarine"]


@pytest.fixture
def studio() -> Studio:
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    pigments = [PIGMENTS[name] for name in PALETTE]
    sheet = Sheet(generate_paper(SIZE, SIZE, 3, device), pigments)
    return Studio({"painting": sheet}, PALETTE)


def pigment_on_sheet(studio: Studio) -> float:
    sheet = studio.sheets["painting"]
    return float((sheet.suspended + sheet.deposited + sheet.buried).sum())


def pigment_in_brush(studio: Studio) -> float:
    brush = studio.brush
    assert brush is not None
    return sum(brush.concentration) * brush.reservoir


def lay_wet_patch(studio: Studio) -> None:
    for y in (40, 64, 88):
        studio.load_brush("mop", 16, {"french_ultramarine": 0.05}, 1.0)
        studio.stroke("painting", [[24, y], [104, y]], 120, smooth=False)


def test_pigment_is_conserved_as_a_deep_puddle_drains(studio: Studio) -> None:
    # Fast flow and the surface stream leave the same cells at once; together they once
    # removed more pigment than the cells held, and the shortfall was made up from nothing.
    sheet = studio.sheets["painting"]
    sheet.water[30:98, 30:98] = 0.05
    sheet.water[58:70, 58:70] = 10.0
    sheet.suspended[0, 58:70, 58:70] = 60.0
    sheet._used.add(0)
    before = pigment_on_sheet(studio)
    studio.wait(5)
    assert pigment_on_sheet(studio) == pytest.approx(before, rel=1e-4)


def test_flow_alone_conserves_water(studio: Studio) -> None:
    sheet = studio.sheets["painting"]
    sheet.parameters = dataclasses.replace(sheet.parameters, evaporation_rate=0.0, absorption_rate=0.0)
    lay_wet_patch(studio)
    before = float(sheet.water.sum())
    studio.wait(5)
    assert float(sheet.water.sum()) == pytest.approx(before, rel=1e-4)


def test_a_drying_film_does_not_gather_into_drops(studio: Studio) -> None:
    lay_wet_patch(studio)
    deepest = float(studio.sheets["painting"].water.max())
    studio.wait(15)
    assert float(studio.sheets["painting"].water.max()) <= 1.1 * deepest


def test_brush_and_sheet_together_conserve_pigment(studio: Studio) -> None:
    studio.load_brush("round", 12, {"cadmium_red": 4.0}, 1.0)
    studio.stroke("painting", [[30, 64], [98, 64]], 120, smooth=False)
    studio.load_brush("round", 12, {"french_ultramarine": 6.0}, 0.03)  # nearly empty: it can give very little
    before = pigment_on_sheet(studio) + pigment_in_brush(studio)
    studio.stroke("painting", [[30, 66], [98, 66]], 120, smooth=False)
    assert pigment_on_sheet(studio) + pigment_in_brush(studio) == pytest.approx(before, rel=0.01)


@pytest.mark.parametrize(("start", "end", "sign"), [(40, 100, 1), (88, 28, -1)])
def test_a_stroke_carries_wet_paint_the_way_it_travels(studio: Studio, start: int, end: int, sign: int) -> None:
    studio.load_brush("round", 10, {"cadmium_red": 4.0}, 1.0)
    studio.stroke("painting", [[64, 64]], 100, smooth=False, dwell=0.6)
    sheet = studio.sheets["painting"]

    def centre_of_paint() -> float:
        paint = sheet.suspended[0] + sheet.deposited[0]
        return float((paint * sheet._xs).sum() / paint.sum())

    before = centre_of_paint()
    studio.load_brush("flat", 9, {}, 0.4)
    studio.stroke("painting", [[start, 64, 0.9], [end, 64, 0.9]], 120, smooth=False)
    assert sign * (centre_of_paint() - before) > 2.0


def test_brush_running_dry_leaves_streaks_along_the_stroke(studio: Studio) -> None:
    # Without hairs a dry brush skipped on the grain of the paper only, which leaves speckle
    # with no direction: every line along the stroke carried about the same paint.
    studio.load_brush("flat", 14, {"french_ultramarine": 3.0}, 0.3)
    studio.stroke("painting", [[16, 64, 0.8], [112, 64, 0.8]], 140, smooth=False)
    studio.dry()
    paint_by_line = studio.sheets["painting"].deposited[1, 54:75, 40:104].mean(dim=1)
    assert float(paint_by_line.min()) < 0.25 * float(paint_by_line.max())


def test_streaky_film_from_a_brush_running_low_does_not_gather_into_deep_drops(studio: Studio) -> None:
    # Wicking along damp paper once answered to surface tension as well as to depth, and in a
    # thin film broken by the gaps between hairs it pumped water into drops several washes deep.
    studio.load_brush("round", 9, {"french_ultramarine": 0.5}, 0.6)
    for x in (40, 55, 70, 85):
        studio.stroke("painting", [[x, 12, 0.9], [x + 3, 116, 0.9]], 100, smooth=False)
    sheet = studio.sheets["painting"]
    deepest_laid = float(sheet.water.max())
    for _ in range(10):
        studio.wait(4)
        assert float(sheet.water.max()) <= 1.1 * deepest_laid


def test_wash_rows_that_barely_touch_do_not_pile_into_deep_drops(studio: Studio) -> None:
    # Uneven sizing leaves thin dry lines between rows that only just meet. Pool-scale surface
    # tension, measured across those lines, once pumped the wash into drops twenty washes deep.
    sheet = studio.sheets["painting"]
    for y in (20, 60, 100):
        studio.load_brush("mop", 22, {"french_ultramarine": 0.5}, 1.0)
        studio.stroke("painting", [[-10, y, 0.9], [138, y, 0.9]], 280, smooth=False)
    for _ in range(10):
        studio.wait(4)
        assert float(sheet.water.max()) < 2.0


def test_flat_brush_ends_its_stroke_square(studio: Studio) -> None:
    # A flat brush once left the same round-ended mark as a round one, so no plane could have a corner.
    studio.load_brush("flat", 10, {"french_ultramarine": 1.0}, 1.0)
    studio.stroke("painting", [[40, 64, 1.0], [80, 64, 1.0]], 120, smooth=False)
    water = studio.sheets["painting"].water
    assert float(water[64 + 7, 78]) > 0.1  # the full width is laid right up to the end of the stroke
    assert float(water[64, 80 + 7]) == 0.0  # and nothing beyond it, where a round tip would reach


def test_loaded_passage_runs_down_a_tilted_sheet(studio: Studio) -> None:
    # Tilt once only biased the flow inside a puddle; its lower edge held as firmly as on a level sheet.
    def lowest_painted_row(tilt: float) -> int:
        sheet = studio.sheets["painting"]
        for field in (sheet.water, sheet.saturation, sheet.suspended, sheet.deposited):
            field.zero_()
        studio.tilt("painting", 0.0, tilt)
        studio.load_brush("round", 8, {"french_ultramarine": 1.0}, 1.0)
        studio.stroke("painting", [[30, 30, 0.9], [98, 30, 0.9]], 110, smooth=False)
        studio.stroke("painting", [[64, 34]], 100, smooth=False, dwell=3.0)
        studio.wait(30)
        return int((sheet.water + sheet.saturation > 0).any(dim=1).nonzero().max())

    assert lowest_painted_row(0.2) >= lowest_painted_row(0.0) + 6


def test_thick_wet_paint_does_not_settle_into_a_checkerboard(studio: Studio) -> None:
    # The surface stream spreads thick paint fast. Unlimited, it overshot from cell to cell in each
    # substep and left alternate cells light and dark across every passage of strong colour.
    sheet = studio.sheets["painting"]
    sheet.water[24:104, 24:104] = 0.9
    sheet.suspended[0, 24:104, 24:104] = 1.8
    sheet.suspended[1, 24:104, 24:64] = 1.2
    sheet._used.update((0, 1))
    sheet.advance(8.0)
    paint = (sheet.suspended + sheet.deposited).sum(0)[34:94, 34:94]
    alternate = torch.ones_like(paint)
    alternate[::2, 1::2] = -1
    alternate[1::2, ::2] = -1
    local = paint - torch.nn.functional.avg_pool2d(paint[None, None], 3, 1, 1)[0, 0]
    assert float((local * alternate)[2:-2, 2:-2].mean().abs() / paint.mean()) < 0.01


def test_stroke_on_dry_paper_dries_darker_at_its_edge(studio: Studio) -> None:
    # Water must keep reaching the edge of a wash as it dries there, carrying pigment with it.
    # With too little of that flow a stroke dried as a flat stamp, paler at its edge than its middle.
    studio.load_brush("flat", 14, {"french_ultramarine": 1.0}, 1.0)
    studio.stroke("painting", [[20, 64, 1.0], [108, 64, 1.0]], 110, smooth=False)
    studio.dry()
    across = studio.sheets["painting"].deposited[1, 48:80, 36:92].mean(dim=1)
    assert float(across[:6].max()) > 1.15 * float(across[12:20].mean())


def laid_water(studio: Studio, kind: str, hair: str = "") -> torch.Tensor:
    """Water left by one level stroke of a full brush, from x = 40 to x = 88 at y = 64."""
    sheet = studio.sheets["painting"]
    for field in (sheet.water, sheet.saturation, sheet.suspended, sheet.deposited):
        field.zero_()
    studio.load_brush(kind, 10, {"french_ultramarine": 1.0}, 1.0, hair=hair)
    studio.stroke("painting", [[40, 64, 1.0], [88, 64, 1.0]], 120, smooth=False)
    return sheet.water.clone()


def test_shape_of_the_head_sets_how_a_stroke_ends(studio: Studio) -> None:
    # Every flat head once ended the same way. Just past the end of the stroke, at the corner
    # of the head: a square end reaches it, a rounded end does not, and a slanted end reaches
    # it on one side of the stroke only.
    upper, lower = (64 - 9, 90), (64 + 9, 90)
    flat = laid_water(studio, "flat")
    assert float(flat[upper]) > 0.1 and float(flat[lower]) > 0.1
    filbert = laid_water(studio, "filbert")
    assert float(filbert[upper]) < 0.5 * float(flat[upper]) and float(filbert[lower]) < 0.5 * float(flat[lower])
    angular = laid_water(studio, "angular")
    assert (float(angular[upper]) > 0.1) != (float(angular[lower]) > 0.1)


@pytest.mark.parametrize(("head", "twist"), [("round", 0), ("sword", -48)])
def test_raised_paper_does_not_clip_a_large_press(studio: Studio, head: str, twist: int) -> None:
    sheet = studio.sheets["painting"]
    sheet.cockle.fill_(1)
    sheet.tooth.fill_(1)
    studio.load_brush(head, 36, {"french_ultramarine": 1}, 1)
    brush = studio.brush
    assert brush is not None
    contact = brush.contact(1, 0, twist=twist)

    def footprint(margin: float) -> torch.Tensor:
        press = torch.zeros_like(sheet.water)
        rows, columns, coverage = sheet._coverage(
            press.new_tensor([[64, 64]]),
            press.new_tensor([brush.size]),
            contact.softness,
            irregular=True,
            margin=margin,
            contact=contact,
            heading=press.new_tensor([1, 0]),
        )
        press[rows, columns] = coverage
        return press

    torch.testing.assert_close(footprint(0), footprint(10))


def test_comber_leaves_bare_lines_even_when_full(studio: Studio) -> None:
    # A comber's hairs stand apart whatever it holds; a flat brush of the same size lays an unbroken band.
    def emptiest_line(kind: str) -> float:
        across = laid_water(studio, kind)[56:73, 48:80].mean(dim=1)
        return float(across.min() / across.max())

    assert emptiest_line("flat") > 0.6
    assert emptiest_line("comber") < 0.3


@pytest.mark.parametrize("head", ["comber", "fan"])
def test_separate_tufts_leave_several_tracks_across_the_head(studio: Studio, head: str) -> None:
    # With the same random clumps as a flat, all the gaps could fall at one end of the brush.
    for seed in (6, 13, 53):
        studio.seed, studio.loads = seed, 0
        wet = laid_water(studio, head)[52:77, 44:85] > 0.05
        tracks = (~wet[:-1] & wet[1:]).sum(dim=0)
        assert int(tracks.median()) >= 3


def test_stippler_dab_breaks_in_both_directions(studio: Studio) -> None:
    # A single row of hairs left parallel stripes even when the brush never moved.
    studio.load_brush("stippler", 16, {"cadmium_red": 1.5}, 1.0)
    studio.stroke("painting", [[64, 64, 1]], 120, smooth=False)
    dots = paint(studio, 0)[54:75, 54:75] > 0.04
    assert 0.25 < float(dots.float().mean()) < 0.75
    for axis in (0, 1):
        assert float(dots.diff(dim=axis).float().mean()) > 0.15


def test_a_fast_stippler_leaves_a_broken_mark_through_the_middle(studio: Studio) -> None:
    # Interpolating across nearby gaps before deciding which tufts touched
    # used to leave only flecks at the two ends of the stroke.
    studio.load_brush("stippler", 12, {"cadmium_red": 2.2}, 0.75)
    studio.stroke("painting", [[20, 64, 0.9], [108, 64, 0.9]], 900, smooth=False)
    middle = paint(studio, 0)[52:77, 36:92] > 0.02
    assert float(middle.any(0).float().mean()) > 0.5
    assert float(middle.float().mean()) < 0.5


def test_squirrel_carries_a_wash_further_than_synthetic(studio: Studio) -> None:
    # The hair decides how much water a brush of a given size holds, and so how far it paints.
    def left_in_brush(hair: str) -> float:
        laid_water(studio, "round", hair)
        brush = studio.brush
        assert brush is not None
        for _ in range(4):
            studio.stroke("painting", [[20, 30, 1.0], [108, 30, 1.0]], 120, smooth=False)
        return brush.fullness

    assert left_in_brush("squirrel") > left_in_brush("red_sable") > left_in_brush("golden_synthetic")


def stroke_with(studio: Studio, kind: str, **held: float) -> torch.Tensor:
    """Water left by one level stroke from x = 30 to x = 98 at y = 64, with the brush held a given way."""
    sheet = studio.sheets["painting"]
    for field in (sheet.water, sheet.saturation, sheet.suspended, sheet.deposited):
        field.zero_()
    studio.load_brush(kind, 9, {"french_ultramarine": 1.0}, 0.8)
    studio.stroke("painting", [{"x": 30, "y": 64, **held}, {"x": 98, "y": 64, **held}], 120, smooth=False)
    return sheet.water.clone()


def test_flat_head_turned_end_on_draws_a_line(studio: Studio) -> None:
    # The edge of a flat head was always square to its travel, so it could only draw at full width.
    def width(twist: float) -> int:
        return int((stroke_with(studio, "flat", twist=twist)[:, 64] > 0.05).sum())

    assert width(90.0) < 0.5 * width(0.0)


@pytest.mark.parametrize("timed", [False, True])
def test_fast_stroke_reaches_its_last_point(studio: Studio, timed: bool) -> None:
    # A 0.24 second stroke used to lose the last 16 pixels when rounded to two clock ticks.
    studio.load_brush("flat", 4, {"cadmium_red": 1.0}, 1.0)
    path: list[dict[str, float]] = [{"x": 16, "y": 64}, {"x": 112, "y": 64}]
    if timed:
        path[0]["t"], path[1]["t"] = 0.0, 0.24
    studio.stroke("painting", path, 400, smooth=False)
    assert float(studio.sheets["painting"].water[64, 112]) > 0.1
    assert studio.clock == pytest.approx(0.24, abs=0.05)


@pytest.mark.parametrize("head", ["round", "flat", "filbert", "sword"])
def test_a_fast_change_of_hold_shapes_both_ends_within_one_tick(studio: Studio, head: str) -> None:
    studio.load_brush(head, 9, {"cadmium_red": 1.5}, 1)
    path = [
        {"x": 28, "y": 64, "pressure": 1, "angle": 0 if head == "round" else 45},
        {
            "x": 100,
            "y": 64,
            "pressure": 1,
            "angle": 90 if head == "round" else 45,
            "twist": 51 if head == "sword" else 90,
        },
    ]
    studio.stroke("painting", path, 720, smooth=False)
    width = (paint(studio, 0) > 0.025).sum(0)
    start, end = int(width[36:44].median()), int(width[86:94].median())
    assert studio.clock == pytest.approx(0.1)
    assert end > start + 4 if head == "round" else start > end + 4


def test_smoothing_does_not_move_the_brush_during_a_pause() -> None:
    path = [
        {"x": 16, "y": 64, "t": 0},
        {"x": 80, "y": 64, "t": 0.4},
        {"x": 80, "y": 64, "t": 1.4},
        {"x": 80, "y": 112, "t": 1.8},
    ]
    traced = trace_journey(path, smooth=True, speed=120, dwell=0.3)
    resting = journey_between(traced, 0.5, 1.3)
    assert (resting[:, :2] == [80, 64]).all()


@pytest.mark.parametrize("head,size,twist", [("rigger", 0.5, 0), ("flat", 1.0, 90), ("fan", 4.0, 90)])
def test_a_fine_wet_line_between_pixel_centres_still_touches_the_sheet(
    studio: Studio, head: str, size: float, twist: float
) -> None:
    # Compare the same part of the same paper with a fresh, identical load.
    def line(painter: Studio, y: float) -> torch.Tensor:
        painter.load_brush(head, size, {"cadmium_red": 1.0}, 1.0)
        path = [{"x": x, "y": y, "pressure": 1, "twist": twist} for x in (24, 104)]
        painter.stroke("painting", path, 100, smooth=False)
        return paint(painter, 0)[:, 28:101].sum(0)

    on_row = line(deepcopy(studio), 64.0)
    between = line(studio, 64.5)
    assert float(between.min()) > 0
    assert float(between.sum()) == pytest.approx(float(on_row.sum()), rel=0.2)


@pytest.mark.parametrize("head", ["flat", "fan", "filbert", "sword"])
def test_a_fine_dab_does_not_stretch_along_the_blade(studio: Studio, head: str) -> None:
    studio.load_brush(head, 0.5, {"cadmium_red": 1}, 1.0)
    studio.stroke("painting", [{"x": 64.5, "y": 64.5, "pressure": 1, "angle": 0}], 120, smooth=False)
    pigment = paint(studio, 0)
    assert float(pigment.sum()) > 0
    # The sword's cut can extend vertically. All four blades lie across the same two columns.
    assert float(pigment[:, 64:66].sum()) == pytest.approx(float(pigment.sum()), rel=0.01)


@pytest.mark.parametrize("arrival", [0.4, 0.08])
def test_a_flat_holds_its_direction_during_a_pause(studio: Studio, arrival: float) -> None:
    studio.load_brush("flat", 12, {"cadmium_red": 1}, 1.0)
    path = [{"x": x, "y": 64, "t": t} for x, t in ((24, 0), (80, arrival), (80, arrival + 1))]
    studio.stroke("painting", path, 120, smooth=True)
    assert float(paint(studio, 0)[:, 88:].sum()) < 0.01


@pytest.mark.parametrize("head,angle,twist", [("sword", 45, 0), ("flat", 90, 30)])
def test_a_small_change_of_hold_does_not_change_the_shape_of_a_dab(
    studio: Studio, head: str, angle: float, twist: float
) -> None:
    def dab(lean: float, turn: float) -> torch.Tensor:
        studio.loads = 0
        studio.load_brush(head, 20, {}, 1.0)
        sheet = studio.sheets["painting"]
        sheet.water.zero_()
        sheet.saturation.zero_()
        point = {"x": 64, "y": 64, "pressure": 1, "angle": lean, "twist": turn}
        studio.stroke("painting", [point], 120, smooth=False, dwell=0.1)
        return sheet.water.clone()

    start = dab(angle, twist)
    turned = dab(angle - 0.01, twist + 0.01)
    assert float((start - turned).abs().sum()) < 0.01 * float(start.sum())


def test_round_brush_laid_over_draws_broader_and_drier_than_upright(studio: Studio) -> None:
    # A brush could only be held one way. Upright it should draw a narrow wet line with its
    # point; laid over, a broad mark with its side that leaves less water where it touches.
    upright, laid_over = stroke_with(studio, "round", angle=0.0), stroke_with(studio, "round", angle=90.0)
    assert int((laid_over[:, 64] > 0).sum()) > 1.5 * int((upright[:, 64] > 0).sum())
    assert float(laid_over[laid_over > 0].mean()) < 0.7 * float(upright[upright > 0].mean())


def test_pause_in_a_stroke_leaves_more_paint_where_the_brush_rested(studio: Studio) -> None:
    # A stroke had one speed. With times, the brush can rest, and a resting brush goes on giving up paint.
    sheet = studio.sheets["painting"]
    studio.load_brush("round", 8, {"french_ultramarine": 1.0}, 1.0)
    journey = [
        {"x": 24, "y": 64, "t": 0.0},
        {"x": 64, "y": 64, "t": 0.4},
        {"x": 64, "y": 64, "t": 3.4},
        {"x": 104, "y": 64, "t": 3.8},
    ]
    before = studio.clock
    studio.stroke("painting", journey, 120, smooth=False)
    assert studio.clock - before == pytest.approx(3.8, abs=0.11)
    paint = (sheet.suspended + sheet.deposited)[1]
    assert float(paint[58:71, 58:71].sum()) > 1.5 * float(paint[58:71, 30:43].sum())


def paint(studio: Studio, pigment: int) -> torch.Tensor:
    sheet = studio.sheets["painting"]
    return sheet.suspended[pigment] + sheet.deposited[pigment]


@pytest.mark.parametrize(("wet", "unbroken"), [(True, True), (False, False)])
def test_thick_paint_from_a_drained_brush_breaks_on_dry_paper_and_not_on_a_wet_film(
    studio: Studio, wet: bool, unbroken: bool
) -> None:
    # Thick paint on a half-drained brush is a dry-brush load. It was laid the same way into a
    # wet wash, catching only the peaks of the grain: charging the way painters do it left beads.
    if wet:
        lay_wet_patch(studio)
        studio.wait_for_film("painting", 64, 64, 0.12, 300)
    studio.load_brush("round", 6, {"cadmium_red": 5.0}, 1.0)
    studio.drain(0.5)
    studio.stroke("painting", [[34, 64, 0.7], [94, 64, 0.7]], 90, smooth=False)
    line = paint(studio, 0)[62:67, 40:80].mean(dim=0)
    bare = float((line < 0.3 * line.median()).float().mean())
    assert (bare == 0.0) == unbroken


def test_drained_brush_lifts_paint_from_a_wash_that_is_losing_its_shine(studio: Studio) -> None:
    # A damp brush soaked up water only from a film deeper than the one it would lay, so on a
    # thin film it took nothing, and what it loosened it left where it was.
    for y in (40, 64, 88):
        studio.load_brush("mop", 16, {"french_ultramarine": 1.5}, 1.0)
        studio.stroke("painting", [[24, y], [104, y]], 120, smooth=False)
    studio.wait_for_film("painting", 64, 64, 0.12, 400)
    for _ in range(2):
        studio.load_brush("round", 3, {}, 1.0)
        studio.drain(0.2)
        studio.stroke("painting", [[64, 36, 0.8], [64, 92, 0.8]], 120, smooth=False)
    brush = studio.brush
    assert brush is not None
    assert brush.concentration[1] * brush.reservoir > 5.0
    studio.dry()
    blue = paint(studio, 1)
    assert float(blue[44:86, 63:66].mean()) < 0.8 * float(blue[44:86, 76:84].mean())


def test_scrubbing_paint_that_hardly_stains_lifts_no_more_than_lies_on_the_paper() -> None:
    # A brush loosens settled pigment in proportion to how firmly it scrubs over how strongly the paint stains.
    # A paint that stained less than the brush scrubbed was asked to give up more than lay on the paper: the paper
    # was left holding less than none, and the clamps that followed made up the difference from nothing.
    faint = dataclasses.replace(PIGMENTS["french_ultramarine"], name="faint_stain", staining=0.1)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    sheet = Sheet(generate_paper(SIZE, SIZE, 3, device), [faint])
    studio = Studio({"painting": sheet}, ["faint_stain"])
    sheet.deposited[0, 52:77, 24:105] = 2.0
    sheet._used.add(0)
    studio.load_brush("flat", 10, {}, 0.3, hair="badger")
    before = pigment_on_sheet(studio) + pigment_in_brush(studio)
    for _ in range(3):
        studio.stroke("painting", [[24, 64, 1.0], [104, 64, 1.0]], 60, smooth=False)
    studio.wait(5)
    assert pigment_on_sheet(studio) + pigment_in_brush(studio) == pytest.approx(before, rel=1e-4)


def test_damp_brush_draws_one_wet_colour_into_the_next(studio: Studio) -> None:
    # The brush moved wet paint only about its own width, so no amount of stroking across a
    # join, or stirring in standing water, mixed two colours.
    for name, left, right in (("cadmium_red", 20, 60), ("french_ultramarine", 68, 108)):
        for y in (48, 64, 80):
            studio.load_brush("round", 10, {name: 2.0}, 1.0)
            studio.stroke("painting", [[left, y], [right, y]], 120, smooth=False)
    beyond = (slice(56, 73), slice(78, 100))
    before = float(paint(studio, 0)[beyond].sum())
    studio.load_brush("round", 9, {}, 1.0)
    studio.drain(0.6)
    studio.stroke("painting", [[30, 64, 0.9], [100, 64, 0.9]], 110, smooth=False)
    assert float(paint(studio, 0)[beyond].sum()) > before + 20.0


def test_granulating_paint_gathers_in_the_hollows_of_the_grain(studio: Studio) -> None:
    sheet = studio.sheets["painting"]
    for y in (40, 64, 88):
        studio.load_brush("mop", 16, {"cadmium_red": 1.0, "french_ultramarine": 1.0}, 1.0)
        studio.stroke("painting", [[24, y], [104, y]], 120, smooth=False)
    studio.dry()
    region = (slice(50, 80), slice(40, 90))
    tooth = sheet.tooth[region]

    def gathering(pigment: int) -> float:
        amount = paint(studio, pigment)[region]
        return float(amount[tooth < 0.4].mean() / amount[tooth > 0.6].mean())

    # Ultramarine granulates and cadmium red hardly does.
    assert gathering(1) > 1.25
    assert gathering(1) > gathering(0) + 0.1


def test_granulating_paint_in_an_ordinary_wash_stays_where_it_settles(studio: Studio) -> None:
    # With nothing to stop it in a thin film, the rolling of settled paint into the hollows
    # turned a plain flat wash of ultramarine into coarse blotches and hid the blooms in it.
    sheet = studio.sheets["painting"]
    for y in (36, 58, 80):
        studio.load_brush("flat", 12, {"french_ultramarine": 0.8}, 1.0)
        studio.stroke("painting", [[24, y, 0.9], [104, y, 0.9]], 150, smooth=False)
    assert sheet.wetness_at(64, 58)["film"] < 0.7
    studio.dry()
    region = (slice(40, 76), slice(34, 94))
    tooth, amount = sheet.tooth[region], paint(studio, 1)[region]
    assert float(amount[tooth < 0.4].mean() / amount[tooth > 0.6].mean()) < 1.25


def mask_disc(studio: Studio, radius: float = 10.0) -> None:
    studio.mask("painting", [[64, 64]], radius)


def paint_within(studio: Studio, radius: float) -> float:
    sheet = studio.sheets["painting"]
    ys, xs = torch.meshgrid(torch.arange(SIZE), torch.arange(SIZE), indexing="ij")
    inside = ((xs - 64) ** 2 + (ys - 64) ** 2 <= radius**2).to(sheet.deposited.device)
    return float(((sheet.deposited + sheet.suspended) * inside).sum())


def test_masking_fluid_keeps_the_paper_under_it_clean_through_a_wash(studio: Studio) -> None:
    mask_disc(studio)
    lay_wet_patch(studio)
    studio.dry()
    studio.unmask("painting")
    sheet = studio.sheets["painting"]
    assert paint_within(studio, 6) == pytest.approx(0.0, abs=1e-6)
    assert pigment_on_sheet(studio) > 0
    assert float(sheet.mask.sum()) == 0.0 and float(sheet.mask_pigment.sum()) == 0.0


def test_no_film_stands_on_paper_sealed_by_masking_fluid(studio: Studio) -> None:
    mask_disc(studio)
    lay_wet_patch(studio)
    studio.wait(3)
    sheet = studio.sheets["painting"]
    assert float(sheet.water[58:71, 58:71].max()) == 0.0
    assert float(sheet.mask_water[58:71, 58:71].sum()) > 0.0


def test_paint_under_masking_fluid_is_kept_when_it_is_removed(studio: Studio) -> None:
    lay_wet_patch(studio)
    studio.dry()
    under = paint_within(studio, 6)
    mask_disc(studio)
    for y in (40, 64, 88):
        studio.load_brush("mop", 16, {"cadmium_red": 2.0}, 1.0)
        studio.stroke("painting", [[24, y], [104, y]], 120, smooth=False)
    studio.dry()
    studio.unmask("painting")
    assert paint_within(studio, 6) == pytest.approx(under, rel=1e-4)


def test_masking_fluid_put_into_wet_paint_seals_nothing(studio: Studio) -> None:
    lay_wet_patch(studio)
    mask_disc(studio)
    assert float(studio.sheets["painting"].mask[58:71, 58:71].max()) == 0.0


def test_pigment_is_conserved_when_paint_lands_on_masking_fluid(studio: Studio) -> None:
    sheet = studio.sheets["painting"]
    mask_disc(studio, 20.0)
    studio.load_brush("round", 10, {"french_ultramarine": 1.5}, 1.0)
    before = pigment_in_brush(studio)
    studio.stroke("painting", [[30, 64], [98, 64]], 60, smooth=False)
    given = before - pigment_in_brush(studio)
    on_sheet = pigment_on_sheet(studio) + float(sheet.mask_pigment.sum())
    assert on_sheet == pytest.approx(given, rel=1e-3)
    assert float(sheet.mask_pigment.sum()) > 0.0


def test_a_sheet_saved_before_masking_fluid_existed_still_loads(studio: Studio) -> None:
    sheet = studio.sheets["painting"]
    lay_wet_patch(studio)
    state = {name: value for name, value in sheet.state().items() if name not in sheet.OPTIONAL_STATE_FIELDS}
    sheet.mask.fill_(1.0)
    sheet.load_state(state)
    assert float(sheet.mask.sum()) == 0.0


def test_fixative_takes_neither_under_a_film_of_water_nor_on_masking_fluid(studio: Studio) -> None:
    mask_disc(studio)
    lay_wet_patch(studio)
    studio.fix("painting")
    fixative = studio.sheets["painting"].fixative
    assert float(fixative[60:69, 60:69].max()) == 0.0  # sealed by the fluid
    assert float(fixative[40, 40]) == 0.0  # under the wet patch
    assert float(fixative[5, 5]) == 1.0


def test_a_sheet_saved_before_fixative_existed_still_loads(studio: Studio) -> None:
    sheet = studio.sheets["painting"]
    lay_wet_patch(studio)
    state = {name: value for name, value in sheet.state().items() if name != "fixative"}
    sheet.fixative.fill_(1.0)
    sheet.load_state(state)
    assert float(sheet.fixative.sum()) == 0.0


def test_masking_fluid_laid_with_falling_pressure_tapers(studio: Studio) -> None:
    studio.mask("painting", [[20, 64, 1.0], [108, 64, 0.0]], 10.0)
    sealed = studio.sheets["painting"].mask >= 0.5
    assert int(sealed[:, 28].sum()) > 2 * int(sealed[:, 100].sum()) > 0


def test_the_finest_ring_of_masking_fluid_keeps_out_water_from_every_side(studio: Studio) -> None:
    """A circle of fluid at the smallest radius and no pressure, so every angle is met, with deep water against it
    outside and a thin film on damp paper inside, which takes in any water that finds a gap. Measured: the water
    inside gains 3e-5 in 2 s; with the narrowest fluid at radius 1.0 it gained 13.7."""
    sheet = studio.sheets["painting"]
    sheet.parameters = dataclasses.replace(sheet.parameters, evaporation_rate=0.0, absorption_rate=0.0)
    turns = [2 * math.pi * step / 96 for step in range(97)]
    studio.mask("painting", [[64 + 30 * math.cos(turn), 64 + 30 * math.sin(turn), 0.0] for turn in turns], 0.5)
    open_paper = sheet.mask < MASK_SEALED
    inside = (torch.hypot(sheet._xs - 64, sheet._ys - 64) < 30) & open_paper
    sheet.water[inside] = 0.05
    sheet.water[~inside & open_paper] = 1.0
    sheet.saturation.copy_(sheet.capacity)
    before = float(sheet.water[inside].sum())
    studio.wait(2)
    assert float(sheet.water[inside].sum()) < before + 0.1


def test_a_sheet_saved_before_crisp_marks_existed_still_loads(studio: Studio) -> None:
    sheet = studio.sheets["painting"]
    mask_disc(studio)
    # On CPU the state tensors share storage with the sheet until saved.
    state = {name: value.clone() for name, value in sheet.state().items() if name != "crisp"}
    sheet.mask.zero_()
    sheet.load_state(state)
    assert float(sheet.mask.sum()) > 0.0 and not bool(sheet.crisp.any())
    torch.testing.assert_close(sheet.mask.cpu(), state["mask"])


def test_a_wash_saved_before_currents_resumes_at_rest(studio: Studio) -> None:
    sheet = studio.sheets["painting"]
    lay_wet_patch(studio)
    state = {name: value.clone() for name, value in sheet.state().items() if name not in ("momentum", "displacement")}
    assert sheet.momentum.any() and sheet.displacement.any()
    sheet.water.zero_()
    sheet.suspended.zero_()
    sheet.load_state(state)
    assert not sheet.momentum.any() and not sheet.displacement.any()
    torch.testing.assert_close(sheet.water.cpu(), state["water"])
    torch.testing.assert_close(sheet.suspended.cpu(), state["suspended"])


INKS = ["carbon_ink", "soluble_ink"]


def ink_studio() -> Studio:
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    palette = [*INKS, "burnt_sienna"]
    sheet = Sheet(generate_paper(SIZE, SIZE, 3, device), [PIGMENTS[name] for name in palette])
    return Studio({"painting": sheet}, palette)


def test_a_pen_line_lays_the_same_ink_from_its_start_to_its_end() -> None:
    """A line one pixel wide holds its full ink in one row, in every column from its first point to its last, however
    fast it is drawn. Measured: 2.0 in each of its 101 columns, at both speeds."""
    for speed in (120, 2000):
        studio = ink_studio()
        studio.pen("painting", [[14, 64], [114, 64]], 1.0, {"carbon_ink": 2.0}, speed, smooth=False)
        ink = studio.sheets["painting"].deposited[0]
        per_column = ink[:, 14:115].sum(dim=0)
        assert 1.96 <= float(per_column.min()) <= float(per_column.max()) <= 2.04
        assert float(ink[64].sum()) == pytest.approx(float(ink.sum()))


@pytest.mark.parametrize("wash", [{}, {"burnt_sienna": 0.6}])
def test_carbon_ink_stays_put_under_a_wash_and_soluble_ink_runs_into_it(wash: dict[str, float]) -> None:
    """A line of each ink, one wash laid over both, clear or coloured, then dried. Under the clear wash, measured:
    carbon_ink keeps 0.992 of its ink on its line and 0.005 lies more than 2 px from it; soluble_ink keeps 0.14 on its
    line and 0.63 has run beyond 2 px. Under a burnt sienna wash: 0.993 and 0.004 for carbon_ink, 0.17 and 0.57 for soluble_ink, which a coloured wash
    dissolves as a clear one does."""
    studio = ink_studio()
    sheet = studio.sheets["painting"]
    lines = {"carbon_ink": 56, "soluble_ink": 72}
    for name, row in lines.items():
        studio.pen("painting", [[30, row], [98, row]], 1.0, {name: 2.0}, 120, smooth=False)
    laid = sheet.deposited.clone()
    studio.load_brush("mop", 16, wash, 1.0)
    studio.stroke("painting", [[20, 64], [108, 64]], 120, smooth=False)
    studio.dry()
    ink = sheet.deposited + sheet.suspended + sheet.buried

    def shares(name: str) -> tuple[float, float]:
        """Share of the ink laid that is still on the line, and the share more than 2 px from it."""
        index = INKS.index(name)
        total = float(laid[index].sum())
        away = (sheet._ys - lines[name]).abs() > 2
        return float(ink[index][laid[index] > 0].sum()) / total, float(ink[index][away].sum()) / total

    kept, beyond = shares("carbon_ink")
    assert kept > 0.97 and beyond < 0.02
    kept, beyond = shares("soluble_ink")
    assert kept < 0.5 and beyond > 0.3
