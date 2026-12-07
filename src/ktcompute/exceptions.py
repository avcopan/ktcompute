"""Errors raised by the compute layer."""


class DependencyNotFoundError(Exception):
    """A program's executable is not where its variable or ``PATH`` says."""
