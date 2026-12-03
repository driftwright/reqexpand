"""Expand package extras without dropping PEP 508 environment markers."""

from reqexpand.expand import CycleError, combine_markers, expand_requirements
from reqexpand.pyproject import PyprojectError, expand_pyproject

__version__ = "0.1.0"

__all__ = [
    "CycleError",
    "PyprojectError",
    "__version__",
    "combine_markers",
    "expand_pyproject",
    "expand_requirements",
]
