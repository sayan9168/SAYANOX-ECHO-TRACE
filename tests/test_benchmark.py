import pytest

from echotrace.analysis import benchmark_missingness_sweep


def chain_events():
    return [
        {"subject": "proc:1", "object": "file:/tmp/a"},
        {"subject": "file:/tmp/a", "object": "net:example:443"},
    ]


def test_dropout_sweep_has_monotonic_paired_results_and_reproducible_percentiles():
    first = benchmark_missingness_sweep(
        chain_events(), dropout_rates=[1, 0.5, 0], runs=100, seed=27
    )
    second = benchmark_missingness_sweep(
        chain_events(), dropout_rates=[0, 0.5, 1], runs=100, seed=27
    )

    assert first == second
    points = first.points
    assert [point.dropout_rate for point in points] == [0.0, 0.5, 1.0]
    assert points[0].mean_reachable_pairs == 3.0
    assert points[0].minimum_reachable_pairs == 3
    assert points[2].mean_reachable_pairs == 0.0
    assert points[2].maximum_reachable_pairs == 0
    assert points[0].mean_reachable_pairs >= points[1].mean_reachable_pairs >= points[2].mean_reachable_pairs
    assert points[1].minimum_reachable_pairs <= points[1].percentile_05_reachable_pairs
    assert points[1].percentile_05_reachable_pairs <= points[1].percentile_95_reachable_pairs
    assert points[1].percentile_95_reachable_pairs <= points[1].maximum_reachable_pairs
    assert first.to_dict()["experiment_class"] == "simulated_missingness_sweep"


def test_empty_graph_sweep_reports_zero_counts():
    report = benchmark_missingness_sweep([], dropout_rates=[0.25], runs=1, seed=0)
    assert report.event_count == 0
    assert report.node_count == 0
    assert report.points[0].mean_reachable_pairs == 0.0


@pytest.mark.parametrize(
    "kwargs, message",
    [
        ({"dropout_rates": []}, "at least one"),
        ({"dropout_rates": [0.1, 0.1]}, "unique"),
        ({"dropout_rates": [float("nan")]}, "finite number"),
        ({"dropout_rates": [1.1]}, "between 0 and 1"),
        ({"dropout_rates": [0.5], "runs": 0}, "runs must"),
    ],
)
def test_invalid_sweep_parameters_are_rejected(kwargs, message):
    options = {"dropout_rates": [0.0]}
    options.update(kwargs)
    with pytest.raises(ValueError, match=message):
        benchmark_missingness_sweep([], **options)
