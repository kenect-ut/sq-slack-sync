"""Medium tests for the Squadcast to Slack sync.

Each test runs the real ``main()`` end to end and mocks only the outbound HTTP
calls, so the assertions are about what the job sends to Slack rather than about
internal state.
"""
import json

import httpx
import respx

from tests.support import SLACK_IDS, SLACK_URL, mock_slack_lookup, mock_squadcast


def usergroup_updates(route):
    """Map usergroup id to the members sent for it."""
    updates = {}
    for call in route.calls:
        body = json.loads(call.request.read())
        updates[body["usergroup"]] = body["users"].split(",")
    return updates


@respx.mock
async def test_syncs_a_usergroup_for_each_tagged_schedule(whoisoncall):
    mock_squadcast(whoisoncall)
    mock_slack_lookup()
    respx.get(f"{SLACK_URL}/conversations.info").mock(
        return_value=httpx.Response(200, json={"ok": True, "channel": {"topic": {"value": ""}}})
    )
    respx.post(f"{SLACK_URL}/conversations.setTopic").mock(
        return_value=httpx.Response(200, json={"ok": True})
    )
    groups = respx.post(f"{SLACK_URL}/usergroups.users.update").mock(
        return_value=httpx.Response(200, json={"ok": True})
    )

    import main
    await main.main()

    updates = usergroup_updates(groups)
    # alpha carries no tags, so it is skipped; the other three are synced.
    assert set(updates) == {"S000000BETA", "S000000GAMMA", "S000000DELTA"}
    assert updates["S000000BETA"] == ["U_BETA"]
    assert updates["S000000GAMMA"] == ["U_GAMMA"]


@respx.mock
async def test_squad_members_are_expanded_into_individual_slack_users(whoisoncall):
    mock_squadcast(whoisoncall)
    mock_slack_lookup()
    respx.get(f"{SLACK_URL}/conversations.info").mock(
        return_value=httpx.Response(200, json={"ok": True, "channel": {"topic": {"value": ""}}})
    )
    respx.post(f"{SLACK_URL}/conversations.setTopic").mock(
        return_value=httpx.Response(200, json={"ok": True})
    )
    groups = respx.post(f"{SLACK_URL}/usergroups.users.update").mock(
        return_value=httpx.Response(200, json={"ok": True})
    )

    import main
    await main.main()

    # The delta schedule's single squad participant holds two members, and both
    # must reach Slack as individual users.
    assert usergroup_updates(groups)["S000000DELTA"] == ["U_DELTA_ONE", "U_DELTA_TWO"]


@respx.mock
async def test_channel_topic_is_set_for_schedules_tagged_with_a_channel(whoisoncall):
    mock_squadcast(whoisoncall)
    mock_slack_lookup()
    respx.post(f"{SLACK_URL}/usergroups.users.update").mock(
        return_value=httpx.Response(200, json={"ok": True})
    )
    respx.get(f"{SLACK_URL}/conversations.info").mock(
        return_value=httpx.Response(200, json={"ok": True, "channel": {"topic": {"value": "stale"}}})
    )
    topic = respx.post(f"{SLACK_URL}/conversations.setTopic").mock(
        return_value=httpx.Response(200, json={"ok": True})
    )

    import main
    await main.main()

    assert topic.called
    body = json.loads(topic.calls.last.request.read())
    assert body["channel"] == "C000000DELTA"
    # The topic lists every schedule the run processed, not only the tagged one.
    assert body["topic"] == (
        "beta prod critical Schedule: <@U_BETA>\n"
        "gamma prod critical Schedule: <@U_GAMMA>\n"
        "delta prod critical Schedule: <@U_DELTA_ONE> <@U_DELTA_TWO>"
    )


@respx.mock
async def test_channel_topic_is_left_alone_when_already_current(whoisoncall):
    mock_squadcast(whoisoncall)
    mock_slack_lookup()
    respx.post(f"{SLACK_URL}/usergroups.users.update").mock(
        return_value=httpx.Response(200, json={"ok": True})
    )
    topic = respx.post(f"{SLACK_URL}/conversations.setTopic").mock(
        return_value=httpx.Response(200, json={"ok": True})
    )

    # Work out the topic the job would build, and report it as already set.
    import main
    from squadcast_client import WhoIsOncall
    from slack_client import SlackClient

    schedules = WhoIsOncall(**whoisoncall["data"]).whoIsOncall
    tagged = [s for s in schedules if any(t.key == "slack-usergroup-id" for t in s.schedule.tags)]
    mock_slack_lookup()
    async with SlackClient("xoxb-test") as client:
        current = await main.format_channel_topic(tagged, client)

    respx.get(f"{SLACK_URL}/conversations.info").mock(
        return_value=httpx.Response(200, json={"ok": True, "channel": {"topic": {"value": current}}})
    )

    await main.main()

    assert not topic.called, "topic should not be rewritten when it already matches"


@respx.mock
async def test_users_missing_from_slack_are_skipped_not_fatal(whoisoncall):
    mock_squadcast(whoisoncall)
    # gamma's on-call user has no Slack account.
    known = {k: v for k, v in SLACK_IDS.items() if k != "user12@example.com"}
    mock_slack_lookup(known)
    respx.get(f"{SLACK_URL}/conversations.info").mock(
        return_value=httpx.Response(200, json={"ok": True, "channel": {"topic": {"value": ""}}})
    )
    respx.post(f"{SLACK_URL}/conversations.setTopic").mock(
        return_value=httpx.Response(200, json={"ok": True})
    )
    groups = respx.post(f"{SLACK_URL}/usergroups.users.update").mock(
        return_value=httpx.Response(200, json={"ok": True})
    )

    import main
    await main.main()

    updates = usergroup_updates(groups)
    # The unknown user drops out and its group is left untouched, but the run
    # continues and the other schedules still sync.
    assert "S000000GAMMA" not in updates
    assert updates["S000000BETA"] == ["U_BETA"]
