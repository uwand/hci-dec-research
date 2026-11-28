"""Observable-input contracts and baseline consensus rules.

Consensus algorithms accept only validated, immutable public snapshots.
"""

from .contracts import (
    ConsensusContext, ConsensusDecision, ReportObservation,
    build_consensus_context,
)
from .b0 import decide_b0

__all__ = ["ConsensusContext", "ConsensusDecision", "ReportObservation",
           "build_consensus_context", "decide_b0"]
