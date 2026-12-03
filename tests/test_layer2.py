"""Tests of layer 2."""

from ktcompute import greet_jim


def test_greet_jim_says_hello_to_jim() -> None:
    """The greeting names Jim."""
    assert greet_jim() == "Hello, Jim!"
