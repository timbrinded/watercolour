"""Flow and settling in the wet part of one sheet or a batch of sheets."""

from __future__ import annotations

from functools import lru_cache
from typing import TYPE_CHECKING, NamedTuple

import torch
import torch.nn.functional as F
from torch import Tensor

from . import accelerator

if TYPE_CHECKING:
    from .simulation import Region, Sheet, SimulationParameters


# Depth of film that stands over the peaks of the grain. A deeper film is an unbroken, shining
# surface; a thinner one lies in the valleys and is broken up by the grain.
SHINE_DEPTH = 0.15

# Damping of the surface-tension flux. Levelling and surface tension share one explicit
# update: with levelling using at most 0.15 of the stable range per substep, this value
# keeps their sum inside it.
SURFACE_TENSION_DAMPING = 160.0

# Maximum travel along either axis in one explicit substep, in cells.
WAVE_COURANT = 0.32
CURRENT_COURANT = 0.2

# How much a unit of tilt lowers the depth at which the downhill edge of a puddle advances.
TILT_RELEASE = 3.0

# Largest share of the difference between two cells that the surface stream may even out in one substep.
STABLE_SPREADING = 0.12

# Depth of film below which settled pigment does not roll at all, and the depth at which it
# rolls freely. A granulating paint in an ordinary wash stays where it settles; charged into
# deep water it gathers in the hollows of the grain.
SEDIMENT_ONSET_DEPTH = 0.5
SEDIMENT_FREE_DEPTH = 1.0
ROLLING_DEPTH_SCALE = 1.0 / (SEDIMENT_FREE_DEPTH - SEDIMENT_ONSET_DEPTH)

# How readily settled grains roll, as a share of how readily grains in suspension drift.
SETTLED_ROLLING = 0.1

# Masking fluid: a cell this fully covered is sealed, so no water crosses into it or out of it.
MASK_SEALED = 0.5


def faces(field: Tensor, axis: int) -> tuple[Tensor, Tensor]:
    """Return the two cells on either side of each interior face along an axis."""
    if axis == 0:
        return field[..., :-1, :], field[..., 1:, :]
    return field[..., :, :-1], field[..., :, 1:]


def transport(field: Tensor, flux_y: Tensor, flux_x: Tensor) -> None:
    """Move quantity across faces; positive flux goes toward the higher index."""
    field[..., :-1, :] -= flux_y
    field[..., 1:, :] += flux_y
    field[..., :, :-1] -= flux_x
    field[..., :, 1:] += flux_x


def _laplacian(field: Tensor, inside: Tensor) -> Tensor:
    """Curvature of the film measured within the puddle only.

    Neighbours outside the puddle are ignored, which is the boundary condition of a
    film that wets the paper completely: its edge is not pulled back by surface tension.
    """
    padded = F.pad(field, (1, 1, 1, 1))
    present = F.pad(inside, (1, 1, 1, 1)).float()
    total = torch.zeros_like(field)
    for rows, columns in (
        (slice(0, -2), slice(1, -1)),
        (slice(2, None), slice(1, -1)),
        (slice(1, -1), slice(0, -2)),
        (slice(1, -1), slice(2, None)),
    ):
        total += present[..., rows, columns] * (padded[..., rows, columns] - field)
    return total


@lru_cache(maxsize=16)
def _pool_kernel(radius: float, device: torch.device, dtype: torch.dtype) -> Tensor:
    reach = int(3 * radius)
    offsets = torch.arange(-reach, reach + 1, device=device, dtype=dtype)
    kernel = torch.exp(-0.5 * (offsets / radius) ** 2)
    return kernel / kernel.sum()


def _smooth_within(
    field: Tensor, inside: Tensor, radius: float, launch: accelerator.Kernels | None
) -> tuple[Tensor, Tensor]:
    """Gaussian smoothing of a field using only values inside the puddle.

    Also returns the share of each cell's surroundings that is inside the puddle. Where
    that share is small there is too little water to average over and the result is not smooth.
    """
    kernel = _pool_kernel(radius, field.device, field.dtype)
    reach = kernel.numel() // 2
    pair = torch.stack((field * inside, inside))
    if launch is not None and not field.is_cuda:
        partial = torch.zeros_like(pair)
        size = pair.numel(), *field.shape[-2:], reach
        launch("smooth", (*size, 1), (pair, partial, kernel))
        pair.zero_()
        launch("smooth", (*size, 0), (partial, pair, kernel))
    else:
        stacked = pair.reshape(-1, 1, *field.shape[-2:])
        stacked = F.conv2d(stacked, kernel.reshape(1, 1, -1, 1), padding=(reach, 0))
        stacked = F.conv2d(stacked, kernel.reshape(1, 1, 1, -1), padding=(0, reach))
        pair = stacked.reshape_as(pair)
    smoothed, coverage = pair
    return torch.where(inside, smoothed / coverage.clamp(min=1e-6), field), coverage


class _Film(NamedTuple):
    """Fields for a substep, in the argument order of the water_flux kernel."""

    water: Tensor
    pressure: Tensor  # depth, paper relief and the pull of wetted paper
    curvature: Tensor  # curvature of the water surface, on which surface tension acts
    pool_pressure: Tensor  # pressure of the smoothed film: depth and surface tension at the scale of the pool
    body: Tensor  # 1 in the body of a pool, falling to 0 where the film is patchy
    thickness: Tensor  # total pigment concentration, which thickens the paint and lowers its surface tension
    wet: Tensor
    advance: Tensor  # depth a puddle must reach before its edge moves onto each cell
    wicking: Tensor  # mobility of water along the surface of damp paper


def _water_flux(film: _Film, p: SimulationParameters, rate: float, axis: int, pull: float | Tensor) -> Tensor:
    """Water crossing each face in one substep; positive toward the higher index."""
    depth_lower, depth_upper = faces(film.water, axis)
    depth = (0.5 * (depth_lower + depth_upper)).clamp(max=p.mobility_depth_limit)
    thick_lower, thick_upper = faces(film.thickness, axis)
    slowed = rate / (1.0 + p.viscosity * 0.5 * (thick_lower + thick_upper))
    # A film flowing over paper it does not slip on carries h^3/(3 viscosity) per unit of pressure
    # gradient (lubrication theory). The roughness of the paper moves the no-slip plane into the
    # grain and holds a film that lies within it, so it slows thin films rather than letting them
    # slip: the mobility is the cube of the depth, with no square term. It is taken relative to a
    # full wash, at which the flow rates were set, so a full wash flows as before. The cube is held
    # at the square of the depth limit, the fastest flow the explicit substep was built to contain,
    # so every film deeper than about 1.19 moves at that one rate.
    mobility = slowed * (depth**3).clamp(max=p.mobility_depth_limit**2)
    # Damp paper also carries a little water along its own surface, however thin the film. That
    # water answers to depth and to the pull of the paper, not to the shape of a free surface:
    # given surface tension to act on, it pumps a thin broken film into deep drops.
    wicking = slowed * torch.minimum(*faces(film.wicking, axis))

    lower, upper = faces(film.pressure, axis)
    flux = (mobility + wicking) * (lower - upper + pull)

    # Surface tension drives water toward where the surface is more concave. The term is
    # stiff, so it is damped to keep the explicit update stable (after Vantzos et al. 2018);
    # the cost is that it acts fully at small scales and only slowly at large ones.
    curve_lower, curve_upper = faces(film.curvature, axis)
    flux = flux + mobility * p.surface_tension * (curve_upper - curve_lower) / (
        1.0 + SURFACE_TENSION_DAMPING * mobility * p.surface_tension
    )

    # At the scale of the pool neither levelling nor surface tension is stiff, so water
    # moves at a rate much nearer its true one.
    pool_lower, pool_upper = faces(film.pool_pressure, axis)
    flux = flux + p.pool_speed * mobility * (pool_lower - pool_upper) * torch.minimum(*faces(film.body, axis))

    # The edge of a puddle holds until the water behind it is deep enough to advance.
    wet_lower, wet_upper = faces(film.wet, axis)
    advance_lower, advance_upper = faces(film.advance, axis)
    # On a tilted sheet the weight of the water bears on its lower edge, which gives way sooner
    # there (and later at the upper edge): this is what lets a loaded passage run.
    downhill = TILT_RELEASE * torch.as_tensor(pull, device=film.water.device)
    open_upward = wet_upper | (depth_lower > advance_upper * (1.0 - downhill).clamp(0.1, 2.0))
    open_downward = wet_lower | (depth_upper > advance_lower * (1.0 + downhill).clamp(0.1, 2.0))
    return torch.where(flux > 0, flux * open_upward, flux * open_downward)


def _surface_stream(film: _Film, p: SimulationParameters, rate: float, axis: int) -> Tensor:
    """Volume of surface water streaming across each face in one substep, toward clearer water."""
    depth_lower, depth_upper = faces(film.water, axis)
    depth = (0.5 * (depth_lower + depth_upper)).clamp(max=p.mobility_depth_limit)
    thick_lower, thick_upper = faces(film.thickness, axis)
    wet_lower, wet_upper = faces(film.wet, axis)
    # A surface stream needs a film deep enough to have a free surface: it runs in shiny
    # water and dies away as the film thins to a moist sheen.
    free = ((depth - p.stream_minimum_depth) / p.stream_minimum_depth).clamp(0, 1)
    # The stream spreads paint as diffusion does, the faster the thicker the paint. One explicit
    # substep can carry only so much: beyond that the paint would overshoot from cell to cell and
    # settle into a checkerboard, so the stream is held to the fastest rate that stays smooth.
    spreading = rate * depth * torch.maximum(thick_lower, thick_upper)
    held = STABLE_SPREADING / spreading.clamp(min=STABLE_SPREADING)
    # A stream driven by a stress on the surface, not by a pressure, carries h^2/(2 viscosity):
    # it stays a square of the depth where the pressure-driven film flow is a cube.
    return rate * held * free * depth**2 * (thick_lower - thick_upper) * (wet_lower & wet_upper)


def _outflow(flux_y: Tensor, flux_x: Tensor, like: Tensor) -> Tensor:
    """Total leaving each cell across its four faces."""
    outflow = torch.zeros_like(like)
    outflow[..., :-1, :] += flux_y.clamp(min=0)
    outflow[..., 1:, :] += (-flux_y).clamp(min=0)
    outflow[..., :, :-1] += flux_x.clamp(min=0)
    outflow[..., :, 1:] += (-flux_x).clamp(min=0)
    return outflow


def _limit_outflow(flux_y: Tensor, flux_x: Tensor, available: Tensor) -> tuple[Tensor, Tensor]:
    """Scale fluxes down so that no cell gives away more than is available to it."""
    share = (available / (_outflow(flux_y, flux_x, available) + 1e-9)).clamp(max=1.0)
    flux_y = torch.where(flux_y > 0, flux_y * share[..., :-1, :], flux_y * share[..., 1:, :])
    flux_x = torch.where(flux_x > 0, flux_x * share[..., :, :-1], flux_x * share[..., :, 1:])
    return flux_y, flux_x


def _current_flux(
    momentum: Tensor, displacement: Tensor, speed_squared: Tensor, limit: Tensor, dt: float, axis: int
) -> Tensor:
    """Accelerate the film down the slope of a disturbance, returning its volume flux."""
    lower, upper = faces(momentum, axis)
    slope = torch.sub(*faces(displacement, axis))
    # The shallow-water wave speed squared is gravity times free depth. Take the
    # shallower depth at each face so dry paper and masking fluid are walls.
    wave = torch.minimum(*faces(speed_squared, axis))
    impulse = 0.5 * dt * wave * slope
    lower += impulse
    upper += impulse
    momentum.clamp_(min=-limit, max=limit)
    # The two cells send opposite travelling waves across the face. The pressure jump term
    # damps cell-scale waves without diffusing the pigment or the tangential current.
    return 0.5 * dt * (lower + upper + wave.sqrt() * slope) * (wave > 0)


def _current(
    momentum: Tensor,
    displacement: Tensor,
    film: _Film,
    sealed: Tensor,
    flux_y: Tensor,
    flux_x: Tensor,
    p: SimulationParameters,
    dt: float,
) -> tuple[Tensor, Tensor]:
    """Advance the fast disturbance over the slowly levelling film.

    Displacement is a pressure head relative to the slow film, not a second
    reservoir. Its gradient drives horizontal momentum in both directions.
    The divergence of that current changes the head, so a wave can travel
    across a level wash and turn back at the rim. The water carries its own
    momentum as well as pigment, so a brush can leave rotating currents.
    """
    depth = (film.water - SHINE_DEPTH).clamp(0, p.mobility_depth_limit) * ~sealed
    # Implicit bed friction increases with viscosity and as the inverse square
    # of depth. Where the water lies within the grain, only the slow flow remains.
    drag = p.bottom_drag * (1.0 + p.viscosity * film.thickness) * dt
    depth_squared = depth.square()
    momentum *= depth_squared / (depth_squared + drag).clamp(min=1e-9)
    speed_squared = (depth * p.wave_speed**2).clamp(max=(WAVE_COURANT / dt) ** 2)
    limit = film.water * (CURRENT_COURANT / dt)
    surge_y = _current_flux(momentum[0], displacement, speed_squared, limit, dt, 0)
    surge_x = _current_flux(momentum[1], displacement, speed_squared, limit, dt, 1)
    total_y, total_x = _limit_outflow(flux_y + surge_y, flux_x + surge_x, film.water)
    # Only the additional water that actually crossed each face changes the wave height.
    transport(displacement, total_y - flux_y, total_x - flux_x)
    displacement *= 1.0 / (1.0 + dt * p.bottom_drag)
    velocity = momentum / film.water.clamp(min=SHINE_DEPTH)
    transport(momentum, _carried(velocity, total_y, 0), _carried(velocity, total_x, 1))
    return total_y, total_x


def _carried(concentration: Tensor, flux: Tensor, axis: int, wet: Tensor | None = None) -> Tensor:
    """Carry an amount per unit water from the upstream cell across each face.

    For pigment in a fast current, reconstruct its concentration at the face.
    Using just the cell mean blurs a streak every time it crosses a cell.
    """
    lower, upper = faces(concentration, axis)
    if wet is None:
        return torch.where(flux > 0, lower, upper) * flux
    gradient = (upper - lower) * torch.logical_and(*faces(wet, axis))
    left, right = faces(gradient, axis)
    # Half a van Leer slope: zero at an extremum or beside a dry cell.
    slope = (left * right).clamp(min=0) / (left.abs() + right.abs()).clamp(min=1e-9) * left.sign()
    pad = (0, 0, 1, 1) if axis == 0 else (1, 1, 0, 0)
    low, high = faces(F.pad(slope, pad), axis)
    return torch.where(flux > 0, lower + low, upper - high) * flux


def _pigment_flux(concentration: Tensor, water: Tensor, wet: Tensor, flux: Tensor, spread: float, axis: int) -> Tensor:
    """Pigment carried by the water flux, plus diffusion through the film."""
    lower, upper = faces(concentration, axis)
    carried = _carried(concentration, flux, axis)
    wet_lower, wet_upper = faces(wet, axis)
    depth_lower, depth_upper = faces(water, axis)
    depth = torch.minimum(depth_lower, depth_upper).clamp(max=1.0) * (wet_lower & wet_upper)
    # Pigment in a thin film lies against the paper and spreads little.
    return carried + spread * depth * depth * (lower - upper)


def _sediment_flux(suspended: Tensor, water: Tensor, wet: Tensor, downhill: Tensor, axis: int) -> Tensor:
    """Pigment rolling down the grain across each face: a share of what the higher cell holds.

    It rolls only where there is depth of water to carry it. In the film of an ordinary wash
    it stays where it settled; in deep water a granulating paint gathers in the hollows.
    """
    lower, upper = faces(suspended, axis)
    wet_lower, wet_upper = faces(wet, axis)
    depth = torch.minimum(*faces(water, axis)) * (wet_lower & wet_upper)
    freedom = ((depth - SEDIMENT_ONSET_DEPTH) / (SEDIMENT_FREE_DEPTH - SEDIMENT_ONSET_DEPTH)).clamp(0, 1)
    return torch.where(downhill > 0, downhill * lower, downhill * upper) * freedom * freedom


class _Wash:
    """Paper properties, flow rates and moving fields shared by all substeps of one time step."""

    def __init__(self, sheet: Sheet, region: Region, used: list[int]) -> None:
        p = self.parameters = sheet.parameters
        dt = p.time_step
        self.tilt = sheet.tilt
        self.step = dt / p.flow_substeps
        self.rate = p.flow_rate * dt / p.flow_substeps
        self.surface_rate = p.marangoni * dt / p.flow_substeps
        self.spread = p.pigment_diffusion * dt / p.flow_substeps
        water = self.water = sheet.water[..., *region]
        tooth = self.tooth = sheet.tooth[..., *region]
        self.relief = p.tooth_pressure * tooth + p.cockle_pressure * sheet.cockle[..., *region]
        # Paper counts as fully wettable once it has taken up a modest share of its capacity.
        dampness = self.dampness = (
            sheet.saturation[..., *region] / (p.wettable_saturation * sheet.capacity[..., *region])
        ).clamp(0, 1)
        # Sizing is uneven: where it is heavy, dry paper is harder to wet and damp paper carries
        # water more slowly, so a wet edge is held in some places and let through in others.
        sizing = sheet.sizing[..., *region]
        # Depth a puddle must reach before its edge advances onto a neighbouring cell: high on
        # dry paper, falling to almost nothing as the paper becomes damp. Sizing heavier than
        # average raises it and lighter sizing does not lower it, so an ordinary stroke keeps its
        # edge everywhere while a flooded one creeps forward in lobes.
        self.advance = (
            p.damp_advance_depth
            + p.dry_advance_depth
            * (0.7 + 0.6 * tooth)
            * torch.exp(p.sizing_unevenness * (2.0 * sizing - 1.0).clamp(min=0))
            * (1.0 - dampness) ** 2
        )
        self.wicking = p.wicking * dampness * torch.exp(p.wicking_unevenness * (1.0 - 2.0 * sizing))
        # Masking fluid seals the paper: no water crosses a face with a sealed cell on either side, so a
        # wash meets the rubber as it meets a wall, and its paint gathers along the edge.
        self.sealed = sheet.mask[..., *region] >= MASK_SEALED
        # Heavy pigment sinks through the film and rolls down the slopes of the grain into its
        # hollows. The paper's own relief is fixed, so its slope across each face is too. Only a
        # paint that really granulates does this: the effect falls away as the square of the tendency.
        per_pigment = (-1,) + (1,) * water.ndim
        self.drift = p.sedimentation * dt / p.flow_substeps * sheet._granulation[used].reshape(per_pigment) ** 2
        momentum = self.momentum = sheet.momentum[..., *region]
        displacement = self.displacement = sheet.displacement[..., *region]
        self.moving = bool(momentum.any() | displacement.any())

    def film(self, water: Tensor, suspended: Tensor, launch: accelerator.Kernels | None = None) -> tuple[_Film, Tensor]:
        """Evaluate pressure and pigment concentration before moving anything across a face."""
        p = self.parameters
        wet = water > p.wet_threshold
        concentration = suspended / water.clamp(min=1e-6)
        thickness = concentration.sum(dim=0).clamp(max=p.thickness_limit)
        wetting = p.wetting_strength * self.dampness * torch.exp(-water / p.wetting_depth)
        smooth, coverage = _smooth_within(water, wet, p.pool_scale, launch)
        if launch is None:
            curvature = _laplacian(water, wet)
            pool = smooth - p.surface_tension * _laplacian(smooth, wet)
        else:
            curvature, pool = torch.empty_like(water), torch.empty_like(water)
            size = water.numel(), *water.shape[-2:]
            launch("pressure", size, (water, smooth, wet, curvature, pool), p.surface_tension)
        # A one-sided average at the rim of a pool would drive the wash into deep drops.
        body = ((coverage - 0.98) / 0.02).clamp(0, 1)
        pressure = water + self.relief - wetting
        return _Film(water, pressure, curvature, pool, body, thickness, wet, self.advance, self.wicking), concentration


def move(sheet: Sheet, region: Region, used: list[int], suspended: Tensor) -> None:
    """Move the water film and the pigment in it.

    The film obeys a thin-film equation: flux is mobility, the cube of the depth, times
    the gradient of a pressure made of depth, the relief of the paper, surface tension
    (the curvature of the water surface) and the pull of wetted paper on a thin film.
    Paint lowers surface tension, so water is also drawn from paint-rich areas toward
    clear water. Pigment is a separate quantity carried by that flux and diffusing
    through the film.
    """
    wash = _Wash(sheet, region, used)
    motion = wash.water, wash.momentum, wash.displacement
    paper = wash.tooth, wash.advance, wash.wicking, wash.relief, wash.dampness
    launch = accelerator.for_fields(suspended, wash.drift, *motion, *paper)
    if launch and suspended.is_contiguous() and wash.parameters.stream_minimum_depth > 0:
        _move_native(wash, suspended, launch)
    else:
        _move_torch(wash, suspended)


def _move_torch(wash: _Wash, suspended: Tensor) -> None:
    p = wash.parameters
    water, sealed = wash.water, wash.sealed
    open_y = ~torch.logical_or(*faces(sealed, 0))
    open_x = ~torch.logical_or(*faces(sealed, 1))
    downhill_y = wash.drift * torch.sub(*faces(wash.tooth, 0))
    downhill_x = wash.drift * torch.sub(*faces(wash.tooth, 1))
    for _ in range(p.flow_substeps):
        film, concentration = wash.film(water, suspended)
        flux_y = _water_flux(film, p, wash.rate, 0, wash.tilt[1]) * open_y
        flux_x = _water_flux(film, p, wash.rate, 1, wash.tilt[0]) * open_x

        # A cell cannot give away more water than it holds.
        base_y, base_x = _limit_outflow(flux_y, flux_x, water)
        if wash.moving:
            flux_y, flux_x = _current(wash.momentum, wash.displacement, film, sealed, base_y, base_x, p, wash.step)
        else:
            flux_y, flux_x = base_y, base_x

        # Paint lowers surface tension, so the surface of the film streams from paint-rich
        # water toward clear water while clear water returns beneath it (the Marangoni
        # effect). Pigment is carried across the pool; the depth of the water is unchanged.
        stream_y = _surface_stream(film, p, wash.surface_rate, 0) * open_y
        stream_x = _surface_stream(film, p, wash.surface_rate, 1) * open_x
        stream_y, stream_x = _limit_outflow(stream_y, stream_x, 0.5 * water)

        pigment_y = _pigment_flux(concentration, water, film.wet, base_y + stream_y, wash.spread, 0)
        pigment_x = _pigment_flux(concentration, water, film.wet, base_x + stream_x, wash.spread, 1)
        if wash.moving:
            pigment_y += _carried(concentration, flux_y - base_y, 0, film.wet)
            pigment_x += _carried(concentration, flux_x - base_x, 1, film.wet)
        pigment_y = pigment_y + _sediment_flux(suspended, water, film.wet, downhill_y, 0)
        pigment_x = pigment_x + _sediment_flux(suspended, water, film.wet, downhill_x, 1)
        # Flow, stream and diffusion together must not take more of a pigment than a cell holds.
        pigment_y, pigment_x = _limit_outflow(pigment_y, pigment_x, suspended)
        transport(water, flux_y, flux_x)
        transport(suspended, pigment_y, pigment_x)
        water.clamp_(min=0)
        suspended.clamp_(min=0)


def _limit(launch: accelerator.Kernels, flux: Tensor, available: Tensor, share: Tensor, fraction: float = 1.0) -> None:
    size = available.numel(), available.size(-1)
    launch("outflow_share", size, (flux, available, share), fraction)
    launch("limit_flux", size, (flux, share))


def _move_native(wash: _Wash, suspended: Tensor, launch: accelerator.Kernels) -> None:
    p = wash.parameters
    step = wash.step
    momentum, displacement = wash.momentum, wash.displacement
    # A region can have the row stride of the entire sheet.
    water = wash.water.contiguous()
    tooth, sealed = wash.tooth.contiguous(), wash.sealed.contiguous()
    wash.advance, wash.wicking = wash.advance.contiguous(), wash.wicking.contiguous()
    motion, head = momentum.contiguous(), displacement.contiguous()
    height, width = water.shape[-2:]
    cells, count = water.numel(), suspended.numel()
    axes = 2 * cells, height, width
    sheets = cells // (height * width)
    pull = torch.stack(
        [
            torch.as_tensor(t, device=water.device, dtype=water.dtype).reshape(-1).expand(sheets)
            for t in reversed(wash.tilt)
        ],
        dim=1,
    )

    # PyTorch's CUDA divide by a scalar multiplies by its reciprocal.
    divisor = 1.0 / p.stream_minimum_depth if water.is_cuda else p.stream_minimum_depth
    rates = (
        wash.rate, wash.surface_rate, p.viscosity, p.mobility_depth_limit,
        p.mobility_depth_limit**2, p.surface_tension, SURFACE_TENSION_DAMPING, p.pool_speed, TILT_RELEASE,
        p.stream_minimum_depth, divisor, STABLE_SPREADING,
    )  # fmt: skip

    # Each face belongs to the cell above or to its left. The last row of
    # vertical faces and the last column of horizontal faces stay at zero.
    base = water.new_zeros((2, cells))
    stream = torch.zeros_like(base)
    share = torch.empty_like(water)
    wave = torch.empty_like(base) if wash.moving else None
    total = torch.zeros_like(base) if wash.moving else None
    pigment = water.new_zeros((2, count))
    paint_share = torch.empty_like(suspended)

    for _ in range(p.flow_substeps):
        film, concentration = wash.film(water, suspended, launch)
        launch("water_flux", axes, (*film, sealed, pull, base, stream), *rates)
        _limit(launch, base, water, share)

        if total is not None:
            launch(
                "accelerate", axes, (water, film.thickness, sealed, motion, head, wave),
                step, (WAVE_COURANT / step) ** 2, SHINE_DEPTH,
                p.mobility_depth_limit, p.bottom_drag, p.viscosity, p.wave_speed**2,
            )  # fmt: skip
            # Clamping in the original layout preserves signed zero even in
            # the scalar tail of a vectorized row on the CPU.
            momentum.copy_(motion)
            limit = water * (CURRENT_COURANT / step)
            for component in momentum.unbind(0):
                component.clamp_(min=-limit, max=limit)
            motion.copy_(momentum)
            velocity = motion / water.clamp(min=SHINE_DEPTH)
            launch("current", axes, (motion, head, wave, base, total), step)
            _limit(launch, total, water, share)
            damping = 1.0 / (1.0 + step * p.bottom_drag)
            launch("transport_motion", (cells, height, width), (motion, velocity, head, total, base), damping)
        if count:
            _limit(launch, stream, water, share, 0.5)
            paint = water, film.wet, tooth, wash.drift, concentration, suspended, base, stream, total, pigment
            launch(
                "pigment_flux",
                (2 * count, height, width, cells),
                paint,
                wash.spread,
                SEDIMENT_ONSET_DEPTH,
                ROLLING_DEPTH_SCALE,
            )
            _limit(launch, pigment, suspended, paint_share)
            launch("transport", (count, width), (suspended, pigment))
        launch("transport", (cells, width), (water, total if total is not None else base))
    wash.water.copy_(water)
    if wash.moving:
        momentum.copy_(motion)
        displacement.copy_(head)


def settle(sheet: Sheet, region: Region, used: list[int], suspended: Tensor, deposited: Tensor, buried: Tensor) -> None:
    """Exchange pigment between suspension and the paper (Curtis section 4.5).

    Water lifts from the buried layer as from the top one; what it lifts settles back into the top layer.
    """
    if not used:
        return
    p = sheet.parameters
    dt = p.time_step
    tooth = sheet.tooth[..., *region]
    water = sheet.water[..., *region]
    per_pigment = (-1,) + (1,) * water.ndim
    density = sheet._density[used].reshape(per_pigment)
    staining = sheet._staining[used].reshape(per_pigment)
    tendency = sheet._granulation[used].reshape(per_pigment)
    granulation = p.granulation_strength * tendency
    wet = water > p.wet_threshold
    # Paint settled on fixed paper is locked: only the share that no fixative holds can roll or lift.
    unfixed = 1.0 - sheet.fixative[..., *region]
    # Under deep water the grains of a granulating paint that have settled go on rolling
    # into the hollows of the grain, and there they stay: nothing spreads them out again. Grains that have dried
    # are held by the gum: water that wets them again lifts them, below, but does not set them rolling.
    rolling = SETTLED_ROLLING * p.sedimentation * dt * tendency**2
    loose = deposited * unfixed * ~sheet.dried_paint[..., *region]
    dt *= p.settling_rate
    properties = density, staining, granulation
    paint = suspended, deposited, buried
    launch = accelerator.for_fields(water, tooth, rolling, loose, unfixed, *properties, *paint)
    if launch and all(field.is_contiguous() for field in paint):
        cells, count = water.numel(), suspended.numel()
        width = water.size(-1)
        wet, tooth, loose = wet.contiguous(), tooth.contiguous(), loose.contiguous()
        flux = water.new_zeros((2, count))
        launch(
            "roll_grains",
            (2 * count, water.size(-2), width, cells),
            (water.contiguous(), wet, tooth, rolling, loose, flux),
            SEDIMENT_ONSET_DEPTH,
            ROLLING_DEPTH_SCALE,
        )
        _limit(launch, flux, loose, torch.empty_like(loose))
        layers = flux, wet, tooth, unfixed.contiguous(), *properties, *paint
        launch("settle", (count, width, cells), layers, dt, p.resolubility * dt)
        return
    roll_y = _sediment_flux(loose, water, wet, rolling * torch.sub(*faces(tooth, 0)), 0)
    roll_x = _sediment_flux(loose, water, wet, rolling * torch.sub(*faces(tooth, 1)), 1)
    transport(deposited, *_limit_outflow(roll_y, roll_x, loose))
    loose = deposited * unfixed
    lifting = (1.0 + (tooth - 1.0) * granulation) * (density / staining) * (p.resolubility * dt)
    down = suspended * (1.0 - tooth * granulation) * density * dt
    up = loose * lifting
    transfer = (down - up) * wet
    transfer = torch.maximum(torch.minimum(transfer, suspended), -loose)
    suspended -= transfer
    deposited += transfer
    risen = (buried * unfixed * lifting * wet).clamp(max=buried)
    buried -= risen
    suspended += risen
