import importlib.util
import unittest
from dataclasses import replace
from pathlib import Path

import huawei_lte_api.exceptions

from test_sms_flow import FakeClient, make_settings


MODULE_PATH = Path(__file__).resolve().parent / "check-sms.py"
SPEC = importlib.util.spec_from_file_location("check_sms_module", MODULE_PATH)
check_sms = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(check_sms)


class RunForeverTests(unittest.TestCase):
    def test_run_forever_logs_startup_summary(self):
        settings = make_settings()
        logs = []

        with self.assertRaisesRegex(RuntimeError, "stop loop"):
            check_sms.run_forever(
                settings,
                translator=lambda value: value,
                sleeper=lambda _: (_ for _ in ()).throw(RuntimeError("stop loop")),
                logger=logs.append,
                client_factory=lambda _settings: (_ for _ in ()).throw(
                    huawei_lte_api.exceptions.LoginErrorAlreadyLoginException("already", 108001)
                ),
                logout_func=lambda _: False,
            )

        self.assertTrue(any("SMS watcher started" in log for log in logs))

    def test_create_client_passes_timeout_to_router_connection(self):
        settings = make_settings()
        calls = {}

        class FakeConnection:
            pass

        class FakeClientWrapper:
            def __init__(self, connection):
                self.connection = connection

        def fake_connection_factory(url, timeout=None):
            calls["url"] = url
            calls["timeout"] = timeout
            return FakeConnection()

        client = check_sms.create_client(
            settings,
            connection_factory=fake_connection_factory,
            client_class=FakeClientWrapper,
        )

        self.assertIsInstance(client, FakeClientWrapper)
        self.assertEqual(settings.router_timeout, calls["timeout"])
        self.assertIn(settings.huawei_router_ip_address, calls["url"])

    def test_create_client_url_encodes_router_credentials(self):
        settings = replace(
            make_settings(),
            huawei_router_account="admin@example.com",
            huawei_router_password="pa/ss?#word",
        )
        calls = {}

        def fake_connection_factory(url, timeout=None):
            calls["url"] = url
            calls["timeout"] = timeout
            return object()

        class FakeClientWrapper:
            def __init__(self, connection):
                self.connection = connection

        check_sms.create_client(
            settings,
            connection_factory=fake_connection_factory,
            client_class=FakeClientWrapper,
        )

        self.assertIn("admin%40example.com", calls["url"])
        self.assertIn("pa%2Fss%3F%23word", calls["url"])

    def test_run_forever_does_not_reuse_stale_client_during_already_login_recovery(self):
        settings = make_settings()
        previous_client = FakeClient({"Messages": {"Message": []}})
        login_error = huawei_lte_api.exceptions.LoginErrorAlreadyLoginException("already", 108001)
        client_events = [previous_client, login_error]
        logout_calls = []

        def client_factory(_settings):
            event = client_events.pop(0)
            if isinstance(event, Exception):
                raise event
            return event

        def fake_poll_once(*args, **kwargs):
            return "idle"

        def fake_logout(client):
            logout_calls.append(client)
            return False

        with self.assertRaisesRegex(RuntimeError, "stop loop"):
            check_sms.run_forever(
                settings,
                translator=lambda value: value,
                sleeper=lambda _: (_ for _ in ()).throw(RuntimeError("stop loop")),
                logger=lambda _: None,
                client_factory=client_factory,
                poll_once_func=fake_poll_once,
                logout_func=fake_logout,
            )

        self.assertEqual([None], logout_calls)


if __name__ == "__main__":
    unittest.main()
