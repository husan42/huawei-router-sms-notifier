import unittest

from src.sms_cleanup import prune_inbox_if_needed, resolve_max_messages


class FakeSmsApi:
    def __init__(self, count, oldest_message=None):
        self.count = count
        self.oldest_message = oldest_message
        self.get_sms_list_calls = []
        self.deleted_ids = []

    def get_sms_list(self, page, box_type, read_count, sort_type, ascending, unread_preferred):
        self.get_sms_list_calls.append(
            {
                "page": page,
                "box_type": box_type,
                "read_count": read_count,
                "sort_type": sort_type,
                "ascending": ascending,
                "unread_preferred": unread_preferred,
            }
        )
        messages = []
        if self.oldest_message is not None:
            messages.append(self.oldest_message)
        return {"Count": str(self.count), "Messages": {"Message": messages}}

    def delete_sms(self, sms_id):
        self.deleted_ids.append(sms_id)


class FakeClient:
    def __init__(self, sms_api):
        self.sms = sms_api


class PruneInboxIfNeededTests(unittest.TestCase):
    def test_uses_default_threshold_when_env_value_is_missing(self):
        self.assertEqual(450, resolve_max_messages(None))

    def test_uses_configured_threshold_when_env_value_is_set(self):
        self.assertEqual(400, resolve_max_messages("400"))

    def test_does_not_delete_when_inbox_below_threshold(self):
        sms_api = FakeSmsApi(count=449)
        client = FakeClient(sms_api)

        deleted = prune_inbox_if_needed(client, max_messages=450, logger=lambda _: None)

        self.assertFalse(deleted)
        self.assertEqual([], sms_api.deleted_ids)

    def test_deletes_oldest_message_when_threshold_is_reached(self):
        sms_api = FakeSmsApi(
            count=450,
            oldest_message={
                "Index": "123",
                "Date": "2026-03-19 00:00:00",
                "Phone": "+886912345678",
            },
        )
        client = FakeClient(sms_api)

        deleted = prune_inbox_if_needed(client, max_messages=450, logger=lambda _: None)

        self.assertTrue(deleted)
        self.assertEqual([123], sms_api.deleted_ids)


if __name__ == "__main__":
    unittest.main()
