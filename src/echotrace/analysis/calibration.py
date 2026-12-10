"""Evaluation metrics for user-supplied binary probability predictions.

This module evaluates predictions against supplied labels. It does not train,
fit, or calibrate a predictor and makes no claim that ECHO-TRACE produces
threat probabilities.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Any, Iterable, Sequence

_LOG_EPSILON = 1e-15


@dataclass(frozen=True, slots=True)
class ReliabilityBin:
    """Equal-width probability bin for a reliability table."""

    index: int
    lower_bound: float
    upper_bound: float
    upper_inclusive: bool
    sample_count: int
    mean_probability: float | None
    observed_positive_fraction: float | None
    absolute_calibration_gap: float | None

    def to_dict(self) -> dict[str, int | float | bool | None]:
        return {
            "index": self.index,
            "lower_bound": self.lower_bound,
            "upper_bound": self.upper_bound,
            "upper_inclusive": self.upper_inclusive,
            "sample_count": self.sample_count,
            "mean_probability": self.mean_probability,
            "observed_positive_fraction": self.observed_positive_fraction,
            "absolute_calibration_gap": self.absolute_calibration_gap,
        }


@dataclass(frozen=True, slots=True)
class CalibrationMetrics:
    """Proper scores and binned calibration summaries for supplied labels."""

    sample_count: int
    positive_count: int
    negative_count: int
    brier_score: float
    log_loss: float
    expected_calibration_error: float
    maximum_calibration_error: float
    bins: tuple[ReliabilityBin, ...]

    def to_dict(self) -> dict[str, Any]:
        warnings = []
        if self.positive_count == 0 or self.negative_count == 0:
            warnings.append("Only one observed label class is present; calibration conclusions are limited.")
        return {
            "sample_count": self.sample_count,
            "positive_count": self.positive_count,
            "negative_count": self.negative_count,
            "brier_score": self.brier_score,
            "log_loss": self.log_loss,
            "log_loss_probability_clipping_epsilon": _LOG_EPSILON,
            "expected_calibration_error": self.expected_calibration_error,
            "maximum_calibration_error": self.maximum_calibration_error,
            "reliability_bin_count": len(self.bins),
            "reliability_bin_method": "equal-width; [lower, upper), with 1 included in the final bin",
            "reliability_bins": [item.to_dict() for item in self.bins],
            "metric_definitions": {
                "brier_score": "mean squared difference between probability and binary label",
                "log_loss": "mean binary cross-entropy after clipping probabilities away from 0 and 1",
                "expected_calibration_error": (
                    "sample-weighted mean absolute gap between mean probability and observed positive "
                    "fraction across non-empty bins"
                ),
                "maximum_calibration_error": (
                    "largest absolute gap between mean probability and observed positive fraction "
                    "across non-empty bins"
                ),
            },
            "warnings": warnings,
            "limitations": [
                (
                    "Metrics evaluate only the supplied predictions and labels; no predictor was fitted, "
                    "transformed, or calibrated."
                ),
                (
                    "Reliability-bin errors depend on the bin count and the finite labeled sample; "
                    "empty-bin statistics are null."
                ),
                "These metrics do not establish threat-detection quality or generalization to another dataset.",
            ],
            "interpretation": (
                "Descriptive evaluation of supplied binary predictions and labels only; no predictor "
                "was fitted, transformed, or calibrated."
            ),
        }


def evaluate_binary_calibration(
    observations: Iterable[Sequence[float | int]],
    *,
    bin_count: int = 10,
) -> CalibrationMetrics:
    """Compute Brier score, clipped log loss, ECE/MCE, and reliability bins.

    ``observations`` contains ``(probability, label)`` pairs where label is
    binary. Equal-width bins use ``[lower, upper)``; the final bin includes 1.
    Log loss clips probabilities to ``[1e-15, 1-1e-15]`` so extreme inputs
    yield finite, reproducible metrics.
    """
    if isinstance(bin_count, bool) or not isinstance(bin_count, int) or not 1 <= bin_count <= 100:
        raise ValueError("bin_count must be an integer from 1 to 100")

    counts = [0] * bin_count
    probability_sums = [0.0] * bin_count
    positive_sums = [0] * bin_count
    brier_sum = 0.0
    log_loss_sum = 0.0
    total = positives = 0

    for row_number, observation in enumerate(observations, 1):
        if not isinstance(observation, Sequence) or isinstance(observation, (str, bytes)) or len(observation) != 2:
            raise ValueError(f"observation {row_number} must be a (probability, label) pair")
        probability, label = observation
        if isinstance(probability, bool) or not isinstance(probability, (int, float)):
            raise ValueError(f"observation {row_number} probability must be numeric")
        try:
            probability = float(probability)
        except (OverflowError, ValueError) as exc:
            raise ValueError(f"observation {row_number} probability must be finite and between 0 and 1") from exc
        if not math.isfinite(probability) or not 0.0 <= probability <= 1.0:
            raise ValueError(f"observation {row_number} probability must be finite and between 0 and 1")
        if isinstance(label, bool):
            label = int(label)
        if not isinstance(label, int) or label not in (0, 1):
            raise ValueError(f"observation {row_number} label must be 0 or 1")

        index = min(int(probability * bin_count), bin_count - 1)
        counts[index] += 1
        probability_sums[index] += probability
        positive_sums[index] += label
        brier_sum += (probability - label) ** 2
        clipped = min(max(probability, _LOG_EPSILON), 1.0 - _LOG_EPSILON)
        log_loss_sum += -(label * math.log(clipped) + (1 - label) * math.log(1.0 - clipped))
        total += 1
        positives += label

    if total == 0:
        raise ValueError("at least one labeled prediction is required")

    reliability_bins: list[ReliabilityBin] = []
    ece = 0.0
    mce = 0.0
    for index, count in enumerate(counts):
        lower = index / bin_count
        upper = (index + 1) / bin_count
        if count == 0:
            reliability_bins.append(
                ReliabilityBin(index, lower, upper, index == bin_count - 1, 0, None, None, None)
            )
            continue
        mean_probability = probability_sums[index] / count
        observed_fraction = positive_sums[index] / count
        gap = abs(mean_probability - observed_fraction)
        ece += count / total * gap
        mce = max(mce, gap)
        reliability_bins.append(
            ReliabilityBin(
                index=index,
                lower_bound=lower,
                upper_bound=upper,
                upper_inclusive=index == bin_count - 1,
                sample_count=count,
                mean_probability=mean_probability,
                observed_positive_fraction=observed_fraction,
                absolute_calibration_gap=gap,
            )
        )

    return CalibrationMetrics(
        sample_count=total,
        positive_count=positives,
        negative_count=total - positives,
        brier_score=brier_sum / total,
        log_loss=log_loss_sum / total,
        expected_calibration_error=ece,
        maximum_calibration_error=mce,
        bins=tuple(reliability_bins),
    )
