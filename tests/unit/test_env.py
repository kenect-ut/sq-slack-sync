"""Unit tests for env.get.

Pure environment access — no HTTP, no app wiring — so this is the unit lane.
"""
import pytest

import env


def test_returns_the_variables_value(monkeypatch):
    monkeypatch.setenv("SOME_VAR", "a-value")
    assert env.get("SOME_VAR") == "a-value"


def test_falls_back_to_the_default_when_unset(monkeypatch):
    monkeypatch.delenv("SOME_VAR", raising=False)
    assert env.get("SOME_VAR", default="fallback") == "fallback"


def test_prefers_the_set_value_over_the_default(monkeypatch):
    monkeypatch.setenv("SOME_VAR", "real")
    assert env.get("SOME_VAR", default="fallback") == "real"


def test_exits_2_when_a_required_variable_is_missing(monkeypatch):
    monkeypatch.delenv("SOME_VAR", raising=False)
    # main() relies on this exit code to distinguish config failure from a crash,
    # and the CronJob's failure semantics follow from it.
    with pytest.raises(SystemExit) as excinfo:
        env.get("SOME_VAR")
    assert excinfo.value.code == 2
