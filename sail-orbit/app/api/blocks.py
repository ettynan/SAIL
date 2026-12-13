"""Define account blocking endpoints for SAIL Orbit."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.extensions import get_db
from app.models.orbit import OrbitBlock
from app.models.user import User
from app.schemas.orbit import OrbitBlockResponse
from app.services.auth import get_current_user
from app.services.orbit import validate_target

# Group blocking operations under the /orbits/blocks URL prefix.
router = APIRouter(
    prefix="/orbits/blocks",
    tags=["Blocks"],
)


@router.get(
    "",
    response_model=list[OrbitBlockResponse],
)
def list_blocks(
    current_user: User = Depends(get_current_user),
    database: Session = Depends(get_db),
):
    """Return blocks established by the authenticated user."""

    # Restrict block records to the account responsible for the block.
    blocks = (
        database.query(OrbitBlock)
        .filter(OrbitBlock.blocker_id == current_user.id)
        .order_by(
            OrbitBlock.created_at.desc(),
            OrbitBlock.id.desc(),
        )
        .all()
    )

    return blocks


@router.post(
    "/{user_id}",
    response_model=OrbitBlockResponse,
    status_code=status.HTTP_201_CREATED,
)
def block_user(
    user_id: int,
    current_user: User = Depends(get_current_user),
    database: Session = Depends(get_db),
):
    """Block another account."""

    validate_target(database, current_user.id, user_id)

    # Check for an existing block in the same relationship direction.
    existing_block = (
        database.query(OrbitBlock)
        .filter(
            OrbitBlock.blocker_id == current_user.id,
            OrbitBlock.blocked_id == user_id,
        )
        .first()
    )

    # Prevent duplicate block records.
    if existing_block is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="User is already blocked.",
        )

    # Establish a block without deleting existing Orbit memberships.
    block = OrbitBlock(
        blocker_id=current_user.id,
        blocked_id=user_id,
    )

    database.add(block)
    database.commit()
    database.refresh(block)

    return block


@router.delete(
    "/{user_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def unblock_user(
    user_id: int,
    current_user: User = Depends(get_current_user),
    database: Session = Depends(get_db),
):
    """Remove a block established by the authenticated user."""

    # Restrict block removal to the account responsible for the block.
    block = (
        database.query(OrbitBlock)
        .filter(
            OrbitBlock.blocker_id == current_user.id,
            OrbitBlock.blocked_id == user_id,
        )
        .first()
    )

    if block is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Block not found.",
        )

    # Remove the directional block without affecting any block
    # established in the opposite direction.
    database.delete(block)
    database.commit()
