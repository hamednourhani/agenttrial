"""agenttrial - run a flow of stages over many tasks and record what happened."""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("agenttrial")
except PackageNotFoundError:  # running from a source tree that is not installed
    __version__ = "0.0.0+dev"
