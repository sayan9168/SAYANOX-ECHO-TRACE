import pytest

from echotrace.analysis import simulate_missingness_sensitivity


def chain_events():
    return [
        {"event": {"subject": "proc:1", "object": "file:/tmp/a"}},
        {"event": {"subject": "file:/tmp/a", "object": "net:example:443"}},
    ]


def test_counterfactual_full_dropout_removes_connectivity_without_mutating_input():
    events = chain_events()
    result = simulate_missingness_sensitivity(events, dropout_rate=1.0, runs=3, seed=9)

    assert result.event_count == 2
    assert result.node_count == 3
    assert result.baseline_reachable_pairs == 3
    assert result.mean_simulated_reachable_pairs == 0.0
    assert result.mean_lost_reachable_pairs == 3.0
    assert events == chain_events()
    assert result.to_dict()["outcome_class"] == "simulated_missingness"


def test_counterfactual_is_reproducible_for_same_seed():
    first = simulate_missingness_sensitivity(chain_events(), dropout_rate=0.5, runs=20, seed=42)
    second = simulate_missingness_sensitivity(chain_events(), dropout_rate=0.5, runs=20, seed=42)
    assert first == second


def test_zero_dropout_preserves_baseline_connectivity():
    result = simulate_missingness_sensitivity(chain_events(), dropout_rate=0, runs=2, seed=1)
    assert result.baseline_reachable_pairs == 3
    assert result.mean_simulated_reachable_pairs == 3.0
    assert result.mean_lost_reachable_pairs == 0.0


@pytest.mark.parametrize(
    "kwargs, message",
    [
        ({"dropout_rate": -0.1}, "between 0 and 1"),
        ({"dropout_rate": float("nan")}, "finite number"),
        ({"dropout_rate": 0.5, "runs": 0}, "runs must"),
        ({"dropout_rate": 0.5, "seed": True}, "seed must"),
    ],
)
def test_invalid_counterfactual_settings_are_rejected(kwargs, message):
    settings = {"dropout_rate": 0.5}
    settings.update(kwargs)
    with pytest.raises(ValueError, match=message):
        simulate_missingness_sensitivity([], **settings)


def test_counterfactual_rejects_malformed_event_records():
    with pytest.raises(ValueError, match="must be a mapping"):
        simulate_missingness_sensitivity([None], dropout_rate=0.2)
