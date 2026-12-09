"""The ``autotherm`` partition-function codec.

Encode wraps a call to ``autotherm.partition_function`` in a ``PythonInput``.
autotherm is imported only when that call runs, so ktcompute works without it.
Decode returns autotherm's output as-is: autotherm sets the program name and its
own version.
"""

from functools import partial
from importlib import metadata

from ktdata import Species
from ktdata.partition import PartitionFunctionInput, PartitionFunctionOutput
from numpy.typing import ArrayLike

from ..codec import Codec
from ..native import NativeOutput, PythonInput

DISTRIBUTION = "autotherm"


def encode(inp: PartitionFunctionInput) -> PythonInput:
    """Return the Python caller for ``autotherm.partition_function``.

    Args:
        inp: The species, temperatures, and keywords. autotherm takes no
            settings, so ``keywords`` must be empty.

    Returns:
        The in-process call, with no arguments left to give.

    Raises:
        ValueError: ``inp.keywords`` isn't empty
    """
    if inp.keywords:
        msg = f"autotherm takes no keywords; got {sorted(inp.keywords)}."
        raise ValueError(msg)
    return PythonInput(partial(run, inp.species, inp.temperatures))


def run(species: Species, temperatures: ArrayLike) -> PartitionFunctionOutput:
    """Import and call autotherm's ``partition_function``.

    Args:
        species: The final model of the species.
        temperatures: Temperatures, in K.

    Returns:
        autotherm's output, which sets the program name to ``"autotherm"`` and
        sets its own version.

    Raises:
        ModuleNotFoundError: autotherm isn't installed.
    """
    from autotherm import partition_function  # noqa: PLC0415

    return partition_function(species, temperatures)


def decode(inp: PartitionFunctionInput, out: NativeOutput) -> PartitionFunctionOutput:  # noqa: ARG001
    """Return autotherm's output as-is.

    Args:
        inp: The input that was encoded.
        out: The in-process call's result, in ``out.value``.

    Returns:
        The partition functions, with the program name and version set by
        autotherm.
    """
    return PartitionFunctionOutput.model_validate(out.value)


def version() -> str | None:
    """Return the installed autotherm's version, or None if it isn't installed.

    Reads the distribution's metadata, so autotherm isn't imported.
    """
    try:
        return metadata.version(DISTRIBUTION)
    except metadata.PackageNotFoundError:
        return None


codec = Codec(
    "autotherm",
    encode=encode,
    decode=decode,
    version=version,
)
