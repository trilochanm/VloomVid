from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials
from fastapi.security import HTTPBearer
from sqlalchemy.orm import Session

from backend.auth.jwt import decode_access_token
from backend.database.connection import get_db
from backend.database.models import UserDB
from backend.database.user_repository import UserRepository


security = HTTPBearer()


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(
        security
    ),
    db: Session = Depends(get_db),
) -> UserDB:
    """
    Resolve the authenticated user from a JWT access token.
    Enforces active user standing and valid account status.
    """

    token = credentials.credentials

    # ---------------------------------
    # Decode and validate JWT
    # ---------------------------------

    try:
        payload = decode_access_token(token)
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token.",
            headers={
                "WWW-Authenticate": "Bearer"
            },
        )

    # ---------------------------------
    # Extract user ID
    # ---------------------------------

    user_id = payload.get("sub")

    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication token.",
            headers={
                "WWW-Authenticate": "Bearer"
            },
        )

    # ---------------------------------
    # Find user
    # ---------------------------------

    repository = UserRepository(db)

    user = repository.get_by_id(user_id)

    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account not found.",
            headers={
                "WWW-Authenticate": "Bearer"
            },
        )

    token_version = payload.get("ver", 0)
    if type(token_version) is not int or token_version != user.auth_token_version:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token.",
            headers={
                "WWW-Authenticate": "Bearer"
            },
        )

    # ---------------------------------
    # Check account status
    # ---------------------------------

    if not user.is_active or user.account_status != "active":
        detail = "User account is suspended." if user.account_status == "suspended" else "User account is inactive."
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=detail,
            headers={
                "WWW-Authenticate": "Bearer"
            },
        )

    return user


def require_admin_user(
    current_user: UserDB = Depends(get_current_user),
) -> UserDB:
    """
    Enforces that the authenticated user possesses an administrative role
    ('admin' or 'superadmin') and is in good standing ('active' account status).

    Returns:
        UserDB: Authenticated admin user record.

    Raises:
        HTTPException(403): If the user does not have administrative privileges.
    """
    if current_user.role not in ("admin", "superadmin"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator access required.",
        )

    return current_user


def require_superadmin_user(
    current_user: UserDB = Depends(require_admin_user),
) -> UserDB:
    """
    Enforces that the authenticated user possesses the highest administrative role
    ('superadmin').

    Returns:
        UserDB: Authenticated superadmin user record.

    Raises:
        HTTPException(403): If the user is only a standard admin or customer.
    """
    if current_user.role != "superadmin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Superadministrator access required.",
        )

    return current_user
