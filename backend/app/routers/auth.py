"""
Per-user authentication.

    POST /api/auth/login   - exchange username+password for a session token
    POST /api/auth/users   - create a new user (any authenticated user can
                              invite another — see note below)
    GET  /api/auth/me      - who am I (useful for the frontend to check
                              whether its stored token is still valid)

Audit finding addressed: "Single shared API key today, not per-user
accounts."

Scope note: user creation is gated by "any valid token", not "admin
only" — for a small finance team where anyone with access is already
trusted, this was judged sufficient. Enforcing role=admin for invites is
a one-line change (see require_role in app/auth.py) if a stricter policy
is needed later.
"""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app import models, schemas
from app.auth import require_auth
from app.database import get_db
from app.security import create_token, hash_password, verify_password

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/login", response_model=schemas.TokenResponse)
def login(payload: schemas.LoginRequest, db: Session = Depends(get_db)):
    user = db.query(models.User).filter(models.User.username == payload.username).first()
    if not user or not verify_password(payload.password, user.password_hash, user.password_salt):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid username or password")
    token = create_token(user.username, user.role)
    return schemas.TokenResponse(access_token=token, username=user.username, role=user.role)


@router.post("/users", response_model=schemas.UserResponse, dependencies=[Depends(require_auth)])
def create_user(payload: schemas.UserCreateRequest, db: Session = Depends(get_db)):
    existing = db.query(models.User).filter(models.User.username == payload.username).first()
    if existing:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Username already exists")
    if len(payload.password) < 8:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Password must be at least 8 characters")
    password_hash, password_salt = hash_password(payload.password)
    user = models.User(
        username=payload.username,
        password_hash=password_hash,
        password_salt=password_salt,
        role=payload.role,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@router.get("/me", response_model=schemas.UserResponse)
def me(current=Depends(require_auth), db: Session = Depends(get_db)):
    user = db.query(models.User).filter(models.User.username == current["sub"]).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    return user
