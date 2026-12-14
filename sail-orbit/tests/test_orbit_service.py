"""Tests for Orbit relationship management services."""

from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.extensions import SessionLocal
from app.models.orbit import Notification, OrbitMembership
from app.models.user import User
from app.services.orbit import (
    assign_membership,
    create_notification,
    get_membership,
    validate_target,
)
from run import app  # noqa: F401


@pytest.fixture
def database():
    """Provide an isolated database transaction for each test."""
    # Roll back temporary records after each test.
    with SessionLocal() as session:
        try:
            yield session
        finally:
            session.rollback()


@pytest.fixture
def users(database):
    """Create two temporary accounts for relationship testing."""
    # Unique identifiers prevent conflicts with existing accounts.
    accounts = []
    for _ in range(2):
        identifier = uuid4().hex
        user = User(
            username=f"test_{identifier}",
            email=f"{identifier}@example.com",
            password_hash="unused",
            is_active=True,
        )
        database.add(user)
        accounts.append(user)
    # Assign database IDs without committing temporary records.
    database.flush()
    return accounts


def test_validate_target_accepts_active_user(database, users):
    """Verify that an active account is a valid relationship target."""
    owner, member = users
    validate_target(database, owner.id, member.id)


@pytest.mark.parametrize(
    ("target", "status_code"),
    [
        ("self", 400),
        ("unknown", 404),
        ("inactive", 404),
    ],
)
def test_validate_target_rejects_invalid_user(database, users, target, status_code):
    """Verify that invalid relationship targets are rejected."""
    owner, member = users
    # Isolate each invalid target condition.
    if target == "self":
        target_id = owner.id
    elif target == "unknown":
        target_id = -1
    else:
        member.is_active = False
        database.flush()
        target_id = member.id
    with pytest.raises(HTTPException) as error:
        validate_target(database, owner.id, target_id)
    assert error.value.status_code == status_code


@pytest.mark.parametrize("orbit_level", ["inner", "middle", "outer"])
def test_assign_membership(database, users, orbit_level):
    """Verify that each supported Orbit level can be assigned."""
    owner, member = users
    membership = assign_membership(database, owner.id, member.id, orbit_level)
    database.flush()
    # Verify the membership stored in PostgreSQL.
    stored = database.get(OrbitMembership, membership.id)
    assert stored is not None
    assert stored.owner_id == owner.id
    assert stored.member_id == member.id
    assert stored.orbit_level == orbit_level


def test_update_membership(database, users):
    """Verify that reassignment updates an existing membership."""
    owner, member = users
    membership = assign_membership(database, owner.id, member.id, "outer")
    database.flush()
    membership_id = membership.id
    updated = assign_membership(database, owner.id, member.id, "inner")
    database.flush()
    # Reassignment must retain the original membership record.
    assert updated.id == membership_id
    assert updated.orbit_level == "inner"
    count = (
        database.query(OrbitMembership)
        .filter_by(owner_id=owner.id, member_id=member.id)
        .count()
    )
    assert count == 1


def test_get_membership(database, users):
    """Verify membership retrieval and directional access."""
    owner, member = users
    assert get_membership(database, owner.id, member.id) is None
    assign_membership(database, owner.id, member.id, "inner")
    database.flush()
    # Granting access does not establish a reciprocal relationship.
    assert get_membership(database, owner.id, member.id) is not None
    assert get_membership(database, member.id, owner.id) is None


@pytest.mark.parametrize(
    "notification_type",
    ["orbit_added", "request_received", "request_accepted"],
)
def test_create_notification(database, users, notification_type):
    """Verify that relationship notifications are created as unread."""
    sender, recipient = users
    create_notification(database, recipient.id, sender.id, notification_type)
    database.flush()
    # Retrieve the notification using its relationship details.
    notification = (
        database.query(Notification)
        .filter_by(
            recipient_id=recipient.id,
            sender_id=sender.id,
            notification_type=notification_type,
        )
        .one()
    )
    assert notification.is_read is False
