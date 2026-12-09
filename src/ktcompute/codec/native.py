"""Native invocations a codec produces, and the output they give."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class SubprocessInput:
    """A command to run in a scratch directory, with the files to write there first.

    Attributes:
        command: The command line, program first.
        files: File contents by name, written before the command runs.
    """

    command: tuple[str, ...]
    files: Mapping[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class PythonInput:
    """A function to call in-process.

    Attributes:
        function: Called with no arguments; its return value is the output.
    """

    function: Callable[[], Any]


@dataclass(frozen=True)
class NativeOutput:
    """What a native invocation left behind, for the codec to decode.

    Attributes:
        directory: The scratch directory a subprocess ran in (None in-process).
        stdout: The subprocess's captured output.
        value: A PythonInput's return value.
    """

    directory: Path | None
    stdout: str = ""
    returncode: int | None = None
    value: Any = None
