import unittest

from huawei_lte_api.enums.sms import BoxTypeEnum

from src.sms_cleanup import prune_inbox_if_needed, resolve_max_messages


def make_message(index, date, smstat=1, phone="+886912345678"):
    return {
        "Index": str(index),
        "Date": date,
        "Smstat": str(smstat),
        "Phone": phone,
        "Content": "test",
    }


def make_messages(amount, smstat=1, start_index=1000):
    return [
        make_message(start_index + offset, "2026-03-{day:02d} 00:00:00".format(day=(offset % 28) + 1), smstat=smstat)
        for offset in range(amount)
    ]


class FakeSmsApi:
    def __init__(self, counts=None, boxes=None, delete_error=None, descending=False):
        self.counts = counts
        self.boxes = boxes or {}
        self.delete_error = delete_error
        self.descending = descending
        self.deleted_ids = []
        self.list_calls = []
        self.count_calls = 0

    def sms_count(self):
        self.count_calls += 1
        if self.counts is None:
            raise RuntimeError("sms-count is not supported by this firmware")
        return self.counts

    def get_sms_list(self, page, box_type, read_count, sort_type, ascending, unread_preferred):
        self.list_calls.append(
            {
                "page": page,
                "box_type": box_type,
                "read_count": read_count,
                "sort_type": sort_type,
                "ascending": ascending,
                "unread_preferred": unread_preferred,
            }
        )
        messages = sorted(self.boxes.get(box_type, []), key=lambda item: item["Date"], reverse=self.descending)
        page_messages = messages[:read_count]
        return {"Count": str(len(page_messages)), "Messages": {"Message": page_messages}}

    def delete_sms(self, sms_id):
        if self.delete_error is not None:
            raise self.delete_error
        self.deleted_ids.append(sms_id)
        for messages in self.boxes.values():
            for message in list(messages):
                if int(message["Index"]) == sms_id:
                    messages.remove(message)


class LegacySmsApi:
    """Firmware without the sms/sms-count endpoint."""

    def __init__(self, boxes=None):
        self.boxes = boxes or {}
        self.deleted_ids = []
        self.list_calls = []

    def get_sms_list(self, page, box_type, read_count, sort_type, ascending, unread_preferred):
        self.list_calls.append({"box_type": box_type, "read_count": read_count})
        messages = sorted(self.boxes.get(box_type, []), key=lambda item: item["Date"])
        return {"Count": str(min(len(messages), read_count)), "Messages": {"Message": messages[:read_count]}}

    def delete_sms(self, sms_id):
        self.deleted_ids.append(sms_id)


class FakeClient:
    def __init__(self, sms_api):
        self.sms = sms_api


def build_counts(local_inbox, local_max=500, sim_used=0, sim_max=0):
    return {
        "LocalUnread": "0",
        "LocalInbox": str(local_inbox),
        "LocalOutbox": "0",
        "LocalDraft": "0",
        "LocalDeleted": "0",
        "SimUnread": "0",
        "SimInbox": str(sim_used),
        "SimOutbox": "0",
        "SimDraft": "0",
        "LocalMax": str(local_max),
        "SimMax": str(sim_max),
        "SimUsed": str(sim_used),
        "NewMsg": "0",
    }


class ResolveMaxMessagesTests(unittest.TestCase):
    def test_uses_default_threshold_when_env_value_is_missing(self):
        self.assertEqual(450, resolve_max_messages(None))

    def test_uses_configured_threshold_when_env_value_is_set(self):
        self.assertEqual(400, resolve_max_messages("400"))


class PruneInboxIfNeededTests(unittest.TestCase):
    def test_does_not_delete_when_inbox_below_threshold(self):
        sms_api = FakeSmsApi(
            counts=build_counts(local_inbox=449),
            boxes={BoxTypeEnum.LOCAL_INBOX: make_messages(449)},
        )

        purged = prune_inbox_if_needed(FakeClient(sms_api), max_messages=450, logger=lambda _: None)

        self.assertFalse(purged)
        self.assertEqual([], sms_api.deleted_ids)

    def test_deletes_oldest_message_when_threshold_is_reached(self):
        messages = [
            make_message(101, "2026-03-01 00:00:00"),
            make_message(102, "2026-03-02 00:00:00"),
        ]
        sms_api = FakeSmsApi(
            counts=build_counts(local_inbox=450),
            boxes={BoxTypeEnum.LOCAL_INBOX: messages},
        )

        purged = prune_inbox_if_needed(FakeClient(sms_api), max_messages=450, logger=lambda _: None)

        self.assertTrue(purged)
        self.assertEqual([101], sms_api.deleted_ids)

    def test_uses_storage_counters_instead_of_the_sms_list_page_count(self):
        """sms/sms-list reports the page size, so a full inbox used to look like a single message."""
        sms_api = FakeSmsApi(
            counts=build_counts(local_inbox=500, local_max=500),
            boxes={BoxTypeEnum.LOCAL_INBOX: make_messages(60)},
        )

        purged = prune_inbox_if_needed(FakeClient(sms_api), max_messages=450, logger=lambda _: None)

        self.assertTrue(purged)
        self.assertEqual(1, sms_api.count_calls)
        self.assertEqual(50, len(sms_api.deleted_ids))

    def test_purges_when_router_capacity_is_lower_than_the_configured_threshold(self):
        sms_api = FakeSmsApi(
            counts=build_counts(local_inbox=100, local_max=100),
            boxes={BoxTypeEnum.LOCAL_INBOX: make_messages(30)},
        )

        purged = prune_inbox_if_needed(FakeClient(sms_api), max_messages=450, logger=lambda _: None)

        self.assertTrue(purged)
        self.assertEqual(6, len(sms_api.deleted_ids))

    def test_counts_outbox_and_draft_against_the_local_capacity(self):
        counts = build_counts(local_inbox=430, local_max=500)
        counts["LocalOutbox"] = "20"
        counts["LocalDraft"] = "5"
        sms_api = FakeSmsApi(counts=counts, boxes={BoxTypeEnum.LOCAL_INBOX: make_messages(30)})

        purged = prune_inbox_if_needed(FakeClient(sms_api), max_messages=450, logger=lambda _: None)

        self.assertTrue(purged)
        self.assertEqual(6, len(sms_api.deleted_ids))

    def test_keeps_unread_messages_until_storage_is_actually_full(self):
        messages = [
            make_message(201, "2026-03-01 00:00:00", smstat=0),
            make_message(202, "2026-03-02 00:00:00", smstat=1),
            make_message(203, "2026-03-03 00:00:00", smstat=0),
        ]
        sms_api = FakeSmsApi(
            counts=build_counts(local_inbox=460, local_max=500),
            boxes={BoxTypeEnum.LOCAL_INBOX: messages},
        )

        purged = prune_inbox_if_needed(FakeClient(sms_api), max_messages=450, logger=lambda _: None)

        self.assertTrue(purged)
        self.assertEqual([202], sms_api.deleted_ids)

    def test_deletes_unread_messages_when_storage_is_full(self):
        messages = [
            make_message(301, "2026-03-01 00:00:00", smstat=0),
            make_message(302, "2026-03-02 00:00:00", smstat=0),
        ]
        sms_api = FakeSmsApi(
            counts=build_counts(local_inbox=500, local_max=500),
            boxes={BoxTypeEnum.LOCAL_INBOX: messages},
        )

        purged = prune_inbox_if_needed(FakeClient(sms_api), max_messages=450, logger=lambda _: None)

        self.assertTrue(purged)
        self.assertEqual([301, 302], sms_api.deleted_ids)

    def test_deletes_oldest_message_even_when_firmware_ignores_ascending(self):
        messages = [
            make_message(401, "2026-03-01 00:00:00"),
            make_message(402, "2026-03-02 00:00:00"),
        ]
        sms_api = FakeSmsApi(
            counts=build_counts(local_inbox=450),
            boxes={BoxTypeEnum.LOCAL_INBOX: messages},
            descending=True,
        )

        prune_inbox_if_needed(FakeClient(sms_api), max_messages=450, logger=lambda _: None)

        self.assertEqual([401], sms_api.deleted_ids)

    def test_purges_sim_storage_when_it_is_full(self):
        sim_messages = [make_message(501, "2026-03-01 00:00:00")]
        sms_api = FakeSmsApi(
            counts=build_counts(local_inbox=10, sim_used=50, sim_max=50),
            boxes={
                BoxTypeEnum.LOCAL_INBOX: make_messages(10),
                BoxTypeEnum.SIM_INBOX: sim_messages,
            },
        )

        purged = prune_inbox_if_needed(FakeClient(sms_api), max_messages=450, logger=lambda _: None)

        self.assertTrue(purged)
        self.assertEqual([501], sms_api.deleted_ids)
        self.assertEqual(
            [BoxTypeEnum.SIM_INBOX],
            [call["box_type"] for call in sms_api.list_calls],
        )

    def test_ignores_sim_storage_when_the_router_reports_no_sim_capacity(self):
        sms_api = FakeSmsApi(
            counts=build_counts(local_inbox=10, sim_used=0, sim_max=0),
            boxes={BoxTypeEnum.LOCAL_INBOX: make_messages(10)},
        )

        purged = prune_inbox_if_needed(FakeClient(sms_api), max_messages=450, logger=lambda _: None)

        self.assertFalse(purged)
        self.assertEqual([], sms_api.list_calls)

    def test_falls_back_to_listing_when_storage_counters_are_unavailable(self):
        messages = make_messages(450, start_index=2000)
        sms_api = LegacySmsApi(boxes={BoxTypeEnum.LOCAL_INBOX: messages})

        purged = prune_inbox_if_needed(FakeClient(sms_api), max_messages=450, logger=lambda _: None)

        self.assertTrue(purged)
        self.assertEqual(1, len(sms_api.deleted_ids))

    def test_stops_purging_when_the_router_rejects_a_delete(self):
        sms_api = FakeSmsApi(
            counts=build_counts(local_inbox=500, local_max=500),
            boxes={BoxTypeEnum.LOCAL_INBOX: make_messages(60)},
            delete_error=RuntimeError("router busy"),
        )
        logs = []

        purged = prune_inbox_if_needed(FakeClient(sms_api), max_messages=450, logger=logs.append)

        self.assertFalse(purged)
        self.assertEqual([], sms_api.deleted_ids)
        self.assertTrue(any("router busy" in entry for entry in logs))

    def test_returns_false_when_client_has_no_sms_api(self):
        self.assertFalse(prune_inbox_if_needed(None, max_messages=450, logger=lambda _: None))
        self.assertFalse(prune_inbox_if_needed(FakeClient(None), max_messages=450, logger=lambda _: None))


if __name__ == "__main__":
    unittest.main()
