"""Tests of the messpf codec."""

import shutil
import subprocess
from pathlib import Path

import pytest
from ktdata.partition import PartitionFunctionInput
from ktdata.species import Conformer, ElectronicLevel, Species

from ktcompute.codec.exceptions import CalculationError
from ktcompute.codec.native import NativeOutput
from ktcompute.codec.programs import messpf


@pytest.fixture
def ch3_input() -> PartitionFunctionInput:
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
def ch3_pair_input(ch3_input: PartitionFunctionInput) -> PartitionFunctionInput:
    """Two CH3 conformers, the second 1 kcal/mol above the first."""
    ground = ch3_input.species.conformers[0]
    excited = Conformer.model_validate(
        {**ground.model_dump(), "zero_energy": ground.zero_energy + 0.0015936014}
    )
    species = Species(name="CH3", conformers=[excited, ground])
    return PartitionFunctionInput(
        program="messpf", species=species, temperatures=[300.0, 1000.0]
    )


@pytest.fixture
def h_atom_input() -> PartitionFunctionInput:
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


DATA = Path(__file__).parent / "data" / "messpf"


@pytest.fixture
def ch3_run() -> Path:
    """The directory of a hand run of messpf on CH3 (``pf.dat`` and ``pf.log``)."""
    return DATA / "ch3"


CH3_PF_INP = """\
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


def test_encode_writes_the_prior_art_ch3_input(
    ch3_input: PartitionFunctionInput,
) -> None:
    """A single-conformer CH3 encodes as one RRHO model at zero energy."""
    native = messpf.encode(ch3_input)
    text = native.files[messpf.INPUT_FILE]
    assert native.command == ("messpf", messpf.INPUT_FILE)
    assert text == CH3_PF_INP


def _values(text: str, keyword: str) -> list[float]:
    """The numbers after each `keyword` that starts a line of `text`."""
    lines = (line.split() for line in text.splitlines())
    return [float(words[1]) for words in lines if words and words[0] == keyword]


def test_encode_offsets_union_members_from_the_ground_conformer(
    ch3_pair_input: PartitionFunctionInput,
) -> None:
    """Conformers 0.0015936014 hartree apart (1 kcal/mol) are a Union at 1 and 0."""
    text = messpf.encode(ch3_pair_input).files[messpf.INPUT_FILE]
    assert "Union" in text.split()
    assert _values(text, "ZeroEnergy[kcal/mol]") == pytest.approx([1.0, 0.0])


def test_encode_writes_the_relative_temperature_increment_keyword(
    ch3_input: PartitionFunctionInput,
) -> None:
    """The ``relative_temperature_increment`` keyword sets MESS's increment."""
    inp = PartitionFunctionInput.model_validate(
        {
            **ch3_input.model_dump(),
            "keywords": {"relative_temperature_increment": 0.002},
        }
    )
    text = messpf.encode(inp).files[messpf.INPUT_FILE]
    assert _values(text, "RelativeTemperatureIncrement") == [0.002]


@pytest.mark.skipif(shutil.which("messpf") is None, reason="messpf is not installed")
@pytest.mark.parametrize("name", ["ch3_input", "ch3_pair_input", "h_atom_input"])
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


@pytest.fixture
def ch3_no_temperatures_run() -> NativeOutput:
    """A messpf run on CH3 with no ``TemperatureList[K]``: exit 134, empty pf.dat."""
    directory = DATA / "ch3_no_temperatures"
    stdout = (directory / "stdout").read_text()
    return NativeOutput(directory=directory, stdout=stdout, returncode=134)


def test_parse_pf_dat_temperatures_match_the_input_temperatures(
    ch3_input: PartitionFunctionInput, ch3_run: Path
) -> None:
    """MESS's extra 298.2 K row is dropped: the rows are the requested temperatures."""
    table = messpf.parse_pf_dat((ch3_run / messpf.OUTPUT_FILE).read_text())
    assert table[:, 0] == pytest.approx(ch3_input.temperatures)


def test_failure_gives_messs_own_reason(
    ch3_run: Path, ch3_no_temperatures_run: NativeOutput
) -> None:
    """A failed run gives the reason MESS printed; a successful one gives None."""
    reason = messpf.failure(ch3_no_temperatures_run)
    assert reason is not None
    assert "temperature list has not been initialized" in reason
    assert messpf.failure(NativeOutput(directory=ch3_run, returncode=0)) is None


def test_decode_matches_output(
    ch3_input: PartitionFunctionInput, ch3_run: Path
) -> None:
    """Decode gives the requested temperatures and MESS's Z_0 for them."""
    out = messpf.decode(ch3_input, NativeOutput(directory=ch3_run, returncode=0))
    assert out.temperatures == pytest.approx(ch3_input.temperatures)
    assert out.z0 == pytest.approx([63.8035, 68.2698])


def test_decode_raises_calculation_error_on_a_failed_run(
    ch3_input: PartitionFunctionInput, ch3_no_temperatures_run: NativeOutput
) -> None:
    """A run MESS aborted is a CalculationError, not an empty result."""
    with pytest.raises(CalculationError):
        messpf.decode(ch3_input, ch3_no_temperatures_run)


def test_decode_fails_when_pf_dat_is_missing(
    ch3_input: PartitionFunctionInput, tmp_path: Path
) -> None:
    """A run that never wrote ``pf.dat`` is a CalculationError."""
    with pytest.raises(CalculationError):
        messpf.decode(ch3_input, NativeOutput(directory=tmp_path))
