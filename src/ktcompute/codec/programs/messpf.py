"""The MESS partition-function codec (``messpf``).

Encode writes the species to ``pf.inp`` and runs ``messpf pf.inp``:

- ``inp.temperatures`` become ``TemperatureList[K]``, and the keyword
  ``relative_temperature_increment`` (default 0.001) becomes
  ``RelativeTemperatureIncrement``.
- The species is one ``Species`` block: a single conformer writes its model
  directly; several are a ``Union`` of their models.
- A molecule's model is ``RRHO`` (geometry, ``Core RigidRotor`` with its
  symmetry factor, frequencies, electronic levels, and ``ZeroEnergy`` relative
  to the species' ground energy); an atom's is ``Atom`` (mass and electronic
  levels, no energy keyword).

Decode reads the T, Z_0, Z_1 and Z_2 columns of ``pf.dat``. An ``ERROR`` line
in ``pf.log``, or no ``pf.dat``, is a calculation error.
"""

import textwrap

import pint
from ktdata.partition import PartitionFunctionInput, PartitionFunctionOutput
from ktdata.species import Conformer

from ..codec import Codec
from ..native import NativeOutput, SubprocessInput

INPUT_FILE = "pf.inp"
OUTPUT_FILE = "pf.dat"
LOG_FILE = "pf.log"

_UNITS = pint.UnitRegistry()

HARTREE_TO_KCAL = _UNITS.Quantity(1, "hartree / particle").to("kcal / mol").magnitude


def encode(inp: PartitionFunctionInput) -> SubprocessInput:
    """Write the MESS input file and the command that runs it.

    Args:
        inp: The species, temperatures and keywords.

    Returns:
        The ``messpf`` command and the ``pf.inp`` file.
    """
    files = {INPUT_FILE: _input(inp)}
    return SubprocessInput(command=("messpf", INPUT_FILE), files=files)


def decode(inp: PartitionFunctionInput, out: NativeOutput) -> PartitionFunctionOutput:
    """Read the partition functions from ``pf.dat``.

    Args:
        inp: The input that was encoded.
        out: The scratch directory MESS ran in.

    Returns:
        The partition function and its first two log-derivatives by temperature.
    """
    raise NotImplementedError


def _input(inp: PartitionFunctionInput) -> str:
    """The text of ``pf.inp``."""
    lines = []

    temperature_list = " ".join(f"{t:.1f}" for t in inp.temperatures)
    lines.append(f"TemperatureList[K]  {temperature_list}")
    increment = inp.keywords.get("relative_temperature_increment", 0.001)
    lines.append(f"RelativeTemperatureIncrement  {increment}")
    lines.append(f"Species  {inp.species.name}")

    # One model per conformer, offset from the species' ground energy
    ground_energy = inp.species.ground_energy
    models = [
        _model_block(c, (c.zero_energy - ground_energy) * HARTREE_TO_KCAL)
        for c in inp.species.conformers
    ]
    if len(models) == 1:
        model = models[0]
    else:
        model = "\n".join(["Union", _indent("\n".join(models)), "End"])
    lines.append(_indent(model))  # its End closes the species too

    return "\n".join(lines) + "\n"


def _model_block(conformer: Conformer, offset: float) -> str:
    """One conformer's MESS model (``RRHO`` or ``Atom``), offset in kcal/mol."""
    lines = []

    # Geometry, followed by "+++" base class separator
    if not conformer.is_atom:
        lines.append(f"Geometry[angstrom]  {conformer.atom_count}")
        coordinates = conformer.coordinates.tolist()
        geometry = "\n".join(
            f"{s:<2s} {x:10.6f} {y:10.6f} {z:10.6f}"
            for s, (x, y, z) in zip(conformer.symbols, coordinates, strict=True)
        )
        lines.append(_indent(geometry))
        lines.append("+++")

        # Symmetry factor
        lines.append("Core RigidRotor")
        lines.append(_indent(f"SymmetryFactor  {conformer.symmetry_factor:.1f}"))
        lines.append("End")
    else:
        # An atom's mass: MESS's own, by name
        lines.append(f"Name  {conformer.symbols[0]}")

    # Frequencies
    if conformer.frequencies:
        lines.append(f"Frequencies[1/cm]  {len(conformer.frequencies)}")
        frequencies = " ".join(f"{f:.1f}" for f in conformer.frequencies)
        lines.append(_indent(frequencies))

    # Electronic levels
    lines.append(f"ElectronicLevels[1/cm]  {len(conformer.electronic_levels)}")
    lines.extend(
        _indent(f"{level.energy:.1f} {level.degeneracy}")
        for level in conformer.electronic_levels
    )

    # Energy offset (an atom takes none)
    if not conformer.is_atom:
        lines.append(f"ZeroEnergy[kcal/mol]  {offset:.6f}")

    model = "Atom" if conformer.is_atom else "RRHO"
    body = "\n".join(lines)
    return "\n".join([model, _indent(body), "End"])


def _indent(text: str, indent: int = 2) -> str:
    return textwrap.indent(text, " " * indent)


codec = Codec(
    "messpf",
    encode=encode,
    decode=decode,
)
