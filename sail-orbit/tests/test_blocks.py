"""Integration tests for Orbit blocking APIs."""

from uuid import uuid4

import httpx2
import pytest
from sqlalchemy import delete, or_

from app.extensions import SessionLocal
from app.models.orbit import OrbitBlock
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
    """Create temporary accounts and remove test records afterward."""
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
        # Remove blocks before deleting temporary accounts.
        with SessionLocal() as db:
            db.execute(
                delete(OrbitBlock).where(
                    or_(
                        OrbitBlock.blocker_id.in_(ids),
                        OrbitBlock.blocked_id.in_(ids),
                    )
                )
            )
            db.execute(delete(User).where(User.id.in_(ids)))
            db.commit()


def auth_headers(user_id):
    """Generate authorization headers for a test account."""
    return {"Authorization": f"Bearer {create_access_token(user_id)}"}


@pytest.mark.anyio
async def test_block_lifecycle(client, users):
    """Verify block creation, retrieval and removal."""
    blocker, blocked = users
    headers = auth_headers(blocker)
    path = f"/orbits/blocks/{blocked}"
    response = await client.post(path, headers=headers)
    assert response.status_code == 201
    assert response.json()["blocker_id"] == blocker
    assert response.json()["blocked_id"] == blocked
    block_id = response.json()["id"]

    # Reject duplicate blocks.
    response = await client.post(path, headers=headers)
    assert response.status_code == 409

    # Only the account that created the block can retrieve it.
    response = await client.get("/orbits/blocks", headers=headers)
    assert response.status_code == 200
    assert [item["id"] for item in response.json()] == [block_id]
    response = await client.get("/orbits/blocks", headers=auth_headers(blocked))
    assert response.status_code == 200
    assert response.json() == []

    # Prevent removal by the blocked account.
    response = await client.delete(
        f"/orbits/blocks/{blocker}",
        headers=auth_headers(blocked),
    )
    assert response.status_code == 404

    # Remove the block and verify the updated listing.
    assert (await client.delete(path, headers=headers)).status_code == 204
    response = await client.get("/orbits/blocks", headers=headers)
    assert response.status_code == 200
    assert response.json() == []
    assert (await client.delete(path, headers=headers)).status_code == 404
