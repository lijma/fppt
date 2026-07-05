"""fppt — YAML-first HTML presentation decks."""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("fppt")
except PackageNotFoundError:  # pragma: no cover - source tree without install metadata
    __version__ = "0.0.0"
