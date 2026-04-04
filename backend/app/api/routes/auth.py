from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import get_current_user, require_roles
from app.db.session import get_db
from app.models.system import AuditLog, UserAccount
from app.schemas.auth import LoginRequest, TokenResponse, UserCreateRequest, UserOut, UserUpdateRequest
from app.services.password import hash_password, verify_password
from app.services.token import create_access_token

router = APIRouter()


@router.post("/login", response_model=TokenResponse)
async def login(payload: LoginRequest, db: Session = Depends(get_db)) -> TokenResponse:
    user = db.query(UserAccount).filter(UserAccount.username == payload.username.strip()).first()

    if user is None:
        # Backward compatibility fallback for first startup before data migration.
        if payload.username == settings.admin_username and payload.password == settings.admin_password:
            token = create_access_token(subject=payload.username, role="admin")
            return TokenResponse(access_token=token, username=payload.username, role="admin")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password",
        )

    if not user.enabled or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password",
        )

    user.last_login_at = datetime.now(timezone.utc)
    db.add(
        AuditLog(
            actor=user.username,
            action="user_login",
            target_type="user",
            target_id=str(user.id),
            detail_json={"role": user.role},
        )
    )
    db.commit()

    token = create_access_token(subject=user.username, role=user.role)
    return TokenResponse(access_token=token, username=user.username, role=user.role)


@router.get("/users", response_model=list[UserOut])
def list_users(
    db: Session = Depends(get_db),
    _: str = Depends(get_current_user),
    __: str = Depends(require_roles(["admin"])),
) -> list[UserOut]:
    users = db.query(UserAccount).order_by(UserAccount.id.asc()).all()
    return [UserOut(id=u.id, username=u.username, role=u.role, enabled=bool(u.enabled)) for u in users]


@router.post("/users", response_model=UserOut)
def create_user(
    payload: UserCreateRequest,
    db: Session = Depends(get_db),
    actor: str = Depends(get_current_user),
    __: str = Depends(require_roles(["admin"])),
) -> UserOut:
    existed = db.query(UserAccount).filter(UserAccount.username == payload.username.strip()).first()
    if existed:
        raise HTTPException(status_code=400, detail="Username already exists")

    entity = UserAccount(
        username=payload.username.strip(),
        password_hash=hash_password(payload.password),
        role=payload.role,
        enabled=1,
    )
    db.add(entity)
    db.flush()
    db.add(
        AuditLog(
            actor=actor,
            action="create_user",
            target_type="user",
            target_id=str(entity.id),
            detail_json={"username": entity.username, "role": entity.role},
        )
    )
    db.commit()
    db.refresh(entity)
    return UserOut(id=entity.id, username=entity.username, role=entity.role, enabled=bool(entity.enabled))


@router.put("/users/{user_id}", response_model=UserOut)
def update_user(
    user_id: int,
    payload: UserUpdateRequest,
    db: Session = Depends(get_db),
    actor: str = Depends(get_current_user),
    __: str = Depends(require_roles(["admin"])),
) -> UserOut:
    entity = db.query(UserAccount).filter(UserAccount.id == user_id).first()
    if not entity:
        raise HTTPException(status_code=404, detail="User not found")

    if payload.password:
        entity.password_hash = hash_password(payload.password)
    if payload.role:
        entity.role = payload.role
    if payload.enabled is not None:
        entity.enabled = 1 if payload.enabled else 0

    db.add(
        AuditLog(
            actor=actor,
            action="update_user",
            target_type="user",
            target_id=str(entity.id),
            detail_json={"role": entity.role, "enabled": bool(entity.enabled)},
        )
    )
    db.commit()
    db.refresh(entity)
    return UserOut(id=entity.id, username=entity.username, role=entity.role, enabled=bool(entity.enabled))
