"""Fixtures shared across test files."""

import pytest
from ktdata.partition import PartitionFunctionInput
from ktdata.species import Conformer, ElectronicLevel, Species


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
