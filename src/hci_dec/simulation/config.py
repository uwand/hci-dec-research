"""Versioned, validated manifest. All probabilities are synthetic design choices."""

from dataclasses import dataclass
from math import isfinite
from pathlib import Path
from typing import Any

import yaml


@dataclass(frozen=True)
class ScenarioConfig:
    raw: dict[str, Any]

    @classmethod
    def load(cls, path: str | Path) -> "ScenarioConfig":
        with Path(path).open(encoding="utf-8") as stream:
            raw = yaml.safe_load(stream)
        if not isinstance(raw, dict):
            raise ValueError("Scenario YAML must contain a mapping")
        cls._validate(raw)
        return cls(raw)

    @staticmethod
    def _validate(raw: dict[str, Any]) -> None:
        required = {"schema_version", "scenario_id", "master_seed", "contest", "stations", "contributors", "reporting", "network"}
        if set(raw) != required:
            raise ValueError(f"Scenario root keys must be exactly {sorted(required)}")
        schema_version = raw["schema_version"]
        if schema_version not in ("0.1", "0.2", "0.3", "0.4", "0.5", "0.6"):
            raise ValueError("Only scenario schema_version 0.1 through 0.6 is supported")
        if not isinstance(raw["scenario_id"], str) or not raw["scenario_id"].strip():
            raise ValueError("scenario_id must be non-empty")
        if type(raw["master_seed"]) is not int or raw["master_seed"] < 0:
            raise ValueError("master_seed must be a nonnegative integer")
        expected = {
            "contest": {"contest_id", "rule_set", "candidates"},
            "stations": {"count", "regions", "registered_voters_range", "turnout_rate_range", "invalid_rate_range"},
            "contributors": {"per_station_range", "fair_like_eligibility_probability"},
            "reporting": {"manipulated_report_probability", "ordinary_error_probability", "shared_origin_probability", "provenance_disclosure_probability"},
            "network": {"outage_probability", "max_extra_delay_minutes", "duplicate_delivery_probability", "evidence_delay_minutes", "disclosure_delay_minutes"},
        }
        if schema_version in ("0.2", "0.3", "0.4", "0.5", "0.6"):
            expected["reporting"] |= {
                "partial_report_probability",
                "candidate_omission_probability",
                "summary_omission_probability",
            }
        if schema_version in ("0.3", "0.4", "0.5", "0.6"):
            expected["reporting"].add("ordinary_error_type_weights")
        if schema_version in ("0.4", "0.5", "0.6"):
            expected["reporting"].update({
                "document_source_error_probability", "document_source_error_type_weights"
            })
        if schema_version in ("0.5", "0.6"):
            expected["reporting"].update({
                "coordinated_station_probability",
                "coordinated_participant_fraction",
                "coordinated_min_participants",
                "coordinated_vote_transfer_range",
            })
        if schema_version == "0.6":
            expected["reporting"].add("report_correction_probability")
            expected["network"].add("correction_delay_minutes_range")
        for section, keys in expected.items():
            if not isinstance(raw[section], dict) or set(raw[section]) != keys:
                raise ValueError(f"{section}: expected keys {sorted(keys)}")
        contest = raw["contest"]
        if contest["rule_set"] != "single_choice":
            raise ValueError("v0.1 supports only single_choice elections")
        if not isinstance(contest["contest_id"], str) or not contest["contest_id"].strip():
            raise ValueError("contest_id must be non-empty")
        cand = contest["candidates"]
        if (not isinstance(cand, list) or len(cand) < 2
            or any(not isinstance(x, str) or not x.strip() for x in cand)
            or len(cand) != len(set(cand))):
            raise ValueError("At least two unique nonblank candidate IDs are required")

        def integer(value: Any, label: str, minimum: int = 0) -> None:
            if type(value) is not int or value < minimum:
                raise ValueError(f"{label} must be an integer >= {minimum}")

        def interval(value: Any, label: str, low: float, high: float, integer_only: bool = False) -> None:
            if not isinstance(value, list) or len(value) != 2:
                raise ValueError(f"{label} must be an interval [min, max]")
            for x in value:
                if isinstance(x, bool) or not isinstance(x, (int, float)) or (integer_only and type(x) is not int):
                    raise ValueError(f"{label}: invalid numeric bound")
            if value[0] < low or value[1] > high or value[0] > value[1]:
                raise ValueError(f"{label} must satisfy {low} <= min <= max <= {high}")

        st = raw["stations"]
        integer(st["count"], "stations.count", 1)
        integer(st["regions"], "stations.regions", 1)
        if st["regions"] > st["count"]:
            raise ValueError("regions must not exceed stations")
        interval(st["registered_voters_range"], "registered_voters_range", 10, 10000000, True)
        interval(st["turnout_rate_range"], "turnout_rate_range", 0, 1)
        interval(st["invalid_rate_range"], "invalid_rate_range", 0, 1)
        interval(raw["contributors"]["per_station_range"], "per_station_range", 1, 10000, True)
        for section, keys in {
            "contributors": ["fair_like_eligibility_probability"],
            "reporting": ["manipulated_report_probability", "ordinary_error_probability", "shared_origin_probability", "provenance_disclosure_probability"] + (
                ["partial_report_probability", "candidate_omission_probability", "summary_omission_probability"]
                if schema_version in ("0.2", "0.3", "0.4", "0.5", "0.6") else []
            ),
            "network": ["outage_probability", "duplicate_delivery_probability"],
        }.items():
            for key in keys:
                value = raw[section][key]
                if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value <= 1:
                    raise ValueError(f"{section}.{key} must be a probability in [0,1]")
        if schema_version in ("0.4", "0.5", "0.6"):
            value = raw["reporting"]["document_source_error_probability"]
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(value) or not 0 <= value <= 1:
                raise ValueError("reporting.document_source_error_probability must be a probability in [0,1]")
        if schema_version in ("0.2", "0.3", "0.4", "0.5", "0.6"):
            rep = raw["reporting"]
            if rep["partial_report_probability"] > 0 and not (
                rep["candidate_omission_probability"] > 0 or rep["summary_omission_probability"] > 0
            ):
                raise ValueError("Enabled partial reports need a positive omission probability")
        if schema_version in ("0.3", "0.4", "0.5", "0.6"):
            from .diverse_errors import ERROR_FAMILIES
            weight_sets = ["ordinary_error_type_weights"]
            if schema_version in ("0.4", "0.5", "0.6"):
                weight_sets.append("document_source_error_type_weights")
            for key in weight_sets:
                weights = raw["reporting"][key]
                if not isinstance(weights, dict) or set(weights) != set(ERROR_FAMILIES):
                    raise ValueError(f"{key} must define exactly {list(ERROR_FAMILIES)}")
                for name, weight in weights.items():
                    if isinstance(weight, bool) or not isinstance(weight, (int, float)) or not isfinite(weight) or not 0 <= weight <= 1:
                        raise ValueError(f"{key}.{name} must be in [0,1]")
                if abs(sum(weights.values()) - 1.0) > 1e-9:
                    raise ValueError(f"{key} must sum to 1")
        if schema_version in ("0.5", "0.6"):
            rep = raw["reporting"]
            for key in ("coordinated_station_probability", "coordinated_participant_fraction"):
                val = rep[key]
                if (isinstance(val, bool) or not isinstance(val, (int, float))
                    or not isfinite(val) or not 0 <= val <= 1):
                    raise ValueError(f"reporting.{key} must be a finite probability in [0,1]")
            integer(rep["coordinated_min_participants"], "reporting.coordinated_min_participants", 2)
            interval(rep["coordinated_vote_transfer_range"],
                     "reporting.coordinated_vote_transfer_range", 1, 10000000, True)
            if rep["coordinated_station_probability"] > 0 and rep["coordinated_participant_fraction"] == 0:
                raise ValueError("coordinated_participant_fraction must be positive for enabled attacks")
        if schema_version == "0.6":
            p = raw["reporting"]["report_correction_probability"]
            if isinstance(p, bool) or not isinstance(p, (int, float)) or not isfinite(p) or not 0 <= p <= 1:
                raise ValueError("reporting.report_correction_probability must be in [0,1]")
            interval(raw["network"]["correction_delay_minutes_range"],
                     "network.correction_delay_minutes_range", 1, 10000000, True)
        for key in ["max_extra_delay_minutes", "evidence_delay_minutes", "disclosure_delay_minutes"]:
            integer(raw["network"][key], f"network.{key}")

    @property
    def seed(self) -> int:
        return self.raw["master_seed"]

    @property
    def candidates(self) -> tuple[str, ...]:
        return tuple(self.raw["contest"]["candidates"])
