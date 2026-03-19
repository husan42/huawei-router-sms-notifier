import gettext
import os
import requests
import smtplib
import time
from pathlib import Path
from urllib.parse import quote

import huawei_lte_api.exceptions
from dotenv import load_dotenv
from huawei_lte_api.AuthorizedConnection import AuthorizedConnection
from huawei_lte_api.Client import Client

from src.app_config import load_settings
from src.router_session import safe_logout
from src.smtp_auth import authenticate_smtp_server
from src.sms_cleanup import prune_inbox_if_needed
from src.sms_flow import poll_once


PROJECT_DIR = Path(__file__).resolve().parent.parent
SUPPORTED_LOCALES = {
    "zh_TW": "zh_TW",
    "zh_HK": "zh_HK",
    "zh_CN": "zh_CN",
    "en_US": "en_US",
}


os.chdir(PROJECT_DIR)
load_dotenv()


def load_translator(locale):
    current_locale = SUPPORTED_LOCALES.get(locale, "zh_TW")
    translation = gettext.translation(
        "messages",
        str(PROJECT_DIR / "locale"),
        [current_locale],
        fallback=True,
    )
    return translation.gettext


def create_smtp_server(settings, logger=print, translator=lambda value: value):
    logger(
        translator("Connecting SMTP server {host}:{port} with security mode {security}").format(
            host=settings.smtp_host,
            port=settings.smtp_port,
            security=settings.smtp_security,
        )
    )
    if settings.smtp_security == "ssl":
        server = smtplib.SMTP_SSL(settings.smtp_host, settings.smtp_port, timeout=settings.smtp_timeout)
        server.ehlo()
        return server
    if settings.smtp_security == "starttls":
        server = smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=settings.smtp_timeout)
        server.ehlo()
        logger(translator("Starting TLS negotiation..."))
        server.starttls()
        server.ehlo()
        return server
    server = smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=settings.smtp_timeout)
    server.ehlo()
    return server


def send_email(message, settings, logger=print, translator=lambda value: value):
    if not settings.mail_recipient:
        raise ValueError(translator("MAIL_RECIPIENT is empty"))

    server = None
    try:
        server = create_smtp_server(settings, logger=logger, translator=translator)
        server = authenticate_smtp_server(
            server,
            mode=settings.smtp_auth_mode,
            username=settings.smtp_username,
            password=settings.smtp_password,
            logger=logger,
            auth_timeout=settings.smtp_auth_timeout,
            reconnect=lambda: create_smtp_server(settings, logger=logger, translator=translator),
        )
        logger(
            translator("Sending email to {recipient}").format(
                recipient=", ".join(settings.mail_recipient)
            )
        )
        server.sendmail(settings.mail_sender, settings.mail_recipient, message.as_string())
    finally:
        if server is not None:
            try:
                server.quit()
            except Exception:
                pass


def send_telegram_message(message_text, settings, logger=print):
    if not settings.telegram_token or not settings.telegram_chat_id:
        return

    response = requests.post(
        f"https://api.telegram.org/bot{settings.telegram_token}/sendMessage",
        json={
            "chat_id": settings.telegram_chat_id,
            "text": message_text,
        },
        timeout=settings.smtp_timeout,
    )
    response.raise_for_status()
    logger("Telegram notification sent.")


def build_router_url(settings):
    return "http://{}:{}@{}/".format(
        quote(settings.huawei_router_account, safe=""),
        quote(settings.huawei_router_password, safe=""),
        settings.huawei_router_ip_address,
    )


def create_client(settings, connection_factory=AuthorizedConnection, client_class=Client):
    connection = connection_factory(
        build_router_url(settings),
        timeout=settings.router_timeout,
    )
    client = client_class(connection)
    setattr(client, "_connection", connection)
    return client


def run_forever(
    settings,
    translator,
    sleeper=time.sleep,
    logger=print,
    client_factory=create_client,
    poll_once_func=poll_once,
    logout_func=safe_logout,
):
    client = None
    logger(
        translator(
            "SMS watcher started. Router:{router_ip} Poll:{delay}s InboxLimit:{limit} RouterTimeout:{timeout}s"
        ).format(
            router_ip=settings.huawei_router_ip_address,
            delay=settings.delay_second,
            limit=settings.max_sms_inbox,
            timeout=settings.router_timeout,
        )
    )

    while True:
        client = None
        try:
            client = client_factory(settings)
            poll_once_func(
                client,
                settings,
                send_email_func=lambda message: send_email(
                    message,
                    settings,
                    logger=logger,
                    translator=translator,
                ),
                send_telegram_func=lambda message_text: send_telegram_message(
                    message_text,
                    settings,
                    logger=logger,
                ),
                sleeper=sleeper,
                logger=logger,
                translator=translator,
                prune_inbox_func=prune_inbox_if_needed,
            )
        except huawei_lte_api.exceptions.ResponseErrorLoginRequiredException:
            logout_func(client)
            logger(translator("Session timeout, login again!"))
            sleeper(settings.delay_second)
        except huawei_lte_api.exceptions.LoginErrorAlreadyLoginException:
            if logout_func(client):
                logger(translator("Router session was already active. Logged out and will retry."))
            else:
                logger(
                    translator(
                        "Router session was already active before the client finished initializing. Retrying..."
                    )
                )
            sleeper(settings.delay_second)
        except Exception as error:
            logout_func(client)
            logger(
                translator("Router connection failed! Please check the settings. \nError message:\n{error_msg}").format(
                    error_msg=error
                )
            )
            sleeper(settings.delay_second)


def main():
    settings = load_settings()
    translator = load_translator(settings.locale)
    run_forever(settings, translator)
