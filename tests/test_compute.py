"""Tests of the compute layer."""

import shutil
import tempfile
from pathlib import Path

import numpy as np
import pytest
from ktdata.partition import PartitionFunctionInput, PartitionFunctionOutput

from ktcompute import compute
from ktcompute.codec import Codec, NativeOutput, PythonInput, register, unregister
from ktcompute.compute import KEEP_SCRATCH, resolve_executable
from ktcompute.exceptions import DependencyNotFoundError

needs_messpf = pytest.mark.skipif(
    shutil.which("messpf") is None, reason="messpf is not installed"
)


@pytest.fixture
def fake_executable(tmp_path: Path) -> Path:
    """An executable file that stands in for a program."""
    path = tmp_path / "fake-messpf"
    path.write_text("#!/bin/sh\n")
    path.chmod(0o755)
    return path


def test_resolve_executable_prefers_the_variable_over_the_command(
    fake_executable: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The executable variable wins over the codec's command."""
    monkeypatch.setenv("KTCOMPUTE_MESSPF_EXECUTABLE", str(fake_executable))
    assert resolve_executable("messpf", "no-such-program") == fake_executable


def test_resolve_executable_finds_the_command_on_path(
    fake_executable: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """With no variable set, the command is looked up on ``PATH``."""
    monkeypatch.delenv("KTCOMPUTE_MESSPF_EXECUTABLE", raising=False)
    monkeypatch.setenv("PATH", str(fake_executable.parent))
    assert resolve_executable("messpf", fake_executable.name) == fake_executable


def test_resolve_executable_raises_naming_the_variable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A variable naming a missing file raises, and the message names the variable."""
    monkeypatch.setenv("KTCOMPUTE_MESSPF_EXECUTABLE", str(tmp_path / "no-messpf"))
    with pytest.raises(DependencyNotFoundError, match="KTCOMPUTE_MESSPF_EXECUTABLE"):
        resolve_executable("messpf", "messpf")


def test_compute_with_missing_executable_makes_no_directory(
    ch3_input: PartitionFunctionInput,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A missing executable raises before any scratch directory is made."""
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    monkeypatch.setenv("KTCOMPUTE_MESSPF_EXECUTABLE", str(tmp_path / "no-messpf"))
    with pytest.raises(DependencyNotFoundError):
        compute(ch3_input)
    assert list(tmp_path.iterdir()) == []


@needs_messpf
@pytest.mark.parametrize(("keep", "left"), [("", 0), ("1", 1)])
def test_compute_runs_ch3_and_removes_scratch_unless_kept(
    keep: str,
    left: int,
    ch3_input: PartitionFunctionInput,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """CH3 gives the prior art's Z_0; its temporary directory stays only if kept."""
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    monkeypatch.setenv(KEEP_SCRATCH, keep)
    out = compute(ch3_input)
    assert out.temperatures == pytest.approx([300.0, 1000.0])
    assert out.z0 == pytest.approx([63.8035, 68.2698])
    assert len(list(tmp_path.iterdir())) == left


@needs_messpf
def test_compute_keeps_a_given_scratch_directory(
    ch3_input: PartitionFunctionInput, tmp_path: Path
) -> None:
    """A given scratch directory is made, run in, and kept; MESS logs no warning."""
    scratch = tmp_path / "ch3"
    compute(ch3_input, scratch=scratch)
    assert {"pf.inp", "pf.dat", "pf.log"} <= {p.name for p in scratch.iterdir()}
    assert "WARNING" not in (scratch / "pf.log").read_text()


def test_compute_runs_an_in_process_codec(ch3_input: PartitionFunctionInput) -> None:
    """A codec whose encode gives a PythonInput runs in-process, with no directory."""
    table = np.array([[300.0, 1.0, 2.0, 3.0]])

    def decode(
        inp: PartitionFunctionInput, out: NativeOutput
    ) -> PartitionFunctionOutput:
        assert out.directory is None
        temperatures, z0, z1, z2 = out.value.T
        return PartitionFunctionOutput(
            temperatures=temperatures, z0=z0, z1=z1, z2=z2, program=inp.program
        )

    register(Codec("toy", encode=lambda _: PythonInput(lambda: table), decode=decode))
    try:
        inp = PartitionFunctionInput.model_validate(
            {**ch3_input.model_dump(), "program": "toy", "temperatures": [300.0]}
        )
        out = compute(inp)
    finally:
        unregister("toy")
    assert out.z0 == pytest.approx([1.0])
