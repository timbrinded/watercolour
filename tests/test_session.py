"""Rules of a painting session: nothing is taken back, and the limits hold."""

import json
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path
from unittest.mock import Mock

import pytest
import torch

from watercolor.cli import _parser, main
from watercolor.session import Configuration, RuleViolation, Session

STROKE = [
    {"action": "load", "brush": "round", "size": 8, "pigments": {"cobalt_blue": 1.0}, "water": 1.0},
    {"action": "stroke", "path": [[20, 30], [70, 30]]},
]
STROKE_THEN_WAIT = [*STROKE, {"action": "wait", "seconds": 4}]
# Two strokes, then a wait far longer than a test: a command given this is still at work when it is killed.
UNENDING_PASS = [*STROKE, STROKE[1], {"action": "wait", "seconds": 3600}]


def new_session(
    directory: Path, stroke_budget: int | None = 10, pencil_allowed: bool = True, pencil_after_paint: bool = False
) -> Session:
    configuration = Configuration(
        prompt="test",
        size=96,
        seed=1,
        palette=["cobalt_blue"],
        stroke_budget=stroke_budget,
        scrap_allowed=False,
        pencil_allowed=pencil_allowed,
        pencil_after_paint=pencil_after_paint,
    )
    return Session.create(directory / "painting", configuration)


def test_restoring_an_earlier_state_is_refused(tmp_path: Path) -> None:
    session = new_session(tmp_path)
    session.paint(STROKE)
    shutil.copy(session.directory / "state.pt", tmp_path / "earlier.pt")
    session.paint(STROKE)
    shutil.copy(tmp_path / "earlier.pt", session.directory / "state.pt")
    with pytest.raises(RuleViolation):
        Session(session.directory)


def test_a_sparse_painting_resumes_with_every_bit_of_both_sheets(tmp_path: Path) -> None:
    # Neither dimension divides evenly into checkpoint blocks. The last cell,
    # very faint paint, dense layers and signed zeros must all survive a save.
    config = Configuration("shore", 131, 3, ["cobalt_blue", "burnt_sienna"], None, True, True, height=129)
    session = Session.create(tmp_path / "painting", config)
    painting, scrap = session.studio.sheets.values()
    painting.deposited[1, -1, -1] = 1e-40
    painting.fixative.fill_(1.0)
    painting.mask[-1, -1] = 1.0
    painting.crisp[-1, -1] = True
    painting.momentum[0, 0, 0] = -0.0
    scrap.graphite[0, 0] = 0.75
    session.paint([{"action": "tilt", "x": 0.03, "y": -0.04}])
    before = session.studio.sheets
    after = Session(session.directory).studio.sheets
    for name, sheet in before.items():
        assert after[name].tilt == sheet.tilt
        restored = after[name].state()
        for key, field in sheet.state().items():
            assert torch.equal(restored[key].view(torch.uint8), field.view(torch.uint8)), key


def test_a_dense_checkpoint_can_be_continued_and_reopened(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    actions = [{"action": "wait", "seconds": 0.3}, STROKE[0]]
    with monkeypatch.context() as old:
        old.setattr("watercolor.session._pack", torch.Tensor.cpu)
        original = new_session(tmp_path)
        original.paint(STROKE)
        old.setattr(original.studio, "load_brush", Mock(side_effect=KeyboardInterrupt))
        with pytest.raises(KeyboardInterrupt):
            original.paint(actions)
    resumed = Session(original.directory)
    assert resumed.studio.brush == original.studio.brush
    assert resumed.paint(actions) == 1
    # A legacy reader only knows the brush saved with the sheet.
    checkpoint = torch.load(original.directory / "state.pt", weights_only=True)
    assert checkpoint["loads"] == 2
    reopened = Session(original.directory)
    assert reopened.studio.brush == resumed.studio.brush
    expected = original.studio.sheets["painting"].state()
    actual = reopened.studio.sheets["painting"].state()
    for name, field in expected.items():
        assert torch.equal(actual[name], field), name


def test_reloading_without_rinsing_survives_an_interrupted_pass(tmp_path: Path) -> None:
    top_up = STROKE[0] | {"rinse": False, "water": 0.35, "pigments": {}}
    actions = [top_up, top_up, {"action": "wait", "seconds": 0.1}, STROKE[1]]
    whole = new_session(tmp_path / "whole")
    whole.paint(STROKE)
    whole.paint(actions)

    cut = new_session(tmp_path / "cut")
    cut.paint(STROKE)
    cut_short_while_waiting(cut, spans_saved=0)
    with pytest.raises(KeyboardInterrupt):
        cut.paint(actions)
    resumed = Session(cut.directory)
    assert resumed.studio.brush == cut.studio.brush
    assert resumed.studio.loads == 3
    assert resumed.paint(actions) == 2
    assert resumed.studio.brush == whole.studio.brush
    assert resumed.studio.clock == whole.studio.clock
    for name, field in whole.studio.sheets["painting"].state().items():
        assert torch.equal(getattr(resumed.studio.sheets["painting"], name).cpu(), field), name


def test_a_pass_over_the_stroke_budget_is_refused_whole(tmp_path: Path) -> None:
    session = new_session(tmp_path, stroke_budget=1)
    session.paint(STROKE)
    with pytest.raises(RuleViolation):
        session.paint(STROKE)
    assert Session(session.directory).strokes_used == 1


def test_a_painting_started_without_a_stroke_budget_has_no_limit(tmp_path: Path) -> None:
    session = new_session(tmp_path, stroke_budget=None)
    for _ in range(3):
        session.paint([STROKE[0], *[STROKE[1]] * 4])
    assert session.strokes_used == 12
    assert session.report()["stroke_budget"] is None
    assert Session(session.directory).configuration.stroke_budget is None


@pytest.mark.parametrize(("width", "height"), [(128, 4096), (4096, 128), (4096, 4096)])
def test_sheet_dimensions_are_independent(width: int, height: int) -> None:
    args = _parser().parse_args(["new", "paper", "--prompt", "test", "--size", str(width), "--height", str(height)])
    assert (args.size, args.height) == (width, height)


@pytest.mark.parametrize("flag", ["--size", "--height"])
@pytest.mark.parametrize("pixels", ["127", "4097"])
def test_dimensions_outside_the_range_are_refused(flag: str, pixels: str, capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as error:
        _parser().parse_args(["new", "paper", "--prompt", "test", flag, pixels])
    assert error.value.code == 2
    assert f"{flag}: expected 128..4096 pixels, got {pixels}" in capsys.readouterr().err


def test_the_command_starts_a_painting_without_a_stroke_budget_unless_one_is_given(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    for name, flags, expected in (("unlimited", [], None), ("limited", ["--stroke-budget", "40"], 40)):
        directory = tmp_path / name
        monkeypatch.setattr(
            sys, "argv", ["watercolor", "new", str(directory), "--prompt", "test", "--size", "128", *flags]
        )
        main()
        assert json.loads(capsys.readouterr().out)["stroke_budget"] == expected
        assert Session(directory).configuration.stroke_budget == expected


def test_a_finished_painting_accepts_nothing_more(tmp_path: Path) -> None:
    session = new_session(tmp_path)
    session.paint(STROKE)
    picture, video = session.finish()
    assert picture.exists() and video.exists()
    with pytest.raises(RuleViolation):
        Session(session.directory).paint(STROKE)


def test_stroke_whose_times_run_backward_is_refused(tmp_path: Path) -> None:
    session = new_session(tmp_path)
    backward = [{"x": 10, "y": 10, "t": 0.0}, {"x": 40, "y": 10, "t": 1.0}, {"x": 70, "y": 10, "t": 0.5}]
    with pytest.raises(ValueError, match="backward"):
        session.paint([STROKE[0], {"action": "stroke", "path": backward}])
    assert session.strokes_used == 0


def test_draining_the_brush_lowers_its_fullness_and_keeps_its_strength(tmp_path: Path) -> None:
    session = new_session(tmp_path)
    session.paint([STROKE[0]])
    loaded = session.studio.brush
    assert loaded is not None
    strength = list(loaded.concentration)
    session.paint([{"action": "drain", "water": 0.4}])
    drained = Session(session.directory).studio.brush
    assert drained is not None
    assert drained.fullness == pytest.approx(0.4, abs=0.01)
    assert drained.concentration == pytest.approx(strength)


def test_draining_cannot_fill_a_brush(tmp_path: Path) -> None:
    session = new_session(tmp_path)
    session.paint([STROKE[0] | {"water": 0.3}])
    held = session.studio.brush
    assert held is not None
    before = held.reservoir
    session.paint([{"action": "drain", "water": 0.9}])
    assert held.reservoir == before


def test_draining_with_no_brush_in_hand_is_refused(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="no brush"):
        new_session(tmp_path).paint([{"action": "drain", "water": 0.4}])


def test_wetness_is_read_on_continuous_scales(tmp_path: Path) -> None:
    session = new_session(tmp_path)
    session.paint(STROKE)
    painted, bare = session.wetness([(45, 30), (45, 80)])
    assert painted["film"] > 0.05
    assert bare == {"x": 45, "y": 80, "film": 0.0, "paper": 0.0}
    session.paint([{"action": "wait", "seconds": 8}])
    later = session.wetness([(45, 30)])[0]
    # The film thins as the paper beneath it fills: neither is a step from one named state to another.
    assert 0.0 < later["film"] < painted["film"]
    assert later["paper"] > painted["paper"]
    with pytest.raises(ValueError, match="off the sheet"):
        session.wetness([(200, 30)])


def test_a_moving_wash_continues_across_passes_and_is_recorded_while_it_flows(tmp_path: Path) -> None:
    session = new_session(tmp_path)
    session.paint(
        [
            {"action": "load", "brush": "mop", "size": 24, "water": 1.0},
            {"action": "stroke", "path": [[24, 30], [72, 30]]},
            *STROKE,
        ]
    )
    sheet = session.studio.sheets["painting"]
    assert sheet.has_current()
    resumed = Session(session.directory)
    before = len(list((session.directory / "frames").iterdir()))
    resumed.paint([{"action": "wait", "seconds": 8}])
    # An ordinary eight-second wait records forty frames. The rapid part of
    # the motion needs closer sampling, without changing the simulation.
    assert len(list((session.directory / "frames").iterdir())) > before + 40
    sheet.advance(8)
    actual = resumed.studio.sheets["painting"]
    for name in ("water", "suspended", "deposited", "momentum", "displacement"):
        torch.testing.assert_close(getattr(actual, name), getattr(sheet, name))


def test_waiting_for_the_film_to_thin_ends_when_it_has(tmp_path: Path) -> None:
    session = new_session(tmp_path)
    session.paint(STROKE)
    started = session.studio.clock
    depth = session.wetness([(45, 30)])[0]["film"]
    session.paint([{"action": "wait", "seconds": 600, "at": [45, 30], "film": depth / 2}])
    assert session.wetness([(45, 30)])[0]["film"] <= depth / 2
    assert session.studio.clock - started < 600
    # Bare paper has no film to wait for, and a point off the sheet is refused.
    before = session.studio.clock
    session.paint([{"action": "wait", "seconds": 600, "at": [45, 80], "film": 0.1}])
    assert session.studio.clock == before
    with pytest.raises(ValueError, match="off the sheet"):
        session.paint([{"action": "wait", "seconds": 5, "at": [200, 30], "film": 0.1}])


def start_paint_command(session: Session, actions: list[dict]) -> subprocess.Popen:
    """Run the paint command on a painting as a process of its own, as a painter's tool would."""
    given = session.directory.parent / "pass.json"
    given.write_text(json.dumps(actions))
    command = [
        sys.executable,
        "-c",
        "from watercolor.cli import main; main()",
        "paint",
        str(session.directory),
        str(given),
    ]
    return subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def wait_for_strokes(command: subprocess.Popen, session: Session, count: int) -> None:
    """Wait until the running command has recorded this many strokes in the painting's log."""
    deadline = time.monotonic() + 120
    while (session.directory / "log.jsonl").read_text().count('"detail": {"action": "stroke"') < count:
        assert command.poll() is None, "the paint command ended before it could be interrupted"
        assert time.monotonic() < deadline, "the paint command recorded no strokes"
        time.sleep(0.05)


def kill(command: subprocess.Popen) -> None:
    command.send_signal(signal.SIGKILL)  # what a tool's timeout sends: it cannot be caught
    command.wait()


def cut_short_while_waiting(session: Session, spans_saved: int) -> None:
    """Make the session's next wait end as a kill would, once this many of its spans have been saved."""
    save = session.studio.while_waiting
    spans = iter(range(spans_saved))

    def save_until_killed() -> None:
        if next(spans, None) is None:
            raise KeyboardInterrupt
        save()

    session.studio.while_waiting = save_until_killed


def test_a_paint_command_killed_part_way_leaves_the_painting_usable(tmp_path: Path) -> None:
    session = new_session(tmp_path)
    command = start_paint_command(session, UNENDING_PASS)
    try:
        wait_for_strokes(command, session, 2)
    finally:
        kill(command)
    survivor = Session(session.directory)
    assert survivor.strokes_used == 2
    stopped = survivor.report()["interrupted_pass"]
    assert (stopped["actions_completed"], stopped["actions_given"]) == (3, 4)


def test_a_second_command_is_refused_while_one_is_at_work(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    session = new_session(tmp_path)
    monkeypatch.setattr(sys, "argv", ["watercolor", "status", str(session.directory)])
    command = start_paint_command(session, UNENDING_PASS)
    try:
        wait_for_strokes(command, session, 1)
        with pytest.raises(SystemExit):
            main()
        assert "another command is at work" in capsys.readouterr().err
    finally:
        kill(command)
    main()
    assert json.loads(capsys.readouterr().out)["strokes_used"] >= 1


def test_a_pass_cut_short_carries_on_from_where_it_stopped(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("watercolor.session.SAVE_INTERVAL", 0.0)
    whole = new_session(tmp_path / "whole")
    whole.paint(STROKE_THEN_WAIT)

    session = new_session(tmp_path / "cut")
    cut_short_while_waiting(session, spans_saved=3)
    with pytest.raises(KeyboardInterrupt):
        session.paint(STROKE_THEN_WAIT)
    frames = session.directory / "frames"
    recorded = len(list(frames.iterdir()))

    resumed = Session(session.directory)
    # The frame recorded after the last save shows time that was not kept.
    assert len(list(frames.iterdir())) == recorded - 1
    stopped = resumed.interruption()
    assert stopped is not None
    assert (stopped.completed, stopped.given) == (2, 3)
    assert 0 < stopped.waited < 4
    # The stroke is not laid twice, and the wait lasts in all what was asked of it.
    assert resumed.paint(STROKE_THEN_WAIT) == 2
    assert resumed.strokes_used == 1
    assert resumed.studio.clock == pytest.approx(whole.studio.clock, abs=0.01)
    assert resumed.interruption() is None


def test_a_pass_cut_short_in_its_first_action_is_begun_again_whole(tmp_path: Path) -> None:
    session = new_session(tmp_path)
    session.paint(STROKE)
    started = session.studio.clock
    wait = [{"action": "wait", "seconds": 5}]
    cut_short_while_waiting(session, spans_saved=0)
    with pytest.raises(KeyboardInterrupt):
        session.paint(wait)
    reopened = Session(session.directory)
    assert reopened.studio.clock == started
    assert reopened.paint(wait) == 0
    assert reopened.studio.clock == pytest.approx(started + 5)


def test_a_save_the_log_records_is_used_though_it_was_not_yet_put_in_place(tmp_path: Path) -> None:
    session = new_session(tmp_path)
    shutil.copy(session.directory / "state.pt", tmp_path / "earlier.pt")
    session.paint(STROKE)
    # The files as they stand when a command is killed between recording a save and putting it in place.
    shutil.move(session.directory / "state.pt", session.directory / "state.pending.pt")
    shutil.copy(tmp_path / "earlier.pt", session.directory / "state.pt")
    assert Session(session.directory).strokes_used == 1


def test_masking_fluid_counts_against_the_budget_but_does_not_end_the_underdrawing(tmp_path: Path) -> None:
    session = new_session(tmp_path, stroke_budget=2)
    session.paint([{"action": "mask", "path": [[40, 40]], "radius": 6}])
    assert session.strokes_used == 1 and not session.paint_applied
    session.paint([{"action": "pencil", "path": [[10, 10], [30, 30]]}])
    with pytest.raises(RuleViolation):
        session.paint([{"action": "mask", "path": [[50, 50]], "radius": 6}, {"action": "unmask"}])


def test_masking_fluid_of_an_impossible_size_is_refused(tmp_path: Path) -> None:
    session = new_session(tmp_path)
    with pytest.raises(ValueError):
        session.paint([{"action": "mask", "path": [[40, 40]], "radius": 0.1}])
    with pytest.raises(ValueError):
        session.paint([{"action": "unmask", "path": [[40, 40]]}])


def test_masking_fluid_with_an_impossible_pressure_is_refused(tmp_path: Path) -> None:
    session = new_session(tmp_path)
    with pytest.raises(ValueError):
        session.paint([{"action": "mask", "path": [[40, 40, 1.5], [60, 40, 0.5]], "radius": 6}])


def test_a_pen_needs_no_brush_but_counts_against_the_budget_and_ends_the_underdrawing(tmp_path: Path) -> None:
    session = new_session(tmp_path, stroke_budget=1)
    pen = {"action": "pen", "path": [[20, 40], [70, 40, 0.5]], "width": 1.5, "ink": {"cobalt_blue": 2.0}}
    for impossible in (
        {"width": 9},
        {"ink": {"cobalt_blue": 0.0}},
        {"ink": {"ivory_black": 2.0}},
        {"path": [[20, 40, 2]]},
    ):
        with pytest.raises(ValueError):
            session.paint([pen | impossible])
    session.paint([pen])
    assert session.strokes_used == 1 and session.studio.brush is None
    with pytest.raises(RuleViolation, match="underdrawing"):
        session.paint([{"action": "pencil", "path": [[10, 10], [30, 30]]}])
    with pytest.raises(RuleViolation, match="budget"):
        session.paint([pen])


def test_fixative_counts_against_the_budget_but_does_not_end_the_underdrawing(tmp_path: Path) -> None:
    session = new_session(tmp_path, stroke_budget=2)
    session.paint([{"action": "fix", "path": [[40, 40]], "radius": 6}])
    assert session.strokes_used == 1 and not session.paint_applied
    session.paint([{"action": "pencil", "path": [[10, 10], [30, 30]]}])
    reopened = Session(session.directory)
    assert float(reopened.studio.sheets["painting"].fixative[40, 40]) == 1.0
    with pytest.raises(RuleViolation):
        reopened.paint([{"action": "fix"}, {"action": "fix"}])


def test_fixative_takes_a_path_and_a_radius_together_or_neither(tmp_path: Path) -> None:
    session = new_session(tmp_path)
    for action, problem in (
        ({"path": [[40, 40]]}, "together, or neither"),
        ({"radius": 6}, "together, or neither"),
        ({"path": [], "radius": 6}, "path is empty"),
        ({"path": [[40, 40]], "radius": 0.5}, "between 1 and 80"),
        ({"path": [[40, 40]], "radius": 81}, "between 1 and 80"),
        ({"path": [[40, 40, 0.5]], "radius": 6}, r"\[x, y\]"),
        ({"sheet": "margin"}, "unknown sheet"),
    ):
        with pytest.raises(ValueError, match=problem):
            session.paint([{"action": "fix"} | action])
    with pytest.raises(RuleViolation, match="no scrap sheet"):
        session.paint([{"action": "fix", "sheet": "scrap"}])
    assert session.strokes_used == 0


def test_pencil_after_paint_is_refused_unless_the_painting_allows_it(tmp_path: Path) -> None:
    session = new_session(tmp_path)
    session.paint(STROKE)
    with pytest.raises(RuleViolation, match="underdrawing"):
        session.paint([{"action": "pencil", "path": [[10, 10], [30, 30]]}])
    allowing = new_session(tmp_path / "allowing", pencil_after_paint=True)
    allowing.paint(STROKE)
    allowing.paint([{"action": "pencil", "path": [[10, 10, 0.5], [30, 30]], "darkness": 1.2, "radius": 2.0}])
    with pytest.raises(RuleViolation, match="underdrawing"):
        allowing.paint([{"action": "erase", "path": [[10, 10], [30, 30]]}])


def test_pencil_of_an_impossible_darkness_radius_or_pressure_is_refused(tmp_path: Path) -> None:
    session = new_session(tmp_path)
    for impossible, problem in (
        ({"darkness": 0.0}, "darkness"),
        ({"darkness": 2.6}, "darkness"),
        ({"radius": 0.4}, "radius"),
        ({"path": [[10, 10, 1.5], [30, 30]]}, "pressure"),
    ):
        with pytest.raises(ValueError, match=problem):
            session.paint([{"action": "pencil", "path": [[10, 10], [30, 30]]} | impossible])


def test_dry_media_count_against_the_budget_and_can_follow_paint(tmp_path: Path) -> None:
    session = new_session(tmp_path, stroke_budget=2)
    draw = {
        "action": "draw",
        "medium": "pastel",
        "pigments": {"cobalt_blue": 2.0},
        "path": [[20, 40], [70, 40]],
        "radius": 3,
    }
    for impossible, problem in (
        ({"medium": "crayon"}, "unknown medium"),
        ({"pigments": {"ivory_black": 2.0}}, "palette"),
        ({"pigments": {"cobalt_blue": 0.0}}, "at most 4"),
        ({"pigments": {"cobalt_blue": 4.5}}, "at most 4"),
        ({"radius": 0.4}, "radius"),
        ({"path": [[20, 40, 1.2]]}, "pressure"),
    ):
        with pytest.raises(ValueError, match=problem):
            session.paint([draw | impossible])
    session.paint(STROKE)
    session.paint([draw])
    assert session.strokes_used == 2
    with pytest.raises(RuleViolation, match="budget"):
        session.paint([draw])


def test_dry_media_are_refused_when_the_painting_allows_no_pencil(tmp_path: Path) -> None:
    session = new_session(tmp_path, pencil_allowed=False)
    with pytest.raises(RuleViolation, match="dry media"):
        session.paint(
            [{"action": "draw", "medium": "pastel", "pigments": {"cobalt_blue": 2.0}, "path": [[20, 40]], "radius": 3}]
        )


def test_pencil_after_paint_is_refused_for_a_painting_without_pencil(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="allows pencil"):
        new_session(tmp_path, pencil_allowed=False, pencil_after_paint=True)
