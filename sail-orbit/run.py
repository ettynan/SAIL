"""Run the SAIL Orbit FastAPI application."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.auth import router as auth_router
from app.api.blocks import router as blocks_router
from app.api.comments import router as comments_router
from app.api.notifications import router as notifications_router
from app.api.orbit_requests import router as orbit_requests_router
from app.api.orbits import router as orbits_router
from app.api.posts import router as posts_router
from app.api.reactions import router as reactions_router
from app.api.users import router as users_router

app = FastAPI(title="SAIL Orbit")

# Allow the local React/Vite frontend to make cross-origin requests
# to the FastAPI backend during development.
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register authentication endpoints such as POST /auth/register and
# POST /auth/login.
app.include_router(auth_router)

# Register authenticated user account and profile endpoints such as
# GET /users/me.
app.include_router(users_router)

# Register post creation, retrieval, editing, and deletion endpoints.
app.include_router(posts_router)

# Register comment and reply creation, retrieval, editing, and deletion.
app.include_router(comments_router)

# Register post Like/Dislike reactions and reaction counts.
app.include_router(reactions_router)

# Register Orbit membership creation, retrieval, modification,
# and removal endpoints.
app.include_router(orbits_router)

# Register Orbit Request creation, retrieval, acceptance, and rejection.
app.include_router(orbit_requests_router)

# Register account blocking, unblocking, and block retrieval endpoints.
app.include_router(blocks_router)

# Register notification retrieval and read status endpoints.
app.include_router(notifications_router)
