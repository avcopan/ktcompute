"""Find codecs by program name: registered, built-in, or installed by other packages."""

from functools import cache
from importlib import import_module
from importlib.metadata import EntryPoint, entry_points

from .codec import Codec
from .exceptions import CodecNotFoundError

# Program name -> module under ktcompute.codec.programs
_BUILTIN: dict[str, str] = {"messpf": "messpf", "autotherm": "autotherm"}
_REGISTERED: dict[str, Codec] = {}

# Third-party packages publish codecs as entry points in this group. The entry
# point name is the program name and its value is a Codec object:
#   ```toml
#   [project.entry-points."ktcompute.codecs"]
#   myprog = "mypackage.codec:codec"  # noqa: ERA001
#   ```
ENTRY_POINT_GROUP = "ktcompute.codecs"


def register(codec: Codec) -> Codec:
    """Make a codec resolvable by its program name for this process."""
    _REGISTERED[codec.program] = codec
    return codec


def unregister(program: str) -> None:
    """Remove a codec registered with ``register``."""
    _REGISTERED.pop(program, None)


def get_codec(program: str) -> Codec:
    """Resolve the codec for a program by name.

    Args:
        program: A program name.

    Raises:
        CodecNotFoundError: No codec is available for the program.
    """
    codec = _REGISTERED.get(program)
    if codec is None and program in _BUILTIN:
        module = import_module(f"ktcompute.codec.programs.{_BUILTIN[program]}")
        codec = module.codec
    if codec is None:
        codec = _plugin(program)
    if codec is None:
        msg = f"No codec found for program '{program}'."
        raise CodecNotFoundError(msg)
    return codec


def supported_programs() -> tuple[str, ...]:
    """Built-in and installed plugin program names."""
    plugins = list(_plugin_entry_points())
    return tuple(dict.fromkeys([*_BUILTIN, *plugins, *_REGISTERED]))


def _plugin(name: str) -> Codec | None:
    """Load an installed codec published under the entry point group, if any."""
    ep = _plugin_entry_points().get(name)
    if ep is not None:
        loaded = ep.load()
        if not isinstance(loaded, Codec):
            msg = f"Entry point {ep.value!r} for program '{name}' is not a Codec."
            raise CodecNotFoundError(msg)
        return loaded
    return None


@cache
def _plugin_entry_points() -> dict[str, EntryPoint]:
    """The installed codec entry points by program, cached."""
    found: dict[str, EntryPoint] = {}
    for ep in entry_points(group=ENTRY_POINT_GROUP):
        found.setdefault(ep.name, ep)
    return found
