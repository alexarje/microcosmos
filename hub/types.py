from __future__ import annotations
from dataclasses import dataclass, field
import numpy as np

@dataclass
class Sample:
    """A chunk of samples from one stream of one sensor. data is (n_samples, n_channels)."""
    sensor: str
    stream: str
    t: float          # hub clock time of the last sample, seconds
    data: np.ndarray
    rate: float

@dataclass
class Event:
    address: str
    t: float
    args: list = field(default_factory=list)
