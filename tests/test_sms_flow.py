import unittest

from src.app_config import Settings
from src.sms_flow import poll_once, process_message


class FakeSmsApi:
    def __init__(self, sms_list):
        self.sms_list = sms_list
        self.read_ids = []

    def get_sms_list(self, *args):
        return self.sms_list

    def set_read(self, sms_id):
        self.read_ids.append(sms_id)


class FakeUser:
    def __init__(self):
        self.logout_calls = 0

    def logout(self):
        self.logout_calls += 1


class FakeClient:
    def __init__(self, sms_list):
        self.sms = FakeSmsApi(sms_list)
        self.user = FakeUser()


def make_settings():
    return Settings(
        huawei_router_ip_address="192.168.8.1",
        huawei_router_account="admin",
        huawei_router_password="secret",
        router_timeout=10,
        smtp_host="smtp.example.com",
        smtp_port=587,
        smtp_security="starttls",
        smtp_username="user@example.com",
        smtp_password="secret",
        smtp_auth_mode="auto",
        smtp_auth_timeout=8,
        smtp_timeout=60,
        telegram_token="bot-token",
        telegram_chat_id="123456",
        mail_sender="user@example.com",
        mail_recipient=["target@example.com"],
        delay_second=20,
        max_sms_inbox=450,
        locale="zh_TW",
        skip_keywords=["skip-me"],
        test_mode_latest_sms=False,
    )


class SmsFlowTests(unittest.TestCase):
    def test_process_message_keeps_sms_unread_in_test_mode(self):
        settings = Settings(**{**make_settings().__dict__, "test_mode_latest_sms": True})
        client = FakeClient({"Messages": {"Message": []}})
        sleeps = []
        sms_message = {
            "Index": "123",
            "Phone": "+886912345678",
            "Date": "2026-03-19 12:34:56",
            "Content": "normal message",
        }

        outcome = process_message(
            client,
            sms_message,
            settings,
            send_email_func=lambda _: None,
            send_telegram_func=lambda _: None,
            sleeper=sleeps.append,
            logger=lambda _: None,
            translator=lambda value: value,
        )

        self.assertEqual("sent", outcome)
        self.assertEqual([], client.sms.read_ids)
        self.assertEqual([20], sleeps)

    def test_poll_once_processes_latest_sms_even_when_already_read_in_test_mode(self):
        settings = Settings(**{**make_settings().__dict__, "test_mode_latest_sms": True})
        client = FakeClient(
            {
                "Messages": {
                    "Message": [
                        {
                            "Index": "123",
                            "Smstat": "1",
                            "Phone": "+886912345678",
                            "Date": "2026-03-19 12:34:56",
                            "Content": "normal message",
                        }
                    ]
                }
            }
        )
        sent_messages = []
        logs = []

        outcome = poll_once(
            client,
            settings,
            send_email_func=sent_messages.append,
            send_telegram_func=lambda _: None,
            sleeper=lambda _: None,
            logger=logs.append,
            translator=lambda value: value,
            prune_inbox_func=lambda *args, **kwargs: False,
        )

        self.assertEqual("sent", outcome)
        self.assertEqual(1, len(sent_messages))
        self.assertTrue(any("Test mode enabled" in log for log in logs))

    def test_process_message_sends_telegram_after_email_when_configured(self):
        settings = make_settings()
        client = FakeClient({"Messages": {"Message": []}})
        sent_messages = []
        telegram_messages = []
        sleeps = []
        sms_message = {
            "Index": "123",
            "Phone": "+886912345678",
            "Date": "2026-03-19 12:34:56",
            "Content": "normal message",
        }

        outcome = process_message(
            client,
            sms_message,
            settings,
            send_email_func=sent_messages.append,
            send_telegram_func=telegram_messages.append,
            sleeper=sleeps.append,
            logger=lambda _: None,
            translator=lambda value: value,
        )

        self.assertEqual("sent", outcome)
        self.assertEqual(1, len(sent_messages))
        self.assertEqual(1, len(telegram_messages))
        self.assertIn("normal message", telegram_messages[0])

    def test_process_message_skips_telegram_when_not_configured(self):
        settings = Settings(**{**make_settings().__dict__, "telegram_token": None, "telegram_chat_id": None})
        client = FakeClient({"Messages": {"Message": []}})
        telegram_calls = []
        sms_message = {
            "Index": "123",
            "Phone": "+886912345678",
            "Date": "2026-03-19 12:34:56",
            "Content": "normal message",
        }

        outcome = process_message(
            client,
            sms_message,
            settings,
            send_email_func=lambda _: None,
            send_telegram_func=lambda _: telegram_calls.append("called"),
            sleeper=lambda _: None,
            logger=lambda _: None,
            translator=lambda value: value,
        )

        self.assertEqual("sent", outcome)
        self.assertEqual([], telegram_calls)

    def test_process_message_does_not_fail_when_telegram_sending_fails(self):
        settings = make_settings()
        client = FakeClient({"Messages": {"Message": []}})
        sleeps = []
        logs = []
        sms_message = {
            "Index": "123",
            "Phone": "+886912345678",
            "Date": "2026-03-19 12:34:56",
            "Content": "normal message",
        }

        outcome = process_message(
            client,
            sms_message,
            settings,
            send_email_func=lambda _: None,
            send_telegram_func=lambda _: (_ for _ in ()).throw(RuntimeError("telegram failed")),
            sleeper=sleeps.append,
            logger=logs.append,
            translator=lambda value: value,
        )

        self.assertEqual("sent", outcome)
        self.assertEqual([123], client.sms.read_ids)
        self.assertEqual([20], sleeps)
        self.assertTrue(any("Telegram notification failed" in log for log in logs))

    def test_poll_once_logs_idle_state_when_no_messages_are_found(self):
        settings = make_settings()
        client = FakeClient({"Messages": {"Message": []}})
        logs = []

        outcome = poll_once(
            client,
            settings,
            send_email_func=lambda _: None,
            send_telegram_func=lambda _: None,
            sleeper=lambda _: None,
            logger=logs.append,
            translator=lambda value: value,
            prune_inbox_func=lambda *args, **kwargs: False,
        )

        self.assertEqual("idle", outcome)
        self.assertTrue(any("No SMS found" in log for log in logs))

    def test_process_message_logs_out_when_email_sending_fails(self):
        settings = make_settings()
        client = FakeClient({"Messages": {"Message": []}})
        sleeps = []
        sms_message = {
            "Index": "123",
            "Phone": "+886912345678",
            "Date": "2026-03-19 12:34:56",
            "Content": "normal message",
        }

        with self.assertRaisesRegex(RuntimeError, "smtp failed"):
            process_message(
                client,
                sms_message,
                settings,
                send_email_func=lambda _: (_ for _ in ()).throw(RuntimeError("smtp failed")),
                send_telegram_func=lambda _: None,
                sleeper=sleeps.append,
                logger=lambda _: None,
                translator=lambda value: value,
            )

        self.assertEqual(1, client.user.logout_calls)
        self.assertEqual([], sleeps)
        self.assertEqual([], client.sms.read_ids)

    def test_process_message_logs_out_and_sleeps_when_keyword_is_skipped(self):
        settings = make_settings()
        client = FakeClient({"Messages": {"Message": []}})
        sleeps = []
        sent_messages = []
        sms_message = {
            "Index": "123",
            "Phone": "+886912345678",
            "Date": "2026-03-19 12:34:56",
            "Content": "please skip-me now",
        }

        outcome = process_message(
            client,
            sms_message,
            settings,
            send_email_func=sent_messages.append,
            send_telegram_func=lambda _: None,
            sleeper=sleeps.append,
            logger=lambda _: None,
            translator=lambda value: value,
        )

        self.assertEqual("skipped", outcome)
        self.assertEqual([123], client.sms.read_ids)
        self.assertEqual(1, client.user.logout_calls)
        self.assertEqual([20], sleeps)
        self.assertEqual([], sent_messages)

    def test_poll_once_keeps_forwarding_when_inbox_cleanup_fails(self):
        settings = make_settings()
        client = FakeClient(
            {
                "Messages": {
                    "Message": [
                        {
                            "Index": "123",
                            "Smstat": "0",
                            "Phone": "+886912345678",
                            "Date": "2026-03-19 12:34:56",
                            "Content": "normal message",
                        }
                    ]
                }
            }
        )
        sent_messages = []
        logs = []

        outcome = poll_once(
            client,
            settings,
            send_email_func=sent_messages.append,
            send_telegram_func=lambda _: None,
            sleeper=lambda _: None,
            logger=logs.append,
            translator=lambda value: value,
            prune_inbox_func=lambda *args, **kwargs: (_ for _ in ()).throw(RuntimeError("purge failed")),
        )

        self.assertEqual("sent", outcome)
        self.assertEqual(1, len(sent_messages))
        self.assertTrue(any("Inbox cleanup failed" in log for log in logs))

    def test_poll_once_passes_the_configured_threshold_to_the_cleanup(self):
        settings = make_settings()
        client = FakeClient({"Messages": {"Message": []}})
        prune_calls = []

        poll_once(
            client,
            settings,
            send_email_func=lambda _: None,
            send_telegram_func=lambda _: None,
            sleeper=lambda _: None,
            logger=lambda _: None,
            translator=lambda value: value,
            prune_inbox_func=lambda client, **kwargs: prune_calls.append(kwargs),
        )

        self.assertEqual(1, len(prune_calls))
        self.assertEqual(450, prune_calls[0]["max_messages"])

    def test_poll_once_logs_out_and_sleeps_when_inbox_is_empty(self):
        settings = make_settings()
        client = FakeClient({"Messages": {"Message": []}})
        sleeps = []

        outcome = poll_once(
            client,
            settings,
            send_email_func=lambda _: None,
            send_telegram_func=lambda _: None,
            sleeper=sleeps.append,
            logger=lambda _: None,
            translator=lambda value: value,
            prune_inbox_func=lambda *args, **kwargs: False,
        )

        self.assertEqual("idle", outcome)
        self.assertEqual(1, client.user.logout_calls)
        self.assertEqual([20], sleeps)


if __name__ == "__main__":
    unittest.main()
