from typing import Sequence
from uuid import UUID, uuid4

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from backend.ft_transcendence.models import Notifications
from backend.ft_transcendence.schemas import (
    NotificationEvent,
    NotificationReadStatus,
    NotificationType,
)

NOTIFICATION_TEMPLATES = {
    NotificationType.SCAN_COMPLETED: (
        "Scan completed",
        "{platform_name} scan completed",
    ),
    NotificationType.DRAFT_CREATED: (
        "Draft ready",
        "Your erasure request draft for {platform_name} is ready.",
    ),
    NotificationType.ERASED: ("Erasure recorded", "{platform_name} marked as erased."),
    NotificationType.DRAFT_SENT: (
        "Request recorded",
        "Simulated request sent to {platform_name}.",
    ),
}


async def create_notification_event_handler(
    notif: NotificationEvent, session: AsyncSession
) -> Notifications | None:
    template = NOTIFICATION_TEMPLATES.get(notif.type)
    if template is None:
        raise ValueError(f"Unsupported notification type: {notif.type}")

    platform_name = notif.meta_data.get("platform_name")
    if not isinstance(platform_name, str) or not platform_name.strip():
        raise ValueError(f"{notif.type} requires a non-empty platform_name")

    platform_name = platform_name.strip()
    title, message_template = template
    message = message_template.format(platform_name=platform_name)
    if len(message) > 500:
        raise ValueError("Notification message exceeds 500 characters")

    result = await session.scalars(
        insert(Notifications)
        .values(
            id=uuid4(),
            event_id=notif.event_id,
            user_id=notif.user_id,
            type=notif.type,
            event_type=notif.event_type,
            title=title,
            message=message,
            meta_data={"platform_name": platform_name},
        )
        .on_conflict_do_nothing(index_elements=[Notifications.event_id])
        .returning(Notifications)
    )
    return result.one_or_none()


async def list_notification_handler(
    user_id: UUID,
    session: AsyncSession,
    limit: int = 20,
    offset: int = 0,
    read_status: NotificationReadStatus = NotificationReadStatus.UNREAD,
) -> Sequence[Notifications]:
    if not 1 <= limit <= 100:
        raise ValueError("limit must be between 1 and 100")
    if offset < 0:
        raise ValueError("offset must be non-negative")

    query = select(Notifications).where(Notifications.user_id == user_id)
    if read_status == NotificationReadStatus.READ:
        query = query.where(Notifications.read_at.is_not(None))
    elif read_status == NotificationReadStatus.UNREAD:
        query = query.where(Notifications.read_at.is_(None))

    result = await session.scalars(
        query.order_by(Notifications.created_at.desc(), Notifications.id.desc())
        .limit(limit)
        .offset(offset)
    )
    return result.all()


async def mark_batch_notifications_read_handler(
    user_id: UUID, notification_ids: list[UUID], session: AsyncSession
) -> Sequence[UUID]:
    result = await session.scalars(
        update(Notifications)
        .where(
            Notifications.user_id == user_id,
            Notifications.id.in_(notification_ids),
            Notifications.read_at.is_(None),
        )
        .values(read_at=func.now())
        .returning(Notifications.id)
    )
    return result.all()
