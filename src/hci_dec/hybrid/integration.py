"""Step 3.7: paired observable-only integration, not truth-based evaluation.

Native results remain unmodified. Per-method failures are distinct from
intentional withholding. The public context is frozen before any method runs.
The default hybrid operator remains descriptive (no qualified model family).
"""
from __future__ import annotations

from collections import Counter
from dataclasses import asdict
import json
from pathlib import Path
import tempfile
from typing import Any

from hci_dec.consensus import integration as baseline
from hci_dec.consensus.contracts import ConsensusContext
from hci_dec.consensus.runner import load_public_context
from .contracts import build_hybrid_input, fingerprint
from .consensus import VERSION as CONSENSUS_VERSION, ConsensusPolicy
from .explanation import (EXPLANATION_VERSION, canonical_bytes, digest,
                          explain_hybrid_snapshot, _decision_trace)
from .adaptation import AdaptiveParameters, ParameterState
from .adaptation_runner import load_plan, verify_adaptation
from .risk import INTEGRITY_VERSION, PATTERN_VERSION, RISK_VERSION, ScreeningRule
from .evidence import EVIDENCE_RULE_VERSION, PROVENANCE_RULE_VERSION, FuzzyQualityRule

VERSION = "hybrid-integration-0.1"
SCOPE = "PUBLIC_ONLY_FIXED_POLICY_ENGINEERING_NOT_H1_H5_EVALUATION"
METHOD_IDS = (*baseline.METHOD_VERSIONS, "HCI-DEC")
METHOD_VERSIONS = {**baseline.METHOD_VERSIONS, "HCI-DEC": CONSENSUS_VERSION}
PRODUCER_VERSIONS = {"CONSENSUS": CONSENSUS_VERSION, "EXPLANATION": EXPLANATION_VERSION,
                     "INTEGRITY": INTEGRITY_VERSION, "PATTERNS": PATTERN_VERSION,
                     "EVIDENCE": EVIDENCE_RULE_VERSION, "PROVENANCE": PROVENANCE_RULE_VERSION,
                     "RISK_SCREENING": RISK_VERSION}
NATIVE_STATUSES = ("VALIDATED", "UNRESOLVED", "PROVISIONAL", "ABSTAIN", "REVIEW")
SUCCESS = ("VALID_DECISION", "INTENTIONAL_WITHHOLDING")
FAILURES = ("INVALID_VECTOR", "INVALID_OUTPUT", "TIMEOUT", "NUMERICAL_ERROR",
            "MISSING_OUTPUT", "EXECUTION_ERROR")
OUTCOMES = (*SUCCESS, *FAILURES)
OUTPUT_FILES = ("comparisons.jsonl", "decisions.jsonl", "summary.json")
MANIFEST = "integration_manifest.json"


class InvalidVector(ValueError):
    """An invalid selected vector was returned, not an abstention."""


def require(condition, message):
    if not condition:
        raise ValueError(message)


def _unique(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs), "Duplicate JSON field")
    return result


def _load(path):
    def invalid(value):
        raise ValueError(f"Nonfinite JSON constant: {value}")
    return json.loads(Path(path).read_bytes(), object_pairs_hook=_unique, parse_constant=invalid)


def _safe_public(public_dir):
    public = Path(public_dir).resolve()
    for name in baseline.PUBLIC_FILES:
        p = (public / name).resolve()
        require(p.is_relative_to(public) and p.is_file(), f"Missing or unsafe public artifact: {name}")
    return public


def _vector(context, vector, status):
    if status in ("VALIDATED", "PROVISIONAL"):
        if (type(vector) is not dict or set(vector) != set(context.candidates)
                or any(type(v) is not int or v < 0 for v in vector.values())
                or sum(vector.values()) > context.registered_voters):
            raise InvalidVector("Invalid selected candidate-vote vector")
    elif vector is not None:
        raise InvalidVector("Nonselecting status returned a vector")


def _hybrid(context, certificate):
    """Check the public scope and native/trace agreement, without changing output."""
    require(type(certificate) is dict, "Certificate must be an object")
    expected_scope = {"contest_id": context.contest_id, "station_id": context.station_id,
                      "cutoff_minute": context.cutoff_minute, "snapshot_sha256": fingerprint(context)}
    c = certificate["consensus"]
    trace = certificate["decision_trace"]
    decision = c["decision"]
    require(all(x[k] == v for x in (certificate, c) for k, v in expected_scope.items()),
            "Cross-method snapshot mismatch")
    require(all(decision[k] == expected_scope[k] for k in ("contest_id", "station_id", "cutoff_minute")),
            "Native hybrid decision scope mismatch")
    require(decision["explanation"]["snapshot_sha256"] == expected_scope["snapshot_sha256"]
            and certificate["observation_manifest"]["event_prefix_ids"] == list(context.event_prefix_ids)
            and decision["explanation"]["event_prefix_ids"] == list(context.event_prefix_ids),
            "Hybrid event prefix mismatch")
    require(certificate["certificate_version"] == EXPLANATION_VERSION
            and all(certificate["versions"][k] == v for k, v in PRODUCER_VERSIONS.items())
            and c["model_version"] == CONSENSUS_VERSION
            and all(x["method_id"] == "HCI-DEC" for x in (certificate, c, decision)),
            "Hybrid producer mismatch")
    eligible = [r for r in context.reports if r.eligible_for_consensus]
    complete = sum(len(r.candidate_votes) == len(context.candidates) for r in eligible)
    expected_counts = {"reports": len(context.reports), "eligible_reports": len(eligible),
                       "evidence": len(context.evidence), "disclosed_origin_links": len(context.disclosed_provenance),
                       "event_prefix": len(context.event_prefix_ids)}
    require(certificate["context"] == {"candidate_ids": list(context.candidates),
                "registered_voters": context.registered_voters, "eligible_reports": len(eligible),
                "complete_eligible_reports": complete}, "Hybrid context mismatch")
    pairs = sorted([sorted((r.report_a, r.report_b)) for r in context.disclosed_provenance])
    expected_manifest = {"event_prefix_ids": list(context.event_prefix_ids),
                         "report_sha256": {r.report_id: digest(asdict(r)) for r in context.reports},
                         "evidence_sha256": {e.evidence_id: digest(asdict(e)) for e in context.evidence},
                         "disclosed_origin_pairs": pairs}
    require(certificate["observation_manifest"] == expected_manifest, "Observation manifest mismatch")
    explanation = decision["explanation"]
    require(explanation["report_ids"] == sorted(expected_manifest["report_sha256"])
            and explanation["evidence_ids"] == sorted(expected_manifest["evidence_sha256"])
            and explanation["disclosed_origin_pairs"] == pairs, "Native observation references mismatch")
    documentary, screening = c["documentary_assessment"], c["screening"]
    require(all(x[k] == v for x in (documentary, screening) for k, v in expected_scope.items())
            and all(x["observation_counts"] == expected_counts for x in (c, documentary, screening))
            and documentary["model_version"] == EVIDENCE_RULE_VERSION
            and screening["model_version"] == RISK_VERSION
            and screening["screening_rule"] == ScreeningRule().to_dict()
            and documentary["quality_rule"] == FuzzyQualityRule().to_dict()
            and documentary["provenance_assessment"]["disclosed_pairs"] == pairs
            and c["observed_provenance"] == documentary["provenance_assessment"],
            "Nested assessment scope or provenance mismatch")
    require(screening["report_manipulation_probabilities"] is None
            and screening["vector_authenticity_probabilities"] is None
            and screening["calibration_status"] == "NOT_PERFORMED"
            and screening["probabilistic_risk_inference_status"] == "NOT_EXECUTED"
            and all(r["risk_estimate"]["kind"] == "UNCALIBRATED_SCORE" and r["risk_estimate"]["calibration_id"] is None
                    for r in screening["reports"]), "Unqualified screening probabilities")
    require(sorted(r["report_id"] for r in screening["reports"]) == sorted(expected_manifest["report_sha256"]),
            "Screening report inventory mismatch")
    require(certificate["consensus_sha256"] == digest(c)
            and certificate["certificate_sha256"] == digest({k: v for k, v in certificate.items() if k != "certificate_sha256"}),
            "Hybrid certificate digest mismatch")
    status = decision["status"]
    require(status in ("PROVISIONAL", "ABSTAIN", "REVIEW", "VALIDATED") and decision["reason"], "Unknown hybrid status")
    _vector(context, decision["candidate_votes"], status)
    require(c["decision_status"] == trace["status"] == status
            and trace["reason"] == decision["reason"] and trace["candidate_votes"] == decision["candidate_votes"],
            "Native hybrid decision and trace differ")
    require(c["decision_rule"] == asdict(ConsensusPolicy())
            and c["mandatory_review"] == (status == "REVIEW")
            and status != "VALIDATED" and c["probabilistic_hypothesis_inference_status"] == "UNAVAILABLE"
            and c["probabilistic_risk_inference_status"] == "NOT_EXECUTED"
            and c["calibration_status"] == "NOT_PERFORMED"
            and c["outside_hypothesis"] == {"hypothesis_id": "OUTSIDE", "probability_defined": False}
            and all(c[k] is None for k in ("acceptance_set", "conditional_models", "model_family_version",
                                          "report_manipulation_probabilities", "vector_authenticity_probabilities"))
            and all(h[k] is None for h in c["hypotheses"] for k in ("accepted", "posterior_bound", "robust_margin")),
            "Default integration must preserve the protected nonprobabilistic operator")
    for h in c["hypotheses"]:
        _vector(context, h["candidate_votes"], "PROVISIONAL")
        require(any(dict(r.candidate_votes) == h["candidate_votes"] for r in eligible),
                "Hypothesis not observed in an eligible report")
    require(trace == _decision_trace(c, len(eligible), complete), "Reconstructed decision trace differs")
    if status == "PROVISIONAL":
        require(any(dict(r.candidate_votes) == decision["candidate_votes"] and r.eligible_for_consensus
                    for r in context.reports), "Provisional vector not observed in an eligible report")
    return decision


def _failure(method, outcome, kind):
    # Do not serialize arbitrary exception messages, paths, or hidden data.
    return {"method_id": method, "method_version": METHOD_VERSIONS[method],
            "execution_status": outcome, "decision_status": None, "reason": None,
            "candidate_votes": None, "automatic_validation": None,
            "native_decision": None, "explanation_certificate": None, "failure_kind": kind}


def _invoke(context, method, call):
    try:
        result = call()
    except TimeoutError:
        return _failure(method, "TIMEOUT", "METHOD_REPORTED_TIMEOUT")
    except ArithmeticError:
        return _failure(method, "NUMERICAL_ERROR", "METHOD_ARITHMETIC_EXCEPTION")
    except Exception:
        return _failure(method, "EXECUTION_ERROR", "METHOD_EXCEPTION")
    if result is None:
        return _failure(method, "MISSING_OUTPUT", "METHOD_RETURNED_NONE")
    try:
        if method == "HCI-DEC":
            native = _hybrid(context, result)
            vector = native["candidate_votes"]
            certificate = result
        else:
            native = baseline.validate_baseline_decision(context, method, result)
            vector = native["selected_candidate_votes"]
            certificate = None
        status = native["status"]
        require(type(native["reason"]) is str and bool(native["reason"]), "Invalid native reason")
        _vector(context, vector, status)
        row = {"method_id": method, "method_version": METHOD_VERSIONS[method],
               "execution_status": "VALID_DECISION" if status in ("VALIDATED", "PROVISIONAL") else "INTENTIONAL_WITHHOLDING",
               "decision_status": status, "reason": native["reason"], "candidate_votes": vector,
               "automatic_validation": status == "VALIDATED", "native_decision": native,
               "explanation_certificate": certificate, "failure_kind": None}
        return json.loads(canonical_bytes(row))
    except (InvalidVector, baseline.InvalidBaselineVector):
        return _failure(method, "INVALID_VECTOR", "SELECTED_VECTOR_CONTRACT_VIOLATION")
    except Exception:
        return _failure(method, "INVALID_OUTPUT", "NATIVE_OUTPUT_CONTRACT_VIOLATION")


def _comparison(decisions):
    validated = [d for d in decisions if d["automatic_validation"] is True]
    withheld = [d for d in decisions if d["automatic_validation"] is False]
    failed = [d for d in decisions if d["execution_status"] in FAILURES]
    distinct = len({canonical_bytes(d["candidate_votes"]) for d in validated})
    if failed:
        category = "INCOMPLETE_EXECUTION"
    elif distinct > 1:
        category = "CONFLICTING_VALIDATIONS"
    elif not validated:
        category = "NO_AUTOMATIC_VALIDATION"
    elif not withheld:
        category = "ALL_VALIDATED_SAME_VECTOR"
    else:
        category = "MIXED_VALIDATED_WITHHELD"
    return {"class": category, "validated_method_ids": [d["method_id"] for d in validated],
            "withheld_method_ids": [d["method_id"] for d in withheld],
            "failed_method_ids": [d["method_id"] for d in failed],
            "distinct_validated_vectors": distinct,
            "native_statuses": {d["method_id"]: d["decision_status"] for d in decisions}}


def compare_methods(context: ConsensusContext) -> dict[str, Any]:
    """Exactly five invocations with the same immutable public context.

    Input errors fail closed, while exceptions from individual methods are
    retained as diagnostic outcomes. No hard wall-clock timeout is enforced.
    """
    state = build_hybrid_input(context, model_version=CONSENSUS_VERSION)
    require(tuple(name for name, _ in baseline.METHODS) == METHOD_IDS[:-1], "Unexpected baseline registry")
    decisions = [_invoke(context, name, lambda call=call: call(context)) for name, call in baseline.METHODS]
    decisions.append(_invoke(context, "HCI-DEC", lambda: explain_hybrid_snapshot(state)))
    require(fingerprint(context) == state.snapshot_sha256, "Public context mutated during execution")
    comparison = _comparison(decisions)
    return {"integration_version": VERSION, "scope": SCOPE,
            "result": "FAIL" if comparison["failed_method_ids"] else "PASS",
            "contest_id": context.contest_id, "station_id": context.station_id,
            "cutoff_minute": context.cutoff_minute, "snapshot_sha256": state.snapshot_sha256,
            "event_prefix_ids": list(context.event_prefix_ids), "method_versions": METHOD_VERSIONS.copy(),
            "comparison": comparison, "decisions": decisions}


def compare_public_snapshot(public_dir, station_id, cutoff_minute):
    require(type(cutoff_minute) is int and cutoff_minute >= 0, "Invalid cutoff")
    return compare_methods(load_public_context(_safe_public(public_dir), station_id, cutoff_minute))


def _source(root):
    require((root / "plan_manifest.json").resolve().is_relative_to(root.resolve()), "Unsafe plan index")
    index, worlds = baseline._plan_index(root)
    return baseline._source_manifest(root, index, worlds)


def _compute(root, source, times, out):
    counts = {m: {"native_statuses": {s: 0 for s in NATIVE_STATUSES},
                  "execution_statuses": {s: 0 for s in OUTCOMES}, "reason_counts": Counter()}
              for m in METHOD_IDS}
    classes = Counter()
    worlds = stations = snapshots = 0
    with (out / "comparisons.jsonl").open("wb") as groups, (out / "decisions.jsonl").open("wb") as decisions:
        for world in source["worlds"]:
            worlds += 1
            public = baseline._public_world(root, world["relative_path"])
            identity = {k: world[k] for k in ("regime_id", "phase_id", "replicate", "relative_path")}
            ids = baseline._station_ids(public)
            stations += len(ids)
            for station in ids:
                for minute in times:
                    group = compare_public_snapshot(public, station, minute)
                    rows = group.pop("decisions")
                    snapshots += 1
                    classes[group["comparison"]["class"]] += 1
                    common = {k: group[k] for k in ("integration_version", "scope", "contest_id", "station_id", "cutoff_minute", "snapshot_sha256", "event_prefix_ids")}
                    groups.write(canonical_bytes({"world": identity, **group}))
                    for row in rows:
                        decisions.write(canonical_bytes({"world": identity, **common, **row}))
                        n = counts[row["method_id"]]
                        n["execution_statuses"][row["execution_status"]] += 1
                        if row["decision_status"] is not None:
                            n["native_statuses"][row["decision_status"]] += 1
                            n["reason_counts"][row["reason"]] += 1
    failures = 0
    for n in counts.values():
        n["reason_counts"] = dict(sorted(n["reason_counts"].items()))
        n["attempted"] = snapshots
        n["failed"] = sum(n["execution_statuses"][s] for s in FAILURES)
        n["validated"] = n["native_statuses"]["VALIDATED"]
        n["withheld"] = snapshots - n["failed"] - n["validated"]
        # No truth-based quantities. Denominator includes method failures.
        n["validation_fraction_all_attempts"] = n["validated"] / snapshots
        failures += n["failed"]
    summary = {"integration_version": VERSION, "scope": SCOPE, "result": "FAIL" if failures else "PASS",
               "worlds": worlds, "stations": stations, "snapshots": snapshots,
               "decision_records": snapshots * len(METHOD_IDS), "failed_method_executions": failures,
               "by_method": counts, "comparison_classes": dict(sorted(classes.items())),
               "conditional_validation_risk": None, "wrong_validation_incidence": None,
               "replication_note": "World-level generation units; station/cutoff records are not independent replications."}
    (out / "summary.json").write_bytes(canonical_bytes(summary))
    return summary


def _manifest(root, source, times, folder, summary):
    require(source == _source(root), "Public sources changed during integration")
    return {"integration_version": VERSION, "scope": SCOPE, "result": summary["result"],
            "source": source, "cutoffs": list(times), "method_versions": METHOD_VERSIONS.copy(),
            "producer_versions": PRODUCER_VERSIONS.copy(), "decision_policy": asdict(ConsensusPolicy()),
            "output_sha256": {name: baseline._sha_file(folder / name) for name in OUTPUT_FILES}}


def run_integration(plan_dir, out_dir, cutoffs):
    root = Path(plan_dir).resolve()
    target = Path(out_dir).resolve()
    times = baseline._cutoffs(cutoffs)
    require(not target.is_relative_to(root), "Output must be outside the input plan directory")
    if target.exists():
        raise FileExistsError(f"Output directory must not exist: {target}")
    source = _source(root)
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".hybrid-integration-", dir=target.parent) as temp:
        staging = Path(temp) / "run"
        staging.mkdir()
        summary = _compute(root, source, times, staging)
        manifest = _manifest(root, source, times, staging, summary)
        (staging / MANIFEST).write_bytes(canonical_bytes(manifest))
        if target.exists():
            raise FileExistsError(f"Output directory must not exist: {target}")
        staging.rename(target)
    return {**summary, "manifest_sha256": digest(manifest), "files": sorted([MANIFEST, *OUTPUT_FILES])}


def verify_integration(plan_dir, run_dir, *, expected_manifest=None):
    root, folder = Path(plan_dir).resolve(), Path(run_dir).resolve()
    require({p.name for p in folder.iterdir()} == {MANIFEST, *OUTPUT_FILES}, "Unexpected integration output inventory")
    require(all((folder / name).is_file() and not (folder / name).is_symlink()
                for name in (MANIFEST, *OUTPUT_FILES)), "Unsafe integration output file")
    manifest = _load(folder / MANIFEST)
    require(type(manifest) is dict and (folder / MANIFEST).read_bytes() == canonical_bytes(manifest), "Noncanonical manifest")
    require(expected_manifest is None or digest(manifest) == expected_manifest, "External integration manifest mismatch")
    times = baseline._cutoffs(manifest["cutoffs"])
    require(list(times) == manifest["cutoffs"], "Cutoff ordering mismatch")
    source = _source(root)
    require(manifest["source"] == source, "Frozen public sources differ")
    require(set(manifest["output_sha256"]) == set(OUTPUT_FILES), "Unexpected output hash inventory")
    require(all(baseline._sha_file(folder / name) == manifest["output_sha256"][name] for name in OUTPUT_FILES),
            "Integration output hash mismatch")
    with tempfile.TemporaryDirectory(prefix=".hybrid-integration-check-") as temp:
        staging = Path(temp)
        summary = _compute(root, source, times, staging)
        expected = _manifest(root, source, times, staging, summary)
        require(expected == manifest, "Integration manifest differs from deterministic public replay")
        # Compare actual bytes in bounded chunks, not merely the claimed hashes.
        for name in OUTPUT_FILES:
            with (folder / name).open("rb") as a, (staging / name).open("rb") as b:
                while True:
                    x, y = a.read(1048576), b.read(1048576)
                    require(x == y, "Integration output differs from deterministic public replay")
                    if not x:
                        break
    return {**summary, "manifest_sha256": digest(manifest), "external_manifest_checked": expected_manifest is not None,
            "verification_status": "PUBLIC_REPLAY_MATCH" if summary["result"] == "PASS" else "PUBLIC_REPLAY_MATCH_WITH_FAILURES"}


def verify_integration_adaptation(plan_path, run_dir, *, expected_head=None):
    """Verify authorized-feedback replay, then cross-check all fixed certificates.

    Labels never enter compare_methods. No adaptive consensus is claimed.
    """
    replay = verify_adaptation(plan_path, run_dir, expected_head=expected_head)
    plan, _, worlds, _ = load_plan(plan_path)
    require(digest(plan) == replay["plan_sha256"], "Adaptation plan changed")
    folder = Path(run_dir)
    previous = None
    approved = ParameterState().to_dict()
    checked_reports = failed = 0
    classes = Counter()
    for i, step in enumerate(plan["steps"], 1):
        records = [_load(folder / f"{j:08d}.json") for j in (2*i-1, 2*i)]
        for j, record, kind in zip((2*i-1, 2*i), records, ("PREDICTION", "UPDATE")):
            require(record["sequence"] == j and record["record_type"] == kind and record["previous_record_sha256"] == previous
                    and record["plan_sha256"] == replay["plan_sha256"]
                    and record["record_sha256"] == digest({k: v for k, v in record.items() if k != "record_sha256"}),
                    "Adaptation record changed after replay")
            previous = record["record_sha256"]
        prediction, update = (r["payload"] for r in records)
        partition, public = worlds[step["world_id"]]
        require(prediction["tick"] == update["tick"] == step["tick"]
                and prediction["world_id"] == update["world_id"] == step["world_id"]
                and prediction["partition"] == partition
                and prediction["parameter_state"] == update["previous_state"] == approved,
                "Adaptive state or schedule discontinuity")
        require(update["prediction_payload_sha256"] == digest(prediction), "Prediction/update linkage mismatch")
        group = compare_public_snapshot(public, step["station_id"], step["cutoff_minute"])
        classes[group["comparison"]["class"]] += 1
        failed += len(group["comparison"]["failed_method_ids"])
        cert = group["decisions"][-1]["explanation_certificate"]
        require(cert is not None and cert == prediction["fixed_consensus_certificate"], "Fixed consensus cross-replay mismatch")
        fixed = {r["report_id"]: r["risk_estimate"]["value"] for r in cert["consensus"]["screening"]["reports"]}
        rows = prediction["report_predictions"]
        require(len(rows) == len(fixed) and {r["report_id"] for r in rows} == set(fixed), "Fixed screening report inventory mismatch")
        for row in rows:
            require(row["fixed_score"] == fixed[row["report_id"]]
                    and row["fixed_alert_threshold"] == AdaptiveParameters().alert_threshold
                    and row["fixed_alert"] == (row["fixed_score"] >= row["fixed_alert_threshold"])
                    and row["parameter_state_sha256"] == approved["state_sha256"]
                    and row["manipulation_probability"] is None, "Fixed screening or adaptive state mismatch")
            checked_reports += 1
        approved = update["approved_state"]
    require(previous == replay["head_sha256"] and approved == replay["final_parameter_state"], "Final adaptation head or state mismatch")
    return {"integration_version": VERSION, "scope": "AUTHORIZED_FEEDBACK_CROSS_REPLAY_NOT_H1_H5_EVALUATION",
            "result": "FAIL" if failed else "PASS",
            "verification_status": "AUTHORIZED_FEEDBACK_CROSS_REPLAY_MATCH" if not failed else "AUTHORIZED_FEEDBACK_CROSS_REPLAY_MATCH_WITH_FAILURES",
            "verified_predictions": len(plan["steps"]), "matched_fixed_certificates": len(plan["steps"]),
            "checked_report_predictions": checked_reports, "failed_method_executions": failed,
            "comparison_classes": dict(sorted(classes.items())), "adaptation_replay": replay}
