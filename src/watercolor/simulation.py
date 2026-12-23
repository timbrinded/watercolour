"""Watercolor sheet simulation.

The model follows Curtis, Anderson, Seims, Fleischer and Salesin,
"Computer-Generated Watercolor" (SIGGRAPH 1997): a film of surface water that
carries suspended pigment, a layer of pigment deposited on the paper, and water
held inside the paper. A thin-film equation levels the wash. In standing water
the brush also excites a shallow-water disturbance with its own momentum.

Paint laid over paint that has dried forms a new layer, as Curtis's glazes do. The
top layer and the dried layer under it are kept as pigment, and water lifts from
both. A third layer merges the two older ones where that changes nothing visible;
elsewhere the oldest is kept only as the colour it shows.

Lengths are in pixels, time in seconds, water depth in arbitrary units where 1.0
is a full wash.
"""

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from functools import cached_property

import torch
import torch.nn.functional as F
from torch import Tensor

from . import dry_media, flow
from .flow import MASK_SEALED, SHINE_DEPTH
from .optics import GRAPHITE_SHADE, PaintLayers, lay_over, under
from .paper import COLD_PRESS_GRAIN, PAPER_COLOR, Grain, Paper, generate_paper
from .pigments import Pigment


@dataclass(frozen=True)
class SimulationParameters:
    time_step: float = 0.1
    coarse_time_step: float = 1.0  # used when only the paper itself is drying
    flow_rate: float = 7.0
    flow_substeps: int = 12
    surface_tension: float = 30.0  # square of the capillary length, in pixels
    pool_scale: float = 4.0  # smoothing radius, in pixels, that separates ripples from the shape of a pool
    pool_speed: float = 8.0  # how much faster water moves at the scale of a pool than between neighbouring cells
    wetting_strength: float = 0.5  # pull of wetted paper on a thin film, which pins the edge of a puddle
    wetting_depth: float = 0.15  # film depth over which that pull fades
    wettable_saturation: float = 0.3  # share of capacity at which paper is fully wettable
    wicking: float = 0.3  # mobility of water along the surface of damp paper; it feeds the drying edge of a wash
    marangoni: float = 2.6  # strength of the surface stream from paint-rich toward clear water
    thickness_limit: float = 8.0
    stream_minimum_depth: float = 0.28  # film depth below which there is no surface stream
    dry_advance_depth: float = 1.2  # depth at which a puddle creeps onto dry paper
    damp_advance_depth: float = 0.03  # depth at which it creeps onto damp paper
    # Deepest film whose depth adds to the surface stream. Its square is the fastest the film may flow, which the
    # explicit substep must contain.
    mobility_depth_limit: float = 1.3
    sizing_unevenness: float = 1.2  # how much harder, in powers of e, the most heavily sized dry paper is to wet
    wicking_unevenness: float = 1.6  # spread, in powers of e, of how readily damp paper carries water along its surface
    tooth_pressure: float = 0.02  # how strongly water pools in the valleys of the grain
    cockle_pressure: float = 0.04  # how strongly water pools in the broad hollows of the sheet
    viscosity: float = 1.2  # how much dissolved paint slows the flow
    wet_threshold: float = 0.01  # surface water above this depth can flow
    damp_threshold: float = 0.6  # paper saturation fraction that admits surface water
    pigment_diffusion: float = 0.27
    resolubility: float = 0.4  # scale of lifting relative to settling
    granulation_strength: float = 0.4
    sedimentation: float = 22.0  # how fast a granulating pigment in deep water rolls down the grain
    settling_rate: float = 0.5  # scale of both settling and lifting
    evaporation_rate: float = 0.005
    edge_evaporation: float = 4.0  # extra evaporation at the edge of a wet area
    edge_radius: int = 4
    absorption_rate: float = 0.02
    absorbed_pigment: float = 0.3  # share of the pigment in absorbed water that the fibres keep
    capacity_minimum: float = 0.35
    capacity_maximum: float = 0.5
    capillary_diffusion: float = 0.03
    paper_evaporation_rate: float = 0.002
    wave_speed: float = 32.0  # wave speed at unit free depth, in pixels per second
    bottom_drag: float = 0.28  # rate of momentum loss to the paper at unit free depth


@dataclass(frozen=True)
class Contact:
    """One instant of a brush touching the sheet."""

    softness: float  # width of the soft edge as a fraction of the radius
    tip: float | None  # depth of a flat head as a fraction of its radius, or None for a round head
    rounded: bool  # whether a flat head ends in a curve, as a filbert does, and not square
    slant: float  # how far the end of a flat head is cut at an angle, as a fraction of its width
    twist: float  # how far the edge of a flat head is turned from square to its travel, in radians
    target_depth: float  # water depth the brush tries to leave behind
    draw_depth: float  # depth of film below which the brush no longer soaks water up
    contact_level: float  # how far below the highest peak the hairs reach; short of the grain's depth, only peaks
    exchange: float  # how strongly the brush mixes with paint already on the sheet
    scrub: float  # how strongly the brush disturbs deposited pigment
    release: float  # water depth a resting brush adds per time step
    thirst: float  # how strongly the brush soaks up standing water
    push: float  # share of the brush's speed that it imparts to the wet paint under its hairs
    carry: float  # share of the wet paint under the hairs that the tip takes up and carries along
    uptake: float  # share of what the hairs loosen or carry that is drawn up into the body of the brush
    splay: float  # share of the brush's width where the hairs have parted and do not touch the paper
    tufts: int  # number of deliberately separated tufts across the head
    streaking: float  # how unevenly paint is held across the hairs
    blade: Tensor | None = None  # tip depth and twist per segment, only when they change during this tick


Region = tuple[slice, slice]

# How readily the brush takes up paint from the sheet, relative to how readily it gives it.
PICKUP_SHARE = 0.25

# Share of the brush's push on pigment that also applies to the water.
WATER_PUSH_SHARE = 0.3

# The hairs displace this fraction of the brush's target depth as they enter a pool.
BRUSH_IMMERSION = 0.3

# Length in pixels of each short move of the sweep.
PUSH_MOVE = 3.0

# How far the hairs wander sideways as they are dragged, as a share of the brush's radius.
HAIR_DEFLECTION = 0.2

# The sheet's undulation changes contact in proportion to the radius. Its grain
# changes the edge by a fixed number of cells, less for a fine mark.
COCKLE_VARIATION = 0.12
GRAIN_VARIATION = 2.0

# A resting brush stops releasing water once the puddle beneath it is this deep.
MAXIMUM_DEPTH = 2.0

# Distance, in widths of the brush, over which its tip gives back the wet paint it has carried off,
# and the share it gives back in one time step when it is resting.
CARRY_REACH = 2.5
RESTING_SHED = 0.1

# Depth of film at which water already on the sheet joins the hairs to the paper across the whole grain.
BRIDGING_FILM = 0.05

# Softness of the edge of a line of masking fluid, as a share of its radius: it dries with a crisp edge.
MASK_EDGE_SOFTNESS = 0.15
# Narrowest radius of masking fluid, after any taper. The finest line then seals an unbroken band one to two cells wide
# at every angle; a thinner one sealed only along rows and columns and broke into dashes at other angles.
MASK_SMALLEST_RADIUS = 1.25

# A brush or pen reaches a cell where it covers more than this share of it.
LAYER_FOOTPRINT = 0.02
# A cell holds paint when it has more than this much pigment.
LAYER_PIGMENT = 1e-3
# When a third layer begins, the two older ones are merged into one where that changes the cell's colour by no more than
# this in any channel, as it does not for transparent glazes or the same paint twice; elsewhere, as under covering
# paint, the oldest is pressed into the colour beneath.
LAYER_MERGE_ERROR = 0.005
# Below this share of the light reaching through both layers of paint, the colour beneath them cannot be told from
# the picture, and is left as it was when paint moves between the layers.
LAYER_THROUGH = 1e-3


def _translate(field: Tensor, dx: float, dy: float) -> Tensor:
    """Shift a field by a whole or fractional number of cells, conserving its total.

    Whatever is shifted beyond the border of the field is lost.
    """
    whole_x, whole_y = math.floor(dx), math.floor(dy)
    part_x, part_y = dx - whole_x, dy - whole_y
    pad = max(abs(whole_x), abs(whole_y)) + 2
    padded = F.pad(field, (pad, pad, pad, pad))
    height, width = field.shape[-2:]
    result = torch.zeros_like(field)
    for step_y, weight_y in ((0, 1.0 - part_y), (1, part_y)):
        top = pad - whole_y - step_y
        for step_x, weight_x in ((0, 1.0 - part_x), (1, part_x)):
            left = pad - whole_x - step_x
            result += weight_y * weight_x * padded[..., top : top + height, left : left + width]
    return result


def _along(values: Tensor, fraction: Tensor) -> Tensor:
    """Values given at each point of a swept path, read at each cell of each of its segments (Sheet._sweep). A single
    point's value holds along the one segment a dab is swept as."""
    if len(values) == 1:
        values = values.repeat(2)
    return values[:-1, None, None] + fraction * (values[1:, None, None] - values[:-1, None, None])


def _joined(hairs: Tensor, splay: float) -> Tensor:
    """The driest hairs part first, leaving untouched paper in the gaps."""
    return ((hairs - splay) / 0.1 + 1.0).clamp(0, 1)


def _soft_edge(distance: Tensor, radius: Tensor, softness: float) -> Tensor:
    """A tip finer than one cell shares contact between neighbouring centres."""
    return ((radius.clamp_min(1.0) - distance) / (radius * softness).clamp_min(1.0)).clamp(0, 1)


def _flat_coverage(
    along: Tensor, across: Tensor, length: Tensor, radius: Tensor, contact: Contact, dab: bool
) -> Tensor:
    """A blade swept along a segment has two sides parallel to the travel, and the sides of
    the blade at each end. Measure the distance to each pair in pixels, so that making a
    thin edge visible between rows of cells does not also extend the blade lengthwise.
    """
    tip = contact.tip
    assert tip is not None
    if contact.blade is None:
        sine, cosine = math.sin(contact.twist), math.cos(contact.twist)
    else:
        tip, turn = contact.blade.T[:, :, None, None]
        sine, cosine = turn.sin(), turn.cos()
    # Coordinates along the blade and through its cut, relative to the middle of the segment.
    # Turning a slanted cut rotates the whole head, including its corners.
    half = length * 0.5
    x = along - half
    edge = -sine * x + cosine * across
    forward = cosine - contact.slant * sine
    sideways = sine + contact.slant * cosine
    depth = forward * x + sideways * across
    normal = math.hypot(1.0, contact.slant)
    blade = _soft_edge(edge.abs() - abs(sine) * half, radius, contact.softness)
    face = _soft_edge((depth.abs() - abs(forward) * half) / normal, radius * (tip / normal), contact.softness)
    if contact.rounded:
        # On an elliptical head, minimise (edge ** 2 + (depth / tip) ** 2) along the segment.
        shift = ((sine * edge - forward * depth / tip**2) / (sine**2 + (forward / tip) ** 2)).clamp(-half, half)
        distance = torch.hypot(edge - sine * shift, (depth + forward * shift) / tip)
        scale = tip if dab else (forward**2 + (tip * sine) ** 2) ** 0.5
        outline = _soft_edge(distance * scale, radius * scale, contact.softness)
    else:
        scale = abs(forward) + tip * abs(sine)
        outline = _soft_edge(across.abs(), radius * scale, contact.softness)
    # A stationary blade prints only its shallow tip. Count both partial overlaps at a corner.
    thickness = tip / normal if dab else scale
    return torch.minimum(blade * face, outline) * (radius * thickness).clamp_max(1.0)


class Sheet:
    """A sheet of paper and everything on it.

    The simulation itself does not care how many sheets it is given: its fields may carry
    leading dimensions, which is how SheetBatch advances several sheets in one pass. The
    tools (brush, blot, graphite) work on a single sheet.
    """

    # Fields older paintings may have no record of. They start empty, except that
    # which paint has dried is worked out from the water (load_state).
    OPTIONAL_STATE_FIELDS = (
        "mask",
        "mask_water",
        "mask_pigment",
        "crisp",
        "fixative",
        "buried",
        "substrate_change",
        "dried_paint",
        "momentum",
        "displacement",
    )
    STATE_FIELDS = ("water", "saturation", "suspended", "deposited", "graphite", *OPTIONAL_STATE_FIELDS)

    def __init__(
        self,
        paper: Paper,
        pigments: Sequence[Pigment],
        parameters: SimulationParameters | None = None,
    ) -> None:
        parameters = parameters or SimulationParameters()
        self.parameters = parameters
        tooth, cockle = paper.tooth, paper.cockle
        self.tooth = tooth
        self.cockle = cockle
        self.sizing = paper.sizing
        self.pigments = tuple(pigments)
        device = tooth.device
        self.ground = (
            torch.tensor(PAPER_COLOR, device=device).reshape(3, 1, 1) if paper.ground is None else paper.ground
        )
        self.relief_shading = paper.relief_shading
        self.peak, self.valley = paper.peak, paper.valley
        span = parameters.capacity_maximum - parameters.capacity_minimum
        # Absorbency varies broadly across the sheet and only slightly with the grain.
        self.capacity = parameters.capacity_minimum + span * (1.0 - 0.8 * cockle - 0.2 * tooth)
        self.water = torch.zeros_like(tooth)
        # Depth times velocity, in (y, x) order, and the disturbance of the free surface.
        self.momentum = torch.zeros(2, *tooth.shape, device=device)
        self.displacement = torch.zeros_like(tooth)
        self.saturation = torch.zeros_like(tooth)
        self.suspended = torch.zeros(len(pigments), *tooth.shape, device=device)
        self.deposited = torch.zeros(len(pigments), *tooth.shape, device=device)
        self.graphite = torch.zeros_like(tooth)
        # Masking fluid on the paper (0 to 1), and the water and paint that have landed on top of it. They
        # sit on the rubber, not in the paper, and come away with it.
        self.mask = torch.zeros_like(tooth)
        self.mask_water = torch.zeros_like(tooth)
        self.mask_pigment = torch.zeros(len(pigments), *tooth.shape, device=device)
        # Cells whose paint ends at a crisp edge: paper sealed by masking fluid, and ink a pen laid on dry paper. The
        # picture shares no paint between such a cell and one beside it that is not crisp. A cell stays crisp for good.
        self.crisp = torch.zeros_like(tooth, dtype=torch.bool)
        # Fixative (0 to 1), alum size or acrylic medium, which locks the paint settled on the paper under it.
        self.fixative = torch.zeros_like(tooth)
        # Layers of paint. `suspended` and `deposited` are the top layer. `buried` is the dried layer under it, which
        # water lifts from as from the top. Paint further down is kept only as the reflectance it adds to the bare
        # sheet and its pencil marks, and can no longer be lifted or moved.
        self.buried = torch.zeros(len(pigments), *tooth.shape, device=device)
        self.substrate_change = torch.zeros(3, *tooth.shape, device=device)
        # Cells whose top layer holds paint that has dried. Paint laid there begins a new layer over it, even where clear
        # water has wet it again; paint laid on paint that has not dried mixes with it.
        self.dried_paint = torch.zeros_like(tooth, dtype=torch.bool)
        self.tilt: tuple[float | Tensor, float | Tensor] = (0.0, 0.0)  # downhill pull along x and y
        self._used: set[int] = set()  # pigments that have ever been on this sheet
        # Sheets whose layers this sheet's time steps open: itself, or the sheets a batch's stack holds.
        self._painted_sheets: tuple[Sheet, ...] = (self,)

        def column(values: list[float]) -> Tensor:
            return torch.tensor(values, device=device).reshape(-1, 1, 1)

        self._density = column([p.density for p in pigments])
        self._staining = column([p.staining for p in pigments])
        self._granulation = column([p.granulation for p in pigments])
        self.pigment_absorption = torch.tensor([p.absorption for p in pigments], device=device)
        self.pigment_scattering = torch.tensor([p.scattering for p in pigments], device=device)
        ys, xs = torch.meshgrid(
            torch.arange(self.height, device=device, dtype=torch.float32),
            torch.arange(self.width, device=device, dtype=torch.float32),
            indexing="ij",
        )
        self._ys, self._xs = ys, xs

    @property
    def height(self) -> int:
        return self.tooth.shape[-2]

    @property
    def width(self) -> int:
        return self.tooth.shape[-1]

    @property
    def grain_depth(self) -> float:
        """Height of the grain from valley to peak; 1 on cold press."""
        return self.peak - self.valley

    @cached_property
    def paper_reflectance(self) -> Tensor:
        """Colour of the bare sheet under an even light, its grain shaded by its relief, with shape (3, H, W)."""
        relief = self.tooth - F.avg_pool2d(self.tooth[None, None], 5, stride=1, padding=2)[0, 0]
        return self.ground * (1.0 + self.relief_shading * relief)

    def beneath_paint(self, rows: slice = slice(None), columns: slice = slice(None)) -> Tensor:
        """Reflectance of what lies under the paint still kept as pigment: the sheet, the pencil drawn on it, and the
        paint and dry marks pressed down, with shape (3, H, W) or that of the rows and columns given."""
        through = (1.0 - GRAPHITE_SHADE * self.graphite[rows, columns]).clamp(0.0, 1.0)
        paper = self.paper_reflectance[:, rows, columns] * through
        return paper + self.substrate_change[:, rows, columns]

    # ----------------------------------------------------------------- layers

    def _open_layer(self, rows: slice, columns: slice, reaching: Tensor, reached: Tensor) -> None:
        """Begin a new layer in the cells a tool first reaches with water or paint, where the top layer holds dried
        paint. Reached records, over the whole sheet, the cells the tool's line has reached so far; a line opens a cell
        once. Where the top layer holds paint that has not dried, the new paint mixes into it."""
        opening = reaching & ~reached[rows, columns] & self.dried_paint[rows, columns]
        reached[rows, columns] |= reaching
        if bool(opening.any()):
            self._begin_layer(rows, columns, opening)

    def _open_under_water(self, region: Region) -> None:
        """Begin a new layer wherever water stands on dried paint, clear or carrying paint: the dried paint lies beneath
        whatever settles out of that water, and the water lifts from it as from the top layer. A batch's stack opens the
        layers of each sheet it holds, as that sheet would alone."""
        rows, columns = region
        opening = self.dried_paint[..., rows, columns] & (
            self.water[..., rows, columns] > self.parameters.wet_threshold
        )
        if not bool(opening.any()):
            return
        for sheet, own in zip(self._painted_sheets, opening.reshape(-1, *opening.shape[-2:])):
            cells = own.nonzero()
            if cells.numel() == 0:
                continue
            (top, left), (bottom, right) = cells.amin(0).tolist(), (cells.amax(0) + 1).tolist()
            sheet._begin_layer(
                slice(rows.start + top, rows.start + bottom),
                slice(columns.start + left, columns.start + right),
                own[top:bottom, left:right],
            )

    def _layers(self, region: Region) -> PaintLayers:
        crisp = self.crisp[region]
        return PaintLayers(self.pigment_absorption, self.pigment_scattering, crisp if crisp.any() else None)

    def _keep_picture(
        self,
        rows: slice,
        columns: slice,
        move: Callable[[tuple[slice, slice], tuple[slice, slice], Tensor, Tensor, Tensor], Tensor],
    ) -> None:
        """Move paint between the layers in the rows and columns without changing the picture.

        Move does it, given the cells worked on, the rows and columns within them, and the colour beneath, the colour of
        the buried layer over it and the colour seen, each over the cells worked on; it returns the colour beneath for
        cells no light reaches. Every cell shares a little of its neighbours' paint, so moving paint changes the colour of the
        cells beside it as well; each of them, like each cell in the rows and columns, keeps the colour it showed, the
        colour beneath taking up the difference.
        """
        # The cells whose colour can change are those in the rows and columns and one more on every side. Their colours
        # depend on one cell further out.
        (top, bottom, _), (left, right, _) = rows.indices(self.height), columns.indices(self.width)
        changing = (
            slice(max(top - 1, 0), min(bottom + 1, self.height)),
            slice(max(left - 1, 0), min(right + 1, self.width)),
        )
        around = (
            slice(max(top - 2, 0), min(bottom + 2, self.height)),
            slice(max(left - 2, 0), min(right + 2, self.width)),
        )
        within = tuple(slice(c.start - a.start, c.stop - a.start) for c, a in zip(changing, around))
        moved = (
            slice(top - around[0].start, bottom - around[0].start),
            slice(left - around[1].start, right - around[1].start),
        )

        def colours() -> tuple[tuple[Tensor, Tensor], tuple[Tensor, Tensor]]:
            # Moving paint can also introduce a crisp edge.
            layers = self._layers(around)
            top = layers.layer(self.deposited[:, *around], self.suspended[:, *around])
            return top, layers.layer(self.buried[:, *around])

        beneath = self.beneath_paint(*around)
        (top_reflectance, top_transmittance), (buried_reflectance, buried_transmittance) = colours()
        shown = lay_over(buried_reflectance, buried_transmittance, beneath)
        seen = lay_over(top_reflectance, top_transmittance, shown)
        hidden = move(around, moved, beneath, shown, seen)

        # The colour beneath that gives each changing cell the colour it showed, where any light reaches it.
        (top_reflectance, top_transmittance), (buried_reflectance, buried_transmittance) = colours()
        solved = under(buried_reflectance, buried_transmittance, under(top_reflectance, top_transmittance, seen))
        reaching = top_transmittance * buried_transmittance > LAYER_THROUGH
        background = torch.where(reaching, solved.clamp(0.0, 1.0), hidden)
        self.substrate_change[:, *changing] += (background - beneath)[:, *within]

    def _begin_layer(self, rows: slice, columns: slice, opening: Tensor) -> None:
        """Move the top layer's settled paint in the opening cells, within the rows and columns, onto the buried layer,
        keeping the picture. Where the two look the same mixed as layered, they are merged and stay liftable; elsewhere
        the buried layer is pressed into the colour beneath, where nothing can lift or move it any more, and the top
        layer's paint takes its place."""

        def move(
            around: tuple[slice, slice], moved: tuple[slice, slice], beneath: Tensor, shown: Tensor, seen: Tensor
        ) -> Tensor:
            # Merging changes a cell's colour where the top layer's settled paint over the buried layer differs from
            # the two mixed; there the buried layer is pressed down. Where no light reaches the colour beneath, a cell
            # pressed down takes the colour of its pressed paint.
            settled_paint = self.deposited[:, *around]
            layers = self._layers(around)
            settled = layers.layer(settled_paint)
            mixed = layers.layer(settled_paint + self.buried[:, *around])
            changed = (lay_over(*settled, shown) - lay_over(*mixed, beneath)).abs().amax(0) > LAYER_MERGE_ERROR
            pressed = opening & changed[moved]
            buried, deposited = self.buried[:, rows, columns], self.deposited[:, rows, columns]
            buried.copy_(torch.where(pressed, deposited, buried + deposited * opening))
            deposited *= ~opening
            self.dried_paint[rows, columns] &= ~opening
            hidden = beneath.clone()
            hidden[:, *moved] = torch.where(pressed, shown[:, *moved], beneath[:, *moved])
            return hidden

        self._keep_picture(rows, columns, move)

    def _press_down(self, rows: slice, columns: slice, cells: Tensor) -> None:
        """Press all the paint in the cells given, within the rows and columns, into the colour beneath, keeping the
        picture: what is laid on them next lies over it. The cells take a crisp edge, so the paint beside them, which
        every cell otherwise shows a little of, does not lie over what is laid on them."""

        def move(
            around: tuple[slice, slice], moved: tuple[slice, slice], beneath: Tensor, shown: Tensor, seen: Tensor
        ) -> Tensor:
            for field in (self.suspended, self.deposited, self.buried):
                field[:, rows, columns] *= ~cells
            self.dried_paint[rows, columns] &= ~cells
            self.crisp[rows, columns] |= cells
            hidden = beneath.clone()
            hidden[:, *moved] = torch.where(cells, seen[:, *moved], beneath[:, *moved])
            return hidden

        self._keep_picture(rows, columns, move)

    def _lay_on_top(
        self, rows: slice, columns: slice, cells: Tensor, reflectance: Tensor, transmittance: Tensor
    ) -> None:
        """Lay a dry mark of the reflectance and transmittance given on the cells, within the rows and columns: over
        the paint already there, which is pressed into the colour beneath, and under any paint laid later."""
        if bool((self._paint_in(rows, columns) > 0).any()):
            self._press_down(rows, columns, cells)
        beneath = self.beneath_paint(rows, columns)
        covered = lay_over(reflectance, transmittance, beneath)
        self.substrate_change[:, rows, columns] += torch.where(cells, covered - beneath, 0.0)

    def _dry_surface(self, water: Tensor, saturation: Tensor, capacity: Tensor) -> Tensor:
        """Cells with no film standing on them and paper no fuller than damp: paint there has dried, and a dry stick
        or pencil takes there."""
        p = self.parameters
        return (water <= p.wet_threshold) & (saturation <= p.damp_threshold * capacity)

    def _dry_paper(self, rows: slice, columns: slice) -> Tensor:
        """The dry cells within the rows and columns."""
        return self._dry_surface(
            self.water[rows, columns], self.saturation[rows, columns], self.capacity[rows, columns]
        )

    def _dried(self, water: Tensor, saturation: Tensor, capacity: Tensor, deposited: Tensor) -> Tensor:
        """Cells whose settled paint has dried."""
        return self._dry_surface(water, saturation, capacity) & (deposited.sum(0) > LAYER_PIGMENT)

    def mark_dried_paint(self) -> None:
        """Record the settled paint wherever the sheet is dry as dried paint, as drying would have: for a sheet saved
        before the record existed, or whose paint was set directly."""
        self.dried_paint |= self._dried(self.water, self.saturation, self.capacity, self.deposited)

    # ------------------------------------------------------------------ state

    def state(self) -> dict[str, Tensor]:
        return {name: getattr(self, name).cpu() for name in self.STATE_FIELDS}

    def load_state(self, state: dict[str, Tensor]) -> None:
        for name in self.STATE_FIELDS:
            if name in state:
                getattr(self, name).copy_(state[name])
            elif name in self.OPTIONAL_STATE_FIELDS:
                getattr(self, name).zero_()
            else:
                raise KeyError(name)
        if "dried_paint" not in state:
            self.mark_dried_paint()
        present = (self.suspended + self.deposited + self.buried).flatten(1).any(dim=1)
        self._used = set(present.nonzero().flatten().tolist())

    def has_surface_water(self) -> bool:
        return bool((self.water > 0).any()) or bool((self.mask_water > 0).any())

    def has_current(self) -> bool:
        """Is the current strong enough to follow in the time-lapse?"""
        return bool((self.momentum.abs() > 1.0).any())

    def is_drying(self) -> bool:
        return self.has_surface_water() or bool((self.saturation > 0).any())

    def stage_fractions(self) -> dict[str, float]:
        """Share of the sheet at each working stage of the paper."""
        p = self.parameters
        shiny = self.water > SHINE_DEPTH * self.grain_depth
        moist = (self.water > p.wet_threshold) & ~shiny
        damp = ~shiny & ~moist & (self.saturation > p.damp_threshold * self.capacity)
        total = self.water.numel()
        fractions = {
            "shiny": float(shiny.sum()) / total,
            "moist": float(moist.sum()) / total,
            "damp": float(damp.sum()) / total,
        }
        fractions["dry"] = 1.0 - sum(fractions.values())
        return fractions

    def wetness_at(self, x: float, y: float, radius: int = 2) -> dict[str, float]:
        """How wet the sheet is about a point, on two continuous scales.

        The film is the depth of water standing on the surface; the paper is how full of water
        the sheet itself is, from 0 (dry) to 1 (it can take up no more).
        """
        rows = slice(max(round(y) - radius, 0), min(round(y) + radius + 1, self.height))
        columns = slice(max(round(x) - radius, 0), min(round(x) + radius + 1, self.width))
        fullness = (self.saturation / self.capacity).clamp(0, 1)
        return {"film": float(self.water[rows, columns].mean()), "paper": float(fullness[rows, columns].mean())}

    def wetness_summary(self) -> dict[str, float]:
        """The film at its deepest and at its usual depth where there is one, and how full the damp paper is."""
        film = self.water[self.water > self.parameters.wet_threshold]
        fullness = (self.saturation / self.capacity).clamp(0, 1)
        damp = fullness[fullness > 0.01]
        return {
            "film_deepest": float(film.max()) if film.numel() else 0.0,
            "film_typical": float(film.median()) if film.numel() else 0.0,
            "paper_fullness": float(damp.mean()) if damp.numel() else 0.0,
        }

    # ------------------------------------------------------------- simulation

    def advance(self, duration: float) -> None:
        """Advance the sheet by a duration that is a multiple of the time step."""
        p = self.parameters
        remaining = duration
        while remaining > 1e-9:
            region = self._active_region()
            if region is None:
                return
            # Work on copies of the pigments actually in use, within the active region only.
            used = sorted(self._used)
            deposited_region = self.deposited[..., *region]
            if not bool((self.water[..., *region] > 0).any()):
                # With no standing water, only the damp paper and beads on the mask can dry.
                dt = min(p.coarse_time_step, remaining)
                self._dry_support(region, dt, deposited_region[used])
                remaining -= dt
                continue
            self._open_under_water(region)
            suspended_region, buried_region = self.suspended[..., *region], self.buried[..., *region]
            suspended, deposited, buried = suspended_region[used], deposited_region[used], buried_region[used]
            flow.move(self, region, used, suspended)
            flow.settle(self, region, used, suspended, deposited, buried)
            self._dry_film(region, p.time_step, suspended, deposited)
            self._dry_support(region, p.time_step, deposited)
            buried_region[used] = buried
            suspended_region[used] = suspended
            deposited_region[used] = deposited
            remaining -= p.time_step

    def _active_region(self) -> Region | None:
        """Bounding box of everything wet or damp, with room for the edge filter."""
        active = (self.water > 0) | (self.saturation > 0) | (self.mask_water > 0)
        active = active.reshape(-1, self.height, self.width).any(dim=0)
        rows = active.any(dim=1).nonzero()
        columns = active.any(dim=0).nonzero()
        if rows.numel() == 0:
            return None
        margin = 2 * self.parameters.edge_radius + 2
        return (
            slice(max(int(rows[0]) - margin, 0), min(int(rows[-1]) + margin + 1, self.height)),
            slice(max(int(columns[0]) - margin, 0), min(int(columns[-1]) + margin + 1, self.width)),
        )

    def _dry_film(self, region: Region, dt: float, suspended: Tensor, deposited: Tensor) -> None:
        p = self.parameters
        water = self.water[..., *region]
        saturation = self.saturation[..., *region]
        interior = (water > p.wet_threshold).float().reshape(-1, 1, *water.shape[-2:])
        for _ in range(2):
            interior = F.avg_pool2d(interior, 2 * p.edge_radius + 1, stride=1, padding=p.edge_radius)
        evaporation = p.evaporation_rate * dt * (1.0 + p.edge_evaporation * (1.0 - interior.reshape(water.shape)))
        had_water = water > 0
        water.sub_(evaporation).clamp_(min=0)

        room = (self.capacity[..., *region] - saturation).clamp(min=0)
        absorbed = torch.minimum(water, p.absorption_rate * dt * room)
        # Water soaking into the paper draws pigment into the fibres with it.
        drawn = suspended * (p.absorbed_pigment * absorbed / water.clamp(min=1e-6))
        suspended -= drawn
        deposited += drawn
        water -= absorbed
        saturation += absorbed

        # Pigment left behind by water that has gone stays on the paper.
        stranded = had_water & (water <= 1e-5)
        deposited += suspended * stranded
        suspended *= ~stranded

    def _dry_support(self, region: Region, dt: float, deposited: Tensor) -> None:
        p = self.parameters
        water = self.water[..., *region]
        saturation = self.saturation[..., *region]
        seep_y = p.capillary_diffusion * dt * torch.sub(*flow.faces(saturation, 0))
        seep_x = p.capillary_diffusion * dt * torch.sub(*flow.faces(saturation, 1))
        flow.transport(saturation, seep_y, seep_x)
        saturation.sub_(p.paper_evaporation_rate * dt * (water <= 0)).clamp_(min=0)

        # Paint has dried once no film stands on it and the paper is no fuller than damp. Paint laid on it later is a
        # new layer, even if clear water wets it again first.
        self.dried_paint[..., *region] |= self._dried(water, saturation, self.capacity[..., *region], deposited)
        # A broken film cannot retain a current for the next wash. Also retire
        # subpixel residuals so the long tail of drying needs only thin-film flow.
        momentum = self.momentum[..., *region]
        displacement = self.displacement[..., *region]
        moving = (water > SHINE_DEPTH) & (momentum.abs().amax(0) + p.wave_speed * displacement.abs() > 0.001)
        momentum *= moving
        displacement *= moving

        # Beads of paint on masking fluid dry where they stand: the rubber takes up nothing, so they only
        # evaporate, and as fast as the edge of a wash. Their paint dries on the rubber.
        on_mask = self.mask_water[..., *region]
        on_mask.sub_(p.evaporation_rate * dt * (1.0 + p.edge_evaporation)).clamp_(min=0)

    # ----------------------------------------------------------------- tools

    def _coverage(
        self,
        points: Tensor,
        radii: Tensor,
        softness: float,
        irregular: bool = False,
        margin: float = 0.0,
        contact: Contact | None = None,
        heading: Tensor | None = None,
    ) -> tuple[slice, slice, Tensor]:
        """Soft coverage in [0, 1] of a swept path, within its bounding box."""
        rows, columns, reached, _ = self._sweep(points, radii, softness, irregular, margin, contact, heading)
        return rows, columns, reached.amax(dim=0)

    def _sweep(
        self,
        points: Tensor,
        radii: Tensor,
        softness: float,
        irregular: bool = False,
        margin: float = 0.0,
        contact: Contact | None = None,
        heading: Tensor | None = None,
    ) -> tuple[slice, slice, Tensor, Tensor]:
        """The coverage of each segment of a swept path, (segments, rows, columns), within its bounding box, and how
        far along its segment each cell lies, for reading values given at each point with _along."""
        radius_max = float(radii.max())
        projection = 1.0
        if contact is not None and contact.tip is not None:
            # A turned corner can project beyond the nominal radius in either direction.
            depth = 1.0 if contact.blade is not None else contact.tip
            projection = math.hypot(1.0, depth + abs(contact.slant))
        reach = radius_max * projection + 2.0 + margin
        if irregular:
            # On a broad press the highest part of the paper can extend past the usual two-cell border.
            raised = radius_max * (1 + COCKLE_VARIATION / 2) + GRAIN_VARIATION * (self.peak - 0.5)
            reach = max(reach, raised * projection)
        x0 = max(int(float(points[:, 0].min()) - reach), 0)
        x1 = min(int(float(points[:, 0].max()) + reach) + 1, self.width)
        y0 = max(int(float(points[:, 1].min()) - reach), 0)
        y1 = min(int(float(points[:, 1].max()) + reach) + 1, self.height)
        rows, columns = slice(y0, max(y1, y0)), slice(x0, max(x1, x0))
        pixel = torch.stack((self._xs[rows, columns], self._ys[rows, columns]), dim=-1)
        dab = len(points) == 1
        if dab:
            points, radii = points.repeat(2, 1), radii.repeat(2)
        start, end = points[:-1, None, None, :], points[1:, None, None, :]
        along = end - start
        offset = pixel[None] - start
        length = along.norm(dim=-1)
        position = (offset * along).sum(-1) / (length * length + 1e-9)
        fraction = position.clamp(0, 1)
        radius = _along(radii, fraction)
        if irregular:
            roughness = (radius / 8.0).clamp(max=1.0) * GRAIN_VARIATION
            spread = 1 - COCKLE_VARIATION / 2 + COCKLE_VARIATION * self.cockle[rows, columns]
            radius = radius * spread + roughness * (self.tooth[rows, columns] - 0.5)
        if contact is not None and contact.tip is not None:
            # A dab has no travel. During a pause keep the direction the brush came in on.
            assert heading is not None
            direction = torch.where(length[..., None] > 1e-6, along / length[..., None].clamp_min(1e-6), heading)
            ahead = (direction * offset).sum(-1)
            across = direction[..., 0] * offset[..., 1] - direction[..., 1] * offset[..., 0]
            covered = _flat_coverage(ahead, across, length, radius, contact, dab)
        else:
            distance = (offset - fraction[..., None] * along).norm(dim=-1)
            if contact is not None:
                covered = _soft_edge(distance, radius, softness) * radius.clamp_max(1.0)
            else:
                covered = ((radius - distance) / (softness * radius).clamp(min=1.0)).clamp(0, 1)
        return rows, columns, covered, fraction

    def apply_brush(
        self,
        points: Tensor,
        radii: Tensor,
        contact: Contact,
        concentration: Tensor,
        available_water: float,
        hairs: Tensor,
        on_tip: Tensor,
        reached: Tensor,
        resting_heading: tuple[float, float],
    ) -> tuple[float, Tensor, Tensor]:
        """Work the brush along a short piece of a stroke.

        The hairs are a profile in [0, 1] across the width of the brush: how closely the hairs
        at each position hold together. The other argument is the amount of each pigment riding on the tip
        of the brush, taken up from wet paint earlier in the stroke. Returns the net water and
        the net amount of each pigment that left the body of the brush, and what the tip now
        carries. The first two can be negative: a brush takes up wet paint as well as laying it down. Reached records
        the cells the stroke has reached: where the brush first reaches paint that has dried, it begins a new layer.
        """
        travel = points[-1] - points[0]
        distance = float(travel.norm())
        heading = travel / distance if distance > 0 else points.new_tensor(resting_heading)
        rows, columns, coverage = self._coverage(
            points,
            radii,
            contact.softness,
            irregular=True,
            margin=distance,
            contact=contact,
            heading=heading,
        )
        if coverage.numel() == 0:
            return 0.0, torch.zeros_like(concentration), on_tip
        tooth = self.tooth[rows, columns]
        water = self.water[rows, columns]
        touching = torch.sigmoid((tooth - (self.peak - contact.contact_level)) / 0.06)
        # A dry or thick load catches only the peaks of dry paper. Where water already stands on
        # the sheet it bridges the grain, and the hairs meet it everywhere they pass.
        touching = torch.maximum(touching, (water / BRIDGING_FILM).clamp(0, 1))
        # Position of each cell across the width of the brush, and the hairs that pass over it.
        # They keep their places along a stroke, so whatever they do is drawn out into streaks.
        if distance == 0 and contact.twist:
            # At rest the clumps sit along the turned edge, just as they do across a moving brush.
            heading = math.cos(contact.twist) * heading + math.sin(contact.twist) * torch.stack(
                (-heading[1], heading[0])
            )
        x = self._xs[rows, columns] - points[0, 0]
        y = self._ys[rows, columns] - points[0, 1]
        across = y * heading[0] - x * heading[1]
        # The hairs are deflected a little by the surface they are dragged over, so the streaks wander.
        across = across / radii.max() + HAIR_DEFLECTION * (2.0 * self.sizing[rows, columns] - 1.0)
        if hairs.ndim == 2:
            # A press prints the individual tips. In motion several tufts can cross the same
            # cell. Interpolate their contact too, or two gaps can cancel a lone moving tuft.
            along = x * heading[0] + y * heading[1]
            grid = torch.stack((across, (along - along.clamp(0, distance)) / radii.max()), dim=-1)
            face = torch.stack((hairs, _joined(hairs, contact.splay))) if distance else hairs[None]
            sampled = F.grid_sample(face[None], grid[None], padding_mode="border", align_corners=True)[0]
            hair = sampled[0]
            joined = sampled[1] if distance else _joined(hair, contact.splay)
        else:
            place = ((across * 0.5 + 0.5).clamp(0, 1) * (len(hairs) - 1)).long()
            hair = hairs[place]
            joined = _joined(hair, contact.splay)
        if contact.tufts:
            # A gap and a tuft each need a pixel to be distinct. Where both fall inside a
            # single cell, blend towards the mean share in contact instead of missing the mark.
            width = radii.max() * (abs(math.cos(contact.twist)) if distance else 1.0)
            resolved = (width / contact.tufts).clamp_max(1)
            joined = resolved * joined + (1 - resolved) * (1 - contact.splay)
            hair = resolved * hair + (1 - resolved) * 0.5
        touching = touching * joined
        footprint = coverage * touching
        # The share of each cell that is open paper; the rest is masking fluid, which the brush meets instead.
        masked = self.mask[rows, columns]
        on_paper = footprint * (1.0 - masked)
        # A stroke in standing water sets it moving. The hairs exchange momentum over
        # their footprint, leaving the current to carry the paint after the brush lifts.
        free = ((water - SHINE_DEPTH) / (1.0 - SHINE_DEPTH)).clamp(0, 1)
        entering = free * ~reached[rows, columns]
        momentum = self.momentum[:, rows, columns]
        if distance > 0:
            velocity = contact.push * travel.flip(0) / self.parameters.time_step
            momentum.lerp_(water * velocity[:, None, None], on_paper * free)
        if available_water > 0:
            self._open_layer(rows, columns, on_paper > LAYER_FOOTPRINT, reached)
        suspended = self.suspended[:, rows, columns]
        deposited = self.deposited[:, rows, columns]
        paint = concentration.reshape(-1, 1, 1) * (1.0 + contact.streaking * (2.0 * hair - 1.0))
        self._used.update((concentration > 0).nonzero().flatten().tolist())

        # The hairs sweep wet paint along in the direction the brush travels.
        if distance > 0 and contact.push > 0:
            # The sweep is made in short moves so that the paint is drawn out evenly. In each move
            # the paint under the hairs advances by the push, its share of the brush's own speed.
            moves = math.ceil(distance / PUSH_MOVE)
            step = travel / moves
            dx, dy = step.tolist()
            radius = radii[0]
            edge = (contact.softness * radius).clamp(min=1.0)
            for move in range(moves):
                centre = points[0] + step * move
                offset = torch.hypot(self._xs[rows, columns] - centre[0], self._ys[rows, columns] - centre[1])
                under = ((radius - offset) / edge).clamp(0, 1) * touching * (coverage > 0) * (1.0 - masked)
                # Water passes between the hairs more easily than the paint it carries.
                for field, share in ((water, WATER_PUSH_SHARE * contact.push), (suspended, contact.push)):
                    carried = field * (share * under)
                    field -= carried
                    field += _translate(carried, dx, dy)

        # The hairs stir up pigment that has settled. A brush with room in it wipes up much of
        # what it loosens, which is how a drained brush lifts paint; a full one only stirs it.
        # A paint that stains less readily than the brush scrubs gives up all that lies loose on the paper, and no
        # more. Paint settled on fixed paper is locked, and the hairs loosen only the share no fixative holds.
        # The buried layer gives up paint to the hairs as the top one does.
        unfixed = 1.0 - self.fixative[rows, columns]
        scrubbing = contact.scrub * on_paper * (water > 0) / self._staining
        loosened = torch.zeros_like(suspended)
        for settled in (deposited, self.buried[:, rows, columns]):
            loose = settled * unfixed
            taken = torch.minimum(loose * scrubbing, loose)
            settled -= taken
            loosened += taken
        wiped = contact.uptake * loosened
        suspended += loosened - wiped

        # Paint in the brush and paint on the sheet mix where they meet.
        mixed = contact.exchange * on_paper * (paint * water - suspended)
        # Paint passes from brush to sheet readily; only the tip of the brush takes paint back up.
        mixed = torch.where(mixed < 0, PICKUP_SHARE * mixed, mixed)
        suspended += mixed
        pigment_out = (mixed - wiped).sum(dim=(1, 2))

        # A brush that is not full soaks up standing water and the paint in it, and the emptier
        # the brush the thinner the film it can draw from.
        soaked = contact.thirst * on_paper * (water - contact.draw_depth).clamp(min=0)
        share = soaked / water.clamp(min=1e-6)
        taken = suspended * share
        momentum *= 1.0 - share
        suspended -= taken
        water -= soaked
        pigment_out -= taken.sum(dim=(1, 2))

        # The brush fills the paper to its target depth, and keeps releasing while it rests. It
        # gives water only to paper drier than itself: a film deep enough for the brush to draw
        # from is left as it is, so a drained brush wipes a moist wash and does not wet it.
        fill = (contact.target_depth * on_paper - water).clamp(min=0) * 0.7 * (water <= contact.draw_depth)
        added = torch.maximum(fill, contact.release * on_paper * (water < MAXIMUM_DEPTH))
        # Over masking fluid the brush leaves beads of paint on the rubber.
        beads = self.mask_water[rows, columns]
        bead_fill = (contact.target_depth * footprint * masked - beads).clamp(min=0) * 0.7
        beaded = torch.maximum(bead_fill, contact.release * footprint * masked * (beads < MAXIMUM_DEPTH))
        used = float(added.sum() + beaded.sum())
        if used > available_water:
            added *= available_water / used
            beaded *= available_water / used
            used = available_water
        water += added
        # The entering hairs displace water even in a stationary dab. Only the first
        # exchange strikes the pool. A resting brush feeds the bead gradually.
        immersed = BRUSH_IMMERSION * contact.target_depth * on_paper
        self.displacement[rows, columns] += entering * (immersed + added - soaked)
        suspended += added * paint
        beads += beaded
        self.mask_pigment[:, rows, columns] += beaded * paint
        pigment_out += (added * paint).sum(dim=(1, 2)) + (beaded * paint).sum(dim=(1, 2))

        # The tip carries off some of the wet paint it passes through and gives it back along the
        # next stretch of the stroke. This is what draws one colour out into another, pulls paint
        # from the edge of a wash, and mixes two colours stirred together in standing water.
        kept = math.exp(-distance / (CARRY_REACH * 2.0 * float(radii.max()))) * (1.0 - RESTING_SHED)
        released = on_tip * (1.0 - kept)
        # The emptier the brush, the more of what its tip carries is drawn up into its body and
        # the less goes back onto the sheet: a damp brush blends, a drained one lifts.
        drawn_up = contact.uptake * released
        on_tip = on_tip - drawn_up
        pigment_out -= drawn_up
        # The tip takes paint up as it sweeps through it: a brush at rest takes none.
        swept = min(1.0, distance / float(radii.max()))
        taken_up = (contact.carry * swept) * on_paper * suspended
        suspended -= taken_up
        receiving = on_paper * (water > 0)
        if float(receiving.sum()) > 0:
            shed = released - drawn_up
            suspended += shed.reshape(-1, 1, 1) * (receiving / receiving.sum())
            on_tip = on_tip - shed
        # Paint the hairs swept onto a sealed cell cannot stay on the paper there: it stands on the rubber.
        self._shed_onto_mask(rows, columns)
        return used - float(soaked.sum()), pigment_out, on_tip + taken_up.sum(dim=(1, 2))

    def _shed_onto_mask(self, rows: slice, columns: slice) -> None:
        sealed = self.mask[rows, columns] >= MASK_SEALED
        water = self.water[rows, columns]
        suspended = self.suspended[:, rows, columns]
        self.mask_water[rows, columns] += water * sealed
        self.mask_pigment[:, rows, columns] += suspended * sealed
        water *= ~sealed
        suspended *= ~sealed

    def apply_mask(self, points: Tensor, radii: Tensor) -> None:
        """Lay masking fluid along a path. It forms its skin only on paper with no film standing on it: put
        into wet paint, it mixes with the water and seals nothing. Paper it seals keeps a crisp edge in the picture."""
        radii = radii.clamp(min=MASK_SMALLEST_RADIUS)
        rows, columns, coverage = self._coverage(points, radii, MASK_EDGE_SOFTNESS, irregular=True)
        dry = (self.water[rows, columns] <= self.parameters.wet_threshold).float()
        mask = torch.maximum(self.mask[rows, columns], coverage * dry)
        self.mask[rows, columns] = mask
        self.crisp[rows, columns] |= mask >= MASK_SEALED

    def apply_pen(
        self, points: Tensor, radii: Tensor, amounts: Tensor, covered: Tensor, reached: Tensor, inked: Tensor
    ) -> None:
        """Draw a short piece of a pen line, laying the amount of each pigment on every cell the line covers fully.

        A cell is covered as far as its centre lies within the line, with a ramp one cell wide centred on the line's
        true edge, and no line is taken as narrower than one cell: a finer one lays a cell's worth of ink along its path
        rather than fading. Covered holds how far this line has already inked each cell, so where its pieces overlap or
        it crosses itself it lays no more; reached holds the cells it has reached, and inked those it has inked on dry
        paper, which keep a crisp edge once the line ends (end_pen_line). On dry paper the ink goes onto the paper and keeps a crisp edge; where a film
        stands it goes into the water and spreads with it; on masking fluid it stays on the rubber. On paint that has
        dried it begins a new layer, as a brush does.
        """
        rows, columns, coverage = self._coverage(points, radii.clamp(min=0.5) + 0.5, 0.0)
        masked = self.mask[rows, columns]
        self._open_layer(rows, columns, coverage * (1.0 - masked) > LAYER_FOOTPRINT, reached)
        laid = (coverage - covered[rows, columns]).clamp(min=0)
        covered[rows, columns] = torch.maximum(covered[rows, columns], coverage)
        ink = amounts.reshape(-1, 1, 1) * laid
        self.mask_pigment[:, rows, columns] += ink * masked
        on_paper = ink * (1.0 - masked)
        wet = self.water[rows, columns] > self.parameters.wet_threshold
        self.suspended[:, rows, columns] += on_paper * wet
        self.deposited[:, rows, columns] += on_paper * ~wet
        # Ink on dry paper is dry as it lands, so paint laid over it later lies over it.
        dry_ink = ~wet & (laid > 0) & (masked < 1.0)
        self.dried_paint[rows, columns] |= dry_ink
        inked[rows, columns] |= dry_ink
        self._used.update((amounts > 0).nonzero().flatten().tolist())

    def end_pen_line(self, inked: Tensor) -> None:
        """Give the cells a pen line inked on dry paper their crisp edge. It is given once the line has ended, so that
        layers the line begins as it goes are worked out with the edges the picture had, and keep their colour."""
        self.crisp |= inked

    def remove_mask(self, points: Tensor | None = None, radii: Tensor | None = None) -> None:
        """Rub masking fluid away, all of it or along a path. Paint dried on the rubber comes away with it;
        paint still wet on it is smeared onto the paper as it is rubbed, and over paint that has dried there it begins
        a new layer."""
        if points is None or radii is None:
            rows, columns = slice(None), slice(None)
            removed = self.mask.clone()
        else:
            rows, columns, coverage = self._coverage(points, radii, 0.3)
            removed = self.mask[rows, columns] * coverage
        mask = self.mask[rows, columns]
        share = (removed / mask.clamp(min=1e-6)).clamp(0, 1) * (mask > 0)
        beads = self.mask_water[rows, columns]
        on_rubber = self.mask_pigment[:, rows, columns]
        wet = beads > 0
        smeared = (share > 0) & wet
        self._open_layer(rows, columns, smeared, torch.zeros_like(self.dried_paint))
        self.water[rows, columns] += beads * share
        self.suspended[:, rows, columns] += on_rubber * share * wet
        beads *= 1.0 - share
        on_rubber *= 1.0 - share
        mask -= removed
        mask.clamp_(min=0)

    def apply_fixative(self, points: Tensor | None = None, radii: Tensor | None = None) -> None:
        """Lay fixative, alum size or acrylic medium, over the whole sheet or along a path. It dries clear and
        cannot be removed. Paint settled on the paper under it, and paint that settles there later, can no longer
        be lifted, rolled or scrubbed; wet paint on it flows as on bare paper. It takes only on paper with no film
        standing on it, and not on masking fluid, with which it would come away."""
        if points is None or radii is None:
            rows, columns = slice(None), slice(None)
            coverage = torch.ones_like(self.fixative)
        else:
            rows, columns, coverage = self._coverage(points, radii, 0.3)
        bare = (self.water[rows, columns] <= self.parameters.wet_threshold) & (self.mask[rows, columns] < MASK_SEALED)
        # Written in place: in a batch the sheet's fixative is a view of the batch's own.
        self.fixative[rows, columns] = torch.maximum(self.fixative[rows, columns], coverage * bare)

    def blot(self, points: Tensor, radii: Tensor) -> None:
        """Press absorbent tissue onto the sheet."""
        rows, columns, coverage = self._coverage(points, radii, 0.3)
        self.water[rows, columns] *= 1.0 - 0.9 * coverage
        self.momentum[:, rows, columns] *= 1.0 - 0.9 * coverage
        self.displacement[rows, columns] *= 1.0 - 0.9 * coverage
        self.suspended[:, rows, columns] *= 1.0 - 0.9 * coverage
        self.saturation[rows, columns] *= 1.0 - 0.3 * coverage
        # Tissue takes up the beads standing on masking fluid too, and the wet paint in them.
        wet = self.mask_water[rows, columns] > 0
        self.mask_pigment[:, rows, columns] *= 1.0 - 0.9 * coverage * wet
        self.mask_water[rows, columns] *= 1.0 - 0.9 * coverage

    def draw_graphite(self, points: Tensor, radii: Tensor, darkness: Tensor) -> None:
        """Draw pencil along a path, at a darkness given for each point. Marks build tone where they overlap a mark
        drawn before. On paper with no paint the graphite lies on the paper, under any paint laid later, and can be
        erased; on paint that has dried it lies on that paint, under any paint laid later, and cannot be. It takes
        nowhere paint is still wet."""
        rows, columns, reached, fraction = self._sweep(points, radii, 1.0)
        coverage = (reached * _along(darkness, fraction)).amax(dim=0)
        on_paper = 1.0 - self.mask[rows, columns]  # pencil on masking fluid comes away with the rubber
        mark = coverage * (0.35 + 0.65 * (self.tooth[rows, columns] + (1.0 - self.peak))) * on_paper
        through = (1.0 - GRAPHITE_SHADE * mark).clamp(0.0, 1.0)  # share of the light the mark lets through
        painted = self._painted(rows, columns)
        graphite = self.graphite[rows, columns]
        lit = (1.0 - GRAPHITE_SHADE * graphite).clamp(0.0, 1.0)
        graphite.copy_(torch.where(painted, graphite, (1.0 - lit * through) / GRAPHITE_SHADE))
        on_paint = painted & self._dry_paper(rows, columns) & (mark > 0)
        if bool(on_paint.any()):
            self._lay_on_top(rows, columns, on_paint, torch.zeros_like(through)[None], through.sqrt()[None])

    def draw_dry(
        self,
        points: Tensor,
        radii: Tensor,
        pressures: Tensor,
        strength: Tensor,
        medium: dry_media.DryMedium,
        covered: Tensor,
    ) -> None:
        """Draw a short piece of a line with a dry stick: coloured pencil or pastel.

        Pressures, one per point, decide how deep into the grain the stick reaches; strength holds the stick's amount of
        each pigment. The stick takes only on paper with no film standing on it and no fuller than damp, and never on
        masking fluid. Each mark lies over the paint and the marks already there and under any paint laid later; no
        water moves it. Covered holds how far this line has already marked each cell, so where its pieces overlap or it
        crosses itself it lays no more.
        """
        radii = radii.clamp(min=0.5) + 0.5  # no line is drawn narrower than a cell, as with the pen
        rows, columns, reached, fraction = self._sweep(points, radii, 0.0)
        if reached.numel() == 0:  # the piece lies wholly off the sheet
            return
        touched = dry_media.touched_share(
            self.tooth[rows, columns], self.peak, _along(pressures, fraction), _along(radii, fraction)
        )
        coverage = (reached * touched).amax(dim=0)
        weight = coverage * (1.0 - self.mask[rows, columns]) * self._dry_paper(rows, columns)
        laid = (weight - covered[rows, columns]).clamp(min=0)
        covered[rows, columns] = torch.maximum(covered[rows, columns], weight)
        cells = laid > 1e-4
        if not bool(cells.any()):
            return
        mark = medium.layer(laid, strength, self.pigment_absorption, self.pigment_scattering)
        self._lay_on_top(rows, columns, cells, *mark)

    def erase_graphite(self, points: Tensor, radii: Tensor) -> None:
        """Rub pencil off the paper. Pencil under paint, or drawn on paint, is out of the eraser's reach."""
        rows, columns, coverage = self._coverage(points, radii, 0.5)
        self.graphite[rows, columns] *= 1.0 - coverage * ~self._painted(rows, columns)

    def _paint_in(self, rows: slice, columns: slice) -> Tensor:
        """Amount of paint kept as pigment in each cell within the rows and columns, in every layer."""
        return (
            self.suspended[:, rows, columns] + self.deposited[:, rows, columns] + self.buried[:, rows, columns]
        ).sum(0)

    def _painted(self, rows: slice, columns: slice) -> Tensor:
        """Cells within the rows and columns that hold paint, or whose colour paint or marks pressed beneath it has
        visibly changed."""
        pressed = self.substrate_change[:, rows, columns].abs().amax(0) > LAYER_MERGE_ERROR
        return (self._paint_in(rows, columns) > LAYER_PIGMENT) | pressed


class SheetBatch:
    """Several sheets of the same size and paint box, advanced together in one pass.

    Each sheet keeps its own paper, brush work and tilt. Their water and pigment are held
    in one stack, of which each sheet sees its own slice, so time passes on all of them
    for about the cost of one.
    """

    def __init__(self, sheets: Sequence[Sheet]) -> None:
        first = sheets[0]
        for sheet in sheets:
            if (sheet.tooth.shape, sheet.pigments, sheet.parameters) != (
                first.tooth.shape,
                first.pigments,
                first.parameters,
            ):
                raise ValueError("sheets in a batch must share their size, pigments and parameters")
        self.sheets = tuple(sheets)
        tooth, cockle, sizing = (
            torch.stack([getattr(sheet, name) for sheet in sheets]) for name in ("tooth", "cockle", "sizing")
        )
        paper = Paper(tooth, cockle, sizing)
        self._stack = Sheet(paper, first.pigments, first.parameters)
        self._stack._painted_sheets = self.sheets
        for index, sheet in enumerate(sheets):
            for name in ("water", "saturation", "mask", "mask_water", "fixative", "dried_paint", "displacement"):
                held = getattr(self._stack, name)[index]
                held.copy_(getattr(sheet, name))
                setattr(sheet, name, held)
            for name in ("suspended", "deposited", "buried", "mask_pigment", "momentum"):
                held = getattr(self._stack, name)[:, index]
                held.copy_(getattr(sheet, name))
                setattr(sheet, name, held)

    def advance(self, duration: float) -> None:
        """Advance every sheet by a duration that is a multiple of the time step."""
        stack = self._stack
        stack._used = set().union(*(sheet._used for sheet in self.sheets))
        device = stack.tooth.device
        stack.tilt = (
            torch.tensor([float(sheet.tilt[0]) for sheet in self.sheets], device=device).reshape(-1, 1, 1),
            torch.tensor([float(sheet.tilt[1]) for sheet in self.sheets], device=device).reshape(-1, 1, 1),
        )
        stack.advance(duration)


@dataclass(frozen=True)
class Support:
    """What a painting is painted on, chosen once when it is begun and regenerated from the seed on every command.

    SUPPORTS names the presets. An option that changes one aspect of the sheet, such as its colour, replaces
    that field of the preset it is given with, so every option describes the same sheet and none stands apart.
    """

    grain: Grain = COLD_PRESS_GRAIN
    color: tuple[float, float, float] = PAPER_COLOR
    relief_shading: float = 0.05  # how strongly the relief of the grain shades the bare sheet
    parameters: SimulationParameters = SimulationParameters()


SUPPORTS = {
    "cold_press": Support(),
    # Pressed smooth: a fine grain a fifth as deep, and a surface that keeps the film on top longer, lifts more
    # easily and dries its edges harder.
    "hot_press": Support(
        grain=Grain(octaves=((1, 0.5), (2, 0.5)), depth=0.2),
        parameters=SimulationParameters(
            absorption_rate=0.01,
            capacity_maximum=0.42,
            absorbed_pigment=0.2,
            sizing_unevenness=0.6,
            wicking_unevenness=0.8,
            resolubility=0.6,
        ),
    ),
    # Unpressed: a coarse grain of broad tops and deep pits, which hold water and coarse granulation. The bare
    # sheet is shaded only by the grain finer than about 5 pixels, so its relief is shaded more strongly.
    "rough": Support(
        grain=Grain(octaves=((3, 0.2), (6, 0.35), (12, 0.45)), plateaus=0.6),
        relief_shading=0.45,
        parameters=SimulationParameters(tooth_pressure=0.15, granulation_strength=0.55, sedimentation=30.0),
    ),
}


def support_sheet(
    support: Support,
    height: int,
    width: int,
    seed: int,
    device: torch.device,
    pigments: Sequence[Pigment],
    printed: Tensor | None = None,
) -> Sheet:
    """Return a sheet of the support; the same seed always gives the same sheet.

    A printed ground, RGB in [0, 1] with shape (3, H, W), multiplies the colour of the support as ink does.
    """
    ground = torch.tensor(support.color).reshape(3, 1, 1)
    if printed is not None:
        ground = ground * printed
    paper = replace(
        generate_paper(height, width, seed, device, support.grain),
        ground=ground.to(device),
        relief_shading=support.relief_shading,
    )
    return Sheet(paper, pigments, support.parameters)
