"""Define notification management endpoints for SAIL Orbit."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.extensions import get_db
from app.models.orbit import Notification
from app.models.user import User
from app.schemas.orbit import NotificationResponse
from app.services.auth import get_current_user

# Group notification operations under the /orbits/notifications URL prefix.
router = APIRouter(
    prefix="/orbits/notifications",
    tags=["Notifications"],
)


@router.get(
    "",
    response_model=list[NotificationResponse],
)
def list_notifications(
    current_user: User = Depends(get_current_user),
    database: Session = Depends(get_db),
):
    """Return notifications belonging to the authenticated user."""

    # Restrict notification retrieval to the intended recipient and
    # return the most recent notifications first.
    notifications = (
        database.query(Notification)
        .filter(Notification.recipient_id == current_user.id)
        .order_by(
            Notification.created_at.desc(),
            Notification.id.desc(),
        )
        .all()
    )

    return notifications


@router.patch(
    "/{notification_id}/read",
    response_model=NotificationResponse,
)
def mark_notification_read(
    notification_id: int,
    current_user: User = Depends(get_current_user),
    database: Session = Depends(get_db),
):
    """Mark an existing notification as read."""

    # Restrict notification updates to the intended recipient.
    notification = (
        database.query(Notification)
        .filter(
            Notification.id == notification_id,
            Notification.recipient_id == current_user.id,
        )
        .first()
    )

    # Prevent access to nonexistent or unauthorized notifications.
    if notification is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Notification not found.",
        )

    # Update the read status while retaining the notification record.
    notification.is_read = True

    database.commit()
    database.refresh(notification)

    return notification
