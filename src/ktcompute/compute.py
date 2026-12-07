"""Run an input through its program's codec: the layer above ``ktcompute.codec``."""

import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from ktdata.partition import PartitionFunctionInput, PartitionFunctionOutput

from .codec import (
    CalculationError,
    NativeOutput,
    PythonInput,
    SubprocessInput,
    get_codec,
)
from .exceptions import DependencyNotFoundError

KEEP_SCRATCH = "KTCOMPUTE_KEEP_SCRATCH"


def run_subprocess(
    native_inp: SubprocessInput, executable: Path, directory: Path
) -> NativeOutput:
    """Run as a subprocess.

    Writes input files to ``directory`` and runs executable as a subprocess.
    """
    for name, text in native_inp.files.items():
        (directory / name).write_text(text)

    run = subprocess.run(  # noqa: S603
        [executable, *native_inp.command[1:]],
        cwd=directory,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        check=False,
    )
    return NativeOutput(
        directory=directory, stdout=run.stdout, returncode=run.returncode
    )


def run_python(native_inp: PythonInput) -> NativeOutput:
    """Run from Python module.

    Executes the function provided by the module, allowing any exceptions raised
    to propagate.
    """
    return NativeOutput(directory=None, value=native_inp.function())


def compute(
    inp: PartitionFunctionInput, *, scratch: Path | None = None
) -> PartitionFunctionOutput:
    """Run one input with its program's codec and return the decoded result.

    A subprocess runs in ``scratch``, which is kept. With ``scratch=None`` it
    runs in a new temporary directory, removed afterwards unless
    ``KTCOMPUTE_KEEP_SCRATCH`` is set.

    Args:
        inp: The input data.
        scratch: The run directory, made if missing and kept afterwards. None
            results in a temporary run directory being created.

    Returns:
        The computed partition function data.

    Raises:
        CodecNotFoundError: No codec for ``inp.program``.
        DependencyNotFoundError: The program's executable can't be found.
        CalculationError: The program ran and failed; a kept run directory is
            named in the message.
    """
    codec = get_codec(inp.program)
    native_inp = codec.encode(inp)
    if isinstance(native_inp, PythonInput):
        return codec.decode(inp, run_python(native_inp))

    executable = resolve_executable(inp.program, native_inp.command[0])
    made = scratch is None
    if scratch is None:
        directory = Path(tempfile.mkdtemp(prefix="ktcompute-"))
    else:
        directory = Path(scratch)
        directory.mkdir(parents=True, exist_ok=True)
    remove = made and not keep_scratch()
    try:
        return codec.decode(inp, run_subprocess(native_inp, executable, directory))
    except CalculationError as error:
        if not remove:
            msg = f"{error} (run directory: {directory})"
            raise CalculationError(msg) from error
        raise
    finally:
        if remove:
            shutil.rmtree(directory, ignore_errors=True)


def resolve_executable(program: str, command: str) -> Path:
    """Return the absolute path of the executable to run for ``program``.

    The environment variable named by `executable_variable` wins over
    ``command``. A value without a path separator is looked up on ``PATH``.

    Args:
        program: The program name, as registered with the codec (``inp.program``).
            Used only to name the override variable.
        command: The executable the codec's ``encode`` names, the first element
            of its command. Used when the override variable isn't set.

    Returns:
        The absolute path of the executable.

    Raises:
        DependencyNotFoundError: The chosen executable doesn't exist or can't run.
    """
    # Determine executable name from environment variable, if set, or command
    variable = executable_variable(program)
    value = os.environ.get(variable) or command

    # Find this executable
    found = shutil.which(Path(value).expanduser())
    if found is not None:
        return Path(found).resolve()

    # If not found, raise an error
    if os.environ.get(variable):
        msg = f"{variable} is {value!r}, which is not an executable file."
    else:
        msg = (
            f"Program not found: {value!r} is not on PATH. Install it, or set "
            f"{variable} to its full path."
        )
    raise DependencyNotFoundError(msg)


def executable_variable(program: str) -> str:
    """Name the environment variable that overrides a program's executable.

    ``messpf`` becomes ``KTCOMPUTE_MESSPF_EXECUTABLE``; non-alphanumeric
    characters become underscores.

    Args:
        program: The program name, as registered with the codec (``inp.program``).
    """
    return f"KTCOMPUTE_{re.sub(r'[^A-Z0-9]', '_', program.upper())}_EXECUTABLE"


def keep_scratch() -> bool:
    """Read KEEP_SCRATCH environment variable."""
    return os.environ.get(KEEP_SCRATCH, "") not in ("", "0")
