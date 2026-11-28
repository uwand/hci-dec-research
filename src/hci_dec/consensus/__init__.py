"""Observable-input contracts and baseline consensus rules.

Consensus algorithms accept only validated, immutable public snapshots.
"""

from .contracts import (
    ConsensusContext, ConsensusDecision, CandidateThresholdResult, ReportObservation,
    build_consensus_context,
)
from .b0 import decide_b0
from .b1 import decide_b1
from .b2 import decide_b2
from .b3 import decide_b3
from .integration import run_baselines, run_baseline_batch, verify_baseline_batch

__all__ = ["ConsensusContext", "ConsensusDecision", "CandidateThresholdResult", "ReportObservation",
           "build_consensus_context", "decide_b0", "decide_b1", "decide_b2", "decide_b3",
           "run_baselines", "run_baseline_batch", "verify_baseline_batch"]
