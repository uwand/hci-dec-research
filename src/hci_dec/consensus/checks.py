"""Common, observable-only consistency diagnostics for consensus baselines."""

def has_inconsistent_summary(report, vector: tuple[tuple[str, int], ...], registered: int) -> bool:
    """Diagnostic only: never substitute a missing value or alter a vote count."""
    valid = sum(value for _, value in vector)
    v = report.claimed_valid_votes
    i = report.claimed_invalid_ballots
    b = report.claimed_ballots_cast
    if v is not None and v != valid:
        return True
    if b is not None and (b < valid or b > registered):
        return True
    if i is not None and valid + i > registered:
        return True
    if i is not None and b is not None and b < i:
        return True
    if i is not None and b is not None and valid + i != b:
        return True
    return False

