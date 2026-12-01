"""Chapter 8 guarded report-level adaptation, without calibrated probabilities.

The fixed Chapter 7 operator and its certificate are intentionally untouched.
Only the additional alert predictor is adapted, using first-visible public
features and explicitly released TRAIN/DEVELOPMENT feedback. Evaluation
feedback cannot enter the session. No restricted-store reader is imported.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from itertools import product
from math import isfinite, log, sqrt

from .contracts import HybridInput, ReleasedTrainingLabel
from .audit import _transition
from .explanation import canonical_bytes, digest, explain_hybrid_snapshot
import json

VERSION = "adaptive-screen-0.1"
UPDATE_VERSION = "model-update-0.1"
PARTITIONS = ("TRAIN", "DEVELOPMENT", "EVALUATION")
FAMILIES = ("INTEGRITY", "PATTERNS", "DOCUMENTARY")
TOL = 1e-12


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def finite(value, low, high):
    return type(value) in (int, float) and isfinite(value) and low <= value <= high


def identifier(value):
    return isinstance(value, str) and bool(value.strip())


def strict(value, fields, kind):
    require(type(value) is dict and set(value) == set(fields), f"Unexpected fields in {kind}")
    return value


def normalized(value):
    return json.loads(canonical_bytes(value))


@dataclass(frozen=True)
class AdaptiveParameters:
    """Protected domain: all three detector families retain positive weights."""
    integrity_weight: float = .40
    pattern_weight: float = .35
    documentary_weight: float = .25
    alert_threshold: float = .20

    def __post_init__(self):
        require(all(finite(w, .10, .80) for w in self.weights), "Adaptive weight outside [0.10, 0.80]")
        require(abs(sum(self.weights) - 1) <= TOL, "Adaptive weights must sum to one")
        require(finite(self.alert_threshold, .05, .95), "Adaptive threshold outside [0.05, 0.95]")

    @property
    def weights(self):
        return (self.integrity_weight, self.pattern_weight, self.documentary_weight)

    @property
    def coordinates(self):
        return (*self.weights, self.alert_threshold)


@dataclass(frozen=True)
class AdaptationPolicy:
    """Illustrative, frozen development policy; not a fitted operating point."""
    window_size: int = 20
    alpha: float = .05
    min_per_class: int = 2
    loss_trigger: float = .25
    grid_step: float = .05
    max_coordinate_change: float = .10
    max_candidates: int = 21
    max_sample_evaluations: int = 100000
    minimum_development_improvement: float = .01

    def __post_init__(self):
        require(type(self.window_size) is int and 1 <= self.window_size <= 10000, "Invalid window size")
        require(type(self.min_per_class) is int and 1 <= self.min_per_class <= 100000, "Invalid class count")
        require(type(self.max_candidates) is int and 1 <= self.max_candidates <= 1000, "Invalid search budget")
        require(type(self.max_sample_evaluations) is int and 1 <= self.max_sample_evaluations <= 10000000, "Invalid sample evaluation budget")
        require(finite(self.alpha, 1e-9, .5), "Invalid alpha")
        require(finite(self.loss_trigger, 0, 1), "Invalid loss trigger")
        require(finite(self.grid_step, .001, .25), "Invalid grid step")
        require(finite(self.max_coordinate_change, .001, .25), "Invalid trust region")
        require(finite(self.minimum_development_improvement, 1e-9, 1), "Improvement must be positive")


@dataclass(frozen=True)
class ParameterState:
    revision: int = 0
    parameters: AdaptiveParameters = AdaptiveParameters()

    def __post_init__(self):
        require(type(self.revision) is int and self.revision >= 0, "Invalid revision")
        require(type(self.parameters) is AdaptiveParameters, "Invalid parameters")

    def to_dict(self):
        content = {"producer_version": VERSION, "revision": self.revision,
                   "parameters": asdict(self.parameters)}
        return {**content, "state_sha256": digest(content)}


def score(features: dict, parameters: AdaptiveParameters) -> float:
    """Same available-family normalization as Step 3.3, with scale frozen.

    Scores remain descriptive. No label probability or authenticity posterior
    is returned; the threshold supplies only a binary screening alert.
    """
    strict(features, FAMILIES, "detector families")
    require(features["PATTERNS"] is not None and
            all(v is None or finite(v, 0, 1) for v in features.values()), "Invalid family feature")
    pairs = [(features[k], w) for k, w in zip(FAMILIES, parameters.weights) if features[k] is not None]
    return sum(v * w for v, w in pairs) / sum(w for _, w in pairs)


def drift_statistic(values, window_size, alpha):
    """Equations (8.9)-(8.10), two disjoint bounded-statistic windows.

    Repeated/dependent comparisons have no nominal false-alarm guarantee.
    A positive signal is observable change, not a finding of harmful drift.
    """
    require(type(window_size) is int and window_size > 0 and finite(alpha, 1e-9, .5), "Invalid monitoring policy")
    require(all(finite(x, 0, 1) for x in values), "Invalid bounded statistic")
    if len(values) < 2 * window_size:
        return {"status": "INSUFFICIENT_WINDOWS", "reference_mean": None, "recent_mean": None,
                "absolute_shift": None, "critical_value": None, "signal": None,
                "reference": [], "recent": [], "alpha": alpha,
                "interpretation": "DESCRIPTIVE_ONLY_DEPENDENCE_AND_REPEATED_TESTING_NOT_CONTROLLED"}
    reference, recent = list(values[-2*window_size:-window_size]), list(values[-window_size:])
    a, b = sum(reference) / window_size, sum(recent) / window_size
    bound = 2 * sqrt(log(4 / alpha) / (2 * window_size))
    return {"status": "OBSERVABLE_SHIFT" if abs(a-b) > bound else "NO_SHIFT_SIGNAL",
            "reference_mean": a, "recent_mean": b, "absolute_shift": abs(a-b),
            "critical_value": bound, "signal": abs(a-b) > bound, "reference": reference, "recent": recent,
            "alpha": alpha, "interpretation": "DESCRIPTIVE_ONLY_DEPENDENCE_AND_REPEATED_TESTING_NOT_CONTROLLED"}


def _movement(a, b):
    return round(max(abs(x-y) for x, y in zip(a.coordinates, b.coordinates)), 12)


def candidates(current: AdaptiveParameters, policy: AdaptationPolicy):
    """Finite local search: one pairwise weight transfer and/or threshold step."""
    options = [current]
    transfers = [(None, None)] + [(i, j) for i in range(3) for j in range(3) if i != j]
    for (i, j), d in product(transfers, (-1, 0, 1)):
        w = list(current.weights)
        if i is not None:
            w[i] += policy.grid_step
            w[j] -= policy.grid_step
        try:
            p = AdaptiveParameters(*(round(v, 12) for v in w),
                                   round(current.alert_threshold + d * policy.grid_step, 12))
        except ValueError:
            continue
        if _movement(current, p) <= policy.max_coordinate_change + TOL and p not in options:
            options.append(p)
    return sorted(options, key=lambda p: p.coordinates)


def classification_metrics(samples, parameters):
    """Report-level FNR/FPR and balanced error, not probability calibration."""
    samples = list(samples)
    require(all(type(y) is int and y in (0, 1) for _, y in samples), "Invalid binary label")
    n_pos = sum(y for _, y in samples)
    n_neg = len(samples) - n_pos
    fn = sum(y == 1 and score(x, parameters) < parameters.alert_threshold for x, y in samples)
    fp = sum(y == 0 and score(x, parameters) >= parameters.alert_threshold for x, y in samples)
    fnr = fn / n_pos if n_pos else None
    fpr = fp / n_neg if n_neg else None
    return {"positive_count": n_pos, "negative_count": n_neg, "false_negative_count": fn,
            "false_positive_count": fp, "false_negative_rate": fnr, "false_positive_rate": fpr,
            "balanced_error": (fnr+fpr)/2 if fnr is not None and fpr is not None else None}


def dominates(a, b):
    require(len(a) == len(b) and bool(a) and all(finite(x, 0, 1) for x in (*a, *b)), "Invalid Pareto objectives")
    return all(x <= y for x, y in zip(a, b)) and any(x < y for x, y in zip(a, b))


def search(current, policy, train, development):
    """Task-matched development search (8.18), not the full station objective.

    Candidates must not worsen TRAIN balanced error. Minimize the two separate
    DEVELOPMENT error rates over admissible candidates; select by balanced
    error then minimum L-infinity/L1 movement then lexicographic coordinates. A strict
    development improvement is required, so equal-loss ties retain incumbent.
    """
    train, development = list(train), list(development)
    base_train = classification_metrics(train, current)
    base_dev = classification_metrics(development, current)
    result = {"search_version": "finite-local-pareto-0.1", "objective_names": ["false_negative_rate", "false_positive_rate"],
              "selection_policy": "TRAIN_NONWORSENING_THEN_DEV_PARETO_BALANCED_ERROR_LINF_L1_COORDINATES",
              "train_incumbent": base_train, "development_incumbent": base_dev,
              "candidate_count": 0, "candidate_budget": policy.max_candidates, "candidates": [],
              "candidate_sample_evaluations": 0, "sample_evaluation_budget": policy.max_sample_evaluations,
              "pareto_candidate_ids": [], "proposed_parameters": None, "development_improvement": None,
              "unavailable_objectives": ["probability_calibration", "station_validation_error", "station_coverage",
                                         "independent_explanation_deficiency", "measured_computational_resources"]}
    if min(base_train["positive_count"], base_train["negative_count"],
           base_dev["positive_count"], base_dev["negative_count"]) < policy.min_per_class:
        return {**result, "status": "INSUFFICIENT_DISJOINT_CLASS_COUNTS"}
    options = candidates(current, policy)
    result["candidate_count"] = len(options)
    result["candidate_sample_evaluations"] = len(options) * (len(train) + len(development))
    if len(options) > policy.max_candidates or result["candidate_sample_evaluations"] > policy.max_sample_evaluations:
        return {**result, "status": "SEARCH_BUDGET_EXCEEDED"}
    rows = []
    for i, p in enumerate(options):
        tr, dev = classification_metrics(train, p), classification_metrics(development, p)
        row = {"candidate_id": f"C-{i+1:03d}", "parameters": asdict(p), "movement_linf": _movement(current, p),
               "movement_l1": round(sum(abs(a-b) for a,b in zip(current.coordinates,p.coordinates)),12),
               "train": tr, "development": dev,
               "train_guard_pass": tr["balanced_error"] <= base_train["balanced_error"] + TOL}
        rows.append(row)
    eligible = [r for r in rows if r["train_guard_pass"]]
    def objectives(row):
        return tuple(row["development"][k] for k in result["objective_names"])
    pareto = [r for r in eligible if not any(dominates(objectives(s), objectives(r)) for s in eligible)]
    chosen = min(pareto, key=lambda r: (r["development"]["balanced_error"], r["movement_linf"], r["movement_l1"],
                                       tuple(r["parameters"][k] for k in AdaptiveParameters.__dataclass_fields__)))
    improvement = base_dev["balanced_error"] - chosen["development"]["balanced_error"]
    result.update(candidates=rows, pareto_candidate_ids=[r["candidate_id"] for r in pareto],
                  proposed_parameters=chosen["parameters"], development_improvement=improvement,
                  proposed_candidate_id=chosen["candidate_id"])
    return {**result, "status": "PROPOSAL_QUALIFIED" if improvement + TOL >= policy.minimum_development_improvement
            else "NO_QUALIFIED_IMPROVEMENT"}


class AdaptiveSession:
    """Single-writer predict-before-release state machine on an explicit clock.

    Each report is scored for prequential loss at its first observed snapshot;
    later document arrivals/corrections do not rewrite that prediction. Release
    payloads bind to that exact public report hash. World partitions are declared
    by the experimenter, and checked for consistency, not inferred from truth.
    """
    def __init__(self, worlds: dict[str, str], policy: AdaptationPolicy | None = None):
        require(type(worlds) is dict and bool(worlds) and
                all(identifier(k) and v in PARTITIONS for k, v in worlds.items()), "Invalid world partition map")
        self._worlds = dict(worlds)
        self._policy = policy if policy is not None else AdaptationPolicy()
        require(type(self._policy) is AdaptationPolicy, "Invalid adaptation policy")
        self._state = ParameterState()
        self._approved_states = {0: self._state}
        self._predictions: dict[tuple[str, str], dict] = {}
        self._feedback: dict[tuple[str, str], dict] = {}
        self._release_ids: set[str] = set()
        self._monitor: list[dict] = []
        self._losses: list[dict] = []
        self._last_tick = -1
        self._last_cutoff: dict[tuple[str, str], int] = {}
        self._last_certificate: dict[tuple[str, str], dict] = {}
        self._evaluation_started = False
        self._pending = None

    @property
    def state(self):
        return self._state

    def predict(self, world_id: str, tick: int, state: HybridInput):
        require(self._pending is None, "Previous prediction awaits update decision")
        require(world_id in self._worlds and type(tick) is int and tick > self._last_tick, "Invalid world or global tick")
        require(type(state) is HybridInput, "Prediction requires observable-only HybridInput")
        partition = self._worlds[world_id]
        require(not self._evaluation_started or partition == "EVALUATION", "Development after locked evaluation")
        key = (world_id, state.observable.station_id)
        cutoff = state.observable.cutoff_minute
        require(cutoff > self._last_cutoff.get(key, -1), "Station cutoffs must strictly increase")
        certificate = explain_hybrid_snapshot(state)  # fixed, protected Chapter 7 path
        require(certificate["consensus"]["probabilistic_hypothesis_inference_status"] == "UNAVAILABLE"
                and certificate["decision_trace"]["status"] != "VALIDATED", "Unexpected probabilistic inference")
        prior = self._last_certificate.get(key)
        transition = _transition(None if prior is None else {"certificate": prior}, certificate)
        parameter_state = self._state.to_dict()
        current, first, new_predictions = [], [], {}
        for r in certificate["consensus"]["screening"]["reports"]:
            rid = r["report_id"]
            fields = {f["feature_id"]: f["value"] for f in r["features"]}
            features = {"INTEGRITY": fields["integrity_violation_fraction"],
                        "PATTERNS": r["anomaly_assessment"]["bounded_score"],
                        "DOCUMENTARY": fields["documentary_quality_deficit"]}
            value = score(features, self._state.parameters)
            p = {"world_id": world_id, "partition": partition, "report_id": rid,
                 "station_id": state.observable.station_id, "contest_id": state.observable.contest_id,
                 "tick": tick, "cutoff_minute": cutoff, "snapshot_sha256": state.snapshot_sha256,
                 "report_sha256": certificate["observation_manifest"]["report_sha256"][rid],
                 "parameter_state_sha256": parameter_state["state_sha256"], "family_features": features,
                 "candidate_missing_fraction": fields["candidate_missing_fraction"],
                 "score_kind": "UNCALIBRATED_SCORE", "score": value,
                 "alert_threshold": self._state.parameters.alert_threshold,
                 "alert": value >= self._state.parameters.alert_threshold,
                 "fixed_score": r["risk_estimate"]["value"],
                 "fixed_alert": r["risk_estimate"]["value"] >= AdaptiveParameters().alert_threshold,
                 "fixed_alert_threshold": AdaptiveParameters().alert_threshold,
                 "manipulation_probability": None}
            p["prediction_sha256"] = digest(p)
            current.append(p)
            report_key = (world_id, rid)
            if report_key not in self._predictions:
                new_predictions[report_key] = normalized(p)
                first.append(rid)
            else:
                require(self._predictions[report_key]["station_id"] == p["station_id"], "Report identifier reused across stations")
        self._predictions.update(new_predictions)
        if partition == "TRAIN" and first:
            missing = [p["candidate_missing_fraction"] for p in current if p["report_id"] in first]
            self._monitor.append({"tick": tick, "world_id": world_id, "station_id": key[1],
                                  "snapshot_sha256": state.snapshot_sha256, "new_report_count": len(first),
                                  "mean_candidate_missing_fraction": sum(missing)/len(missing)})
        self._last_certificate[key] = normalized(certificate)
        self._last_tick, self._last_cutoff[key] = tick, cutoff
        self._evaluation_started |= partition == "EVALUATION"
        payload = {"producer_version": VERSION, "tick": tick, "world_id": world_id, "partition": partition,
                   "parameter_state": parameter_state, "fixed_consensus_certificate": certificate,
                   "fixed_consensus_transition": transition,
                   "report_predictions": current, "first_prediction_report_ids": first,
                   "prediction_semantics": "FIRST_VISIBLE_FROZEN_FOR_PREQUENTIAL_LOSS_CURRENT_SNAPSHOT_FOR_ALERTS",
                   "consensus_semantics": "FIXED_CHAPTER_7_OPERATOR_NO_ADAPTIVE_GATE_CHANGES"}
        self._pending = normalized(payload)
        return normalized(payload)

    def update(self, releases: list[dict], *, rollback_revision: int | None = None):
        require(self._pending is not None, "No committed prediction awaiting feedback")
        tick = self._last_tick
        require(type(releases) is list, "Feedback must be a list of explicit releases")
        require(not self._evaluation_started or (not releases and rollback_revision is None), "Evaluation feedback or rollback cannot enter locked adaptation")
        require(rollback_revision is None or (type(rollback_revision) is int and rollback_revision >= 0 and not releases),
                "Rollback must be explicitly requested without simultaneous feedback")
        fresh, seen, ids = [], set(), set()
        # Validate the entire batch before incorporating any of it.
        for r in releases:
            strict(r, ("world_id", "report_id", "partition", "label", "release_minute", "release_id", "report_sha256"), "feedback release")
            world, rid = r["world_id"], r["report_id"]
            require(identifier(world) and identifier(rid) and world in self._worlds and r["partition"] == self._worlds[world],
                    "Feedback world/partition mismatch")
            require(r["partition"] in ("TRAIN", "DEVELOPMENT"), "Evaluation label prohibited")
            label = ReleasedTrainingLabel(rid, r["label"], r["release_minute"], tick, r["partition"], r["release_id"])
            key = (world, rid)
            require(key in self._predictions and key not in self._feedback and key not in seen,
                    "Feedback needs a unique prior frozen prediction")
            require(label.release_id not in self._release_ids and label.release_id not in ids, "Duplicate release ID")
            p = self._predictions[key]
            require(p["tick"] <= label.release_minute == tick, "Release must occur at its scheduled tick after prediction")
            require(r["report_sha256"] == p["report_sha256"], "Feedback does not identify the frozen report revision")
            y = int(label.label == "MANIPULATED")
            item = {**r, "training_cutoff_minute": tick, "prediction_sha256": p["prediction_sha256"],
                    "prediction_tick": p["tick"], "prediction_parameter_state_sha256": p["parameter_state_sha256"],
                    "frozen_alert": p["alert"], "prequential_zero_one_loss": int(p["alert"] != bool(y)),
                    "frozen_fixed_alert": p["fixed_alert"], "fixed_prequential_zero_one_loss": int(p["fixed_alert"] != bool(y))}
            fresh.append(item)
            seen.add(key)
            ids.add(label.release_id)
        fresh.sort(key=lambda r: (r["world_id"], r["report_id"]))
        for r in fresh:
            self._feedback[(r["world_id"], r["report_id"])] = normalized(r)
            self._release_ids.add(r["release_id"])
            self._losses.append(normalized(r))
        train_losses = [r for r in self._losses if r["partition"] == "TRAIN"]
        recent_ticks = sorted({r["release_minute"] for r in train_losses})[-self._policy.window_size:]
        recent_loss = [r["prequential_zero_one_loss"] for r in train_losses if r["release_minute"] in recent_ticks]
        mean_loss = sum(recent_loss)/len(recent_loss) if recent_loss else None
        feature_shift = drift_statistic([m["mean_candidate_missing_fraction"] for m in self._monitor],
                                        self._policy.window_size, self._policy.alpha)
        before = self._state
        samples = {p: [] for p in ("TRAIN", "DEVELOPMENT")}
        for key, label in sorted(self._feedback.items()):
            samples[label["partition"]].append((self._predictions[key]["family_features"], int(label["label"] == "MANIPULATED")))
        # Updating requires new authorized feedback, not an unlabeled feature shift alone.
        loss_signal = mean_loss is not None and mean_loss >= self._policy.loss_trigger
        result = None
        rollback_source = None
        if rollback_revision is not None:
            target = self._approved_states.get(rollback_revision)
            if target is None or target.revision >= before.revision or target.parameters == before.parameters:
                reason = "ROLLBACK_TARGET_NOT_ELIGIBLE"
            elif _movement(before.parameters, target.parameters) > self._policy.max_coordinate_change + TOL:
                reason = "ROLLBACK_TRUST_REGION_EXCEEDED"
            else:
                rollback_source = target.to_dict()
                self._state = ParameterState(before.revision + 1, target.parameters)
                reason = "ROLLED_BACK_TO_PREVIOUS_APPROVED_PARAMETERS"
        elif self._evaluation_started:
            reason = "EVALUATION_CONFIGURATION_LOCKED"
        elif not fresh:
            reason = "NO_NEW_RELEASED_FEEDBACK"
        elif not (feature_shift["signal"] is True or loss_signal):
            reason = "NO_UPDATE_TRIGGER"
        else:
            result = search(before.parameters, self._policy, samples["TRAIN"], samples["DEVELOPMENT"])
            reason = result["status"]
            if reason == "PROPOSAL_QUALIFIED":
                proposal = AdaptiveParameters(**result["proposed_parameters"])
                require(_movement(before.parameters, proposal) <= self._policy.max_coordinate_change + TOL,
                        "Update exceeds trust region")
                self._state = ParameterState(before.revision + 1, proposal)
                reason = "COMMITTED_QUALIFIED_DEVELOPMENT_UPDATE"
        committed = self._state != before
        if committed:
            self._approved_states[self._state.revision] = self._state
        data_refs = [{"world_id": r["world_id"], "report_id": r["report_id"], "partition": r["partition"],
                      "release_id": r["release_id"], "release_sha256": digest(r),
                      "prediction_sha256": r["prediction_sha256"], "release_minute": r["release_minute"]}
                     for _, r in sorted(self._feedback.items())]
        payload = {"update_version": UPDATE_VERSION, "tick": tick, "world_id": self._pending["world_id"],
                   "prediction_payload_sha256": digest(self._pending),
                   "previous_state": before.to_dict(), "approved_state": self._state.to_dict(),
                   "update_status": "ROLLED_BACK" if rollback_source is not None else "COMMITTED" if committed else "RETAINED",
                   "requested_rollback_revision": rollback_revision, "rollback_source_state": rollback_source,
                   "reason": reason, "effective_after_tick": tick if committed else None,
                   "policy": asdict(self._policy), "policy_sha256": digest(asdict(self._policy)),
                   "data_reference_sha256": digest(data_refs), "eligible_feedback_references": data_refs,
                   "released_feedback": fresh, "training_sample_count": len(samples["TRAIN"]),
                   "development_sample_count": len(samples["DEVELOPMENT"]),
                   "paired_released_training_loss": {"count": len(train_losses),
                       "adaptive": (sum(r["prequential_zero_one_loss"] for r in train_losses)/len(train_losses) if train_losses else None),
                       "fixed": (sum(r["fixed_prequential_zero_one_loss"] for r in train_losses)/len(train_losses) if train_losses else None),
                       "scope": "RELEASED_TRAIN_ONLY_NOT_HELD_OUT_PERFORMANCE"},
                   "monitoring": {"feature_statistic": "TRAIN_NEW_REPORT_SNAPSHOT_MEAN_CANDIDATE_MISSINGNESS",
                                  "feature_window_records": self._monitor[-2*self._policy.window_size:],
                                  "feature_shift": feature_shift, "recent_train_release_ticks": recent_ticks,
                                  "recent_train_prequential_loss": recent_loss,
                                  "mean_train_prequential_loss": mean_loss, "loss_triggered": loss_signal,
                                  "feedback_selection_scope": "OPERATOR_RELEASED_NOT_ASSUMED_REPRESENTATIVE"},
                   "search": result,
                   "guards": {"protected_consensus": "UNCHANGED_FIXED_OPERATOR", "probability_semantics": "UNCALIBRATED_ONLY",
                              "feedback_release_and_partition": "PASS", "historical_predictions": "FROZEN",
                              "parameter_domain": "PASS", "trust_region": "PASS",
                              "max_coordinate_change": self._policy.max_coordinate_change,
                              "actual_coordinate_change": _movement(before.parameters, self._state.parameters),
                              "failed_proposal_action": "RETAIN_LAST_APPROVED_STATE",
                              "evaluation_locked": self._evaluation_started},
                   "scope": "REPORT_LEVEL_DEVELOPMENT_ADAPTATION_NOT_H5_EVALUATION"}
        payload = normalized(payload)
        payload["update_sha256"] = digest(payload)
        self._pending = None
        return payload
