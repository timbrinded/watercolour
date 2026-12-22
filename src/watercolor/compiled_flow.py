"""Thin film and pigment transport on the active rectangle of a sheet."""

import torch
from torch import Tensor

from . import simulation as sim
from .accelerator import Kernels


def _smooth_within(launch: Kernels, water: Tensor, wet: Tensor, scale: float) -> tuple[Tensor, Tensor]:
    if water.is_cuda:
        return sim._smooth_within(water, wet, scale)
    kernel = sim._pool_kernel(scale, water.device, water.dtype)
    pair = torch.stack((water * wet, wet))
    partial = torch.zeros_like(pair)
    size = pair.numel(), *water.shape[-2:], kernel.numel() // 2
    launch("smooth", (*size, 1), (pair, partial, kernel))
    pair.zero_()
    launch("smooth", (*size, 0), (partial, pair, kernel))
    weighted, coverage = pair
    return torch.where(wet, weighted / coverage.clamp(min=1e-6), water), coverage


def _limit(launch: Kernels, flux: Tensor, available: Tensor, share: Tensor, fraction: float = 1.0) -> None:
    size = available.numel(), available.size(-1)
    launch("outflow_share", size, (flux, available, share), fraction)
    launch("limit_flux", size, (flux, share))


def flow(
    launch: Kernels,
    film: Tensor,
    suspended: Tensor,
    momentum: Tensor,
    displacement: Tensor,
    moving: bool,
    relief: Tensor,
    dampness: Tensor,
    advance: Tensor,
    wicking: Tensor,
    sealed: Tensor,
    tooth: Tensor,
    drift: Tensor,
    tilt: tuple[float | Tensor, float | Tensor],
    p: sim.SimulationParameters,
    dt: float,
) -> None:
    # Rows of a subregion can still have the stride of the whole sheet.
    water = film.contiguous()
    tooth, sealed = tooth.contiguous(), sealed.contiguous()
    advance, wicking = advance.contiguous(), wicking.contiguous()
    motion, head = momentum.contiguous(), displacement.contiguous()
    height, width = water.shape[-2:]
    cells, count = water.numel(), suspended.numel()
    axes = 2 * cells, height, width
    sheets = cells // (height * width)
    pull = torch.stack(
        [torch.as_tensor(t, device=water.device, dtype=water.dtype).reshape(-1).expand(sheets) for t in reversed(tilt)],
        dim=1,
    )

    step = dt / p.flow_substeps
    # PyTorch's CUDA divide by a scalar multiplies by its reciprocal.
    divisor = 1.0 / p.stream_minimum_depth if water.is_cuda else p.stream_minimum_depth
    rates = (
        p.flow_rate * dt / p.flow_substeps, p.marangoni * dt / p.flow_substeps, p.viscosity, p.mobility_depth_limit,
        p.mobility_depth_limit**2, p.surface_tension, sim.SURFACE_TENSION_DAMPING, p.pool_speed, sim.TILT_RELEASE,
        p.stream_minimum_depth, divisor, sim.STABLE_SPREADING,
    )  # fmt: skip
    spread = p.pigment_diffusion * dt / p.flow_substeps
    roll = 1.0 / (sim.SEDIMENT_FREE_DEPTH - sim.SEDIMENT_ONSET_DEPTH)

    # Each face belongs to the cell above or to its left. The last row of
    # vertical faces and the last column of horizontal faces stay at zero.
    base = water.new_zeros((2, cells))
    stream = torch.zeros_like(base)
    share, curve, pool = (torch.empty_like(water) for _ in range(3))
    wave = torch.empty_like(base) if moving else None
    total = torch.zeros_like(base) if moving else None
    pigment = water.new_zeros((2, count))
    paint_share = torch.empty_like(suspended)

    for _ in range(p.flow_substeps):
        wet = water > p.wet_threshold
        concentration = suspended / water.clamp(min=1e-6)
        thickness = concentration.sum(dim=0).clamp(max=p.thickness_limit)
        wetting = p.wetting_strength * dampness * torch.exp(-water / p.wetting_depth)
        smooth, coverage = _smooth_within(launch, water, wet, p.pool_scale)
        launch("pressure", (cells, height, width), (water, smooth, wet, curve, pool), p.surface_tension)
        body = ((coverage - 0.98) / 0.02).clamp(0, 1)
        fine = water + relief - wetting
        fields = water, fine, curve, pool, body, thickness, wet, advance, wicking, sealed, pull, base, stream
        launch("water_flux", axes, fields, *rates)
        _limit(launch, base, water, share)

        if total is not None:
            launch(
                "accelerate", axes, (water, thickness, sealed, motion, head, wave),
                step, (sim.WAVE_COURANT / step) ** 2, sim.SHINE_DEPTH,
                p.mobility_depth_limit, p.bottom_drag, p.viscosity, p.wave_speed**2,
            )  # fmt: skip
            # Clamping in the original layout preserves signed zero even in
            # the scalar tail of a vectorized row on the CPU.
            momentum.copy_(motion)
            limit = water * (sim.CURRENT_COURANT / step)
            for component in momentum.unbind(0):
                component.clamp_(min=-limit, max=limit)
            motion.copy_(momentum)
            velocity = motion / water.clamp(min=sim.SHINE_DEPTH)
            launch("current", axes, (motion, head, wave, base, total), step)
            _limit(launch, total, water, share)
            damping = 1.0 / (1.0 + step * p.bottom_drag)
            launch("transport_motion", (cells, height, width), (motion, velocity, head, total, base), damping)
        if count:
            _limit(launch, stream, water, share, 0.5)
            paint = water, wet, tooth, drift, concentration, suspended, base, stream, total, pigment
            launch("pigment_flux", (2 * count, height, width, cells), paint, spread, sim.SEDIMENT_ONSET_DEPTH, roll)
            _limit(launch, pigment, suspended, paint_share)
            launch("transport", (count, width), (suspended, pigment))
        launch("transport", (cells, width), (water, total if total is not None else base))
    film.copy_(water)
    if moving:
        momentum.copy_(motion)
        displacement.copy_(head)


def settle(
    launch: Kernels,
    water: Tensor,
    wet: Tensor,
    tooth: Tensor,
    rolling: Tensor,
    loose: Tensor,
    unfixed: Tensor,
    density: Tensor,
    staining: Tensor,
    granulation: Tensor,
    suspended: Tensor,
    deposited: Tensor,
    buried: Tensor,
    dt: float,
    resolubility: float,
) -> None:
    height, width = water.shape[-2:]
    cells, count = water.numel(), suspended.numel()
    tooth, wet, unfixed = tooth.contiguous(), wet.contiguous(), unfixed.contiguous()
    flux = water.new_zeros((2, count))
    roll = 1.0 / (sim.SEDIMENT_FREE_DEPTH - sim.SEDIMENT_ONSET_DEPTH)
    launch(
        "roll_grains",
        (2 * count, height, width, cells),
        (water.contiguous(), wet, tooth, rolling, loose, flux),
        sim.SEDIMENT_ONSET_DEPTH,
        roll,
    )
    _limit(launch, flux, loose, torch.empty_like(loose))
    layers = flux, wet, tooth, unfixed, density, staining, granulation, suspended, deposited, buried
    launch("settle", (count, width, cells), layers, dt, resolubility * dt)
