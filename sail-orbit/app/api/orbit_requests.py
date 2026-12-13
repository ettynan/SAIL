"""Define Orbit Request management endpoints for SAIL Orbit."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import and_, or_
from sqlalchemy.orm import Session

from app.extensions import get_db
from app.models.orbit import OrbitBlock, OrbitRequest
from app.models.user import User
from app.schemas.orbit import OrbitAssignment, OrbitRequestResponse
from app.services.auth import get_current_user
from app.services.orbit import (
    assign_membership,
    create_notification,
    get_membership,
    validate_target,
)

# Group request operations under the /orbits/requests URL prefix.
router = APIRouter(
    prefix="/orbits/requests",
    tags=["Orbit Requests"],
)


def validate_request_access(
    database: Session,
    requester_id: int,
    recipient_id: int,
) -> None:
    """Prevent Orbit Requests between blocked accounts."""

    # Check for a block in either relationship direction.
    block = (
        database.query(OrbitBlock)
        .filter(
            or_(
                and_(
                    OrbitBlock.blocker_id == requester_id,
                    OrbitBlock.blocked_id == recipient_id,
                ),
                and_(
                    OrbitBlock.blocker_id == recipient_id,
                    OrbitBlock.blocked_id == requester_id,
                ),
            )
        )
        .first()
    )

    if block is not None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Relationship operation is not permitted.",
        )


def get_pending_request(
    database: Session,
    request_id: int,
    recipient_id: int,
) -> OrbitRequest:
    """Retrieve a pending Orbit Request belonging to the recipient."""

    # Restrict request processing to the intended recipient.
    orbit_request = (
        database.query(OrbitRequest)
        .filter(
            OrbitRequest.id == request_id,
            OrbitRequest.recipient_id == recipient_id,
        )
        .first()
    )

    if orbit_request is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Orbit Request not found.",
        )

    # Prevent repeated acceptance or rejection of processed requests.
    if orbit_request.status != "pending":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Orbit Request is no longer pending.",
        )

    return orbit_request


@router.post(
    "/{user_id}",
    response_model=OrbitRequestResponse,
    status_code=status.HTTP_201_CREATED,
)
def send_request(
    user_id: int,
    current_user: User = Depends(get_current_user),
    database: Session = Depends(get_db),
):
    """Request access to another account's Orbit content."""

    validate_target(database, current_user.id, user_id)
    validate_request_access(database, current_user.id, user_id)

    # Check whether the recipient has already granted access.
    membership = get_membership(
        database,
        user_id,
        current_user.id,
    )

    if membership is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Orbit access already exists.",
        )

    # Retrieve any existing request in the same relationship direction.
    orbit_request = (
        database.query(OrbitRequest)
        .filter(
            OrbitRequest.requester_id == current_user.id,
            OrbitRequest.recipient_id == user_id,
        )
        .first()
    )

    if orbit_request is None:
        # Create a request when no directional record exists.
        orbit_request = OrbitRequest(
            requester_id=current_user.id,
            recipient_id=user_id,
            status="pending",
        )
        database.add(orbit_request)
    else:
        # Prevent duplicate pending requests.
        if orbit_request.status == "pending":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An Orbit Request is already pending.",
            )

        # Reuse the existing record for a subsequent request.
        orbit_request.status = "pending"

    # Notify the recipient of the incoming request.
    create_notification(
        database,
        user_id,
        current_user.id,
        "request_received",
    )

    # Commit the request and notification in a single transaction.
    database.commit()
    database.refresh(orbit_request)

    return orbit_request


@router.get(
    "",
    response_model=list[OrbitRequestResponse],
)
def list_requests(
    current_user: User = Depends(get_current_user),
    database: Session = Depends(get_db),
):
    """Return incoming and outgoing Orbit Requests."""

    # Restrict request visibility to participating accounts.
    requests = (
        database.query(OrbitRequest)
        .filter(
            or_(
                OrbitRequest.requester_id == current_user.id,
                OrbitRequest.recipient_id == current_user.id,
            )
        )
        .order_by(
            OrbitRequest.updated_at.desc(),
            OrbitRequest.id.desc(),
        )
        .all()
    )

    return requests


@router.patch(
    "/{request_id}/accept",
    response_model=OrbitRequestResponse,
)
def accept_request(
    request_id: int,
    assignment: OrbitAssignment,
    current_user: User = Depends(get_current_user),
    database: Session = Depends(get_db),
):
    """Accept an Orbit Request and assign an access level."""

    orbit_request = get_pending_request(
        database,
        request_id,
        current_user.id,
    )

    # Confirm account eligibility before granting access.
    validate_target(
        database,
        current_user.id,
        orbit_request.requester_id,
    )

    validate_request_access(
        database,
        orbit_request.requester_id,
        current_user.id,
    )

    # Grant directional access using the explicitly selected Orbit level.
    assign_membership(
        database,
        current_user.id,
        orbit_request.requester_id,
        assignment.orbit_level,
    )

    # Record acceptance without exposing the assigned Orbit level.
    orbit_request.status = "accepted"

    create_notification(
        database,
        orbit_request.requester_id,
        current_user.id,
        "request_accepted",
    )

    # Commit the membership, request status, and notification together.
    database.commit()
    database.refresh(orbit_request)

    return orbit_request


@router.patch(
    "/{request_id}/decline",
    response_model=OrbitRequestResponse,
)
def decline_request(
    request_id: int,
    current_user: User = Depends(get_current_user),
    database: Session = Depends(get_db),
):
    """Decline an incoming Orbit Request."""

    orbit_request = get_pending_request(
        database,
        request_id,
        current_user.id,
    )

    # Retain the request record without granting membership access.
    orbit_request.status = "declined"

    database.commit()
    database.refresh(orbit_request)

    return orbit_request
