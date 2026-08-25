"""Shared test setup.

Environment is set at import time, before any test module imports the app:
``squadcast_client`` reads SQUADCAST_TENANCY at module scope, so the value is
frozen by the first import and cannot be changed by a fixture afterwards.
"""
import json
import os
import pathlib

import pytest

from tests.support import TENANCY

# Assigned, not setdefault: the runtime image ships ENV SQUADCAST_TENANCY, and
# a test run must point at the test tenancy rather than the real one.
os.environ["SQUADCAST_TENANCY"] = TENANCY
os.environ["SQUADCAST_REFRESH_TOKEN"] = "test-refresh-token"
os.environ["SQUADCAST_TEAM_ID"] = "team-0000000000000000000000"
os.environ["SLACK_BOT_TOKEN"] = "xoxb-test"

FIXTURE = pathlib.Path(__file__).parent / "fixtures" / "whoisoncall.json"


@pytest.fixture
def whoisoncall():
    """The whoIsOncall response, derived from a real Squadcast reply.

    Identifiers are generalized and two branches absent from current production
    data are appended: a squad participant, and a slack-channel-id tag.
    """
    return json.loads(FIXTURE.read_text())
