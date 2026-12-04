"""Errors raised by the codec layer."""


class CodecNotFoundError(LookupError):
    """No codec is registered, built in, or installed for a program name."""


class CalculationError(RuntimeError):
    """The program ran and failed; the message is the program's reason."""
