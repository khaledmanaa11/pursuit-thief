"""Host facts for the step-0 declaration, in the kit's six-key ``spec`` spelling.

The kit's own ``seal_step_zero`` seals a placeholder host -- ``{"os": "any", "cpu_type":
"unspecified", "cpu_cores": 0, "ram_gb": 0, "gpu_type": "none", "vram_gb": 0}`` -- while fact
sheet C's "spelling B" shows a real machine filled into the same keys. We collect the real ones
through the probes ``pursuit.security.step0_collect`` already owns (rule 24's auto-collect:
nothing is hand-typed) and fall back to the kit's placeholders field by field.

**Nothing in this module raises.** A step-0 declaration is sealed before the first move of a
league game, and a container whose ``cpu_freq`` probe throws, or a box with no ``nvidia-smi``,
is not a reason to forfeit one. Every fallback is the kit's own honest placeholder and never an
invented host: a GPU that was not detected stays ``"none"`` with ``0.0`` VRAM.

:func:`checked_spec` is the other direction -- the guard that refuses to seal a declaration with
a hole in it. That one DOES raise, by design.
"""

from __future__ import annotations

import platform
from collections.abc import Callable
from typing import TypeVar

import psutil

from pursuit.security.step0_collect import _BYTES_PER_GB, _collect_cpu, _collect_gpu

OS = "os"
CPU_TYPE = "cpu_type"
CPU_CORES = "cpu_cores"
RAM_GB = "ram_gb"
GPU_TYPE = "gpu_type"
VRAM_GB = "vram_gb"

#: The exact six keys the kit's ``seal_step_zero`` seals, in its own order.
SPEC_KEYS: tuple[str, ...] = (OS, CPU_TYPE, CPU_CORES, RAM_GB, GPU_TYPE, VRAM_GB)

#: The kit's own placeholders, reused verbatim as the honest "could not tell" values.
ANY_OS = "any"
UNSPECIFIED = "unspecified"
NO_GPU = "none"

# Structural, not PARAMETERS.md quantities: a binary unit conversion (the same convention as
# `step0_collect._BYTES_PER_GB`, which this module imports rather than re-deriving) and the one
# decimal place fact sheet C's example spec shows (`"ram_gb": 31.9`, `"vram_gb": 12.0`).
_MIB_PER_GB = 1024
_GB_DECIMALS = 1
_MIB_UNITS = frozenset({"mib", "mb"})
_GIB_UNITS = frozenset({"gib", "gb"})

_T = TypeVar("_T")


def _safe(probe: Callable[[], _T | None], fallback: _T) -> _T:
    """Run *probe*; return *fallback* on ANY failure or a ``None`` reading.

    Broad on purpose -- see the module docstring. The probes reach hardware, subprocesses and
    third-party libraries, and the whole point of this file is that none of them can stop a
    declaration from being sealed.
    """
    try:
        value = probe()
    except Exception:
        return fallback
    return fallback if value is None else value


def _ram_gb() -> float:
    """Total physical memory in GB, one decimal place."""
    return round(psutil.virtual_memory().total / _BYTES_PER_GB, _GB_DECIMALS)


def vram_gb(text: object) -> float:
    """GB from ``nvidia-smi``'s ``"12288 MiB"``. ``0.0`` for anything unrecognised.

    Never guesses a unit: a bare number with no unit reads as unknown rather than as megabytes,
    because an invented VRAM figure in a signed declaration is exactly the fabrication rule 24
    forbids.
    """
    parts = str(text).split()
    if not parts:
        return 0.0
    try:
        amount = float(parts[0])
    except ValueError:
        return 0.0
    unit = parts[1].lower() if len(parts) > 1 else ""
    if unit in _MIB_UNITS:
        return round(amount / _MIB_PER_GB, _GB_DECIMALS)
    if unit in _GIB_UNITS:
        return round(amount, _GB_DECIMALS)
    return 0.0


def hardware_spec() -> dict:
    """The six kit ``spec`` keys for THIS host, auto-collected, placeholders where unknown."""
    gpu = _safe(_collect_gpu, {})
    present = bool(gpu.get("present"))
    return {
        OS: _safe(platform.platform, ANY_OS) or ANY_OS,
        CPU_TYPE: _safe(platform.processor, UNSPECIFIED) or UNSPECIFIED,
        CPU_CORES: _safe(lambda: int(_collect_cpu()["cores"]), 0),
        RAM_GB: _safe(_ram_gb, 0.0),
        GPU_TYPE: (str(gpu.get("name") or NO_GPU) if present else NO_GPU),
        VRAM_GB: (vram_gb(gpu.get("vram")) if present else 0.0),
    }


def checked_spec(spec: dict) -> dict:
    """Return exactly the six kit keys of *spec*, or raise naming what is wrong.

    Extra keys are dropped rather than sealed: fact sheet C's spelling B carries ``cpu_freq_mhz``
    and ``gpu_cores_or_cuda`` too, and "a conformant reader MUST accept either spelling", so we
    emit the narrower form the reference itself writes and stay one shape across every sub-game.

    Raises
    ------
    TypeError
        If *spec* is not a dict.
    KeyError
        Naming the first required key that is absent. A declaration with a hole in it is worse
        than one that refuses to build.
    """
    if not isinstance(spec, dict):
        raise TypeError(f"spec must be a dict, got {type(spec).__name__}")
    for key in SPEC_KEYS:
        if key not in spec:
            raise KeyError(f"spec is missing the kit key {key!r}; required: {list(SPEC_KEYS)}")
    return {key: spec[key] for key in SPEC_KEYS}
