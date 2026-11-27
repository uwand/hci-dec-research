"""Typed records. True outcomes and hidden labels never enter an inference snapshot."""

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class TruthRecord:
    station_id: str
    contest_id: str
    region_id: str
    department_id: str
    constituency_id: str
    polling_center_id: str
    registered_voters: int
    ballots_cast: int
    invalid_ballots: int
    valid_votes: int
    candidate_votes: tuple[int, ...]

    def assert_feasible(self) -> None:
        assert 0 <= self.ballots_cast <= self.registered_voters
        assert 0 <= self.invalid_ballots <= self.ballots_cast
        assert self.valid_votes == self.ballots_cast - self.invalid_ballots
        assert sum(self.candidate_votes) == self.valid_votes
        assert all(type(count) is int and count >= 0 for count in self.candidate_votes)


@dataclass(frozen=True)
class GeneratedWorld:
    scenario_id: str
    seed: int
    public_contest: dict[str, Any]
    public_stations: list[dict[str, Any]]
    events: list[dict[str, Any]]
    truth: list[dict[str, Any]]
    hidden_labels: list[dict[str, Any]]
