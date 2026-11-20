"""FastAPI administrative endpoints for provider and video model management.

Protected by `require_admin_user` authorization.
Never returns or accepts plaintext provider secrets.
"""

from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from backend.api.admin_model_schemas import (
    ArchiveModelRequest,
    CreateModelRequest,
    ManagedModelDetail,
    ManagedModelListResponse,
    ManagedModelSummary,
    ModelValidationResponse,
    ProviderListResponse,
    ProviderSummary,
    ProviderValidationResponse,
    ReplaceModelRequest,
    ToggleModelStatusRequest,
    UpdateModelRequest,
)
from backend.auth.dependencies import require_admin_user
from backend.database.connection import get_db
from backend.database.models import UserDB
from backend.services.model_management_service import (
    ModelDependencyError,
    ModelManagementError,
    ModelManagementService,
    ModelNotFoundError,
)

router = APIRouter(
    prefix="/api/v1/admin",
    tags=["admin-models"],
    dependencies=[Depends(require_admin_user)],
)


# =============================================================================
# PROVIDER MANAGEMENT
# =============================================================================

@router.get(
    "/providers",
    response_model=ProviderListResponse,
    summary="List configured video providers and their operational status",
)
def list_providers(
    include_retired: bool = Query(False, description="Include retired legacy providers"),
    db: Session = Depends(get_db),
    _current_admin: UserDB = Depends(require_admin_user),
):
    service = ModelManagementService(db)
    providers = service.list_providers(include_retired=include_retired)
    return ProviderListResponse(providers=[ProviderSummary(**p) for p in providers])


@router.post(
    "/providers/{provider_id}/validate",
    response_model=ProviderValidationResponse,
    summary="Validate provider credentials and connectivity without paid generation calls",
)
def validate_provider(
    provider_id: str,
    db: Session = Depends(get_db),
    _current_admin: UserDB = Depends(require_admin_user),
):
    service = ModelManagementService(db)
    try:
        res = service.validate_provider(provider_id)
        return ProviderValidationResponse(
            provider_id=provider_id,
            valid=res["valid"],
            status=res["status"],
            message=res["message"],
            details=res.get("details", {}),
        )
    except ModelManagementError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


# =============================================================================
# MODEL REGISTRY
# =============================================================================

@router.get(
    "/models",
    response_model=ManagedModelListResponse,
    summary="List managed video models with filtering, search, and pagination",
)
def list_models(
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    search: Optional[str] = Query(None, description="Search by model ID, display name, or endpoint"),
    provider: Optional[str] = Query(None, description="Filter by provider ('fal', 'heygen', 'huggingface')"),
    status_filter: Optional[str] = Query(None, alias="status", description="'active', 'disabled', or 'archived'"),
    mode: Optional[str] = Query(None, description="Filter by generation mode"),
    db: Session = Depends(get_db),
    _current_admin: UserDB = Depends(require_admin_user),
):
    service = ModelManagementService(db)
    table_available = service.is_table_available()
    warning_msg = (
        None
        if table_available
        else "Database table 'managed_video_models' is not initialized. Baseline models remain active."
    )

    models, total = service.list_models(
        search=search,
        provider=provider,
        status=status_filter,
        mode=mode,
        limit=limit,
        offset=offset,
    )
    items = [
        ManagedModelSummary(
            id=m.id,
            provider_id=m.provider_id,
            external_model_id=m.external_model_id,
            external_image_model_id=m.external_image_model_id,
            display_name=m.display_name,
            description=m.description,
            generation_modes=m.generation_modes or [],
            supported_durations=m.supported_durations or [],
            supported_resolutions=m.supported_resolutions or [],
            supported_aspect_ratios=m.supported_aspect_ratios or [],
            supports_audio=m.supports_audio,
            supports_dialogue=m.supports_dialogue,
            supports_reference_images=m.supports_reference_images,
            pricing_type=m.pricing_type,
            price_unit=m.price_unit,
            base_price_usd_micros=m.base_price_usd_micros,
            promotional_price_usd_micros=m.promotional_price_usd_micros,
            promo_expires_at=m.promo_expires_at,
            is_enabled=m.is_enabled,
            is_archived=m.is_archived,
            validation_status=m.validation_status,
            validation_message=m.validation_message,
            replaced_by_model_id=m.replaced_by_model_id,
            created_at=m.created_at,
            updated_at=m.updated_at,
        )
        for m in models
    ]
    return ManagedModelListResponse(
        items=items,
        total=total,
        limit=limit,
        offset=offset,
        warning=warning_msg,
    )


@router.get(
    "/models/{model_id}",
    response_model=ManagedModelDetail,
    summary="Get comprehensive details and job reference count for a model",
)
def get_model(
    model_id: str,
    db: Session = Depends(get_db),
    _current_admin: UserDB = Depends(require_admin_user),
):
    service = ModelManagementService(db)
    try:
        m = service.get_model(model_id)
        jobs_count = service.get_historical_jobs_count(m)
        return ManagedModelDetail(
            id=m.id,
            provider_id=m.provider_id,
            external_model_id=m.external_model_id,
            external_image_model_id=m.external_image_model_id,
            display_name=m.display_name,
            description=m.description,
            generation_modes=m.generation_modes or [],
            input_types=m.input_types or ["text"],
            supported_durations=m.supported_durations or [],
            supported_resolutions=m.supported_resolutions or [],
            supported_aspect_ratios=m.supported_aspect_ratios or [],
            supports_audio=m.supports_audio,
            supports_dialogue=m.supports_dialogue,
            supports_reference_images=m.supports_reference_images,
            adapter_config=m.adapter_config or {},
            pricing_type=m.pricing_type,
            price_unit=m.price_unit,
            billing_quantity=m.billing_quantity,
            base_price_usd_micros=m.base_price_usd_micros,
            rates_by_resolution=m.rates_by_resolution or {},
            rates_by_audio=m.rates_by_audio or {},
            promotional_price_usd_micros=m.promotional_price_usd_micros,
            promo_expires_at=m.promo_expires_at,
            is_enabled=m.is_enabled,
            is_archived=m.is_archived,
            validation_status=m.validation_status,
            validation_message=m.validation_message,
            replaced_by_model_id=m.replaced_by_model_id,
            created_at=m.created_at,
            updated_at=m.updated_at,
            historical_jobs_count=jobs_count,
        )
    except ModelNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))


@router.post(
    "/models",
    response_model=ManagedModelDetail,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new video model configuration",
)
def create_model(
    payload: CreateModelRequest,
    db: Session = Depends(get_db),
    current_admin: UserDB = Depends(require_admin_user),
):
    service = ModelManagementService(db)
    try:
        m = service.create_model(payload.model_dump(), operator=current_admin)
        return get_model(m.id, db=db, _current_admin=current_admin)
    except ModelManagementError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.put(
    "/models/{model_id}",
    response_model=ManagedModelDetail,
    summary="Update supported properties of an existing model configuration",
)
def update_model(
    model_id: str,
    payload: UpdateModelRequest,
    db: Session = Depends(get_db),
    current_admin: UserDB = Depends(require_admin_user),
):
    service = ModelManagementService(db)
    try:
        m = service.update_model(model_id, payload.model_dump(exclude_unset=True), operator=current_admin)
        return get_model(m.id, db=db, _current_admin=current_admin)
    except ModelNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except ModelManagementError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post(
    "/models/{model_id}/status",
    response_model=ManagedModelSummary,
    summary="Enable or disable a model for customer generation",
)
def toggle_model_status(
    model_id: str,
    payload: ToggleModelStatusRequest,
    db: Session = Depends(get_db),
    current_admin: UserDB = Depends(require_admin_user),
):
    service = ModelManagementService(db)
    try:
        m = service.toggle_model_status(model_id, payload.is_enabled, payload.reason, operator=current_admin)
        return ManagedModelSummary(**m.__dict__)
    except ModelNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except ModelManagementError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post(
    "/models/{model_id}/archive",
    response_model=ManagedModelSummary,
    summary="Archive a model to retire it from future generation while preserving history",
)
def archive_model(
    model_id: str,
    payload: ArchiveModelRequest,
    db: Session = Depends(get_db),
    current_admin: UserDB = Depends(require_admin_user),
):
    service = ModelManagementService(db)
    try:
        m = service.archive_model(model_id, payload.reason, operator=current_admin)
        return ManagedModelSummary(**m.__dict__)
    except ModelNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except ModelManagementError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post(
    "/models/{model_id}/replace",
    response_model=ManagedModelSummary,
    summary="Guided model replacement workflow with capability validation",
)
def replace_model(
    model_id: str,
    payload: ReplaceModelRequest,
    db: Session = Depends(get_db),
    current_admin: UserDB = Depends(require_admin_user),
):
    service = ModelManagementService(db)
    try:
        source, _ = service.replace_model(
            model_id=model_id,
            replacement_model_id=payload.replacement_model_id,
            reason=payload.reason,
            operator=current_admin,
        )
        return ManagedModelSummary(**source.__dict__)
    except ModelNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except ModelManagementError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.delete(
    "/models/{model_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Permanently delete an unused model (blocked if referenced by video jobs)",
)
def delete_model(
    model_id: str,
    db: Session = Depends(get_db),
    current_admin: UserDB = Depends(require_admin_user),
):
    service = ModelManagementService(db)
    try:
        service.delete_model(model_id, operator=current_admin)
        return None
    except ModelNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except ModelDependencyError as e:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(e))
    except ModelManagementError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
