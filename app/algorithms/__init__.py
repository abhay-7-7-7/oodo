"""Pure-Python algorithms and data structures for FairQueue (zero DB/web dependencies)."""

from app.algorithms.fairness_metrics import jain_index, percentile
from app.algorithms.fairqueue_scoring import (
    BookingInputs,
    FactorBreakdown,
    FactorDetail,
    FairQueueParams,
    FairQueueWeights,
    OverrideInfo,
    RankedEntry,
    clamp,
    explain_entry,
    normalise_distance,
    normalise_fairness,
    normalise_group,
    normalise_urgency,
    normalise_waiting,
    rank_queue,
    score_booking,
    validate_weights,
)
from app.algorithms.indexed_heap import IndexedMaxHeap, PriorityKey

__all__ = [
    "IndexedMaxHeap",
    "PriorityKey",
    "FairQueueWeights",
    "FairQueueParams",
    "BookingInputs",
    "FactorDetail",
    "FactorBreakdown",
    "OverrideInfo",
    "RankedEntry",
    "clamp",
    "validate_weights",
    "normalise_urgency",
    "normalise_waiting",
    "normalise_fairness",
    "normalise_group",
    "normalise_distance",
    "score_booking",
    "rank_queue",
    "explain_entry",
    "jain_index",
    "percentile",
]
