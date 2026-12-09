"""Tests of the codec registry."""

from collections.abc import Iterator
from typing import NoReturn

import pytest

from ktcompute.codec.codec import Codec
from ktcompute.codec.exceptions import CodecNotFoundError
from ktcompute.codec.registry import get_codec, register, unregister


def _unused(*_: object) -> NoReturn:
    raise AssertionError


@pytest.fixture
def toy() -> Iterator[Codec]:
    """A codec registered as "toy" for the duration of one test."""
    codec = register(Codec("toy", encode=_unused, decode=_unused))
    yield codec
    unregister("toy")


def test_get_codec_finds_a_registered_codec(toy: Codec) -> None:
    """A registered codec is returned by its program name."""
    assert get_codec("toy") is toy


def test_unregister_removes_a_registered_codec(toy: Codec) -> None:
    """After unregistering, the name no longer resolves."""
    unregister(toy.program)
    with pytest.raises(CodecNotFoundError):
        get_codec("toy")


def test_get_codec_raises_codec_not_found_for_an_unknown_name() -> None:
    """A name that is not registered, built in or installed is an error."""
    with pytest.raises(CodecNotFoundError):
        get_codec("no-such-program")


def test_registered_codec_overrides_a_builtin() -> None:
    """A registered codec wins over a built-in of the same name, unimported."""
    codec = register(Codec("messpf", encode=_unused, decode=_unused))
    try:
        assert get_codec("messpf") is codec
    finally:
        unregister("messpf")
