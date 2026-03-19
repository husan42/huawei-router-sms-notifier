import os
from dataclasses import dataclass


DEFAULT_SKIP_KEYWORDS = ["中国海关", "中国文化", "中国台湾"]


@dataclass(frozen=True)
class Settings:
    huawei_router_ip_address: str
    huawei_router_account: str
    huawei_router_password: str
    router_timeout: int
    telegram_token: str | None
    telegram_chat_id: str | None
    smtp_host: str
    smtp_port: int
    smtp_security: str
    smtp_username: str | None
    smtp_password: str | None
    smtp_auth_mode: str
    smtp_auth_timeout: int
    smtp_timeout: int
    mail_sender: str
    mail_recipient: list[str]
    delay_second: int
    max_sms_inbox: int
    locale: str
    skip_keywords: list[str]
    test_mode_latest_sms: bool


def parse_positive_int(name, raw_value, default=None, minimum=1):
    if raw_value is None or str(raw_value).strip() == "":
        if default is None:
            raise ValueError(f"{name} is required")
        return default

    value = int(str(raw_value).strip())
    if value < minimum:
        raise ValueError(f"{name} must be >= {minimum}")
    return value


def parse_required_string(name, raw_value):
    value = (raw_value or "").strip()
    if not value:
        raise ValueError(f"{name} is required")
    return value


def parse_list(raw_value, default=None):
    if raw_value is None or str(raw_value).strip() == "":
        return list(default or [])
    return [item.strip() for item in str(raw_value).split(",") if item.strip()]


def parse_bool(raw_value, default=False):
    if raw_value is None or str(raw_value).strip() == "":
        return default

    return str(raw_value).strip().lower() in {"1", "true", "yes", "on"}


def load_settings(environ=None):
    env = os.environ if environ is None else environ
    huawei_router_ip_address = parse_required_string("HUAWEI_ROUTER_IP_ADDRESS", env.get("HUAWEI_ROUTER_IP_ADDRESS"))
    huawei_router_account = parse_required_string("HUAWEI_ROUTER_ACCOUNT", env.get("HUAWEI_ROUTER_ACCOUNT"))
    huawei_router_password = parse_required_string("HUAWEI_ROUTER_PASSWORD", env.get("HUAWEI_ROUTER_PASSWORD"))
    gmail_account = env.get("GMAIL_ACCOUNT")
    gmail_password = env.get("GMAIL_PASSWORD")
    smtp_username = env.get("SMTP_USERNAME", gmail_account)
    smtp_password = env.get("SMTP_PASSWORD", gmail_password)
    mail_sender = env.get("MAIL_SENDER")
    if not mail_sender:
        if smtp_username and "@" in smtp_username:
            mail_sender = smtp_username
        else:
            mail_sender = "Huawei_SMS@example.invalid"

    smtp_security = env.get("SMTP_SECURITY", "ssl" if env.get("SMTP_PORT", "465").strip() == "465" else "starttls")
    smtp_security = smtp_security.strip().lower()
    if smtp_security not in {"ssl", "starttls", "none"}:
        raise ValueError("SMTP_SECURITY must be one of: ssl, starttls, none")

    smtp_auth_mode = env.get("SMTP_AUTH_MODE", "auto").strip().lower()
    if smtp_auth_mode not in {"auto", "required", "disabled"}:
        raise ValueError("SMTP_AUTH_MODE must be one of: auto, required, disabled")

    mail_recipient = parse_list(env.get("MAIL_RECIPIENT"))
    if not mail_recipient:
        raise ValueError("MAIL_RECIPIENT is required")

    return Settings(
        huawei_router_ip_address=huawei_router_ip_address,
        huawei_router_account=huawei_router_account,
        huawei_router_password=huawei_router_password,
        router_timeout=parse_positive_int("ROUTER_TIMEOUT", env.get("ROUTER_TIMEOUT"), default=10),
        telegram_token=(env.get("TELEGRAM_TOKEN") or "").strip() or None,
        telegram_chat_id=(env.get("TELEGRAM_CHAT_ID") or "").strip() or None,
        smtp_host=env.get("SMTP_HOST", "smtp.example.com").strip(),
        smtp_port=parse_positive_int("SMTP_PORT", env.get("SMTP_PORT"), default=465),
        smtp_security=smtp_security,
        smtp_username=smtp_username,
        smtp_password=smtp_password,
        smtp_auth_mode=smtp_auth_mode,
        smtp_auth_timeout=parse_positive_int("SMTP_AUTH_TIMEOUT", env.get("SMTP_AUTH_TIMEOUT"), default=8),
        smtp_timeout=parse_positive_int("SMTP_TIMEOUT", env.get("SMTP_TIMEOUT"), default=60),
        mail_sender=mail_sender,
        mail_recipient=mail_recipient,
        delay_second=parse_positive_int("DELAY_SECOND", env.get("DELAY_SECOND")),
        max_sms_inbox=parse_positive_int("MAX_SMS_INBOX", env.get("MAX_SMS_INBOX"), default=450),
        locale=env.get("LOCALE", "zh_TW").strip() or "zh_TW",
        skip_keywords=parse_list(env.get("SKIP_KEYWORDS"), default=DEFAULT_SKIP_KEYWORDS),
        test_mode_latest_sms=parse_bool(env.get("TEST_MODE_LATEST_SMS"), default=False),
    )
