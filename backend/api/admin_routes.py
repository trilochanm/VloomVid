from datetime import datetime, timedelta, timezone
from typing import List, Optional
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.api.admin_schemas import (
    AdminAuditLogEntry,
    AdminAuditLogListResponse,
    AdminFailedJobSummary,
    AdminGrantCreditsRequest,
    AdminGrantCreditsResponse,
    AdminLaunchReadiness,
    AdminMediaJobListResponse,
    AdminMediaJobSummary,
    AdminOverviewResponse,
    AdminReactivateUserRequest,
    AdminStudioTelemetryItem,
    AdminSuspendUserRequest,
    AdminUserListResponse,
    AdminUserSummary,
    AdminVideoJobDetail,
    AdminVideoJobListResponse,
    AdminVideoJobSummary,
)
from backend.api.sanitizer import sanitize_diagnostic
from backend.auth.dependencies import require_admin_user
from backend.config import settings
from backend.database.connection import get_db
from backend.database.models import (
    AccountDeletionRequestDB,
    AdminAuditLogDB,
    AudioJobDB,
    AvatarJobDB,
    ImageJobDB,
    UserDB,
    UserOAuthAccountDB,
    VideoJobDB,
)
from backend.services.admin_user_service import (
    AdminUserService,
    AdminUserServiceError,
)
from backend.services.credit_service import CreditService, MICROCREDITS_PER_CREDIT

router = APIRouter(
    prefix="/api/v1/admin",
    tags=["admin"],
    dependencies=[Depends(require_admin_user)],
)


@router.get(
    "/overview",
    response_model=AdminOverviewResponse,
    summary="Get platform administration overview metrics",
)
def get_admin_overview(
    db: Session = Depends(get_db),
    _current_admin: UserDB = Depends(require_admin_user),
):
    """
    Returns platform-level summary statistics including user counts by role,
    account status breakdown, pending privacy/deletion requests, and audit log totals.
    """
    total_users = db.scalar(select(func.count(UserDB.id))) or 0
    active_users = (
        db.scalar(
            select(func.count(UserDB.id)).where(
                UserDB.is_active == True,
                UserDB.account_status == "active",
            )
        )
        or 0
    )
    suspended_users = (
        db.scalar(
            select(func.count(UserDB.id)).where(
                UserDB.account_status == "suspended",
            )
        )
        or 0
    )
    deactivated_users = (
        db.scalar(
            select(func.count(UserDB.id)).where(
                UserDB.account_status == "deactivated",
            )
        )
        or 0
    )
    deleted_users = (
        db.scalar(
            select(func.count(UserDB.id)).where(
                UserDB.account_status == "deleted",
            )
        )
        or 0
    )
    total_customers = (
        db.scalar(
            select(func.count(UserDB.id)).where(
                UserDB.role == "customer",
            )
        )
        or 0
    )
    total_admins = (
        db.scalar(
            select(func.count(UserDB.id)).where(
                UserDB.role == "admin",
            )
        )
        or 0
    )
    total_superadmins = (
        db.scalar(
            select(func.count(UserDB.id)).where(
                UserDB.role == "superadmin",
            )
        )
        or 0
    )
    pending_deletion_requests = (
        db.scalar(
            select(func.count(AccountDeletionRequestDB.id)).where(
                AccountDeletionRequestDB.status == "pending",
            )
        )
        or 0
    )
    total_audit_logs = db.scalar(select(func.count(AdminAuditLogDB.id))) or 0

    now_utc = datetime.now(timezone.utc)
    cutoff_7d = now_utc - timedelta(days=7)
    cutoff_30d = now_utc - timedelta(days=30)

    new_registrations_7d = (
        db.scalar(
            select(func.count(UserDB.id)).where(
                UserDB.created_at >= cutoff_7d,
                UserDB.created_at <= now_utc,
            )
        )
        or 0
    )
    new_registrations_30d = (
        db.scalar(
            select(func.count(UserDB.id)).where(
                UserDB.created_at >= cutoff_30d,
                UserDB.created_at <= now_utc,
            )
        )
        or 0
    )

    # Video generation operational telemetry
    total_video_jobs = db.scalar(select(func.count(VideoJobDB.id))) or 0

    status_counts_rows = db.execute(
        select(VideoJobDB.status, func.count(VideoJobDB.id)).group_by(VideoJobDB.status)
    ).all()
    video_jobs_by_status = {
        "queued": 0,
        "processing": 0,
        "completed": 0,
        "failed": 0,
        "cancelled": 0,
    }
    for status_val, count_val in status_counts_rows:
        if status_val:
            video_jobs_by_status[status_val] = count_val

    failed_jobs_records = list(
        db.scalars(
            select(VideoJobDB)
            .where(VideoJobDB.status == "failed")
            .order_by(VideoJobDB.created_at.desc())
            .limit(5)
        ).all()
    )
    recent_failed_jobs = [
        AdminFailedJobSummary(
            id=job.id,
            user_id=job.user_id,
            provider=job.provider,
            model=job.model,
            error=sanitize_diagnostic(job.error),
            created_at=job.created_at,
            started_at=job.started_at,
            completed_at=job.completed_at,
            latency_ms=job.latency_ms,
        )
        for job in failed_jobs_records
    ]

    def _studio_stats(model_cls) -> AdminStudioTelemetryItem:
        try:
            total = db.scalar(select(func.count(model_cls.id))) or 0
            completed = (
                db.scalar(
                    select(func.count(model_cls.id)).where(model_cls.status == "completed")
                )
                or 0
            )
            failed = (
                db.scalar(
                    select(func.count(model_cls.id)).where(model_cls.status == "failed")
                )
                or 0
            )
            cost_micros = (
                db.scalar(
                    select(func.coalesce(func.sum(model_cls.actual_cost_usd_micros), 0)).where(
                        model_cls.status == "completed"
                    )
                )
                or 0
            )
            credits_micros = (
                db.scalar(
                    select(func.coalesce(func.sum(model_cls.charged_credits_micros), 0)).where(
                        model_cls.status == "completed"
                    )
                )
                or 0
            )
            return AdminStudioTelemetryItem(
                total_jobs=int(total),
                completed_jobs=int(completed),
                failed_jobs=int(failed),
                provider_cost_usd=round(float(cost_micros) / 1_000_000.0, 4),
                charged_credits=int(round(float(credits_micros) / MICROCREDITS_PER_CREDIT)),
            )
        except Exception:
            return AdminStudioTelemetryItem()

    studio_telemetry = {
        "image": _studio_stats(ImageJobDB),
        "audio": _studio_stats(AudioJobDB),
        "avatar": _studio_stats(AvatarJobDB),
    }

    rzp_key = (settings.RAZORPAY_KEY_ID or "").strip()
    if rzp_key.startswith("rzp_live_") and settings.RAZORPAY_KEY_SECRET:
        razorpay_mode = "live"
    elif rzp_key and settings.RAZORPAY_KEY_SECRET:
        razorpay_mode = "test"
    else:
        razorpay_mode = "unconfigured"

    launch_readiness = AdminLaunchReadiness(
        fal_configured=bool(settings.FAL_KEY),
        sarvam_configured=bool(settings.SARVAM_API_KEY),
        razorpay_mode=razorpay_mode,
        mail_configured=bool(settings.MAIL_USERNAME and settings.MAIL_PASSWORD),
        google_oauth_configured=bool(settings.GOOGLE_CLIENT_ID),
        welcome_credits=int(round(settings.WELCOME_CREDITS_MICROCREDITS / MICROCREDITS_PER_CREDIT)),
    )

    return AdminOverviewResponse(
        total_users=total_users,
        active_users=active_users,
        suspended_users=suspended_users,
        deactivated_users=deactivated_users,
        deleted_users=deleted_users,
        total_customers=total_customers,
        total_admins=total_admins,
        total_superadmins=total_superadmins,
        pending_deletion_requests=pending_deletion_requests,
        total_audit_logs=total_audit_logs,
        new_registrations_7d=new_registrations_7d,
        new_registrations_30d=new_registrations_30d,
        total_video_jobs=total_video_jobs,
        video_jobs_by_status=video_jobs_by_status,
        recent_failed_jobs=recent_failed_jobs,
        studio_telemetry=studio_telemetry,
        launch_readiness=launch_readiness,
    )


@router.get(
    "/users",
    response_model=AdminUserListResponse,
    summary="List and filter users with pagination",
)
def list_admin_users(
    limit: int = Query(20, ge=1, le=100, description="Page limit (1–100)"),
    offset: int = Query(0, ge=0, description="Offset index (>=0)"),
    role: Optional[str] = Query(None, description="Filter by user role ('customer', 'admin', 'superadmin')"),
    account_status: Optional[str] = Query(
        None, description="Filter by account status ('active', 'suspended', 'deactivated', 'deleted')"
    ),
    search: Optional[str] = Query(None, description="Case-insensitive search on email address"),
    db: Session = Depends(get_db),
    _current_admin: UserDB = Depends(require_admin_user),
):
    """
    Returns a paginated list of registered user accounts with filtering by role, status,
    or email search. Sanitized: never returns password hashes or OAuth credentials.
    """
    conditions = []

    if role and role.strip():
        conditions.append(UserDB.role == role.strip().lower())

    if account_status and account_status.strip():
        conditions.append(UserDB.account_status == account_status.strip().lower())

    if search and search.strip():
        clean_search = search.strip()
        conditions.append(UserDB.email.contains(clean_search, autoescape=True))

    # Count total matching users
    count_stmt = select(func.count(UserDB.id))
    if conditions:
        count_stmt = count_stmt.where(*conditions)
    total = db.scalar(count_stmt) or 0

    # Fetch paginated items
    select_stmt = select(UserDB)
    if conditions:
        select_stmt = select_stmt.where(*conditions)
    select_stmt = select_stmt.order_by(UserDB.created_at.desc()).offset(offset).limit(limit)

    users = list(db.scalars(select_stmt).all())

    # Bulk-fetch linked OAuth providers for these users
    user_ids = [u.id for u in users]
    oauth_map = {uid: [] for uid in user_ids}

    if user_ids:
        oauth_stmt = select(UserOAuthAccountDB.user_id, UserOAuthAccountDB.provider).where(
            UserOAuthAccountDB.user_id.in_(user_ids)
        )
        for uid, prov in db.execute(oauth_stmt).all():
            if prov not in oauth_map[uid]:
                oauth_map[uid].append(prov)

    items = [
        AdminUserSummary(
            id=u.id,
            email=u.email,
            role=u.role,
            account_status=u.account_status,
            is_active=u.is_active,
            suspension_reason=u.suspension_reason,
            created_at=u.created_at,
            updated_at=u.updated_at,
            has_password=bool(u.password_hash),
            oauth_providers=oauth_map.get(u.id, []),
        )
        for u in users
    ]

    return AdminUserListResponse(
        items=items,
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/users/{user_id}",
    response_model=AdminUserSummary,
    summary="Get single user details by user ID",
)
def get_admin_user_by_id(
    user_id: str,
    db: Session = Depends(get_db),
    _current_admin: UserDB = Depends(require_admin_user),
):
    """
    Returns sanitized account details for a single user by user ID.
    Returns 404 if the user account does not exist.
    """
    user = db.scalar(select(UserDB).where(UserDB.id == user_id.strip()))
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"User account '{user_id}' not found.",
        )

    oauth_records = db.scalars(
        select(UserOAuthAccountDB.provider).where(UserOAuthAccountDB.user_id == user.id)
    ).all()

    return AdminUserSummary(
        id=user.id,
        email=user.email,
        role=user.role,
        account_status=user.account_status,
        is_active=user.is_active,
        suspension_reason=user.suspension_reason,
        created_at=user.created_at,
        updated_at=user.updated_at,
        has_password=bool(user.password_hash),
        oauth_providers=list(oauth_records),
    )


@router.post(
    "/users/{user_id}/suspend",
    response_model=AdminUserSummary,
    summary="Suspend a user account",
)
def suspend_user(
    user_id: str,
    payload: AdminSuspendUserRequest,
    db: Session = Depends(get_db),
    current_admin: UserDB = Depends(require_admin_user),
):
    """
    Suspends a user account. Immediately revokes access to platform APIs and sign-in.
    Preserves credit balances, subscription records, and video assets.
    """
    service = AdminUserService(db)
    try:
        updated_user = service.suspend_user(
            target_user_id=user_id,
            operator=current_admin,
            reason=payload.reason,
        )
    except AdminUserServiceError as e:
        err_msg = str(e)
        if "restricted from" in err_msg or "Superadministrators cannot" in err_msg:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=err_msg)
        if "does not exist" in err_msg:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=err_msg)
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=err_msg)

    oauth_records = db.scalars(
        select(UserOAuthAccountDB.provider).where(UserOAuthAccountDB.user_id == updated_user.id)
    ).all()

    return AdminUserSummary(
        id=updated_user.id,
        email=updated_user.email,
        role=updated_user.role,
        account_status=updated_user.account_status,
        is_active=updated_user.is_active,
        suspension_reason=updated_user.suspension_reason,
        created_at=updated_user.created_at,
        updated_at=updated_user.updated_at,
        has_password=bool(updated_user.password_hash),
        oauth_providers=list(oauth_records),
    )


@router.post(
    "/users/{user_id}/reactivate",
    response_model=AdminUserSummary,
    summary="Reactivate a suspended user account",
)
def reactivate_user(
    user_id: str,
    payload: AdminReactivateUserRequest = AdminReactivateUserRequest(),
    db: Session = Depends(get_db),
    current_admin: UserDB = Depends(require_admin_user),
):
    """
    Reactivates a suspended user account, restoring platform API access and sign-in.
    """
    service = AdminUserService(db)
    try:
        updated_user = service.reactivate_user(
            target_user_id=user_id,
            operator=current_admin,
            reason=payload.reason,
        )
    except AdminUserServiceError as e:
        err_msg = str(e)
        if "restricted from" in err_msg or "Superadministrators cannot" in err_msg:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=err_msg)
        if "does not exist" in err_msg:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=err_msg)
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=err_msg)

    oauth_records = db.scalars(
        select(UserOAuthAccountDB.provider).where(UserOAuthAccountDB.user_id == updated_user.id)
    ).all()

    return AdminUserSummary(
        id=updated_user.id,
        email=updated_user.email,
        role=updated_user.role,
        account_status=updated_user.account_status,
        is_active=updated_user.is_active,
        suspension_reason=updated_user.suspension_reason,
        created_at=updated_user.created_at,
        updated_at=updated_user.updated_at,
        has_password=bool(updated_user.password_hash),
        oauth_providers=list(oauth_records),
    )


@router.get(
    "/audit-logs",
    response_model=AdminAuditLogListResponse,
    summary="List administrative audit logs with pagination and filters",
)
def list_admin_audit_logs(
    limit: int = Query(20, ge=1, le=100, description="Page limit (1–100)"),
    offset: int = Query(0, ge=0, description="Offset index (>=0)"),
    action: Optional[str] = Query(None, description="Filter by audit action (e.g., 'admin.provision_role')"),
    admin_user_id: Optional[str] = Query(None, description="Filter by initiating admin user ID or 'system:cli_provisioning'"),
    target_user_id: Optional[str] = Query(None, description="Filter by target user ID"),
    db: Session = Depends(get_db),
    _current_admin: UserDB = Depends(require_admin_user),
):
    """
    Returns paginated, immutable administrative audit log records ordered by most recent first.
    Exclusively available to authorized administrators.
    """
    conditions = []

    if action and action.strip():
        conditions.append(AdminAuditLogDB.action == action.strip())

    if admin_user_id and admin_user_id.strip():
        conditions.append(AdminAuditLogDB.admin_user_id == admin_user_id.strip())

    if target_user_id and target_user_id.strip():
        conditions.append(AdminAuditLogDB.target_user_id == target_user_id.strip())

    count_stmt = select(func.count(AdminAuditLogDB.id))
    if conditions:
        count_stmt = count_stmt.where(*conditions)
    total = db.scalar(count_stmt) or 0

    select_stmt = select(AdminAuditLogDB)
    if conditions:
        select_stmt = select_stmt.where(*conditions)
    select_stmt = select_stmt.order_by(AdminAuditLogDB.created_at.desc()).offset(offset).limit(limit)

    logs = list(db.scalars(select_stmt).all())

    items = [
        AdminAuditLogEntry(
            id=log.id,
            admin_user_id=log.admin_user_id,
            target_user_id=log.target_user_id,
            action=log.action,
            reason=log.reason,
            outcome=log.outcome,
            details=log.details or {},
            created_at=log.created_at,
        )
        for log in logs
    ]

    return AdminAuditLogListResponse(
        items=items,
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/video-jobs",
    response_model=AdminVideoJobListResponse,
    summary="List and filter video generation jobs with pagination",
)
def list_admin_video_jobs(
    limit: int = Query(20, ge=1, le=100, description="Page limit (1–100)"),
    offset: int = Query(0, ge=0, description="Offset index (>=0)"),
    status: Optional[str] = Query(None, description="Filter by status ('queued', 'processing', 'completed', 'failed', 'cancelled')"),
    provider: Optional[str] = Query(None, description="Filter by provider (e.g. 'fal-ai', 'replicate')"),
    model: Optional[str] = Query(None, description="Filter by model identifier"),
    user_id: Optional[str] = Query(None, description="Filter by customer / user ID"),
    db: Session = Depends(get_db),
    _current_admin: UserDB = Depends(require_admin_user),
):
    """
    Returns a paginated list of video generation jobs with operational filtering.
    Restricted to authorized administrators. Never exposes prompts or customer media URLs.
    """
    conditions = []

    if status and status.strip():
        conditions.append(VideoJobDB.status == status.strip().lower())

    if provider and provider.strip():
        conditions.append(VideoJobDB.provider.ilike(f"%{provider.strip()}%"))

    if model and model.strip():
        conditions.append(VideoJobDB.model.ilike(f"%{model.strip()}%"))

    if user_id and user_id.strip():
        conditions.append(VideoJobDB.user_id == user_id.strip())

    count_stmt = select(func.count(VideoJobDB.id))
    if conditions:
        count_stmt = count_stmt.where(*conditions)
    total = db.scalar(count_stmt) or 0

    select_stmt = select(VideoJobDB)
    if conditions:
        select_stmt = select_stmt.where(*conditions)
    select_stmt = select_stmt.order_by(VideoJobDB.created_at.desc()).offset(offset).limit(limit)

    jobs = list(db.scalars(select_stmt).all())

    items = [
        AdminVideoJobSummary(
            id=j.id,
            user_id=j.user_id,
            provider=j.provider,
            model=j.model,
            status=j.status,
            duration_seconds=j.duration_seconds,
            error=sanitize_diagnostic(j.error),
            created_at=j.created_at,
            started_at=j.started_at,
            completed_at=j.completed_at,
            latency_ms=j.latency_ms,
            cost_status=j.cost_status,
        )
        for j in jobs
    ]

    return AdminVideoJobListResponse(
        items=items,
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/video-jobs/{job_id}",
    response_model=AdminVideoJobDetail,
    summary="Get single video generation job diagnostic details",
)
def get_admin_video_job_by_id(
    job_id: str,
    db: Session = Depends(get_db),
    _current_admin: UserDB = Depends(require_admin_user),
):
    """
    Returns sanitized operational diagnostic details for a single video generation job.
    Never exposes prompts, input image paths, output video URLs, or credentials.
    """
    clean_id = job_id.strip()
    job = db.scalar(select(VideoJobDB).where(VideoJobDB.id == clean_id))
    if not job:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Video job '{clean_id}' not found.",
        )

    return AdminVideoJobDetail(
        id=job.id,
        user_id=job.user_id,
        provider=job.provider,
        model=job.model,
        status=job.status,
        duration_seconds=job.duration_seconds,
        error=sanitize_diagnostic(job.error),
        cost_status=job.cost_status,
        estimated_cost_usd_micros=job.estimated_cost_usd_micros,
        actual_cost_usd_micros=job.actual_cost_usd_micros,
        latency_ms=job.latency_ms,
        provider_request_id=sanitize_diagnostic(job.provider_request_id),
        created_at=job.created_at,
        started_at=job.started_at,
        completed_at=job.completed_at,
    )


@router.get(
    "/media-jobs",
    response_model=AdminMediaJobListResponse,
    summary="List image, audio, or avatar generation jobs for operational monitoring",
)
def list_admin_media_jobs(
    media_type: str = Query("image", pattern="^(image|audio|avatar)$"),
    status_filter: Optional[str] = Query(None, alias="status"),
    limit: int = Query(25, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    _current_admin: UserDB = Depends(require_admin_user),
):
    model_map = {
        "image": ImageJobDB,
        "audio": AudioJobDB,
        "avatar": AvatarJobDB,
    }
    model_cls = model_map[media_type]

    base_stmt = select(model_cls)
    count_stmt = select(func.count(model_cls.id))
    if status_filter and status_filter.strip():
        clean_status = status_filter.strip().lower()
        base_stmt = base_stmt.where(model_cls.status == clean_status)
        count_stmt = count_stmt.where(model_cls.status == clean_status)

    total = db.scalar(count_stmt) or 0
    rows = list(
        db.scalars(
            base_stmt.order_by(model_cls.created_at.desc()).limit(limit).offset(offset)
        ).all()
    )

    items: List[AdminMediaJobSummary] = []
    for row in rows:
        if media_type == "image":
            detail_label = f"{row.aspect_ratio} · {row.quality_tier} · x{row.num_images}"
        elif media_type == "audio":
            detail_label = f"{row.category} · {row.duration_seconds}s"
        else:
            detail_label = f"{row.input_mode} · {row.duration_seconds}s"

        cost_micros = row.actual_cost_usd_micros or row.estimated_cost_usd_micros or 0
        credits_micros = row.charged_credits_micros or 0

        items.append(
            AdminMediaJobSummary(
                id=row.id,
                media_type=media_type,
                user_id=row.user_id,
                provider=row.provider,
                model=row.model,
                status=row.status,
                detail_label=detail_label,
                charged_credits=int(round(credits_micros / MICROCREDITS_PER_CREDIT)),
                provider_cost_usd=round(cost_micros / 1_000_000.0, 4),
                latency_ms=row.latency_ms,
                error=sanitize_diagnostic(row.error),
                created_at=row.created_at,
                completed_at=row.completed_at,
            )
        )

    return AdminMediaJobListResponse(
        items=items,
        total=int(total),
        limit=limit,
        offset=offset,
    )


@router.post(
    "/users/{user_id}/grant-credits",
    response_model=AdminGrantCreditsResponse,
    summary="Grant bonus or support credits to a user account (audited)",
)
def grant_admin_user_credits(
    user_id: str,
    payload: AdminGrantCreditsRequest,
    db: Session = Depends(get_db),
    current_admin: UserDB = Depends(require_admin_user),
):
    clean_user_id = user_id.strip()
    target = db.scalar(select(UserDB).where(UserDB.id == clean_user_id))
    if not target:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"User '{clean_user_id}' not found.",
        )

    credit_service = CreditService(db)
    amount_micros = payload.credits * MICROCREDITS_PER_CREDIT
    grant_ref = f"admin-grant-{uuid4().hex[:12]}"
    credit_service.grant_credits(
        user_id=target.id,
        amount_microcredits=amount_micros,
        entry_type="admin_grant",
        reference_id=grant_ref,
        description=f"Admin grant ({payload.credits} cr): {payload.reason.strip()}",
    )

    audit_id = f"audlog_{uuid4().hex[:16]}"
    audit_entry = AdminAuditLogDB(
        id=audit_id,
        admin_user_id=current_admin.id,
        target_user_id=target.id,
        action="admin.grant_credits",
        reason=payload.reason.strip(),
        outcome="success",
        details={
            "granted_credits": payload.credits,
            "reference_id": grant_ref,
        },
    )
    db.add(audit_entry)
    db.commit()

    new_balance_micros = credit_service.get_balance(target.id)
    return AdminGrantCreditsResponse(
        user_id=target.id,
        granted_credits=payload.credits,
        new_balance_credits=int(round(new_balance_micros / MICROCREDITS_PER_CREDIT)),
        audit_log_id=audit_id,
        message=f"Granted {payload.credits} credits to {target.email}.",
    )
