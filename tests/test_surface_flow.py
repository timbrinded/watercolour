"""The law the film of water on the paper flows by."""

import dataclasses
import math
import statistics

import pytest
import torch

from watercolor import accelerator
from watercolor.paper import generate_paper
from watercolor.pigments import PIGMENTS
from watercolor.rendering import render
from watercolor.simulation import SHINE_DEPTH, Sheet, SheetBatch, SimulationParameters
from watercolor.studio import Studio

# The film neither evaporates nor soaks away, so only its flow changes it.
STILL = dataclasses.replace(
    SimulationParameters(), evaporation_rate=0.0, absorption_rate=0.0, paper_evaporation_rate=0.0
)


def pool() -> tuple[Sheet, Studio]:
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    palette = ["quinacridone_rose", "phthalo_turquoise", "cobalt_blue"]
    sheet = Sheet(generate_paper(96, 128, 3, device), [PIGMENTS[name] for name in palette], STILL)
    sheet.water[6:90, 6:122] = 1.0
    return sheet, Studio({"painting": sheet}, palette)


def centres(sheet: Sheet) -> torch.Tensor:
    paint = sheet.suspended + sheet.deposited
    return (paint * sheet._xs).sum((1, 2)) / paint.sum((1, 2)).clamp(min=1e-9)


@pytest.mark.parametrize(
    "device", [torch.device("cpu"), *(torch.device("cuda", i) for i in range(torch.cuda.device_count()))]
)
@pytest.mark.parametrize("moving", [False, True])
def test_accelerated_wash_matches_the_torch_solver(
    monkeypatch: pytest.MonkeyPatch, device: torch.device, moving: bool
) -> None:
    """A cropped wash on a tilted board, and a current meeting a masked edge."""
    pigments = [PIGMENTS[name] for name in ("cobalt_blue", "cadmium_red", "french_ultramarine")]
    paper = generate_paper(93, 127, 11, device)
    sheet = Sheet(paper, pigments)
    if accelerator.backend(sheet.water.device) is None:
        pytest.skip(f"No accelerator on {device}")
    sheet.tilt = (0.08, -0.05)
    sheet.water[15:73, 0:99] = 0.5 + sheet.tooth[15:73, 0:99]
    sheet.deposited[0, 30:40, 16:24] = 0.5
    sheet.buried[2, 26:58, 10:34] = 0.3
    sheet.suspended[0, 18:63, 2:40] = 0.35
    sheet.suspended[2, 32:71, 46:95] = 0.8
    sheet._used.update((0, 2))
    if moving:
        sheet.mask[24:65, 45] = 1.0
        sheet.mask_pigment[2, 27:39, 45] = 0.2
        sheet.water[24:65, 45] = 0
        sheet.crisp[24:65, 45] = True
        sheet.momentum[1, 31:61, 24:42] = 1.5
        sheet.displacement[27:56, 40:43] = 0.3
    reference = Sheet(paper, pigments)
    reference.tilt = sheet.tilt
    reference.load_state(sheet.state())
    selected = torch.cuda.current_device() if device.type == "cuda" else None
    sheet.advance(0.3)
    picture = render(sheet)
    if selected is not None:
        assert torch.cuda.current_device() == selected
    monkeypatch.setattr(accelerator, "backend", lambda device: None)
    reference.advance(0.3)
    assert torch.equal(picture.view(torch.uint8), render(reference).view(torch.uint8))
    for name, expected in reference.state().items():
        assert torch.equal(getattr(sheet, name).cpu().view(torch.uint8), expected.view(torch.uint8)), name


def test_a_small_wave_travels_at_the_shallow_water_speed() -> None:
    """A ridge splits into two waves. Quadrupling the free depth doubles their speed."""
    # Isolate the disturbance from drag, slow levelling and the relief of the paper.
    parameters = dataclasses.replace(STILL, bottom_drag=0.0, flow_rate=0.0)
    for depth in (0.25, 1.0):
        sheet, _ = pool()
        sheet.parameters = parameters
        middle = sheet.width // 2
        sheet.displacement.copy_(0.004 * torch.exp(-0.5 * ((sheet._xs - middle) / 3) ** 2))
        sheet.water.copy_(SHINE_DEPTH + depth + sheet.displacement)
        sheet.advance(1.0)
        profile = sheet.water.mean(dim=0)
        distance = parameters.wave_speed * math.sqrt(depth)
        assert abs(int(profile[:middle].argmax()) - (middle - distance)) <= 1
        assert abs(int(profile[middle:].argmax()) - distance) <= 1


@pytest.mark.parametrize("direction", [1, -1])
def test_a_sweep_leaves_a_current_with_a_return_flow(direction: int) -> None:
    """Rose in the brush's path and turquoise well outside it move in opposite directions after lift-off."""
    sheet, studio = pool()
    sheet.suspended[0, 45:52, 61:68] = 0.65
    sheet.suspended[1, 27:34, 61:68] = 0.65
    sheet._used.update((0, 1))
    studio.load_brush("round", 9, {"cobalt_blue": 1.4}, 1.0)
    path = [[28, 48, 0.9], [100, 48, 0.9]]
    studio.stroke("painting", path[::direction], 120, smooth=False)
    before = centres(sheet)
    water = sheet.water.sum()
    paint = (sheet.suspended + sheet.deposited).sum((1, 2))
    studio.wait(3)
    rose, turquoise, blue = direction * (centres(sheet) - before)
    assert rose > 5 and blue > 4 and turquoise < -1
    torch.testing.assert_close(sheet.water.sum(), water)
    torch.testing.assert_close((sheet.suspended + sheet.deposited).sum((1, 2)), paint)
    assert sheet.water.min() >= 0 and sheet.suspended.min() >= 0


def test_a_dab_sends_water_out_and_back_beyond_the_hairs() -> None:
    """An isolated spot to the left of the dab moves away first, then back as the surface recovers."""
    sheet, studio = pool()
    sheet.suspended[0, 45:52, 40:47] = 0.65
    sheet._used.add(0)
    studio.load_brush("round", 13, {"cobalt_blue": 1.4}, 1.0)
    studio.stroke("painting", [[64, 48, 0.95]], 100, smooth=False)
    before = centres(sheet)[0]
    studio.wait(0.7)
    outside = centres(sheet)[0]
    assert outside < before - 0.6
    studio.wait(2.3)
    assert centres(sheet)[0] > outside + 0.3


def test_a_current_stops_at_a_mask_and_dies_with_the_film() -> None:
    sheet, studio = pool()
    sheet.mask[:, 64] = 1.0
    sheet.water[:, 64] = 0.0
    studio.load_brush("round", 8, {"cobalt_blue": 1.4}, 1.0)
    studio.stroke("painting", [[22, 48], [54, 48]], 110, smooth=False)
    assert sheet.has_current()
    studio.wait(1)
    assert not sheet.momentum[..., 64:].any() and not sheet.displacement[:, 64:].any()
    assert not sheet.water[:, 64].any() and not sheet.suspended[..., 64:].any()
    sheet.parameters = dataclasses.replace(STILL, evaporation_rate=5.0)
    studio.dry()
    assert not sheet.momentum.any() and not sheet.displacement.any()
    assert not sheet.suspended.any() and sheet.deposited.sum() > 0


def test_a_ripple_levels_at_a_rate_that_goes_as_the_cube_of_the_film_depth() -> None:
    """A film flowing over paper it does not slip on carries h^3 per unit of pressure gradient, so at a fixed
    wavelength a ripple levels at a rate in proportion to the cube of the film's depth (Orchard 1962). 0.8.0 used
    the square: an exponent of 2.0, where this gives 3.0.

    The law shows at the scale of a pool on dry paper, so the ripple is a 5% cosine 32 px long. For each depth a
    level and a rippled sheet of the same paper are advanced together and the ripple is read from their difference,
    so the paper's own relief cancels. The depths stay below a full wash, above which the mobility is capped.
    """
    depths = (0.2, 0.45, 0.9)
    rows, width = 64, 128
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    sheets = []
    for depth in depths:
        level, rippled = (
            Sheet(generate_paper(rows, width, 3, device), [PIGMENTS["french_ultramarine"]], STILL) for _ in range(2)
        )
        level.water.fill_(depth)
        sheets += [level, rippled]
    columns = torch.arange(width, device=device, dtype=torch.float32)
    ripple = torch.cos(math.pi * 8 * (columns + 0.5) / width).expand(rows, width)
    for index, depth in enumerate(depths):
        sheets[2 * index + 1].water.copy_(depth * (1.0 + 0.05 * ripple))
    batch = SheetBatch(sheets)
    inner = (slice(24, 40), slice(24, width - 24))

    def amplitude(index: int) -> float:
        difference = (sheets[2 * index + 1].water - sheets[2 * index].water)[inner]
        return float((difference * ripple[inner]).sum() / (ripple[inner] ** 2).sum())

    # Each rate is the slope of the logarithm of the amplitude, followed until it has fallen by 0.15.
    times = [[0.0] for _ in depths]
    logs = [[math.log(amplitude(index))] for index in range(len(depths))]
    elapsed = 0.0
    while elapsed < 60.0 and any(log[-1] > log[0] - 0.15 for log in logs):
        batch.advance(0.2)
        elapsed += 0.2
        for index, log in enumerate(logs):
            if log[-1] > log[0] - 0.15:
                times[index].append(elapsed)
                log.append(math.log(amplitude(index)))
    rates = [-statistics.linear_regression(t, log).slope for t, log in zip(times, logs)]
    exponents = [
        (math.log(rates[i + 1]) - math.log(rates[i])) / (math.log(depths[i + 1]) - math.log(depths[i]))
        for i in range(2)
    ]
    overall = statistics.linear_regression([math.log(d) for d in depths], [math.log(r) for r in rates]).slope
    # The bounds reach a quarter of the way from the cube toward the square: the square's 2.0 is far outside them.
    assert 2.75 <= overall <= 3.25
    assert all(2.75 <= exponent <= 3.25 for exponent in exponents)
