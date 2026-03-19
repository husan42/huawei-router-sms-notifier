from huawei_lte_api.enums.sms import BoxTypeEnum, SortTypeEnum

from src.app_config import parse_positive_int


def resolve_max_messages(raw_value, default=450):
    return parse_positive_int("MAX_SMS_INBOX", raw_value, default=default)


def prune_inbox_if_needed(client, max_messages=450, logger=print):
    if client is None or getattr(client, "sms", None) is None:
        return False

    sms = client.sms.get_sms_list(
        page=1,
        box_type=BoxTypeEnum.LOCAL_INBOX,
        read_count=1,
        sort_type=SortTypeEnum.DATE,
        ascending=True,
        unread_preferred=False,
    )

    count = int(sms.get("Count", 0))
    if count < max_messages:
        return False

    messages = sms.get("Messages", {}).get("Message", [])
    if not messages:
        return False

    oldest_message = messages[0]
    oldest_message_id = int(oldest_message["Index"])
    client.sms.delete_sms(oldest_message_id)
    logger(
        "Inbox reached {count} messages. Deleted oldest SMS ID:{sms_id} from {phone} dated {date}".format(
            count=count,
            sms_id=oldest_message_id,
            phone=oldest_message.get("Phone", "unknown"),
            date=oldest_message.get("Date", "unknown"),
        )
    )
    return True
