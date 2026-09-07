from dataclasses import dataclass

from huawei_lte_api.enums.sms import BoxTypeEnum, SortTypeEnum

from src.app_config import parse_positive_int


DEFAULT_MAX_MESSAGES = 450
DEFAULT_HEADROOM = 5
MAX_DELETES_PER_RUN = 50
CANDIDATE_LOOKAHEAD = 20


@dataclass(frozen=True)
class StorageBox:
    name: str
    box_type: BoxTypeEnum
    used: int
    capacity: int | None
    limited_by_setting: bool


def resolve_max_messages(raw_value, default=DEFAULT_MAX_MESSAGES):
    return parse_positive_int("MAX_SMS_INBOX", raw_value, default=default)


def to_int(raw_value, default=0):
    try:
        return int(str(raw_value).strip())
    except (AttributeError, TypeError, ValueError):
        return default


def headroom_for(capacity, headroom):
    if not capacity:
        return headroom
    return max(1, min(headroom, capacity // 10))


def resolve_threshold(box, max_messages, headroom):
    limits = []
    if box.capacity:
        limits.append(max(1, box.capacity - headroom_for(box.capacity, headroom)))
    if box.limited_by_setting and max_messages:
        limits.append(max_messages)
    if not limits:
        return max_messages
    return min(limits)


def read_storage_boxes(sms_api, logger=print):
    """Read real storage usage from sms/sms-count.

    sms/sms-list only reports how many messages the current page returned,
    so it can never tell whether the inbox is full.
    """
    sms_count = getattr(sms_api, "sms_count", None)
    if sms_count is None:
        return None

    try:
        counts = sms_count() or {}
    except Exception as error:
        logger(f"Unable to read SMS storage counters: {error}")
        return None

    local_used = (
        to_int(counts.get("LocalInbox"))
        + to_int(counts.get("LocalOutbox"))
        + to_int(counts.get("LocalDraft"))
    )
    local_capacity = to_int(counts.get("LocalMax")) or None
    sim_used = to_int(counts.get("SimUsed"))
    if not sim_used:
        sim_used = (
            to_int(counts.get("SimInbox"))
            + to_int(counts.get("SimOutbox"))
            + to_int(counts.get("SimDraft"))
        )
    sim_capacity = to_int(counts.get("SimMax")) or None

    boxes = [
        StorageBox(
            name="local inbox",
            box_type=BoxTypeEnum.LOCAL_INBOX,
            used=local_used,
            capacity=local_capacity,
            limited_by_setting=True,
        )
    ]
    if sim_capacity:
        boxes.append(
            StorageBox(
                name="SIM inbox",
                box_type=BoxTypeEnum.SIM_INBOX,
                used=sim_used,
                capacity=sim_capacity,
                limited_by_setting=False,
            )
        )
    return boxes


def fallback_storage_boxes(sms_api, max_messages, logger=print):
    """Count the local inbox by listing it when sms/sms-count is unavailable."""
    sms = sms_api.get_sms_list(
        page=1,
        box_type=BoxTypeEnum.LOCAL_INBOX,
        read_count=max(max_messages, 1),
        sort_type=SortTypeEnum.DATE,
        ascending=True,
        unread_preferred=False,
    )
    messages = (sms.get("Messages") or {}).get("Message") or []
    logger(f"SMS storage counters unavailable. Falling back to inbox listing ({len(messages)} messages).")
    return [
        StorageBox(
            name="local inbox",
            box_type=BoxTypeEnum.LOCAL_INBOX,
            used=len(messages),
            capacity=None,
            limited_by_setting=True,
        )
    ]


def sort_key(message):
    return (message.get("Date") or "", to_int(message.get("Index")))


def fetch_oldest_messages(sms_api, box_type, wanted):
    read_count = min(MAX_DELETES_PER_RUN, wanted + CANDIDATE_LOOKAHEAD)
    sms = sms_api.get_sms_list(
        page=1,
        box_type=box_type,
        read_count=read_count,
        sort_type=SortTypeEnum.DATE,
        ascending=True,
        unread_preferred=False,
    )
    messages = (sms.get("Messages") or {}).get("Message") or []
    # Some firmwares ignore Ascending, so order on our side as well.
    return sorted(messages, key=sort_key)


def delete_messages(sms_api, box, wanted, allow_unread, logger):
    messages = fetch_oldest_messages(sms_api, box.box_type, wanted)
    if not messages:
        return 0

    if allow_unread:
        candidates = messages
    else:
        candidates = [message for message in messages if to_int(message.get("Smstat")) == 1]

    deleted = 0
    for message in candidates[:wanted]:
        sms_id = to_int(message.get("Index"), -1)
        if sms_id < 0:
            continue
        try:
            sms_api.delete_sms(sms_id)
        except Exception as error:
            logger(f"Failed to delete SMS ID:{sms_id} from {box.name}: {error}")
            break
        deleted += 1
        logger(
            "Purged SMS ID:{sms_id} from {box} (from {phone} dated {date}{unread}).".format(
                sms_id=sms_id,
                box=box.name,
                phone=message.get("Phone", "unknown"),
                date=message.get("Date", "unknown"),
                unread=", unread" if to_int(message.get("Smstat")) != 1 else "",
            )
        )

    if deleted < wanted and not allow_unread:
        logger(
            f"{box.name} still holds {box.used} messages but only {deleted} read message(s) could be purged. "
            "Unread messages are kept until the storage is actually full."
        )
    return deleted


def prune_inbox_if_needed(
    client,
    max_messages=DEFAULT_MAX_MESSAGES,
    logger=print,
    headroom=DEFAULT_HEADROOM,
):
    sms_api = getattr(client, "sms", None) if client is not None else None
    if sms_api is None:
        return False

    boxes = read_storage_boxes(sms_api, logger=logger)
    if boxes is None:
        boxes = fallback_storage_boxes(sms_api, max_messages, logger=logger)

    purged_any = False
    for box in boxes:
        threshold = resolve_threshold(box, max_messages, headroom)
        if box.used < threshold:
            continue

        wanted = min(box.used - threshold + 1, MAX_DELETES_PER_RUN)
        hard_limit = box.capacity if box.capacity else threshold + headroom_for(box.capacity, headroom)
        allow_unread = box.used >= hard_limit
        logger(
            "{box} holds {used}/{capacity} messages (purge threshold {threshold}). Purging {wanted} oldest.".format(
                box=box.name,
                used=box.used,
                capacity=box.capacity if box.capacity else "?",
                threshold=threshold,
                wanted=wanted,
            )
        )
        if delete_messages(sms_api, box, wanted, allow_unread, logger) > 0:
            purged_any = True

    return purged_any
