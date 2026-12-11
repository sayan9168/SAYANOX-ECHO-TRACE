import pytest

from echotrace.experiments import run_synthetic_deficit_sweep


def test_synthetic_sweep_is_seeded_and_reports_known_dropout_comparison():
    args = dict(dropout_rates=[0.0, 0.5, 1.0], runs=20, seed=17, baseline_events_per_window=8, target_events=8)
    first = run_synthetic_deficit_sweep(**args)
    assert first == run_synthetic_deficit_sweep(**args)
    points = first["points"]
    assert points[0]["mean_true_dropped_events"] == 0
    assert points[0]["mean_estimated_shortfall"] == 0
    assert points[-1]["mean_true_dropped_events"] == 8
    assert points[-1]["mean_estimated_shortfall"] == 8
    assert all(point["mean_absolute_error"] == 0 for point in points)
    assert first["evidence_class"] == "simulated"
    assert "not external validation" in first["warning"]


def test_synthetic_workload_shift_can_expose_false_shortfall_and_mask_dropout():
    reduced = run_synthetic_deficit_sweep(
        dropout_rates=[0.0], runs=1, seed=1,
        baseline_events_per_window=10, target_events=10, workload_multiplier=0.5,
    )["points"][0]
    assert reduced["mean_true_dropped_events"] == 0
    assert reduced["mean_estimated_shortfall"] == 5
    assert reduced["mean_absolute_error"] == 5

    increased = run_synthetic_deficit_sweep(
        dropout_rates=[1.0], runs=1, seed=1,
        baseline_events_per_window=10, target_events=10, workload_multiplier=2.0,
    )["points"][0]
    assert increased["mean_true_dropped_events"] == 20
    assert increased["mean_estimated_shortfall"] == 10
    assert increased["mean_signed_error"] == -10


def test_synthetic_sweep_validates_inputs_and_computation_budget():
    with pytest.raises(ValueError, match="unique"):
        run_synthetic_deficit_sweep(dropout_rates=[0.2, 0.2])
    with pytest.raises(ValueError, match="between 1 and 21"):
        run_synthetic_deficit_sweep(dropout_rates=[])
    with pytest.raises(ValueError, match="workload_multiplier"):
        run_synthetic_deficit_sweep(dropout_rates=[0.1], workload_multiplier=float("nan"))
    with pytest.raises(ValueError, match="budget"):
        run_synthetic_deficit_sweep(
            dropout_rates=[0.1], runs=2000,
            baseline_events_per_window=10000, target_events=10000,
        )
