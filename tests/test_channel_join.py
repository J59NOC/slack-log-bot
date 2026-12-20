import os
import unittest

os.environ.setdefault("SLACK_BOT_TOKEN", "xoxb-test")
os.environ.setdefault("GOOGLE_DRIVE_FOLDER_ID", "root-test")

from slack_sdk.errors import SlackApiError  # noqa: E402

from slack_utils import ensure_public_membership, join_channel  # noqa: E402


class FakeClient:
    def __init__(self, pages, refuse=None):
        self.pages = pages
        self.refuse = refuse or {}
        self.joined = []
        self.list_calls = []

    def conversations_list(self, **kwargs):
        self.list_calls.append(kwargs)
        index = int(kwargs.get("cursor") or 0)
        cursor = str(index + 1) if index + 1 < len(self.pages) else ""
        return {"channels": self.pages[index], "response_metadata": {"next_cursor": cursor}}

    def conversations_join(self, channel):
        if channel in self.refuse:
            raise SlackApiError("refused", {"ok": False, "error": self.refuse[channel]})
        self.joined.append(channel)
        return {"ok": True}


PAGES = [
    [{"id": "C1", "name": "general", "is_member": True},
     {"id": "C2", "name": "random", "is_member": False}],
    [{"id": "C3", "name": "example", "is_member": False}],
]


class EnsurePublicMembershipTest(unittest.TestCase):
    def test_auto_joins_every_missing_channel_across_pages(self):
        client = FakeClient(PAGES)
        joined = ensure_public_membership(client, "auto")
        self.assertEqual(client.joined, ["C2", "C3"])
        self.assertEqual([c["id"] for c in joined], ["C2", "C3"])
        self.assertTrue(all(c["types"] == "public_channel" for c in client.list_calls))
        self.assertTrue(all(c["exclude_archived"] for c in client.list_calls))

    def test_notify_logs_without_joining(self):
        client = FakeClient(PAGES)
        with self.assertLogs("slack_utils", level="WARNING") as logs:
            joined = ensure_public_membership(client, "notify", "logbot")
        self.assertEqual(joined, [])
        self.assertEqual(client.joined, [])
        text = "\n".join(logs.output)
        self.assertIn("#random", text)
        self.assertIn("#example", text)
        self.assertIn("/invite @logbot", text)

    def test_off_does_not_touch_slack(self):
        client = FakeClient(PAGES)
        self.assertEqual(ensure_public_membership(client, "off"), [])
        self.assertEqual(client.list_calls, [])

    def test_a_refused_join_does_not_stop_the_rest(self):
        client = FakeClient(PAGES, refuse={"C2": "is_archived"})
        joined = ensure_public_membership(client, "auto")
        self.assertEqual([c["id"] for c in joined], ["C3"])


class JoinChannelTest(unittest.TestCase):
    def test_missing_scope_points_at_the_manifest(self):
        client = FakeClient([[]], refuse={"C9": "missing_scope"})
        with self.assertLogs("slack_utils", level="ERROR") as logs:
            self.assertFalse(join_channel(client, "C9", "x"))
        self.assertIn("channels:join", "\n".join(logs.output))


if __name__ == "__main__":
    unittest.main()
