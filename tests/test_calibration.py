import math

import pytest

from echotrace.analysis import evaluate_binary_calibration


def test_calibration_metrics_and_reliability_bins_are_computed():
    metrics = evaluate_binary_calibration(
        [(0.1, 0), (0.2, 0), (0.8, 1), (0.7, 1)],
        bin_count=2,
    )

    assert metrics.sample_count == 4
    assert metrics.positive_count == 2
    assert metrics.negative_count == 2
    assert metrics.brier_score == pytest.approx(0.045)
    assert metrics.log_loss == pytest.approx(
        (-math.log(0.9) - math.log(0.8) - math.log(0.8) - math.log(0.7)) / 4
    )
    assert metrics.expected_calibration_error == pytest.approx(0.2)
    assert metrics.maximum_calibration_error == pytest.approx(0.25)
    assert metrics.bins[0].sample_count == 2
    assert metrics.bins[0].mean_probability == pytest.approx(0.15)
    assert metrics.bins[0].observed_positive_fraction == 0.0
    assert metrics.bins[1].upper_inclusive


def test_extreme_probabilities_produce_finite_log_loss():
    metrics = evaluate_binary_calibration([(0.0, 1), (1.0, 0)], bin_count=2)
    assert math.isfinite(metrics.log_loss)
    assert metrics.brier_score == 1.0
    assert metrics.to_dict()["log_loss_probability_clipping_epsilon"] == 1e-15


def test_empty_reliability_bins_have_null_statistics():
    metrics = evaluate_binary_calibration([(0.0, 0), (1.0, 1)], bin_count=4)
    assert metrics.bins[1].sample_count == 0
    assert metrics.bins[1].mean_probability is None
    assert metrics.bins[1].observed_positive_fraction is None
    assert metrics.bins[1].absolute_calibration_gap is None


def test_single_label_class_is_reported_as_a_limit():
    report = evaluate_binary_calibration([(0.2, 0), (0.4, 0)]).to_dict()
    assert report["warnings"]
    assert "Only one observed label class" in report["warnings"][0]
    assert "no predictor was fitted" in report["interpretation"]


@pytest.mark.parametrize(
    "observations, kwargs, message",
    [
        ([], {}, "at least one"),
        ([(float("nan"), 0)], {}, "finite and between"),
        ([(1.1, 0)], {}, "finite and between"),
        ([(10**400, 1)], {}, "finite and between"),
        ([(0.5, 2)], {}, "label must be 0 or 1"),
        ([(True, 1)], {}, "probability must be numeric"),
        ([(0.5, 1)], {"bin_count": 0}, "bin_count must"),
    ],
)
def test_invalid_calibration_inputs_are_rejected(observations, kwargs, message):
    with pytest.raises(ValueError, match=message):
        evaluate_binary_calibration(observations, **kwargs)
