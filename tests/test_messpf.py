"""Tests of the messpf codec."""

import shutil
import subprocess
from pathlib import Path

import pytest
from ktdata.partition import PartitionFunctionInput
from ktdata.species import Conformer, ElectronicLevel, Species

from ktcompute.codec.programs import messpf


@pytest.fixture
def ch3() -> PartitionFunctionInput:
    """CH3 as in the MESS prior art: planar, sigma 6, one doublet level."""
    conformer = Conformer(
        symbols=["C", "H", "H", "H"],
        coordinates=[
            [0.0, 0.0, 0.0],
            [1.08, 0.0, 0.0],
            [-0.54, 0.935, 0.0],
            [-0.54, -0.935, 0.0],
        ],
        frequencies=[619.0, 1262.0, 1262.0, 3186.0, 3275.0, 3275.0],
        symmetry_factor=6.0,
        electronic_levels=[ElectronicLevel(energy=0.0, degeneracy=2)],
        zero_energy=-39.8,
    )
    species = Species(name="CH3", conformers=[conformer])
    return PartitionFunctionInput(
        program="messpf", species=species, temperatures=[300.0, 1000.0]
    )


@pytest.fixture
def ch3_pair(ch3: PartitionFunctionInput) -> PartitionFunctionInput:
    """Two CH3 conformers, the second 1 kcal/mol above the first."""
    ground = ch3.species.conformers[0]
    excited = Conformer.model_validate(
        {**ground.model_dump(), "zero_energy": ground.zero_energy + 0.0015936014}
    )
    species = Species(name="CH3", conformers=[excited, ground])
    return PartitionFunctionInput(
        program="messpf", species=species, temperatures=[300.0, 1000.0]
    )


@pytest.fixture
def h_atom() -> PartitionFunctionInput:
    """The H atom: one doublet level."""
    conformer = Conformer(
        symbols=["H"],
        coordinates=[[0.0, 0.0, 0.0]],
        electronic_levels=[ElectronicLevel(energy=0.0, degeneracy=2)],
        zero_energy=-0.5,
    )
    species = Species(name="H", conformers=[conformer])
    return PartitionFunctionInput(
        program="messpf", species=species, temperatures=[300.0, 1000.0]
    )


CH3_INPUT = """\
TemperatureList[K]  300.0 1000.0
RelativeTemperatureIncrement  0.001
Species  CH3
  RRHO
    Geometry[angstrom]  4
      C    0.000000   0.000000   0.000000
      H    1.080000   0.000000   0.000000
      H   -0.540000   0.935000   0.000000
      H   -0.540000  -0.935000   0.000000
    +++
    Core RigidRotor
      SymmetryFactor  6.0
    End
    Frequencies[1/cm]  6
      619.0 1262.0 1262.0 3186.0 3275.0 3275.0
    ElectronicLevels[1/cm]  1
      0.0 2
    ZeroEnergy[kcal/mol]  0.000000
  End
"""


def test_encode_writes_the_prior_art_ch3_input(ch3: PartitionFunctionInput) -> None:
    """A single-conformer CH3 encodes as one RRHO model at zero energy."""
    native = messpf.encode(ch3)
    text = native.files[messpf.INPUT_FILE]
    assert native.command == ("messpf", messpf.INPUT_FILE)
    assert text == CH3_INPUT


def _values(text: str, keyword: str) -> list[float]:
    """The numbers after each `keyword` that starts a line of `text`."""
    lines = (line.split() for line in text.splitlines())
    return [float(words[1]) for words in lines if words and words[0] == keyword]


def test_encode_offsets_union_members_from_the_ground_conformer(
    ch3_pair: PartitionFunctionInput,
) -> None:
    """Conformers 0.0015936014 hartree apart (1 kcal/mol) are a Union at 1 and 0."""
    text = messpf.encode(ch3_pair).files[messpf.INPUT_FILE]
    assert "Union" in text.split()
    assert _values(text, "ZeroEnergy[kcal/mol]") == pytest.approx([1.0, 0.0])


def test_encode_writes_the_relative_temperature_increment_keyword(
    ch3: PartitionFunctionInput,
) -> None:
    """The ``relative_temperature_increment`` keyword sets MESS's increment."""
    inp = PartitionFunctionInput.model_validate(
        {**ch3.model_dump(), "keywords": {"relative_temperature_increment": 0.002}}
    )
    text = messpf.encode(inp).files[messpf.INPUT_FILE]
    assert _values(text, "RelativeTemperatureIncrement") == [0.002]


@pytest.mark.skipif(shutil.which("messpf") is None, reason="messpf is not installed")
@pytest.mark.parametrize("name", ["ch3", "ch3_pair", "h_atom"])
def test_encoded_input_runs_in_messpf_without_warnings(
    name: str, request: pytest.FixtureRequest, tmp_path: Path
) -> None:
    """MESS reads the encoded input (molecule, Union, atom) with no warning or error."""
    native = messpf.encode(request.getfixturevalue(name))
    for file_name, text in native.files.items():
        (tmp_path / file_name).write_text(text)
    # MESS leaves pf.dat and pf.log behind even when it aborts: check its exit status
    command = native.command  # our own encoder's, not untrusted input
    run = subprocess.run(command, cwd=tmp_path, check=False, capture_output=True)  # noqa: S603
    log = (tmp_path / messpf.LOG_FILE).read_text()
    assert run.returncode == 0
    assert "WARNING" not in log
    assert "ERROR" not in log
