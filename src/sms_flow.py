from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

from huawei_lte_api.enums.sms import BoxTypeEnum

from src.router_session import safe_logout


def logout_and_sleep(client, delay_second, sleeper):
    safe_logout(client)
    sleeper(delay_second)


def build_email_message(message_data, settings, translator):
    message = MIMEMultipart()
    message["Subject"] = translator("You have a message from {Phone_Number}").format(
        Phone_Number=message_data["Phone"]
    )
    message["From"] = settings.mail_sender
    message["To"] = ", ".join(settings.mail_recipient)
    mail_msg = translator("Message date:{Date}\nMessage content：\n {Content}").format(
        Date=message_data["Date"],
        Content=message_data["Content"],
    )
    message.attach(MIMEText(mail_msg, "plain", "utf-8"))
    return message


def build_notification_text(message_data, translator):
    return translator("You have a message from {Phone_Number}").format(
        Phone_Number=message_data["Phone"]
    ) + "\n" + translator("Message date:{Date}\nMessage content：\n {Content}").format(
        Date=message_data["Date"],
        Content=message_data["Content"],
    )


def process_message(
    client,
    sms_message,
    settings,
    send_email_func,
    send_telegram_func=None,
    sleeper=None,
    logger=print,
    translator=lambda value: value,
):
    try:
        content = sms_message["Content"]
        sms_id = int(sms_message["Index"])

        if any(keyword in content for keyword in settings.skip_keywords):
            if not settings.test_mode_latest_sms:
                client.sms.set_read(sms_id)
            logger(f"Skipped SMS ID:{sms_id} due to skip keyword match.")
            logout_and_sleep(client, settings.delay_second, sleeper)
            return "skipped"

        email_message = build_email_message(sms_message, settings, translator)
        send_email_func(email_message)
        if send_telegram_func is not None and settings.telegram_token and settings.telegram_chat_id:
            try:
                send_telegram_func(build_notification_text(sms_message, translator))
            except Exception as error:
                logger(f"Telegram notification failed: {error}")
        if not settings.test_mode_latest_sms:
            client.sms.set_read(sms_id)
        logger(
            translator("ID:{Message_Index} from {Phone_Number} was successfully sent!").format(
                Message_Index=sms_message["Index"],
                Phone_Number=sms_message["Phone"],
            )
        )
        logout_and_sleep(client, settings.delay_second, sleeper)
        return "sent"
    except Exception:
        safe_logout(client)
        raise


def poll_once(
    client,
    settings,
    send_email_func,
    send_telegram_func,
    sleeper,
    logger=print,
    translator=lambda value: value,
    prune_inbox_func=None,
):
    try:
        logger("Checking SMS inbox...")
        if prune_inbox_func is not None:
            try:
                prune_inbox_func(client, max_messages=settings.max_sms_inbox, logger=logger)
            except Exception as error:
                # A failed cleanup must not stop us from forwarding the SMS we can still read.
                logger(f"Inbox cleanup failed: {error}")

        sms = client.sms.get_sms_list(1, BoxTypeEnum.LOCAL_INBOX, 1, 0, 0, 1)
        messages = (sms.get("Messages") or {}).get("Message") or []
        if not messages:
            logger(f"No SMS found. Sleeping {settings.delay_second}s.")
            logout_and_sleep(client, settings.delay_second, sleeper)
            return "idle"

        message = messages[0]
        if settings.test_mode_latest_sms:
            logger("Test mode enabled. Processing latest SMS regardless of read status.")
        else:
            if int(message["Smstat"]) == 1:
                logger(f"Latest SMS ID:{message['Index']} is already read. Sleeping {settings.delay_second}s.")
                logout_and_sleep(client, settings.delay_second, sleeper)
                return "read"
    except Exception:
        safe_logout(client)
        raise

    try:
        logger(f"{message['Date']} Find a new SMS ID:{message['Index']}! from {message['Phone']}")
    except Exception:
        safe_logout(client)
        raise

    return process_message(
        client,
        message,
        settings,
        send_email_func=send_email_func,
        send_telegram_func=send_telegram_func,
        sleeper=sleeper,
        logger=logger,
        translator=translator,
    )
