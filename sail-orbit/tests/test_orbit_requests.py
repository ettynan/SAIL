"""Integration tests for Orbit Request APIs."""

from uuid import uuid4

import httpx2
import pytest
from sqlalchemy import delete, or_

from app.extensions import SessionLocal
from app.models.orbit import Notification, OrbitMembership, OrbitRequest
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
                (OrbitRequest, OrbitRequest.requester_id, OrbitRequest.recipient_id),
            ]:
                db.execute(delete(model).where(or_(first.in_(ids), second.in_(ids))))
            db.execute(delete(User).where(User.id.in_(ids)))
            db.commit()


def auth_headers(user_id):
    """Generate authorization headers for a test account."""
    return {"Authorization": f"Bearer {create_access_token(user_id)}"}


@pytest.mark.anyio
async def test_accept_request(client, users):
    """Verify request creation, retrieval and acceptance."""
    requester, recipient = users
    sender_headers = auth_headers(requester)
    recipient_headers = auth_headers(recipient)
    response = await client.post(
        f"/orbits/requests/{recipient}", headers=sender_headers
    )
    assert response.status_code == 201
    assert response.json()["status"] == "pending"
    request_id = response.json()["id"]

    # Reject duplicate pending requests.
    response = await client.post(
        f"/orbits/requests/{recipient}", headers=sender_headers
    )
    assert response.status_code == 409

    # Both participants must be able to retrieve the request.
    for headers in [sender_headers, recipient_headers]:
        response = await client.get("/orbits/requests", headers=headers)
        assert response.status_code == 200
        assert [item["id"] for item in response.json()] == [request_id]

    # Only the recipient may accept the request.
    path = f"/orbits/requests/{request_id}/accept"
    response = await client.patch(
        path, headers=sender_headers, json={"orbit_level": "inner"}
    )
    assert response.status_code == 404
    response = await client.patch(
        path, headers=recipient_headers, json={"orbit_level": "inner"}
    )
    assert response.status_code == 200
    assert response.json()["status"] == "accepted"
    assert "orbit_level" not in response.json()

    # Acceptance must grant access in the correct direction.
    with SessionLocal() as db:
        membership = (
            db.query(OrbitMembership)
            .filter_by(owner_id=recipient, member_id=requester)
            .one()
        )
        assert membership.orbit_level == "inner"
        notification = (
            db.query(Notification)
            .filter_by(
                recipient_id=requester,
                sender_id=recipient,
                notification_type="request_accepted",
            )
            .one()
        )
        assert notification.is_read is False

    response = await client.patch(
        path, headers=recipient_headers, json={"orbit_level": "inner"}
    )
    assert response.status_code == 409


@pytest.mark.anyio
async def test_decline_request(client, users):
    """Verify that declining a request grants no access."""
    requester, recipient = users
    response = await client.post(
        f"/orbits/requests/{recipient}", headers=auth_headers(requester)
    )
    assert response.status_code == 201
    request_id = response.json()["id"]
    response = await client.patch(
        f"/orbits/requests/{request_id}/decline",
        headers=auth_headers(recipient),
    )
    assert response.status_code == 200
    assert response.json()["status"] == "declined"

    with SessionLocal() as db:
        assert (
            db.query(OrbitMembership)
            .filter_by(owner_id=recipient, member_id=requester)
            .count()
            == 0
        )

    # A declined request may be submitted again.
    response = await client.post(
        f"/orbits/requests/{recipient}", headers=auth_headers(requester)
    )
    assert response.status_code == 201
    assert response.json()["status"] == "pending"
