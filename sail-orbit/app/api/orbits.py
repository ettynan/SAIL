"""Define Orbit membership management endpoints for SAIL Orbit."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import and_, or_
from sqlalchemy.orm import Session

from app.extensions import get_db
from app.models.orbit import OrbitBlock, OrbitMembership
from app.models.user import User
from app.schemas.orbit import OrbitAssignment, OrbitMembershipResponse
from app.services.auth import get_current_user
from app.services.orbit import (
    assign_membership,
    create_notification,
    get_membership,
    validate_target,
)

# Group membership operations under the /orbits URL prefix.
router = APIRouter(prefix="/orbits", tags=["Orbits"])


@router.get(
    "/members",
    response_model=list[OrbitMembershipResponse],
)
def list_members(
    current_user: User = Depends(get_current_user),
    database: Session = Depends(get_db),
):
    """Return memberships belonging to the authenticated user."""

    # Restrict membership details to the assigning account to preserve
    # the privacy of Orbit assignments.
    members = (
        database.query(OrbitMembership)
        .filter(OrbitMembership.owner_id == current_user.id)
        .order_by(OrbitMembership.id)
        .all()
    )

    return members


@router.put(
    "/members/{user_id}",
    response_model=OrbitMembershipResponse,
)
def add_or_update_member(
    user_id: int,
    assignment: OrbitAssignment,
    current_user: User = Depends(get_current_user),
    database: Session = Depends(get_db),
):
    """Add an Orbit member or modify an existing assignment."""

    validate_target(database, current_user.id, user_id)

    # Prevent membership assignments when a block exists in either
    # relationship direction.
    block = (
        database.query(OrbitBlock)
        .filter(
            or_(
                and_(
                    OrbitBlock.blocker_id == current_user.id,
                    OrbitBlock.blocked_id == user_id,
                ),
                and_(
                    OrbitBlock.blocker_id == user_id,
                    OrbitBlock.blocked_id == current_user.id,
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

    # Determine whether the operation creates a new membership or
    # modifies an existing Orbit assignment.
    existing = get_membership(
        database,
        current_user.id,
        user_id,
    )

    membership = assign_membership(
        database,
        current_user.id,
        user_id,
        assignment.orbit_level,
    )

    # Notify newly added members without disclosing the assigned level.
    # Changes to existing assignments do not generate notifications.
    if existing is None:
        create_notification(
            database,
            user_id,
            current_user.id,
            "orbit_added",
        )

    # Commit the membership and notification in a single transaction.
    database.commit()
    database.refresh(membership)

    return membership


@router.delete(
    "/members/{user_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def remove_member(
    user_id: int,
    current_user: User = Depends(get_current_user),
    database: Session = Depends(get_db),
):
    """Remove an existing Orbit membership."""

    # Restrict membership removal to the account that granted access.
    membership = get_membership(
        database,
        current_user.id,
        user_id,
    )

    if membership is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Orbit membership not found.",
        )

    # Revoke the directional membership without modifying any
    # membership established in the opposite direction.
    database.delete(membership)
    database.commit()
