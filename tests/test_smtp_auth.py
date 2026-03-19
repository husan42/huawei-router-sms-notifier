import smtplib
import unittest

from src.smtp_auth import authenticate_smtp_server


class FakeSMTPServer:
    def __init__(self, login_error=None, socket_timeout=60):
        self.login_error = login_error
        self.login_calls = []
        self.sock = FakeSocket(socket_timeout)
        self.closed = False

    def login(self, username, password):
        self.login_calls.append((username, password))
        if self.login_error is not None:
            raise self.login_error
        return (235, b"2.7.0 Authentication successful")

    def close(self):
        self.closed = True


class FakeSocket:
    def __init__(self, timeout):
        self.timeout = timeout
        self.timeout_history = [timeout]

    def gettimeout(self):
        return self.timeout

    def settimeout(self, timeout):
        self.timeout = timeout
        self.timeout_history.append(timeout)


class AuthenticateSmtpServerTests(unittest.TestCase):
    def test_auto_mode_falls_back_when_server_times_out_during_auth(self):
        server = FakeSMTPServer(
            login_error=smtplib.SMTPServerDisconnected(
                "Connection unexpectedly closed: The read operation timed out"
            )
        )
        messages = []

        result = authenticate_smtp_server(
            server,
            mode="auto",
            username="user",
            password="secret",
            logger=messages.append,
        )

        self.assertIs(server, result)
        self.assertEqual([("user", "secret")], server.login_calls)
        self.assertTrue(any("continuing without SMTP login" in msg for msg in messages))

    def test_auto_mode_raises_on_explicit_auth_failure(self):
        server = FakeSMTPServer(
            login_error=smtplib.SMTPAuthenticationError(535, b"Authentication failed")
        )

        with self.assertRaises(smtplib.SMTPAuthenticationError):
            authenticate_smtp_server(
                server,
                mode="auto",
                username="user",
                password="secret",
                logger=lambda _: None,
            )

    def test_disabled_mode_skips_login_entirely(self):
        server = FakeSMTPServer()

        result = authenticate_smtp_server(
            server,
            mode="disabled",
            username="user",
            password="secret",
            logger=lambda _: None,
        )

        self.assertIs(server, result)
        self.assertEqual([], server.login_calls)

    def test_auto_mode_uses_shorter_auth_timeout_and_restores_it(self):
        server = FakeSMTPServer(
            login_error=smtplib.SMTPServerDisconnected(
                "Connection unexpectedly closed: The read operation timed out"
            ),
            socket_timeout=60,
        )

        result = authenticate_smtp_server(
            server,
            mode="auto",
            username="user",
            password="secret",
            logger=lambda _: None,
            auth_timeout=8,
        )

        self.assertIs(server, result)
        self.assertEqual([60, 8, 60], server.sock.timeout_history)

    def test_auto_mode_reconnects_after_auth_disconnect(self):
        server = FakeSMTPServer(
            login_error=smtplib.SMTPServerDisconnected(
                "Connection unexpectedly closed: The read operation timed out"
            )
        )
        replacement = FakeSMTPServer()

        result = authenticate_smtp_server(
            server,
            mode="auto",
            username="user",
            password="secret",
            logger=lambda _: None,
            reconnect=lambda: replacement,
        )

        self.assertIs(replacement, result)
        self.assertTrue(server.closed)


if __name__ == "__main__":
    unittest.main()
