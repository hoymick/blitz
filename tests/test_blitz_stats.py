"""Tests written by Blitz for `blitz.stats` (dogfood run, 2026-12-15), reviewed by hand.

Dropped in review: a test pinning the JSON file's exact indentation (format, not behaviour).
"""

import pytest

from blitz.stats import record_fix, record_run, summary


@pytest.fixture(autouse=True)
def stats_file(tmp_path, monkeypatch):
    path = tmp_path / "missing" / "nested" / "stats.json"
    monkeypatch.setenv("BLITZ_STATS_PATH", str(path))
    return path


def test_blitz_creates_missing_parent_directories(stats_file):
    record_run(mutants_tested=3, run_ms=1234)
    assert stats_file.exists()
    assert summary()["runs"] == 1
    assert summary()["mutants_tested"] == 3


@pytest.mark.parametrize("run_ms, avg_seconds", [
    (49, 0.0),      # rounds down
    (50, 0.1),      # ms → s uses 1000
    (1234, 1.2),    # one decimal
    (1500, 1.5),    # total_run_ms is added
])
def test_blitz_avg_run_seconds(run_ms, avg_seconds):
    record_run(mutants_tested=3, run_ms=run_ms)
    assert summary()["avg_run_seconds"] == avg_seconds


@pytest.mark.parametrize("verified", [1, 7])
def test_blitz_record_fix_adds_tests_verified(verified):
    record_run(0, 0)
    record_fix(verified)
    assert summary()["tests_verified"] == verified
