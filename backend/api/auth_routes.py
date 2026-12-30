from uuid import NAMESPACE_URL, uuid4, uuid5

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from fastapi import Request as HTTPRequest
from sqlalchemy.orm import Session

from backend.api.auth_schemas import (
    LoginRequest,
    LoginResponse,
    OAuthLinkRequest,
    OAuthLinkedAccountResponse,
    OAuthLoginRequest,
    OAuthProviderInfoResponse,
    PasswordResetConfirmRequest,
    PasswordResetConfirmResponse,
    PasswordResetRequest,
    PasswordResetRequestResponse,
    RegisterRequest,
    RegisterResponse,
)
from backend.auth.dependencies import get_current_user
from backend.auth.jwt import create_access_token
from backend.auth.oauth import (
    OAuthVerificationError,
    VerifiedOAuthUser,
    apple_verifier,
    google_verifier,
)
from backend.auth.password import (
    hash_password,
    verify_password,
)
from backend.config import settings
from backend.database.connection import get_db
from backend.database.models import UserDB
from backend.database.oauth_repository import OAuthRepository
from backend.database.repository import CreditRepository
from backend.database.user_repository import UserRepository
from backend.services.password_reset_service import (
    GENERIC_REQUEST_MESSAGE,
    INVALID_TOKEN_MESSAGE,
    PasswordResetRateLimitExceeded,
    PasswordResetService,
)
from backend.services.welcome_bonus_tombstone import (
    has_claimed_welcome_bonus,
    record_welcome_bonus_tombstones,
)


router = APIRouter(
    prefix="/api/v1/auth",
    tags=["authentication"],
)


def _welcome_bonus_entry_id(user_id: str) -> str:
    return str(uuid5(NAMESPACE_URL, f"welcome-bonus:{user_id}"))


def get_password_reset_service(
    db: Session = Depends(get_db),
) -> PasswordResetService:
    return PasswordResetService(db)


@router.get(
    "/oauth/providers",
    response_model=OAuthProviderInfoResponse,
)
def get_oauth_providers():
    """
    Return available OAuth providers and their public client IDs.
    """
    return OAuthProviderInfoResponse(
        google_enabled=bool(settings.GOOGLE_CLIENT_ID),
        google_client_id=settings.GOOGLE_CLIENT_ID or None,
        apple_enabled=bool(settings.APPLE_CLIENT_ID),
        apple_client_id=settings.APPLE_CLIENT_ID or None,
    )


@router.post(
    "/password-reset/request",
    response_model=PasswordResetRequestResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def request_password_reset(
    payload: PasswordResetRequest,
    http_request: HTTPRequest,
    background_tasks: BackgroundTasks,
    service: PasswordResetService = Depends(get_password_reset_service),
):
    client_ip = (
        http_request.client.host
        if http_request.client is not None
        else "unknown"
    )
    try:
        service.check_request_rate_limit(
            email=str(payload.email),
            ip_address=client_ip,
        )
    except PasswordResetRateLimitExceeded as error:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many password-reset attempts. Please try again later.",
        ) from error

    background_tasks.add_task(
        service.process_password_reset_request,
        email=str(payload.email),
    )

    return PasswordResetRequestResponse(
        message=GENERIC_REQUEST_MESSAGE,
    )


@router.post(
    "/password-reset/confirm",
    response_model=PasswordResetConfirmResponse,
)
def confirm_password_reset(
    payload: PasswordResetConfirmRequest,
    http_request: HTTPRequest,
    service: PasswordResetService = Depends(get_password_reset_service),
):
    client_ip = (
        http_request.client.host
        if http_request.client is not None
        else "unknown"
    )
    try:
        succeeded = service.confirm_password_reset(
            raw_token=payload.token,
            new_password=payload.new_password,
            ip_address=client_ip,
        )
    except PasswordResetRateLimitExceeded as error:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many password-reset attempts. Please try again later.",
        ) from error

    if not succeeded:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=INVALID_TOKEN_MESSAGE,
        )

    return PasswordResetConfirmResponse(
        message="Password reset successful. Please sign in with your new password.",
    )


@router.post(
    "/customer/password-reset/request",
    response_model=PasswordResetRequestResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def request_customer_password_reset(
    payload: PasswordResetRequest,
    http_request: HTTPRequest,
    background_tasks: BackgroundTasks,
    service: PasswordResetService = Depends(get_password_reset_service),
):
    client_ip = (
        http_request.client.host
        if http_request.client is not None
        else "unknown"
    )
    try:
        service.check_request_rate_limit(
            email=str(payload.email),
            ip_address=client_ip,
        )
    except PasswordResetRateLimitExceeded as error:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many password-reset attempts. Please try again later.",
        ) from error

    background_tasks.add_task(
        service.process_password_reset_request,
        email=str(payload.email),
        audience="customer",
    )

    return PasswordResetRequestResponse(
        message=GENERIC_REQUEST_MESSAGE,
    )


@router.post(
    "/customer/password-reset/confirm",
    response_model=PasswordResetConfirmResponse,
)
def confirm_customer_password_reset(
    payload: PasswordResetConfirmRequest,
    http_request: HTTPRequest,
    service: PasswordResetService = Depends(get_password_reset_service),
):
    client_ip = (
        http_request.client.host
        if http_request.client is not None
        else "unknown"
    )
    try:
        succeeded = service.confirm_password_reset(
            raw_token=payload.token,
            new_password=payload.new_password,
            ip_address=client_ip,
            audience="customer",
        )
    except PasswordResetRateLimitExceeded as error:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many password-reset attempts. Please try again later.",
        ) from error

    if not succeeded:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=INVALID_TOKEN_MESSAGE,
        )

    return PasswordResetConfirmResponse(
        message="Password reset successful. Please sign in with your new password.",
    )


@router.post(
    "/register",
    response_model=RegisterResponse,
    status_code=201,
)
def register(
    request: RegisterRequest,
    db: Session = Depends(get_db),
):
    """
    Register a new SaaS user with email and password.
    """

    repository = UserRepository(db)

    # ---------------------------------
    # Check whether email already exists
    # ---------------------------------

    existing_user = repository.get_by_email(
        request.email
    )

    if existing_user is not None:
        raise HTTPException(
            status_code=409,
            detail="Email address is already registered.",
        )

    # ---------------------------------
    # Hash password
    # ---------------------------------

    password_hash = hash_password(
        request.password
    )

    # ---------------------------------
    # Create user
    # ---------------------------------

    user = repository.create(
        user_id=str(uuid4()),
        email=request.email,
        password_hash=password_hash,
    )

    # ---------------------------------
    # Initialize credit account & welcome credits
    # ---------------------------------

    credit_repository = CreditRepository(db)
    credit_repository.create_account(user.id)

    if settings.WELCOME_CREDITS_MICROCREDITS > 0:
        existing_ledger = credit_repository.get_ledger(user.id)
        has_welcome_bonus = any(entry.entry_type == "welcome_bonus" for entry in existing_ledger)
        if not has_welcome_bonus and not has_claimed_welcome_bonus(db, email=request.email):
            credit_repository.add_credits(
                user_id=user.id,
                amount_microcredits=settings.WELCOME_CREDITS_MICROCREDITS,
                entry_type="welcome_bonus",
                reference_id=f"welcome_{user.id}",
                description="Welcome bonus credits",
                entry_id=_welcome_bonus_entry_id(user.id),
            )
            record_welcome_bonus_tombstones(db, email=request.email)

    db.commit()

    # ---------------------------------
    # Safe response
    # ---------------------------------

    return RegisterResponse(
        id=user.id,
        email=user.email,
        is_active=user.is_active,
        created_at=user.created_at,
    )


@router.post(
    "/login",
    response_model=LoginResponse,
)
def login(
    request: LoginRequest,
    db: Session = Depends(get_db),
):
    """
    Authenticate a user with email and password and return an access token.
    """

    repository = UserRepository(db)

    # ---------------------------------
    # Find user by email
    # ---------------------------------

    user = repository.get_by_email(
        request.email
    )

    # ---------------------------------
    # Generic authentication failure
    # ---------------------------------

    if user is None:
        raise HTTPException(
            status_code=401,
            detail="Invalid email or password.",
        )

    # ---------------------------------
    # Check account status
    # ---------------------------------

    if not user.is_active:
        raise HTTPException(
            status_code=401,
            detail="Invalid email or password.",
        )

    # ---------------------------------
    # Verify password (safely handles OAuth-only accounts without password)
    # ---------------------------------

    if not user.password_hash or not verify_password(
        request.password,
        user.password_hash,
    ):
        raise HTTPException(
            status_code=401,
            detail="Invalid email or password.",
        )

    # ---------------------------------
    # Create JWT access token
    # ---------------------------------

    access_token = create_access_token(
        user.id,
        user.auth_token_version,
    )

    return LoginResponse(
        access_token=access_token,
        token_type="bearer",
    )


def _handle_oauth_auth(
    verified: VerifiedOAuthUser,
    db: Session,
) -> LoginResponse:
    """
    Internal handler for OAuth sign-in / registration.
    Enforces that email matching alone never automatically merges accounts without linking.
    """
    oauth_repo = OAuthRepository(db)
    user_repo = UserRepository(db)
    credit_repo = CreditRepository(db)

    # 1. Check if this exact provider identity is already linked
    oauth_account = oauth_repo.get_by_provider_user_id(
        provider=verified.provider,
        provider_user_id=verified.provider_user_id,
    )

    if oauth_account is not None:
        user = user_repo.get_by_id(oauth_account.user_id)
        if user is None or not user.is_active:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Account is disabled or inactive.",
            )
        access_token = create_access_token(
            user.id,
            user.auth_token_version,
        )
        return LoginResponse(access_token=access_token, token_type="bearer")

    # 2. Provider identity is not linked. Check if an account with this email already exists.
    if verified.email:
        existing_user = user_repo.get_by_email(verified.email)
        if existing_user is not None:
            # SECURITY REQUIREMENT: Never automatically merge accounts based solely on matching email.
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    "An account with this email address already exists. "
                    "Please sign in with your existing password and link this provider in your settings."
                ),
            )

    # 3. Genuinely new user: create user + oauth account + zero-balance credit account + welcome credits
    new_user_id = str(uuid4())
    user_email = verified.email or f"{verified.provider}_{verified.provider_user_id}@privaterelay.internal"

    new_user = user_repo.create(
        user_id=new_user_id,
        email=user_email,
        password_hash=None,
        is_active=True,
    )

    oauth_repo.create(
        oauth_id=str(uuid4()),
        user_id=new_user.id,
        provider=verified.provider,
        provider_user_id=verified.provider_user_id,
        email=verified.email,
    )

    credit_repo.create_account(new_user.id)

    if settings.WELCOME_CREDITS_MICROCREDITS > 0:
        existing_ledger = credit_repo.get_ledger(new_user.id)
        has_welcome_bonus = any(entry.entry_type == "welcome_bonus" for entry in existing_ledger)
        oauth_ids = [(verified.provider, verified.provider_user_id)]
        if not has_welcome_bonus and not has_claimed_welcome_bonus(
            db,
            email=verified.email,
            oauth_identities=oauth_ids,
        ):
            credit_repo.add_credits(
                user_id=new_user.id,
                amount_microcredits=settings.WELCOME_CREDITS_MICROCREDITS,
                entry_type="welcome_bonus",
                reference_id=f"welcome_{new_user.id}",
                description="Welcome bonus credits",
                entry_id=_welcome_bonus_entry_id(new_user.id),
            )
            record_welcome_bonus_tombstones(
                db,
                email=verified.email,
                oauth_identities=oauth_ids,
            )

    db.commit()

    access_token = create_access_token(
        new_user.id,
        new_user.auth_token_version,
    )
    return LoginResponse(access_token=access_token, token_type="bearer")


@router.post(
    "/google",
    response_model=LoginResponse,
)
def login_with_google(
    request: OAuthLoginRequest,
    db: Session = Depends(get_db),
):
    """
    Authenticate or register a user using a verified Google ID token.
    """
    try:
        verified = google_verifier.verify(request.id_token)
    except OAuthVerificationError as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(e),
        )
    return _handle_oauth_auth(verified, db)


@router.post(
    "/apple",
    response_model=LoginResponse,
)
def login_with_apple(
    request: OAuthLoginRequest,
    db: Session = Depends(get_db),
):
    """
    Authenticate or register a user using a verified Apple identity token.
    """
    try:
        verified = apple_verifier.verify(request.id_token, nonce=request.nonce)
    except OAuthVerificationError as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(e),
        )
    return _handle_oauth_auth(verified, db)


@router.post(
    "/oauth/link",
    response_model=OAuthLinkedAccountResponse,
)
def link_oauth_account(
    request: OAuthLinkRequest,
    current_user: UserDB = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Explicitly link an external provider to the currently authenticated user.
    """
    # 1. Verify token with appropriate provider
    try:
        if request.provider == "google":
            verified = google_verifier.verify(request.id_token)
        elif request.provider == "apple":
            verified = apple_verifier.verify(request.id_token, nonce=request.nonce)
        else:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Unsupported provider: {request.provider}",
            )
    except OAuthVerificationError as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(e),
        )

    oauth_repo = OAuthRepository(db)

    # 2. Check if this provider identity is already linked to another user
    existing_by_provider = oauth_repo.get_by_provider_user_id(
        provider=verified.provider,
        provider_user_id=verified.provider_user_id,
    )
    if existing_by_provider is not None:
        if existing_by_provider.user_id == current_user.id:
            return OAuthLinkedAccountResponse(
                provider=existing_by_provider.provider,
                email=existing_by_provider.email,
                created_at=existing_by_provider.created_at,
            )
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This external account is already linked to another user.",
        )

    # 3. Check if current user already has this provider linked
    existing_for_user = oauth_repo.get_by_user_and_provider(
        user_id=current_user.id,
        provider=verified.provider,
    )
    if existing_for_user is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"A {verified.provider.title()} account is already linked to your profile.",
        )

    # 4. Create link
    account = oauth_repo.create(
        oauth_id=str(uuid4()),
        user_id=current_user.id,
        provider=verified.provider,
        provider_user_id=verified.provider_user_id,
        email=verified.email,
    )
    db.commit()

    return OAuthLinkedAccountResponse(
        provider=account.provider,
        email=account.email,
        created_at=account.created_at,
    )


@router.get(
    "/oauth/accounts",
    response_model=list[OAuthLinkedAccountResponse],
)
def list_linked_oauth_accounts(
    current_user: UserDB = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    List all external provider accounts linked to the currently authenticated user.
    """
    oauth_repo = OAuthRepository(db)
    accounts = oauth_repo.list_for_user(current_user.id)
    return [
        OAuthLinkedAccountResponse(
            provider=acc.provider,
            email=acc.email,
            created_at=acc.created_at,
        )
        for acc in accounts
    ]
