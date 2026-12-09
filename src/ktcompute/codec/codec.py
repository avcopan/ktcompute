"""The codec: how one program's inputs are written and its outputs read."""

from collections.abc import Callable
from dataclasses import dataclass

from ktdata.partition import PartitionFunctionInput, PartitionFunctionOutput

from .native import NativeOutput, PythonInput, SubprocessInput


@dataclass(frozen=True)
class Codec:
    """Translate a partition-function input to a program's native form and back.

    Attributes:
        program: The program name the codec is found by.
        encode: Build the native invocation for an input.
        decode: Read the native output into partition functions.
        version: Report the program's version, or None if unknown.
    """

    program: str
    encode: Callable[[PartitionFunctionInput], SubprocessInput | PythonInput]
    decode: Callable[[PartitionFunctionInput, NativeOutput], PartitionFunctionOutput]
    version: Callable[[], str | None] = lambda: None
