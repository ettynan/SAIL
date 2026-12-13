"""Orbit relationship and access management models for SAIL Orbit."""

from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models import Base


class OrbitMembership(Base):
    """Represent a user's assignment of another user to an Orbit."""

    # Name of the PostgreSQL table represented by this model.
    __tablename__ = "orbit_memberships"

    # Prevent duplicate memberships, self-assignment and invalid Orbit levels.
    __table_args__ = (
        UniqueConstraint(
            "owner_id",
            "member_id",
            name="uq_orbit_membership",
        ),
        CheckConstraint(
            "owner_id != member_id",
            name="ck_orbit_membership_no_self",
        ),
        CheckConstraint(
            "orbit_level IN ('inner', 'middle', 'outer')",
            name="ck_orbit_level",
        ),
    )

    # Primary key used internally to identify each Orbit membership.
    id: Mapped[int] = mapped_column(primary_key=True)

    # Identify the user granting access and the user receiving access.
    owner_id: Mapped[int] = mapped_column(
        ForeignKey("users.id"),
        nullable=False,
        index=True,
    )
    member_id: Mapped[int] = mapped_column(
        ForeignKey("users.id"),
        nullable=False,
        index=True,
    )

    # Store the explicitly selected Orbit level.
    orbit_level: Mapped[str] = mapped_column(
        String(10),
        nullable=False,
    )

    # Record when the membership was created and most recently updated.
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )


class OrbitRequest(Base):
    """Represent a request for access to another user's content."""

    # Name of the PostgreSQL table represented by this model.
    __tablename__ = "orbit_requests"

    # Prevent duplicate requests, self-requests and invalid request statuses.
    __table_args__ = (
        UniqueConstraint(
            "requester_id",
            "recipient_id",
            name="uq_orbit_request",
        ),
        CheckConstraint(
            "requester_id != recipient_id",
            name="ck_orbit_request_no_self",
        ),
        CheckConstraint(
            "status IN ('pending', 'accepted', 'declined')",
            name="ck_orbit_request_status",
        ),
    )

    # Primary key used internally to identify each Orbit Request.
    id: Mapped[int] = mapped_column(primary_key=True)

    # Identify the user requesting access and the recipient of the request.
    requester_id: Mapped[int] = mapped_column(
        ForeignKey("users.id"),
        nullable=False,
        index=True,
    )
    recipient_id: Mapped[int] = mapped_column(
        ForeignKey("users.id"),
        nullable=False,
        index=True,
    )

    # Track whether the request is pending, accepted or declined.
    status: Mapped[str] = mapped_column(
        String(10),
        default="pending",
        nullable=False,
    )

    # Record when the request was created and most recently updated.
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )


class OrbitBlock(Base):
    """Represent a block initiated by a SAIL Orbit user."""

    # Name of the PostgreSQL table represented by this model.
    __tablename__ = "orbit_blocks"

    # Prevent duplicate blocks and users from blocking themselves.
    __table_args__ = (
        UniqueConstraint(
            "blocker_id",
            "blocked_id",
            name="uq_orbit_block",
        ),
        CheckConstraint(
            "blocker_id != blocked_id",
            name="ck_orbit_block_no_self",
        ),
    )

    # Primary key used internally to identify each block.
    id: Mapped[int] = mapped_column(primary_key=True)

    # Identify the user initiating the block and the blocked user.
    blocker_id: Mapped[int] = mapped_column(
        ForeignKey("users.id"),
        nullable=False,
        index=True,
    )
    blocked_id: Mapped[int] = mapped_column(
        ForeignKey("users.id"),
        nullable=False,
        index=True,
    )

    # Record when the block was created.
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )


class Notification(Base):
    """Represent an Orbit-related notification."""

    # Name of the PostgreSQL table represented by this model.
    __tablename__ = "notifications"

    # Restrict notifications to supported Orbit events.
    __table_args__ = (
        CheckConstraint(
            "notification_type IN "
            "('orbit_added', 'request_received', 'request_accepted')",
            name="ck_notification_type",
        ),
    )

    # Primary key used internally to identify each notification.
    id: Mapped[int] = mapped_column(primary_key=True)

    # Identify the notification recipient and the user triggering the event.
    recipient_id: Mapped[int] = mapped_column(
        ForeignKey("users.id"),
        nullable=False,
        index=True,
    )
    sender_id: Mapped[int] = mapped_column(
        ForeignKey("users.id"),
        nullable=False,
        index=True,
    )

    # Identify the event without disclosing the assigned Orbit level.
    notification_type: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
    )

    # Track whether the recipient has read the notification.
    is_read: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        nullable=False,
    )

    # Record when the notification was created.
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
