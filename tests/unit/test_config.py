"""Unit tests for the config loader.

``load_config`` reads config.json from the directory holding config.py, so these
assert against the repo's own committed config rather than a temporary file.
"""
import json

import config


def test_loads_every_default_section():
    cfg = config.load_config()
    assert set(cfg) == {"sync_settings", "slack_settings", "squadcast_settings"}


def test_repo_config_supplies_the_sync_settings():
    cfg = config.load_config()
    assert cfg["sync_settings"]["timeout_seconds"] == 30
    assert cfg["sync_settings"]["log_level"] == "INFO"


def test_falls_back_to_defaults_when_the_file_is_malformed(monkeypatch):
    def raise_decode_error(*_args, **_kwargs):
        raise json.JSONDecodeError("bad", "", 0)

    monkeypatch.setattr(config.json, "load", raise_decode_error)
    cfg = config.load_config()
    # Defaults survive rather than the loader raising: a broken config.json must not
    # take the CronJob down.
    assert cfg == config.DEFAULT_CONFIG


def test_defaults_are_not_mutated_by_a_load(monkeypatch):
    before = json.dumps(config.DEFAULT_CONFIG, sort_keys=True)
    config.load_config()
    assert json.dumps(config.DEFAULT_CONFIG, sort_keys=True) == before


def test_get_config_value_reads_a_known_key():
    assert config.get_config_value("slack_settings", "retry_attempts") == 3


def test_get_config_value_returns_the_default_for_an_unknown_key():
    assert config.get_config_value("sync_settings", "nope", default="fallback") == "fallback"
    assert config.get_config_value("no_such_section", "nope", default=7) == 7
