"""Integration tests for Orbit notification APIs."""

from uuid import uuid4

import httpx2
import pytest
from sqlalchemy import delete, or_

from app.extensions import SessionLocal
from app.models.orbit import Notification
from app.models.user import User
from app.services.auth import create_access_token
from run import app


@pytest.fixture
async def client():
    """Provide a FastAPI test client."""
    async with httpx2.AsyncClient(
        transport=httpx2.ASGITransport(app=app),
        base_url="http://testserver",
    ) as test_client:
        yield test_client


@pytest.fixture
def notification():
    """Create temporary accounts and a notification."""
    with SessionLocal() as db:
        accounts = [
            User(
                username=f"test_{uuid4().hex}",
                email=f"{uuid4().hex}@example.com",
                password_hash="unused",
            )
            for _ in range(2)
        ]
        db.add_all(accounts)
        db.flush()
        sender, recipient = [account.id for account in accounts]
        record = Notification(
            sender_id=sender,
            recipient_id=recipient,
            notification_type="orbit_added",
        )
        db.add(record)
        db.flush()
        notification_id = record.id
        db.commit()
    try:
        yield sender, recipient, notification_id
    finally:
        # Remove notifications before deleting temporary accounts.
        ids = [sender, recipient]
        with SessionLocal() as db:
            db.execute(
                delete(Notification).where(
                    or_(
                        Notification.sender_id.in_(ids),
                        Notification.recipient_id.in_(ids),
                    )
                )
            )
            db.execute(delete(User).where(User.id.in_(ids)))
            db.commit()


def auth_headers(user_id):
    """Generate authorization headers for a test account."""
    return {"Authorization": f"Bearer {create_access_token(user_id)}"}


@pytest.mark.anyio
async def test_notification_lifecycle(client, notification):
    """Verify notification retrieval, privacy and read status."""
    sender, recipient, notification_id = notification
    headers = auth_headers(recipient)
    path = f"/orbits/notifications/{notification_id}/read"

    # Verify unread notification retrieval.
    response = await client.get("/orbits/notifications", headers=headers)
    assert response.status_code == 200
    data = response.json()
    assert len(data) == 1
    assert data[0]["id"] == notification_id
    assert data[0]["is_read"] is False
    assert "orbit_level" not in data[0]

    # Prevent access and modification by another account.
    response = await client.get("/orbits/notifications", headers=auth_headers(sender))
    assert response.status_code == 200
    assert response.json() == []
    response = await client.patch(path, headers=auth_headers(sender))
    assert response.status_code == 404

    # Mark the notification as read and verify persistence.
    response = await client.patch(path, headers=headers)
    assert response.status_code == 200
    assert response.json()["is_read"] is True
    response = await client.get("/orbits/notifications", headers=headers)
    assert response.status_code == 200
    assert response.json()[0]["is_read"] is True
