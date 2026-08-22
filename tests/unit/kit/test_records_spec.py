"""Host facts for step 0: real where they can be read, the kit's placeholder where they cannot.

The contract this file exists to hold is negative: :func:`hardware_spec` NEVER raises. A league
game seals its step-0 declaration before the first move, and a container whose CPU-frequency
probe throws, or a box with no ``nvidia-smi``, must not be able to stop one.
"""

from __future__ import annotations

import pytest

from pursuit.kit import records_spec
from pursuit.kit.records_spec import (
    ANY_OS,
    NO_GPU,
    SPEC_KEYS,
    UNSPECIFIED,
    checked_spec,
    hardware_spec,
    vram_gb,
)

FULL_SPEC = {"os": "Windows (10.0.19045)", "cpu_type": "AuthenticAMD x86_64", "cpu_cores": 24,
             "ram_gb": 31.9, "gpu_type": "RTX 3080 Ti", "vram_gb": 12.0}


def _stub(monkeypatch, *, gpu: dict, cores: int = 24, ram: float = 31.9) -> None:
    monkeypatch.setattr(records_spec, "_collect_gpu", lambda: gpu)
    monkeypatch.setattr(records_spec, "_collect_cpu", lambda: {"cores": cores})
    monkeypatch.setattr(records_spec, "_ram_gb", lambda: ram)
    monkeypatch.setattr(records_spec.platform, "platform", lambda: "Windows (10.0.19045)")
    monkeypatch.setattr(records_spec.platform, "processor", lambda: "AuthenticAMD x86_64")


def test_hardware_spec_fills_the_six_keys_from_the_probes(monkeypatch) -> None:
    _stub(monkeypatch, gpu={"present": True, "name": "RTX 3080 Ti", "vram": "12288 MiB"})
    assert hardware_spec() == FULL_SPEC


def test_a_host_with_no_gpu_reports_none_and_zero_never_an_invented_card(monkeypatch) -> None:
    _stub(monkeypatch, gpu={"present": False, "detail": "not detected"})
    spec = hardware_spec()
    assert spec["gpu_type"] == NO_GPU
    assert spec["vram_gb"] == 0.0


def test_hardware_spec_never_raises_when_every_probe_fails(monkeypatch) -> None:
    def explode() -> dict:
        raise OSError("no /proc, no registry, no anything")

    monkeypatch.setattr(records_spec, "_collect_gpu", explode)
    monkeypatch.setattr(records_spec, "_collect_cpu", explode)
    monkeypatch.setattr(records_spec, "_ram_gb", explode)
    monkeypatch.setattr(records_spec.platform, "platform", explode)
    monkeypatch.setattr(records_spec.platform, "processor", explode)
    assert hardware_spec() == {"os": ANY_OS, "cpu_type": UNSPECIFIED, "cpu_cores": 0,
                               "ram_gb": 0.0, "gpu_type": NO_GPU, "vram_gb": 0.0}


def test_an_empty_probe_reading_falls_back_rather_than_sealing_a_blank(monkeypatch) -> None:
    _stub(monkeypatch, gpu={"present": True, "name": "", "vram": ""})
    monkeypatch.setattr(records_spec.platform, "processor", lambda: "")
    monkeypatch.setattr(records_spec.platform, "platform", lambda: None)
    spec = hardware_spec()
    assert (spec["os"], spec["cpu_type"], spec["gpu_type"]) == (ANY_OS, UNSPECIFIED, NO_GPU)


@pytest.mark.parametrize(("text", "expected"), [
    ("12288 MiB", 12.0), ("12288 MB", 12.0), ("12 GiB", 12.0), ("11.8 GB", 11.8),
])
def test_vram_is_converted_from_the_units_nvidia_smi_prints(text, expected) -> None:
    assert vram_gb(text) == expected


@pytest.mark.parametrize("text", ["", "N/A", "12288", "MiB", None])
def test_vram_never_guesses_a_unit_or_a_number(text) -> None:
    """A bare `12288` is not read as megabytes: an invented figure in a signed declaration is
    the fabrication rule 24 forbids."""
    assert vram_gb(text) == 0.0


def test_checked_spec_keeps_the_six_keys_and_drops_the_wider_spelling() -> None:
    wider = {**FULL_SPEC, "cpu_freq_mhz": 3693, "gpu_cores_or_cuda": "cuda"}
    assert checked_spec(wider) == FULL_SPEC
    assert tuple(checked_spec(wider)) == SPEC_KEYS


def test_checked_spec_names_what_is_wrong() -> None:
    with pytest.raises(TypeError, match="spec must be a dict"):
        checked_spec(["os"])  # type: ignore[arg-type]
    with pytest.raises(KeyError, match="cpu_cores"):
        checked_spec({key: value for key, value in FULL_SPEC.items() if key != "cpu_cores"})
