"""Relationship management services for SAIL Orbit."""

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.orbit import Notification, OrbitMembership
from app.models.user import User


def validate_target(
    database: Session,
    current_user_id: int,
    target_user_id: int,
) -> None:
    """Validate the target account for a relationship operation."""

    # Prevent self-directed memberships, requests, and blocks.
    if current_user_id == target_user_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Self-directed relationship operations are not permitted.",
        )

    # Relationship operations require an existing, active target account.
    target = database.get(User, target_user_id)

    if target is None or not target.is_active:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found.",
        )


def get_membership(
    database: Session,
    owner_id: int,
    member_id: int,
) -> OrbitMembership | None:
    """Retrieve a membership for a specific relationship direction."""

    # Memberships are directional. Reversing the owner and member IDs
    # represents a separate relationship with independent access permissions.
    return (
        database.query(OrbitMembership)
        .filter(
            OrbitMembership.owner_id == owner_id,
            OrbitMembership.member_id == member_id,
        )
        .first()
    )


def assign_membership(
    database: Session,
    owner_id: int,
    member_id: int,
    orbit_level: str,
) -> OrbitMembership:
    """Create or update an Orbit membership."""

    membership = get_membership(database, owner_id, member_id)

    # Create a membership when no assignment exists in this direction.
    if membership is None:
        membership = OrbitMembership(
            owner_id=owner_id,
            member_id=member_id,
            orbit_level=orbit_level,
        )
        database.add(membership)
    else:
        # Update the existing assignment rather than creating a duplicate.
        membership.orbit_level = orbit_level

    # Leave the transaction open so the calling endpoint can commit the
    # membership and any associated notification together.
    return membership


def create_notification(
    database: Session,
    recipient_id: int,
    sender_id: int,
    notification_type: str,
) -> None:
    """Create a relationship notification for the recipient."""

    # Exclude the assigned Orbit level to preserve membership privacy.
    notification = Notification(
        recipient_id=recipient_id,
        sender_id=sender_id,
        notification_type=notification_type,
    )

    # Add the notification to the current database transaction.
    database.add(notification)
