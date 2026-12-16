"""Beta(alpha, beta) source trust, pure functions. Weight in [0.2, 1.0]."""
from typing import NamedTuple

PRIOR_STRENGTH = 4.0   # pseudo-observations: one loss can never zero a source
COST_HURDLE = 0.003    # net return must beat 0.3% to count as a win
W_MIN, W_MAX = 0.2, 1.0


class Beta(NamedTuple):
    alpha: float
    beta: float


def from_prior(prior: float, strength: float = PRIOR_STRENGTH) -> Beta:
    return Beta(prior * strength, (1 - prior) * strength)


def mean(b: Beta) -> float:
    return b.alpha / (b.alpha + b.beta)


def weight(b: Beta) -> float:
    return W_MIN + (W_MAX - W_MIN) * mean(b)


def samples(b: Beta, prior: float, strength: float = PRIOR_STRENGTH) -> int:
    return round(b.alpha + b.beta - strength)


def update(b: Beta, net_return: float, spy_return: float | None = None,
           hurdle: float = COST_HURDLE) -> Beta:
    """Win if net return clears the hurdle and, when SPY is known, beats SPY too."""
    win = net_return > hurdle and (spy_return is None or net_return > spy_return)
    return Beta(b.alpha + 1, b.beta) if win else Beta(b.alpha, b.beta + 1)


def needs_second_source(b: Beta, floor: float = 0.45) -> bool:
    """Low-trust sources need a second independent source."""
    return weight(b) < W_MIN + (W_MAX - W_MIN) * floor


def restricted(b: Beta, prior: float, min_samples: int = 3, floor: float = 0.25) -> bool:
    """A source that has kept leading trades wrong is muted: >= min_samples closed outcomes and trust mean below floor."""
    return samples(b, prior) >= min_samples and mean(b) < floor
