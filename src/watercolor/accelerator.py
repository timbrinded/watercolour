"""Load the optional, shared CPU/CUDA kernels for a painting process.

Both targets take dimensions, contiguous field pointers and float32 constants
in that order. No compiler or cache is required to use the Torch path.
"""

import ctypes
import hashlib
import os
import shutil
import subprocess
import sys
from functools import cache
from importlib import import_module
from importlib.util import cache_from_source
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Protocol
from warnings import warn

import torch
from torch import Tensor

_SOURCE = Path(__file__).with_name("kernels.cpp")

type Fields = tuple[Tensor | None, ...]


class Kernels(Protocol):
    def __call__(self, name: str, shape: tuple[int, ...], fields: Fields, *values: float) -> None: ...


def for_fields(first: Tensor, *others: Tensor) -> Kernels | None:
    """The kernels use two faces per cell, signed 32-bit indices and float32 storage."""
    if first.device.type not in ("cpu", "cuda") or torch.is_autocast_enabled(first.device.type):
        return None
    for field in (first, *others):
        if (
            field.dtype != torch.float32
            or field.device != first.device
            or field.layout != torch.strided
            or field.is_neg()
            or field.requires_grad
            or field.numel() >= 1 << 30
        ):
            return None
    return backend(first.device)


@cache
def backend(device: torch.device) -> Kernels | None:
    """Use the portable implementation if the local compiler or driver is unavailable."""
    try:
        if device.type == "cuda" and torch.version.cuda:
            with torch.cuda.device(device):
                return _cuda(device)
        if device.type == "cpu" and sys.platform == "linux" and (compiler := shutil.which("g++")):
            return _cpu(compiler)
    except (ImportError, OSError, RuntimeError, subprocess.CalledProcessError) as error:
        warn(f"Using the Torch solver because the accelerator could not be loaded ({error})", stacklevel=2)
    return None


def _cpu_cache(command: list[str]) -> Path | None:
    # Separate CLI passes can share a build alongside Python's bytecode. Never
    # load a library from another user's cache or a group-writable directory.
    directory = Path(cache_from_source(__file__)).parent
    if sys.dont_write_bytecode or not os.access(directory, os.W_OK):
        return None
    info = directory.stat()
    if info.st_uid != os.getuid() or info.st_mode & 0o022:
        return None
    # The compiler's predefined macros include its version and the instruction
    # set selected by -march=native. A copied installation may be on a new CPU.
    target = subprocess.run([*command, "-dM", "-E", "-x", "c++", "-"], input=b"", capture_output=True, check=True)
    key = hashlib.sha256(_SOURCE.read_bytes() + os.fsencode("\0".join(command)) + target.stdout).hexdigest()
    return directory / f"kernels.{key}.so"


@cache
def _signature(dimensions: int, pointers: int, scalars: int):
    return (ctypes.c_int,) * dimensions + (ctypes.c_void_p,) * pointers + (ctypes.c_float,) * scalars


def _cpu(compiler: str) -> Kernels:
    command = [
        compiler, "-std=c++17", "-O3", "-march=native", "-fopenmp", "-ffp-contract=off",
        "-fno-math-errno", "-fno-trapping-math", "-fPIC", "-shared",
    ]  # fmt: skip
    cached = _cpu_cache(command)
    if cached is not None and cached.is_file():
        library = ctypes.CDLL(str(cached))
    else:
        with TemporaryDirectory(dir=cached.parent if cached else None) as directory:
            path = Path(directory) / "kernels.so"
            subprocess.run([*command, str(_SOURCE), "-o", str(path)], check=True, capture_output=True)
            # A concurrent painter must see either no library or a complete one.
            if cached is not None:
                path = path.replace(cached)
            library = ctypes.CDLL(str(path))

    def launch(name: str, shape: tuple[int, ...], fields: Fields, *values: float) -> None:
        function = getattr(library, name)
        if function.argtypes is None:
            function.restype = None
            function.argtypes = _signature(len(shape), len(fields), len(values))
        pointers = (t.data_ptr() if t is not None else None for t in fields)
        function(*shape, *pointers, *values)

    return launch


def _check(status: int) -> None:
    if status:
        raise RuntimeError(f"CUDA returned {status!r}")


def _cuda(device: torch.device) -> Kernels:
    driver = import_module("cuda.bindings.driver")
    nvrtc = import_module("cuda.bindings.nvrtc")

    major, minor = torch.cuda.get_device_capability(device)
    options = [f"--gpu-architecture=sm_{major}{minor}".encode(), b"--fmad=false", b"--std=c++17"]
    status, program = nvrtc.nvrtcCreateProgram(_SOURCE.read_bytes(), b"kernels.cu", 0, [], [])
    _check(status)
    try:
        _check(*nvrtc.nvrtcCompileProgram(program, len(options), options))
        status, size = nvrtc.nvrtcGetCUBINSize(program)
        _check(status)
        binary = bytearray(size)
        _check(*nvrtc.nvrtcGetCUBIN(program, binary))
    finally:
        nvrtc.nvrtcDestroyProgram(program)
    # PyTorch may still be deferring creation of this device's context.
    torch.cuda.current_stream(device)
    status, module = driver.cuModuleLoadData(bytes(binary))
    _check(status)

    @cache
    def kernel(name: str):
        status, function = driver.cuModuleGetFunction(module, name.encode())
        _check(status)
        return function

    def launch(name: str, shape: tuple[int, ...], fields: Fields, *values: float) -> None:
        pointers = tuple(t.data_ptr() if t is not None else 0 for t in fields)
        types = _signature(len(shape), len(fields), len(values))
        args = shape + pointers + values
        # The caller may have switched devices since this module was loaded.
        with torch.cuda.device(device):
            stream = torch.cuda.current_stream().cuda_stream
            blocks = (shape[0] + 255) // 256
            _check(*driver.cuLaunchKernel(kernel(name), blocks, 1, 1, 256, 1, 1, 0, stream, (args, types), 0))

    return launch
