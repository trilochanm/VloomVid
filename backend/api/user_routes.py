from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from backend.api.auth_schemas import (
    ChangePasswordRequest,
    ChangePasswordResponse,
    DeleteAccountRequest,
    DeleteAccountResponse,
    UserProfileResponse,
)
from backend.auth.dependencies import get_current_user
from backend.auth.password import hash_password, verify_password
from backend.database.connection import get_db
from backend.database.models import UserDB
from backend.database.oauth_repository import OAuthRepository
from backend.database.user_repository import UserRepository
from backend.services.account_deletion_service import (
    AccountDeletionService,
    ActiveGenerationsProcessingError,
    InvalidDeletionCredentialsError,
)


router = APIRouter(
    prefix="/api/v1/users",
    tags=["users"],
)


@router.get(
    "/me",
    response_model=UserProfileResponse,
)
def get_my_profile(
    current_user: UserDB = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Return the authenticated user's safe profile details, email,
    account creation date, and linked OAuth providers.
    Never returns password hashes or provider tokens.
    """
    oauth_repo = OAuthRepository(db)
    linked_accounts = oauth_repo.list_for_user(current_user.id)
    oauth_providers = [acc.provider for acc in linked_accounts]

    return UserProfileResponse(
        id=current_user.id,
        email=current_user.email,
        is_active=current_user.is_active,
        has_password=bool(current_user.password_hash),
        created_at=current_user.created_at,
        oauth_providers=oauth_providers,
    )


@router.post(
    "/me/password",
    response_model=ChangePasswordResponse,
)
@router.put(
    "/me/password",
    response_model=ChangePasswordResponse,
)
def change_password(
    request: ChangePasswordRequest,
    current_user: UserDB = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Securely change the authenticated user's password.
    Requires verification of the existing password.
    Rejects password changes for OAuth-only accounts without password.
    """
    # 1. Handle OAuth-only accounts safely
    if not current_user.password_hash:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "This account was created with an external sign-in provider and has no existing password set. "
                "Password changes are not permitted on passwordless OAuth accounts."
            ),
        )

    # 2. Verify current password was supplied
    if not request.current_password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Current password is required to change your password.",
        )

    # 3. Verify current password matches
    if not verify_password(request.current_password, current_user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Current password is incorrect.",
        )

    # 4. Check that new password is not identical to current password
    if verify_password(request.new_password, current_user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="New password cannot be the same as your current password.",
        )

    # 5. Hash and persist new password
    user_repo = UserRepository(db)
    user_repo.update_password_hash(
        user_id=current_user.id,
        password_hash=hash_password(request.new_password),
    )

    return ChangePasswordResponse(
        message="Password updated successfully.",
        status="success",
    )


@router.delete(
    "/me",
    response_model=DeleteAccountResponse,
)
@router.post(
    "/me/delete",
    response_model=DeleteAccountResponse,
)
def delete_current_user_account(
    request: DeleteAccountRequest,
    current_user: UserDB = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Permanently delete the authenticated user's account and associated media assets,
    while retaining immutable financial records for compliance and accounting.
    Requires password verification for password accounts or explicit phrase confirmation
    for OAuth-only accounts.
    """
    deletion_service = AccountDeletionService(db)
    try:
        deletion_service.delete_account(
            user=current_user,
            password=request.password,
            confirmation_phrase=request.confirmation_phrase,
        )
    except InvalidDeletionCredentialsError as error:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(error),
        ) from error
    except ActiveGenerationsProcessingError as error:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(error),
        ) from error

    return DeleteAccountResponse(
        message="Your account and associated personal data have been permanently deleted.",
        status="success",
    )

