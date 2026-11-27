"""Independent ordinary transcription-error mechanisms (schema v0.3).

These are synthetic *unintentional* perturbations and are not evidence of fraud.
Each selected error changes at least one latent claim. If the requested mechanism
cannot act on a degenerate count vector, the actual fallback is recorded.
"""

from collections.abc import Mapping

import numpy as np

ERROR_FAMILIES = (
    "CANDIDATE_SWAP",
    "SINGLE_COUNT_OFFSET",
    "DIGIT_SUBSTITUTION",
    "BALANCED_TRANSFER",
    "SUMMARY_COUNT_OFFSET",
)
SUMMARY_FIELDS = ("claimed_valid_votes", "claimed_invalid_ballots", "claimed_ballots_cast")


def _offset(value: int, rng: np.random.Generator) -> int:
    """Change a nonnegative integer by exactly one without becoming negative."""
    return value + (-1 if value > 0 and rng.random() < 0.5 else 1)


def apply_ordinary_error(
    votes: tuple[int, ...],
    totals: Mapping[str, int],
    weights: Mapping[str, float],
    rng: np.random.Generator,
) -> tuple[tuple[int, ...], dict[str, int], str, str]:
    """Return altered votes/totals, actual family, requested family.

    Weight keys and normalization must already be validated by ScenarioConfig.
    No input dictionary is modified. All outputs are nonnegative integers.
    """
    requested = str(rng.choice(ERROR_FAMILIES, p=[weights[k] for k in ERROR_FAMILIES]))
    actual = requested
    altered = list(votes)
    amended_totals = dict(totals)

    if requested == "CANDIDATE_SWAP":
        pairs = [(i, j) for i in range(len(votes)) for j in range(i + 1, len(votes))
                 if altered[i] != altered[j]]
        if pairs:
            i, j = pairs[int(rng.integers(0, len(pairs)))]
            altered[i], altered[j] = altered[j], altered[i]
        else:
            actual = "SINGLE_COUNT_OFFSET"
    elif requested == "DIGIT_SUBSTITUTION":
        i = int(rng.integers(0, len(votes)))
        chars = list(str(altered[i]))
        digit = int(rng.integers(0, len(chars)))
        alternatives = [str(k) for k in range(10) if str(k) != chars[digit]
                        and not (digit == 0 and len(chars) > 1 and k == 0)]
        chars[digit] = alternatives[int(rng.integers(0, len(alternatives)))]
        altered[i] = int("".join(chars))
    elif requested == "BALANCED_TRANSFER":
        donors = [i for i, count in enumerate(altered) if count > 0]
        if donors:
            donor = int(rng.choice(donors))
            recipients = [i for i in range(len(altered)) if i != donor]
            receiver = int(rng.choice(recipients))
            amount = int(rng.integers(1, min(5, altered[donor]) + 1))
            altered[donor] -= amount
            altered[receiver] += amount
        else:
            actual = "SINGLE_COUNT_OFFSET"
    elif requested == "SUMMARY_COUNT_OFFSET":
        target = str(rng.choice(SUMMARY_FIELDS))
        amended_totals[target] = _offset(amended_totals[target], rng)
    elif requested != "SINGLE_COUNT_OFFSET":
        raise ValueError(f"Unsupported ordinary error family: {requested}")

    if actual == "SINGLE_COUNT_OFFSET":
        i = int(rng.integers(0, len(altered)))
        altered[i] = _offset(altered[i], rng)

    assert tuple(altered) != votes or amended_totals != dict(totals)
    assert all(type(x) is int and x >= 0 for x in altered)
    assert all(type(x) is int and x >= 0 for x in amended_totals.values())
    return tuple(altered), amended_totals, actual, requested
