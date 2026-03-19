import smtplib
import socket


def authenticate_smtp_server(
    server,
    mode,
    username,
    password,
    logger=print,
    auth_timeout=None,
    reconnect=None,
):
    normalized_mode = (mode or "auto").strip().lower()
    if normalized_mode not in {"auto", "required", "disabled"}:
        raise ValueError(f"Unsupported SMTP_AUTH_MODE value: {mode}")

    if normalized_mode == "disabled":
        logger("SMTP authentication disabled; continuing without login.")
        return server

    if not username:
        if normalized_mode == "required":
            raise ValueError("SMTP username is empty. Please set SMTP_USERNAME or GMAIL_ACCOUNT")
        logger("SMTP username is empty; continuing without login.")
        return server

    if not password:
        if normalized_mode == "required":
            raise ValueError("SMTP password is empty. Please set SMTP_PASSWORD or GMAIL_PASSWORD")
        logger("SMTP password is empty; continuing without login.")
        return server

    original_timeout = None
    try:
        if auth_timeout is not None and getattr(server, "sock", None) is not None:
            original_timeout = server.sock.gettimeout()
            server.sock.settimeout(auth_timeout)
        logger("Logging in to SMTP server...")
        server.login(username, password)
        return server
    except (socket.timeout, TimeoutError, smtplib.SMTPServerDisconnected) as exc:
        if normalized_mode != "auto":
            raise
        logger(f"SMTP login timed out; continuing without SMTP login. Error: {exc}")
        if reconnect is None:
            return server
        try:
            server.close()
        except Exception:
            pass
        return reconnect()
    finally:
        if original_timeout is not None and getattr(server, "sock", None) is not None:
            server.sock.settimeout(original_timeout)
