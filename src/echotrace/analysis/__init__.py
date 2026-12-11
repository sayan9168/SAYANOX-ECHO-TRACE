"""Deterministic, explainable analysis utilities."""

from .benchmark import DropoutBenchmark, DropoutBenchmarkPoint, benchmark_missingness_sweep
from .calibration import CalibrationMetrics, ReliabilityBin, evaluate_binary_calibration
from .coverage import HeartbeatCoverage, analyze_heartbeat_coverage
from .counterfactual import MissingnessSensitivity, simulate_missingness_sensitivity
from .deficit import RateDeficitEstimate, estimate_rate_deficit
from .evidence_deficit import EvidenceDeficitSummary, aggregate_evidence_deficit
from .provenance import ObservedEdge, ProvenanceGraph, ProvenancePath, build_provenance_graph
from .telemetry_lag import SourceLagSummary, TelemetryLagReport, summarize_telemetry_lag

__all__ = [
    "DropoutBenchmark",
    "DropoutBenchmarkPoint",
    "EvidenceDeficitSummary",
    "CalibrationMetrics",
    "HeartbeatCoverage",
    "MissingnessSensitivity",
    "ObservedEdge",
    "ProvenanceGraph",
    "ProvenancePath",
    "RateDeficitEstimate",
    "SourceLagSummary",
    "TelemetryLagReport",
    "ReliabilityBin",
    "aggregate_evidence_deficit",
    "analyze_heartbeat_coverage",
    "benchmark_missingness_sweep",
    "build_provenance_graph",
    "estimate_rate_deficit",
    "evaluate_binary_calibration",
    "simulate_missingness_sensitivity",
    "summarize_telemetry_lag",
]
