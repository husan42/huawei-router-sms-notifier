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
        mail_sender="user@example.com",
        mail_recipient=["target@example.com"],
        delay_second=20,
        max_sms_inbox=450,
        locale="zh_TW",
        skip_keywords=["skip-me"],
    )


class SmsFlowTests(unittest.TestCase):
    def test_poll_once_logs_idle_state_when_no_messages_are_found(self):
        settings = make_settings()
        client = FakeClient({"Messages": {"Message": []}})
        logs = []

        outcome = poll_once(
            client,
            settings,
            send_email_func=lambda _: None,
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
            sleeper=sleeps.append,
            logger=lambda _: None,
            translator=lambda value: value,
        )

        self.assertEqual("skipped", outcome)
        self.assertEqual([123], client.sms.read_ids)
        self.assertEqual(1, client.user.logout_calls)
        self.assertEqual([20], sleeps)
        self.assertEqual([], sent_messages)

    def test_poll_once_logs_out_and_sleeps_when_inbox_is_empty(self):
        settings = make_settings()
        client = FakeClient({"Messages": {"Message": []}})
        sleeps = []

        outcome = poll_once(
            client,
            settings,
            send_email_func=lambda _: None,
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
