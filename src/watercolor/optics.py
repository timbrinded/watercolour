"""How paint on the sheet reflects an even light, by Kubelka and Munk.

The picture uses it to show the paint, and the sheet uses it to keep the colour of paint that dries under a new layer.
"""

from dataclasses import dataclass

import torch
import torch.nn.functional as F
from torch import Tensor

from . import accelerator

# Optical strength of one unit of pigment: a brush concentration of 1.0 is a mid-strength wash.
TINTING_STRENGTH = 0.4
# Share of a cell's paint seen at the cell itself and at each neighbour along one axis.
EDGE_BLEND = (0.12, 0.76, 0.12)
# Share of the light that a full pencil mark takes from the paper it lies on.
GRAPHITE_SHADE = 0.6


def _blend(
    layers: Tensor,
    shares: tuple[float, float, float],
    crisp: Tensor | None,
    strength: float = 1.0,
    suspended: Tensor | None = None,
) -> Tensor | None:
    if len(shares) != 3 or layers.ndim != 3 or layers.numel() == 0 or min(layers.shape[-2:]) < 2:
        return None
    if crisp is not None and (
        crisp.dtype != torch.bool or crisp.device != layers.device or crisp.shape != layers.shape[-2:]
    ):
        return None
    if suspended is not None and suspended.shape != layers.shape:
        return None
    launch = accelerator.for_fields(layers) if suspended is None else accelerator.for_fields(layers, suspended)
    if launch is None:
        return None
    size = layers.numel(), *layers.shape[-2:]
    mask = crisp.contiguous() if crisp is not None else None
    layers = layers.contiguous()
    if suspended is not None:
        suspended = suspended.contiguous()
    partial, result = torch.empty_like(layers), torch.empty_like(layers)
    launch("blend", (*size, 1), (layers, suspended, partial, mask), *shares, strength)
    launch("blend", (*size, 0), (partial, None, result, mask), *shares, 1.0)
    return result


def blend(layers: Tensor, shares: tuple[float, float, float]) -> Tensor:
    """Share each cell of every layer, shape (N, H, W), with its neighbours along both axes."""
    if (mixed := _blend(layers, shares, None)) is not None:
        return mixed
    return _convolve(layers, shares)


def _convolve(layers: Tensor, shares: tuple[float, float, float]) -> Tensor:
    weights = torch.tensor(shares, device=layers.device)
    layers = F.conv2d(F.pad(layers[:, None], (0, 0, 1, 1), mode="replicate"), weights.reshape(1, 1, 3, 1))
    return F.conv2d(F.pad(layers, (1, 1, 0, 0), mode="replicate"), weights.reshape(1, 1, 1, 3))[:, 0]


def edge_blend(layers: Tensor, crisp: Tensor) -> Tensor:
    """Share paint with neighbouring cells except across the boundary of a crisp mark."""
    return _edge_blend(layers, crisp if crisp.any() else None)


def _edge_blend(layers: Tensor, crisp: Tensor | None, strength: float = 1.0, suspended: Tensor | None = None) -> Tensor:
    # Combine the two top pigment fields and tint them in the first pass,
    # avoiding two more full-sheet temporaries for every colour in the palette.
    if (mixed := _blend(layers, EDGE_BLEND, crisp, strength, suspended)) is not None:
        return mixed
    if suspended is not None:
        layers = layers + suspended
    if strength != 1.0:
        layers = strength * layers
    if crisp is None:
        return _convolve(layers, EDGE_BLEND)
    # An open face passes a share of the difference between the two cells.
    # A boundary between a crisp cell and its neighbour passes nothing.
    share = EDGE_BLEND[0]
    passed = share * (layers[..., :-1, :] - layers[..., 1:, :]) * (crisp[:-1, :] == crisp[1:, :])
    layers = layers - F.pad(passed, (0, 0, 0, 1)) + F.pad(passed, (0, 0, 1, 0))
    passed = share * (layers[..., :, :-1] - layers[..., :, 1:]) * (crisp[:, :-1] == crisp[:, 1:])
    return layers - F.pad(passed, (0, 1)) + F.pad(passed, (1, 0))


@dataclass(frozen=True)
class PaintLayers:
    """Optical properties shared by all layers in a region. A smooth region has no edge mask."""

    absorption: Tensor
    scattering: Tensor
    crisp: Tensor | None

    def layer(self, pigment: Tensor, suspended: Tensor | None = None) -> tuple[Tensor, Tensor]:
        """Reflectance and transmittance of a pigment layer, each with shape (3, H, W)."""
        amount = _edge_blend(pigment, self.crisp, TINTING_STRENGTH, suspended)
        return layer_of(
            torch.einsum("phw,pc->chw", amount, self.absorption), torch.einsum("phw,pc->chw", amount, self.scattering)
        )

    def over(self, pigment: Tensor, background: Tensor, suspended: Tensor | None = None) -> Tensor:
        return lay_over(*self.layer(pigment, suspended), background)


def layer(pigment: Tensor, absorption: Tensor, scattering: Tensor, crisp: Tensor) -> tuple[Tensor, Tensor]:
    """Reflectance and transmittance of a layer, with the edge mask cropped to the same region."""
    return PaintLayers(absorption, scattering, crisp if crisp.any() else None).layer(pigment)


def _packed(first: Tensor, *others: Tensor) -> accelerator.Kernels | None:
    if first.numel() and first.is_contiguous() and all(t.shape == first.shape and t.is_contiguous() for t in others):
        return accelerator.for_fields(first, *others)
    return None


def layer_of(absorption: Tensor, scattering: Tensor) -> tuple[Tensor, Tensor]:
    """Reflectance and transmittance of a layer whose total absorption and scattering are given, each (3, H, W)."""
    if launch := _packed(absorption, scattering):
        size = (absorption.numel(),)
        reflectance, transmittance = torch.empty_like(absorption), torch.empty_like(scattering)
        fields = absorption, scattering, reflectance, transmittance
        if absorption.is_cuda:
            launch("layer_of", size, fields)
        else:
            depth = torch.empty_like(absorption)
            launch("optical_depth", size, (*fields, depth))
            launch("layer_of", size, (reflectance, transmittance, depth.sinh(), depth.cosh()))
        return reflectance, transmittance
    k, s = absorption + 1e-6, scattering + 1e-4
    a = 1.0 + k / s
    b = (a * a - 1.0).sqrt()
    thickness = (b * s).clamp(max=20.0)
    sh = thickness.sinh()
    denominator = a * sh + b * thickness.cosh()
    return sh / denominator, b / denominator


def lay_over(reflectance: Tensor, transmittance: Tensor, background: Tensor) -> Tensor:
    """Colour of a layer of the reflectance and transmittance given over a background."""
    if launch := _packed(reflectance, transmittance, background):
        result = torch.empty_like(background)
        launch("lay_over", (result.numel(),), (reflectance, transmittance, background, result))
        return result
    # The relief of a coarse grain can shade the bare sheet brighter than white; under paint it is taken as white, for
    # light reflected back and forth between a layer and a background brighter than white grows without bound.
    background = background.clamp(max=1.0)
    return reflectance + transmittance**2 * background / (1.0 - reflectance * background)


def under(reflectance: Tensor, transmittance: Tensor, colour: Tensor) -> Tensor:
    """The background under a layer of the reflectance and transmittance given that shows the colour given: the
    inverse of lay_over."""
    excess = colour - reflectance
    return excess / (transmittance**2 + reflectance * excess)


def over(pigment: Tensor, absorption: Tensor, scattering: Tensor, background: Tensor, crisp: Tensor) -> Tensor:
    """Colour of a layer of paint, shape (P, H, W), over a background, by Kubelka and Munk."""
    return lay_over(*layer(pigment, absorption, scattering, crisp), background)
