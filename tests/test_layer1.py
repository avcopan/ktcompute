"""Tests of layer 1."""

from ktcompute import greet


def test_greet_says_hello_to_the_name() -> None:
    """The greeting names the person greeted."""
    assert greet("World") == "Hello, World!"
