"""Shared test constants and HTTP mock helpers.

A real module rather than ``conftest``: importing from conftest works only under
pytest's prepend import mode with the test file sitting next to it, and breaks as soon
as tests move into subdirectories. ``pytest.ini`` puts the repo root on ``pythonpath``,
so ``tests.support`` imports the same way from any lane.
"""
import httpx
import respx

TENANCY = "squadcast.test"

AUTH_URL = f"https://auth.{TENANCY}/oauth/access-token"
GRAPHQL_URL = f"https://api.{TENANCY}/v3/graphql"
SLACK_URL = "https://slack.com/api"

SLACK_IDS = {
    "user4@example.com": "U_ALPHA",
    "user8@example.com": "U_BETA",
    "user12@example.com": "U_GAMMA",
    "user20@example.com": "U_DELTA_ONE",
    "user22@example.com": "U_DELTA_TWO",
}


def mock_squadcast(payload):
    respx.get(AUTH_URL).mock(
        return_value=httpx.Response(200, json={"data": {"access_token": "test-access-token"}})
    )
    respx.post(GRAPHQL_URL).mock(return_value=httpx.Response(200, json=payload))


def mock_slack_lookup(known=None):
    known = SLACK_IDS if known is None else known

    def lookup(request):
        email = request.url.params["email"]
        if email not in known:
            return httpx.Response(200, json={"ok": False, "error": "users_not_found"})
        return httpx.Response(200, json={"ok": True, "user": {"id": known[email], "name": email}})

    return respx.get(f"{SLACK_URL}/users.lookupByEmail").mock(side_effect=lookup)
