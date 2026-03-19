import unittest

from src.router_session import safe_logout


class FakeUser:
    def __init__(self, should_fail=False):
        self.logout_calls = 0
        self.should_fail = should_fail

    def logout(self):
        self.logout_calls += 1
        if self.should_fail:
            raise RuntimeError("logout failed")


class FakeClient:
    def __init__(self, should_fail=False):
        self.user = FakeUser(should_fail=should_fail)
        self._connection = FakeConnection()


class FakeConnection:
    def __init__(self):
        self.close_calls = 0

    def close(self):
        self.close_calls += 1


class SafeLogoutTests(unittest.TestCase):
    def test_safe_logout_ignores_none_client(self):
        self.assertFalse(safe_logout(None))

    def test_safe_logout_logs_out_existing_client(self):
        client = FakeClient()

        self.assertTrue(safe_logout(client))
        self.assertEqual(1, client.user.logout_calls)
        self.assertEqual(1, client._connection.close_calls)

    def test_safe_logout_swallows_logout_errors(self):
        client = FakeClient(should_fail=True)

        self.assertFalse(safe_logout(client))
        self.assertEqual(1, client.user.logout_calls)
        self.assertEqual(1, client._connection.close_calls)


if __name__ == "__main__":
    unittest.main()
