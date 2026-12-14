"""Integration tests for Orbit membership APIs."""

from uuid import uuid4

import httpx2
import pytest
from sqlalchemy import delete, or_

from app.extensions import SessionLocal
from app.models.orbit import Notification, OrbitBlock, OrbitMembership
from app.models.user import User
from app.services.auth import create_access_token
from run import app


@pytest.fixture
async def client():
    """Connect directly to FastAPI."""
    transport = httpx2.ASGITransport(app=app)
    async with httpx2.AsyncClient(
        transport=transport, base_url="http://testserver"
    ) as test_client:
        yield test_client


@pytest.fixture
def users():
    """Create temporary accounts and remove associated test records."""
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
        ids = [account.id for account in accounts]
        db.commit()
    try:
        yield ids
    finally:
        # Remove dependent records before deleting test accounts.
        with SessionLocal() as db:
            for model, first, second in [
                (Notification, Notification.recipient_id, Notification.sender_id),
                (OrbitMembership, OrbitMembership.owner_id, OrbitMembership.member_id),
                (OrbitBlock, OrbitBlock.blocker_id, OrbitBlock.blocked_id),
            ]:
                db.execute(delete(model).where(or_(first.in_(ids), second.in_(ids))))
            db.execute(delete(User).where(User.id.in_(ids)))
            db.commit()


def auth_headers(user_id):
    """Generate authorization headers for a test account."""
    return {"Authorization": f"Bearer {create_access_token(user_id)}"}


@pytest.mark.anyio
async def test_membership_lifecycle(client, users):
    """Verify membership creation, reassignment and removal."""
    owner, member = users
    headers = auth_headers(owner)
    url = f"/orbits/members/{member}"

    response = await client.put(url, headers=headers, json={"orbit_level": "outer"})
    assert response.status_code == 200
    membership_id = response.json()["id"]

    # Reassignment must retain the existing membership.
    response = await client.put(url, headers=headers, json={"orbit_level": "inner"})
    assert response.status_code == 200
    assert response.json()["id"] == membership_id
    assert response.json()["orbit_level"] == "inner"

    # Membership listings must remain directional.
    response = await client.get("/orbits/members", headers=headers)
    assert response.status_code == 200
    assert [item["id"] for item in response.json()] == [membership_id]
    response = await client.get("/orbits/members", headers=auth_headers(member))
    assert response.status_code == 200
    assert response.json() == []

    # Reassignment must not duplicate notifications.
    with SessionLocal() as db:
        assert (
            db.query(Notification)
            .filter_by(
                recipient_id=member,
                sender_id=owner,
                notification_type="orbit_added",
            )
            .count()
            == 1
        )

    assert (await client.delete(url, headers=headers)).status_code == 204
    assert (await client.delete(url, headers=headers)).status_code == 404


@pytest.mark.anyio
@pytest.mark.parametrize("reverse", [False, True])
async def test_blocked_membership(client, users, reverse):
    """Verify that blocking prevents membership assignments."""
    owner, member = users
    blocker, blocked = (member, owner) if reverse else (owner, member)
    with SessionLocal() as db:
        db.add(OrbitBlock(blocker_id=blocker, blocked_id=blocked))
        db.commit()

    response = await client.put(
        f"/orbits/members/{member}",
        headers=auth_headers(owner),
        json={"orbit_level": "inner"},
    )
    assert response.status_code == 403


@pytest.mark.anyio
async def test_membership_validation(client, users):
    """Verify endpoint authentication and audience validation."""
    owner, member = users
    response = await client.get("/orbits/members")
    assert response.status_code == 401

    response = await client.put(
        f"/orbits/members/{member}",
        headers=auth_headers(owner),
        json={"orbit_level": "public"},
    )
    assert response.status_code == 422
