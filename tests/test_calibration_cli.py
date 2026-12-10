import json

import pytest

from echotrace.cli import main


def test_calibration_cli_reads_labels_without_opening_a_ledger(tmp_path, capsys):
    prediction_file = tmp_path / "predictions.csv"
    prediction_file.write_text(
        "\ufeffprobability,label\n0.1,0\n0.2,0\n0.8,1\n0.7,1\n",
        encoding="utf-8",
    )

    assert main(["calibration", "--input", str(prediction_file), "--bins", "2"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["sample_count"] == 4
    assert report["brier_score"] == pytest.approx(0.045)
    assert not (tmp_path / "echotrace.db").exists()


def test_calibration_cli_rejects_missing_headers_and_bad_rows(tmp_path, capsys):
    prediction_file = tmp_path / "bad.csv"
    prediction_file.write_text("score,target\n0.3,1\n", encoding="utf-8")
    assert main(["calibration", "--input", str(prediction_file)]) == 2
    assert "missing column" in capsys.readouterr().err

    prediction_file.write_text("probability,label\nnot-a-number,1\n", encoding="utf-8")
    assert main(["calibration", "--input", str(prediction_file)]) == 2
    assert "CSV row 2" in capsys.readouterr().err

    prediction_file.write_text("probability,label\n0.5,1,unexpected\n", encoding="utf-8")
    assert main(["calibration", "--input", str(prediction_file)]) == 2
    assert "more fields" in capsys.readouterr().err

    prediction_file.write_text("probability,label\n0.5\n", encoding="utf-8")
    assert main(["calibration", "--input", str(prediction_file)]) == 2
    assert "fewer fields" in capsys.readouterr().err
