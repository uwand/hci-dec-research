"""Synthetic truth generator; these objects must be kept outside method inputs."""

from dataclasses import asdict

import numpy as np

from .config import ScenarioConfig
from .models import TruthRecord


def make_truth(config: ScenarioConfig, rng: np.random.Generator) -> tuple[list[TruthRecord], list[dict]]:
    st = config.raw["stations"]
    rcount = st["regions"]
    k = len(config.candidates)
    region_support = [rng.dirichlet(np.full(k, 2.5)) for _ in range(rcount)]
    truth: list[TruthRecord] = []
    visible_stations: list[dict] = []
    for i in range(st["count"]):
        region_no = i % rcount
        index_in_region = i // rcount
        region_id = f"REG-{region_no + 1:02d}"
        department_id = f"{region_id}-DEP-{index_in_region // 8 + 1:02d}"
        constituency_id = f"{department_id}-CON-{index_in_region // 4 + 1:02d}"
        center_id = f"{constituency_id}-CEN-{index_in_region // 2 + 1:02d}"
        station_id = f"ST-{i + 1:04d}"
        reg_min, reg_max = st["registered_voters_range"]
        registered = int(rng.integers(reg_min, reg_max + 1))
        turnout = float(rng.uniform(*st["turnout_rate_range"]))
        invalid_fraction = float(rng.uniform(*st["invalid_rate_range"]))
        cast = int(rng.binomial(registered, turnout))
        invalid = int(rng.binomial(cast, invalid_fraction))
        valid = cast - invalid
        station_support = rng.dirichlet(region_support[region_no] * 35.0)
        votes = tuple(int(x) for x in rng.multinomial(valid, station_support))
        record = TruthRecord(
            station_id=station_id,
            contest_id=config.raw["contest"]["contest_id"],
            region_id=region_id, department_id=department_id,
            constituency_id=constituency_id, polling_center_id=center_id,
            registered_voters=registered, ballots_cast=cast,
            invalid_ballots=invalid, valid_votes=valid,
            candidate_votes=votes,
        )
        record.assert_feasible()
        truth.append(record)
        visible_stations.append({
            "station_id": station_id, "contest_id": record.contest_id,
            "region_id": region_id, "department_id": department_id,
            "constituency_id": constituency_id, "polling_center_id": center_id,
            "registered_voters": registered,
        })
    return truth, visible_stations


def serialize_truth(truth: list[TruthRecord], candidates: tuple[str, ...]) -> list[dict]:
    rows = []
    for rec in truth:
        data = asdict(rec)
        data["candidate_votes"] = dict(zip(candidates, rec.candidate_votes))
        rows.append(data)
    return rows
