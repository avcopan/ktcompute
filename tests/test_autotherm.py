"""Tests of the autotherm codec, and its cross-check with messpf."""

import shutil
import sys

import numpy as np
import pytest
from autogeom import Geometry
from ktdata.partition import PartitionFunctionInput
from ktdata.species import Conformer, ElectronicLevel, Species

from ktcompute import compute
from ktcompute.codec import get_codec

needs_messpf = pytest.mark.skipif(
    shutil.which("messpf") is None, reason="messpf is not installed"
)


def ch4() -> Conformer:
    """CH4: tetrahedral, C-H 1.09 Å, sigma 12, and one singlet level."""
    a = 1.09 / np.sqrt(3.0)
    return Conformer(
        geometry=Geometry(
            symbols=["C", "H", "H", "H", "H"],
            coordinates=[
                [0.0, 0.0, 0.0],
                [a, a, a],
                [a, -a, -a],
                [-a, a, -a],
                [-a, -a, a],
            ],
            charge=0,
            spin=0,
        ),
        frequencies=[1306.0] * 3 + [1534.0] * 2 + [2917.0] + [3019.0] * 3,
        symmetry_factor=12.0,
        zero_energy=-40.4,
    )


def hcn() -> Conformer:
    """HCN: linear, sigma 1, and one singlet level."""
    return Conformer(
        geometry=Geometry(
            symbols=["H", "C", "N"],
            coordinates=[[0.0, 0.0, -1.065], [0.0, 0.0, 0.0], [0.0, 0.0, 1.153]],
            charge=0,
            spin=0,
        ),
        frequencies=[712.0, 712.0, 2097.0, 3311.0],
        symmetry_factor=1.0,
        zero_energy=-93.4,
    )


def ch3_pyramidal(ch3: Conformer) -> Conformer:
    """A made-up second CH3 conformer: sigma 3, a softer umbrella, and 2 mEh higher."""
    geometry = ch3.geometry.model_dump() | {
        "coordinates": [
            [0.0, 0.0, 0.0],
            [1.06, 0.0, 0.25],
            [-0.53, 0.918, 0.25],
            [-0.53, -0.918, 0.25],
        ]
    }
    return Conformer.model_validate(
        {
            **ch3.model_dump(),
            "geometry": geometry,
            "frequencies": [500.0, 1262.0, 1262.0, 3186.0, 3275.0, 3275.0],
            "symmetry_factor": 3.0,
            "zero_energy": -39.798,
        }
    )


def o_3p() -> Conformer:
    """O(3P): ground degeneracy 5 (3P2, not 2S + 1 = 3), and the 3P1 and 3P0 levels."""
    return Conformer(
        geometry=Geometry(symbols=["O"], coordinates=[[0, 0, 0]], charge=0, spin=2),
        ground_degeneracy=5,
        excited_levels=[
            ElectronicLevel(energy=158.5, degeneracy=3),
            ElectronicLevel(energy=226.5, degeneracy=1),
        ],
        zero_energy=-75.0,
    )


TEMPERATURES = [200.0, 300.0, 500.0, 1000.0, 2000.0, 3000.0]


@pytest.fixture
def ch3_autotherm_input(ch3_input: PartitionFunctionInput) -> PartitionFunctionInput:
    """The CH3 input, for autotherm."""
    return PartitionFunctionInput.model_validate(
        {**ch3_input.model_dump(), "program": "autotherm"}
    )


def test_autotherm_rejects_keywords(
    ch3_autotherm_input: PartitionFunctionInput,
) -> None:
    """A keyword is an error, not ignored: messpf's increment doesn't pass silently."""
    inp = PartitionFunctionInput.model_validate(
        {
            **ch3_autotherm_input.model_dump(),
            "keywords": {"relative_temperature_increment": 0.001},
        }
    )
    with pytest.raises(ValueError, match="relative_temperature_increment"):
        compute(inp)


def test_compute_autotherm_gives_ch3_with_its_version(
    ch3_autotherm_input: PartitionFunctionInput,
) -> None:
    """CH3 through compute gives the saved messpf run's numbers, and the version.

    The values are messpf's for the same input (``tests/data/messpf/ch3/``).
    """
    out = compute(ch3_autotherm_input)
    assert out.program == "autotherm"
    assert out.program_version is not None
    assert out.program_version == get_codec("autotherm").version()
    assert out.z0 == pytest.approx([63.8035, 68.2698], rel=5e-6)
    assert out.z1 == pytest.approx([0.010631, 0.00445846], rel=1e-5)
    assert out.z2 == pytest.approx([-3.00251e-05, -2.82455e-06], rel=1e-4)


def test_the_codec_loads_without_autotherm_and_fails_when_called(
    ch3_autotherm_input: PartitionFunctionInput, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The codec module loads without autotherm; compute raises ModuleNotFoundError."""
    monkeypatch.setitem(sys.modules, "autotherm", None)  # `import autotherm` fails
    monkeypatch.delitem(
        sys.modules, "ktcompute.codec.programs.autotherm", raising=False
    )
    get_codec("autotherm")  # loads the module afresh: must not raise
    with pytest.raises(ModuleNotFoundError):
        compute(ch3_autotherm_input)


@needs_messpf
@pytest.mark.parametrize("name", ["CH3", "CH4", "CH3-union", "HCN", "O"])
def test_autotherm_agrees_with_messpf(
    name: str, ch3_input: PartitionFunctionInput
) -> None:
    """The two back-ends agree at every temperature, to messpf's printed digits.

    Six significant digits round Z_0 by up to 5e-6 relative; Z_1 and Z_2 are
    MESS's finite differences of it.
    """
    (ch3,) = ch3_input.species.conformers
    species = {
        "CH3": ch3_input.species,
        "CH4": Species(name="CH4", conformers=[ch4()]),
        "CH3-union": Species(name="CH3", conformers=[ch3, ch3_pyramidal(ch3)]),
        "HCN": Species(name="HCN", conformers=[hcn()]),
        "O": Species(name="O", conformers=[o_3p()]),
    }[name]
    autotherm, messpf = (
        compute(
            PartitionFunctionInput(
                program=program, species=species, temperatures=TEMPERATURES
            )
        )
        for program in ("autotherm", "messpf")
    )
    assert autotherm.temperatures == pytest.approx(messpf.temperatures)
    assert autotherm.z0 == pytest.approx(messpf.z0, rel=5e-6)
    assert autotherm.z1 == pytest.approx(messpf.z1, rel=1e-5)
    assert autotherm.z2 == pytest.approx(messpf.z2, rel=1e-4)
