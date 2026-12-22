"""Benchmark outcome types without optional platform dependencies."""

class WrongSelection(RuntimeError):
    """A model selected a control outside the case's authorized action."""
