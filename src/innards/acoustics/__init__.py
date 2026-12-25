"""Synthetic gear sound that is meant to be hard for the reasons real gears are hard."""

from .phone import through_aac
from .synth import RATE, synthesize
from .voice import Voice

__all__ = ["RATE", "Voice", "synthesize", "through_aac"]
