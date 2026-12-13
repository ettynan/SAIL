"""Pydantic schemas for SAIL Orbit relationship management."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict

# Define the supported relationship levels.
OrbitLevel = Literal["inner", "middle", "outer"]


class OrbitAssignment(BaseModel):
    """Validate an explicitly selected Orbit level."""

    # Require the user to select a level without providing a default.
    orbit_level: OrbitLevel


class OrbitMembershipResponse(BaseModel):
    """Define membership information returned to the Orbit owner."""

    # Read attributes directly from SQLAlchemy instances.
    model_config = ConfigDict(from_attributes=True)

    # Identify the membership and its participants.
    id: int
    owner_id: int
    member_id: int

    # Include the assigned Orbit level and timestamps.
    orbit_level: OrbitLevel
    created_at: datetime
    updated_at: datetime


class OrbitRequestResponse(BaseModel):
    """Define information returned for an Orbit Request."""

    model_config = ConfigDict(from_attributes=True)

    # Identify the request and its participants.
    id: int
    requester_id: int
    recipient_id: int

    # Include the request status and timestamps.
    status: Literal["pending", "accepted", "declined"]
    created_at: datetime
    updated_at: datetime


class OrbitBlockResponse(BaseModel):
    """Define block information returned to the blocking user."""

    model_config = ConfigDict(from_attributes=True)

    # Identify the block and its participants.
    id: int
    blocker_id: int
    blocked_id: int
    created_at: datetime


class NotificationResponse(BaseModel):
    """Define notification information returned to the recipient."""

    model_config = ConfigDict(from_attributes=True)

    # Identify the notification and its participants.
    id: int
    recipient_id: int
    sender_id: int

    # Identify the event without revealing the assigned Orbit level.
    notification_type: Literal[
        "orbit_added",
        "request_received",
        "request_accepted",
    ]

    # Include the read status and creation timestamp.
    is_read: bool
    created_at: datetime
