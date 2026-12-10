"""The MESS partition-function codec (``messpf``).

Encode writes the species to ``pf.inp`` and runs ``messpf pf.inp``:

- ``inp.temperatures`` become ``TemperatureList[K]``, and the keyword
  ``relative_temperature_increment`` (default 0.001) becomes
  ``RelativeTemperatureIncrement``.
- The species is one ``Species`` block: a single conformer writes its model
  directly; several are a ``Union`` of their models.
- A molecule's model is ``RRHO`` (geometry, ``Core RigidRotor`` with its
  symmetry factor, frequencies, electronic levels, and ``ZeroEnergy`` relative
  to the species' ground energy); an atom's is ``Atom`` (its name for MESS's
  mass, electronic levels, no energy keyword). The electronic levels are the
  ground level, at 0 with degeneracy 2S + 1 (or the conformer's
  ``ground_degeneracy``), then the conformer's excited levels.

Decode reads the T, Z_0, Z_1 and Z_2 columns of ``pf.dat``, without the 298.2 K
row that MESS appends. A run that failed (a nonzero exit status, or no table in
``pf.dat``) is a calculation error carrying MESS's own reason.
"""

import textwrap

import numpy as np
import pint
from ktdata.partition import PartitionFunctionInput, PartitionFunctionOutput
from ktdata.species import Conformer

from ..codec import Codec
from ..exceptions import CalculationError
from ..native import NativeOutput, SubprocessInput

INPUT_FILE = "pf.inp"
OUTPUT_FILE = "pf.dat"
LOG_FILE = "pf.log"

_MESSPF_ERROR_PREFIX = "partition_function: "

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


def decode(
    inp: PartitionFunctionInput,  # noqa: ARG001
    out: NativeOutput,
) -> PartitionFunctionOutput:
    """Read the partition functions from ``pf.dat``.

    Args:
        inp: The input that was encoded.
        out: The scratch directory MESS ran in.

    Returns:
        The partition function and its first two log-derivatives by temperature.
    """
    # Check that the directory exists
    if out.directory is None:
        msg = "No mess run directory was provided to read output from"
        raise ValueError(msg)

    # Check for errors
    error_msg = failure(out)
    if error_msg is not None:
        raise CalculationError(error_msg)

    # Parse the output
    result = parse_pf_dat((out.directory / OUTPUT_FILE).read_text())
    return PartitionFunctionOutput(
        temperatures=result[:, 0],
        z0=result[:, 1],
        z1=result[:, 2],
        z2=result[:, 3],
        program="messpf",
    )


def parse_pf_dat(text: str) -> np.ndarray:
    """Read the T, Z_0, Z_1, and Z_2 columns from messpf output file text.

    MESS appends a 298.2 K row after the requested temperatures. That row is
    dropped, so the rows are the requested temperatures in the requested order.

    Args:
        text: The messpf output file text.

    Returns:
        One row per requested temperature: T, Z_0, Z_1, Z_2.

    Raises:
        ValueError: The text has no table rows.
    """
    lines = text.splitlines()
    header = next((i for i, line in enumerate(lines) if line.startswith("T, K")), None)
    if header is None:
        msg = "pf.dat has no 'T, K' header"
        raise ValueError(msg)
    # Skip the "T, K" line and the "Z_0 Z_1 ..." line under it
    rows = [line.split()[:4] for line in lines[header + 2 :] if line.strip()]
    rows = rows[:-1]  # MESS always appends 298.2 K last
    if not rows:
        msg = "pf.dat has no table rows"
        raise ValueError(msg)
    return np.array(rows, dtype=float)


def failure(out: NativeOutput) -> str | None:
    """Why messpf failed, or None if it succeeded.

    MESS aborts (exit 134) on bad input and leaves ``pf.dat`` empty. Its reason
    is a ``partition_function:`` line on stderr, or else the last line of
    ``pf.log``.

    Args:
        out: What the run left behind.

    Returns:
        MESS's reason, or None for a successful run.
    """
    directory = out.directory
    dat = directory / OUTPUT_FILE if directory is not None else None
    has_rows = dat is not None and dat.is_file() and dat.read_text().strip() != ""
    if out.returncode in (None, 0) and has_rows:
        return None
    for line in out.stdout.splitlines():
        if line.startswith(_MESSPF_ERROR_PREFIX):
            return line.removeprefix(_MESSPF_ERROR_PREFIX).strip()
    log = directory / LOG_FILE if directory is not None else None
    if log is not None and log.is_file():
        last = [line.strip() for line in log.read_text().splitlines() if line.strip()]
        if last:
            return last[-1]
    if out.returncode not in (None, 0):
        return f"messpf exited with status {out.returncode}"
    return "messpf wrote no pf.dat table"


def _input(inp: PartitionFunctionInput) -> str:
    """The text of ``pf.inp``."""
    lines = []

    # Every digit given: 298.15 K must not become 298.1 K (MESS reads it as given)
    temperature_list = " ".join(
        np.format_float_positional(t, trim="0") for t in inp.temperatures
    )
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
        symbols = conformer.geometry.symbols
        coordinates = conformer.geometry.coordinates.tolist()
        geometry = "\n".join(
            f"{s:<2s} {x:10.6f} {y:10.6f} {z:10.6f}"
            for s, (x, y, z) in zip(symbols, coordinates, strict=True)
        )
        lines.append(_indent(geometry))
        lines.append("+++")

        # Symmetry factor
        lines.append("Core RigidRotor")
        lines.append(_indent(f"SymmetryFactor  {conformer.symmetry_factor:.1f}"))
        lines.append("End")
    else:
        # An atom's mass: MESS's own, by name
        lines.append(f"Name  {conformer.geometry.symbols[0]}")

    # Frequencies
    if conformer.frequencies:
        lines.append(f"Frequencies[1/cm]  {len(conformer.frequencies)}")
        frequencies = " ".join(f"{f:.1f}" for f in conformer.frequencies)
        lines.append(_indent(frequencies))

    # Electronic levels: the ground level (at 0), then the excited ones
    levels = [conformer.ground_level, *conformer.excited_levels]
    lines.append(f"ElectronicLevels[1/cm]  {len(levels)}")
    lines.extend(_indent(f"{level.energy:.1f} {level.degeneracy}") for level in levels)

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
