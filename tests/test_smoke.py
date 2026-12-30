"""Smoke tests confirming the core Metis packages are importable."""

import analyzer
import compiler
import modules


def test_core_packages_importable() -> None:
    assert compiler is not None
    assert modules is not None
    assert analyzer is not None
