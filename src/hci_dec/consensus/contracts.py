"""Immutable, public-only consensus contracts, shared by B0--B3.

The context constructor accepts precisely the public contest, public station and
observable replay schemas. It does not accept a world, generator configuration,
truth record, hidden labels or a path to restricted data.
"""

from dataclasses import dataclass
from typing import Any, Mapping

from hci_dec.simulation.event_emulator import EVENT_SCHEMAS
from hci_dec.simulation.report_schema import validate_report_payload

CONTRACT_VERSION = "1.0"
PUBLIC_STATION_FIELDS = frozenset({
    "station_id", "contest_id", "region_id", "department_id",
    "constituency_id", "polling_center_id", "registered_voters",
})
PUBLIC_CONTEST_FIELDS = frozenset({"contest_id", "rule_set", "candidates"})
SNAPSHOT_FIELDS = frozenset({
    "station_id", "cutoff_minute", "reports", "evidence",
    "disclosed_provenance", "event_prefix_ids",
})


def _strict_fields(value: Any, expected: frozenset[str], kind: str) -> Mapping:
    if not isinstance(value, dict) or set(value) != expected:
        raise ValueError(f"{kind}: expected exactly {sorted(expected)}")
    return value


def _identifier(value: Any, label: str) -> str:
    if not isinstance(value, str) or not value:
        raise ValueError(f"{label} must be a nonempty string")
    return value


@dataclass(frozen=True)
class ReportObservation:
    report_id: str
    contributor_id: str
    eligible_for_consensus: bool
    candidate_votes: tuple[tuple[str, int], ...]
    claimed_valid_votes: int | None
    claimed_invalid_ballots: int | None
    claimed_ballots_cast: int | None
    capture_minute: int
    submission_minute: int
    evidence_ids: tuple[str, ...]


@dataclass(frozen=True)
class EvidenceObservation:
    evidence_id: str
    report_id: str
    document_type: str
    legibility: float
    completeness: float


@dataclass(frozen=True)
class DisclosedOrigin:
    report_a: str
    report_b: str
    relation: str


@dataclass(frozen=True)
class ConsensusContext:
    contract_version: str
    contest_id: str
    station_id: str
    cutoff_minute: int
    candidates: tuple[str, ...]
    registered_voters: int
    reports: tuple[ReportObservation, ...]
    evidence: tuple[EvidenceObservation, ...]
    disclosed_provenance: tuple[DisclosedOrigin, ...]
    event_prefix_ids: tuple[str, ...]


@dataclass(frozen=True)
class CandidateThresholdResult:
    """Traceable B1 candidate-level support without hidden electoral truth."""

    candidate_id: str
    accepted_score: int | None
    supporting_report_ids: tuple[str, ...]
    observed_reports: int
    missing_reports: int
    score_frequencies: tuple[tuple[int, int], ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "candidate_id": self.candidate_id,
            "accepted_score": self.accepted_score,
            "supporting_report_ids": list(self.supporting_report_ids),
            "observed_reports": self.observed_reports,
            "missing_reports": self.missing_reports,
            "score_frequencies": [
                {"score": score, "report_count": count}
                for score, count in self.score_frequencies
            ],
        }


@dataclass(frozen=True)
class ObservedOriginComponent:
    """One connected component of *disclosed* shared-documentary-origin links.

    This is an observational grouping, not proof of genuine independence between
    distinct components or of intentional coordination within a component.
    """

    component_id: str
    report_ids: tuple[str, ...]
    eligible_report_ids: tuple[str, ...]
    complete_eligible_report_ids: tuple[str, ...]
    disposition: str
    supported_candidate_votes: tuple[tuple[str, int], ...] | None

    def to_dict(self) -> dict[str, Any]:
        return {
            "component_id": self.component_id,
            "report_ids": list(self.report_ids),
            "eligible_report_ids": list(self.eligible_report_ids),
            "complete_eligible_report_ids": list(self.complete_eligible_report_ids),
            "disposition": self.disposition,
            "supported_candidate_votes": (
                dict(self.supported_candidate_votes)
                if self.supported_candidate_votes is not None else None
            ),
        }


@dataclass(frozen=True)
class ProvenanceConsensusResult:
    """Public-only provenance trace for the nonhybrid B3 comparator."""

    component_policy: str
    disclosed_relation_count: int
    observed_component_count: int
    eligible_component_count: int
    linked_component_count: int
    unlinked_eligible_component_count: int
    conflicting_component_count: int
    partial_only_component_count: int
    supporting_component_ids: tuple[str, ...]
    components: tuple[ObservedOriginComponent, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "component_policy": self.component_policy,
            "disclosed_relation_count": self.disclosed_relation_count,
            "observed_component_count": self.observed_component_count,
            "eligible_component_count": self.eligible_component_count,
            "linked_component_count": self.linked_component_count,
            "unlinked_eligible_component_count": self.unlinked_eligible_component_count,
            "conflicting_component_count": self.conflicting_component_count,
            "partial_only_component_count": self.partial_only_component_count,
            "supporting_component_ids": list(self.supporting_component_ids),
            "components": [component.to_dict() for component in self.components],
            "independence_caveat": "Undisclosed links do not establish independence",
        }


@dataclass(frozen=True)
class ConsensusDecision:
    contract_version: str
    method_id: str
    method_version: str
    contest_id: str
    station_id: str
    cutoff_minute: int
    status: str
    reason: str
    selected_candidate_votes: tuple[tuple[str, int], ...] | None
    supporting_report_ids: tuple[str, ...]
    eligible_received_reports: int
    complete_eligible_reports: int
    partial_eligible_reports: int
    ineligible_received_reports: int
    distinct_complete_vectors: int
    leading_support: int
    leading_tie_count: int
    inconsistent_summary_reports: int
    vector_feasible: bool | None
    event_prefix_ids: tuple[str, ...]
    candidate_threshold_results: tuple[CandidateThresholdResult, ...] | None = None
    threshold_min_percent: int | None = None
    threshold_required_support: int | None = None
    threshold_denominator_policy: str | None = None
    threshold_denominator_override: int | None = None
    provenance_consensus: ProvenanceConsensusResult | None = None

    def to_dict(self) -> dict[str, Any]:
        """Use a single documented JSON-compatible representation."""
        output = {
            "contract_version": self.contract_version,
            "method_id": self.method_id,
            "method_version": self.method_version,
            "contest_id": self.contest_id,
            "station_id": self.station_id,
            "cutoff_minute": self.cutoff_minute,
            "status": self.status,
            "reason": self.reason,
            "selected_candidate_votes": (
                dict(self.selected_candidate_votes) if self.selected_candidate_votes is not None else None
            ),
            "supporting_report_ids": list(self.supporting_report_ids),
            "diagnostics": {
                "eligible_received_reports": self.eligible_received_reports,
                "complete_eligible_reports": self.complete_eligible_reports,
                "partial_eligible_reports": self.partial_eligible_reports,
                "ineligible_received_reports": self.ineligible_received_reports,
                "distinct_complete_vectors": self.distinct_complete_vectors,
                "leading_support": self.leading_support,
                "leading_tie_count": self.leading_tie_count,
                "inconsistent_summary_reports": self.inconsistent_summary_reports,
                "vector_feasible": self.vector_feasible,
            },
            "event_prefix_ids": list(self.event_prefix_ids),
        }
        # Fixed-threshold metadata is shared by B1/B2; the B0 schema stays
        # unchanged. Candidate-level detail is emitted only by B1.
        if self.threshold_min_percent is not None:
            output["threshold"] = {
                "minimum_percent": self.threshold_min_percent,
                "required_support": self.threshold_required_support,
                "denominator_policy": self.threshold_denominator_policy,
                "denominator": (
                    self.threshold_denominator_override
                    if self.threshold_denominator_override is not None
                    else self.eligible_received_reports
                ),
            }
        if self.provenance_consensus is not None:
            output["provenance_consensus"] = self.provenance_consensus.to_dict()
        if self.candidate_threshold_results is not None:
            output["candidate_consensus"] = [
                result.to_dict() for result in self.candidate_threshold_results
            ]
        return output


def build_consensus_context(
    *, public_contest: dict, public_station: dict, observable_snapshot: dict
) -> ConsensusContext:
    """Normalize an authorized replay snapshot into immutable B0--B3 inputs.

    This is schema isolation, not process sandboxing or adversarial I/O security.
    """
    contest = _strict_fields(public_contest, PUBLIC_CONTEST_FIELDS, "Public contest")
    station = _strict_fields(public_station, PUBLIC_STATION_FIELDS, "Public station")
    snap = _strict_fields(observable_snapshot, SNAPSHOT_FIELDS, "Observable snapshot")
    contest_id = _identifier(contest["contest_id"], "contest_id")
    if contest["rule_set"] != "single_choice":
        raise ValueError("Only the single_choice contest rule is supported")
    candidates_raw = contest["candidates"]
    if (not isinstance(candidates_raw, list) or not candidates_raw or
        any(not isinstance(c, str) or not c for c in candidates_raw) or
        len(set(candidates_raw)) != len(candidates_raw)):
        raise ValueError("Public contest requires unique, nonempty candidate IDs")
    candidates = tuple(candidates_raw)
    station_id = _identifier(station["station_id"], "station_id")
    if station["contest_id"] != contest_id or snap["station_id"] != station_id:
        raise ValueError("Station/contest/snapshot identity mismatch")
    for key in PUBLIC_STATION_FIELDS - {"station_id", "contest_id", "registered_voters"}:
        _identifier(station[key], f"station.{key}")
    registered = station["registered_voters"]
    if type(registered) is not int or registered < 0:
        raise ValueError("registered_voters must be a nonnegative integer")
    cutoff = snap["cutoff_minute"]
    if type(cutoff) is not int or cutoff < 0:
        raise ValueError("cutoff_minute must be a nonnegative integer")
    if not isinstance(snap["reports"], list) or not isinstance(snap["evidence"], list):
        raise ValueError("reports/evidence must be lists")
    if not isinstance(snap["disclosed_provenance"], list):
        raise ValueError("disclosed_provenance must be a list")
    if not isinstance(snap["event_prefix_ids"], list):
        raise ValueError("event_prefix_ids must be a list")
    prefix = snap["event_prefix_ids"]
    if any(not isinstance(p, str) or not p for p in prefix) or len(prefix) != len(set(prefix)):
        raise ValueError("Invalid or repeated event_prefix_ids")

    reports: list[ReportObservation] = []
    seen_reports: set[str] = set()
    seen_contributors: set[str] = set()
    for raw in snap["reports"]:
        r = _strict_fields(raw, EVENT_SCHEMAS["REPORT_DELIVERED"], "Report")
        validate_report_payload(r, candidates)
        if r["station_id"] != station_id or r["contest_id"] != contest_id:
            raise ValueError("Report station/contest mismatch")
        rid = _identifier(r["report_id"], "report_id")
        contributor = _identifier(r["contributor_id"], "contributor_id")
        if rid in seen_reports:
            raise ValueError("One report_id may occur only once in an effective snapshot")
        if contributor in seen_contributors:
            raise ValueError("More than one effective report per contributor is unsupported")
        seen_reports.add(rid)
        seen_contributors.add(contributor)
        if type(r["eligible_for_consensus"]) is not bool:
            raise ValueError("eligible_for_consensus must be a boolean")
        if (not isinstance(r["evidence_ids"], list) or
            any(not isinstance(x, str) or not x for x in r["evidence_ids"]) or
            len(set(r["evidence_ids"])) != len(r["evidence_ids"])):
            raise ValueError("evidence_ids must be unique nonempty strings")
        if r["submission_minute"] > cutoff:
            raise ValueError("Report submitted after the decision cutoff")
        reports.append(ReportObservation(
            report_id=rid, contributor_id=contributor,
            eligible_for_consensus=r["eligible_for_consensus"],
            candidate_votes=tuple((c, r["claimed_candidate_votes"][c])
                                  for c in candidates if c in r["claimed_candidate_votes"]),
            claimed_valid_votes=r["claimed_valid_votes"],
            claimed_invalid_ballots=r["claimed_invalid_ballots"],
            claimed_ballots_cast=r["claimed_ballots_cast"],
            capture_minute=r["capture_minute"], submission_minute=r["submission_minute"],
            evidence_ids=tuple(r["evidence_ids"]),
        ))

    evidences: list[EvidenceObservation] = []
    seen_evidence: set[str] = set()
    known_report_ids = {r.report_id for r in reports}
    for raw in snap["evidence"]:
        e = _strict_fields(raw, EVENT_SCHEMAS["EVIDENCE_DELIVERED"], "Evidence")
        eid = _identifier(e["evidence_id"], "evidence_id")
        if eid in seen_evidence:
            raise ValueError("Duplicate evidence_id")
        seen_evidence.add(eid)
        if e["report_id"] not in known_report_ids:
            raise ValueError("Evidence references an unknown report")
        _identifier(e["document_type"], "document_type")
        for key in ("legibility", "completeness"):
            value = e[key]
            if type(value) not in (float, int) or not 0 <= value <= 1:
                raise ValueError(f"evidence {key} must be in [0,1]")
        evidences.append(EvidenceObservation(
            evidence_id=eid, report_id=e["report_id"],
            document_type=e["document_type"], legibility=float(e["legibility"]),
            completeness=float(e["completeness"]),
        ))

    origin: list[DisclosedOrigin] = []
    seen_pairs: set[tuple[str, str]] = set()
    for raw in snap["disclosed_provenance"]:
        o = _strict_fields(raw, EVENT_SCHEMAS["ORIGIN_DISCLOSED"], "Origin relation")
        if o["report_a"] not in known_report_ids or o["report_b"] not in known_report_ids:
            raise ValueError("Origin relation references an unknown report")
        if o["report_a"] == o["report_b"] or o["relation"] != "SHARED_DOCUMENTARY_ORIGIN":
            raise ValueError("Invalid disclosed documentary-origin relation")
        pair = tuple(sorted((o["report_a"], o["report_b"])))
        if pair in seen_pairs:
            raise ValueError("Duplicate origin relation")
        seen_pairs.add(pair)
        origin.append(DisclosedOrigin(
            report_a=o["report_a"], report_b=o["report_b"], relation=o["relation"]
        ))

    return ConsensusContext(
        contract_version=CONTRACT_VERSION,
        contest_id=contest_id, station_id=station_id, cutoff_minute=cutoff,
        candidates=candidates, registered_voters=registered,
        reports=tuple(reports), evidence=tuple(evidences),
        disclosed_provenance=tuple(origin), event_prefix_ids=tuple(prefix),
    )
