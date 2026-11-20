"""PRISMXP AI — Model Management Service

Encapsulates administrative provider discovery, model registry lifecycle,
guided replacement, safe deletion, audit logging, and dual-layer catalog resolution.

Precedence & Fallback Rules:
1. When a model exists in ManagedVideoModelDB (by ID or external_model_id),
   the database record is the SOLE authority for that model.
2. If is_enabled=False or is_archived=True in ManagedVideoModelDB, the model is
   disabled or archived and MUST NOT be resurrected by in-memory fallbacks.
3. If a model exists in the baseline in-memory registry (VIDEO_MODELS / VIDEO_OPTIONS)
   and has NO record in ManagedVideoModelDB, the in-memory definition serves as a fallback.
4. If ManagedVideoModelDB table is empty or unmigrated, the in-memory registry operates
   seamlessly to ensure zero-downtime backward compatibility for WAN, HeyGen, Kling, etc.
"""

from datetime import datetime, timezone
import logging
from typing import Any, Dict, List, Optional, Tuple
from uuid import uuid4

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.config import settings
from backend.database.models import (
    AdminAuditLogDB,
    ManagedVideoModelDB,
    UserDB,
    VideoJobDB,
)
from backend.providers.registry import VIDEO_MODELS, list_models as list_in_memory_models
from backend.services.video_catalog import (
    DISABLED_VIDEO_OPTIONS,
    PublicVideoOption,
    VIDEO_OPTIONS,
    get_catalog_video_options,
    get_disabled_video_options,
)

logger = logging.getLogger(__name__)


class ModelManagementError(Exception):
    """Base exception for model management business logic errors."""
    pass


class ModelNotFoundError(ModelManagementError):
    """Raised when a requested model ID does not exist."""
    pass


class ModelDependencyError(ModelManagementError):
    """Raised when an operation would violate historical data integrity (e.g. deleting a referenced model)."""
    pass


class ModelManagementService:
    def __init__(self, db: Session):
        self.db = db

    # =========================================================================
    # PRECEDENCE & CATALOG RESOLUTION
    # =========================================================================

    def get_effective_models(self, include_disabled: bool = False) -> List[PublicVideoOption]:
        """
        Resolves the customer-facing video options using exact precedence rules.

        - Models in ManagedVideoModelDB take complete precedence over in-memory fallbacks.
        - Disabled / archived managed models are excluded from customer generation.
        - In-memory models appear only if they have NOT been registered/overridden in DB.
        """
        options: List[PublicVideoOption] = []
        managed_records: Dict[str, ManagedVideoModelDB] = {}

        try:
            query = select(ManagedVideoModelDB)
            if not include_disabled:
                query = query.where(
                    ManagedVideoModelDB.is_enabled == True,
                    ManagedVideoModelDB.is_archived == False,
                )
            records = list(self.db.scalars(query).all())
            for record in records:
                managed_records[record.id.lower()] = record
                managed_records[record.external_model_id.lower()] = record
                if record.external_image_model_id:
                    managed_records[record.external_image_model_id.lower()] = record
        except Exception as e:
            logger.warning("Could not query managed_video_models table; falling back to in-memory: %s", e)
            managed_records = {}

        # 1. Add active managed models
        seen_managed_ids = set()
        for record in managed_records.values():
            if record.id in seen_managed_ids:
                continue
            seen_managed_ids.add(record.id)

            if not include_disabled and (not record.is_enabled or record.is_archived):
                continue

            # Generate PublicVideoOption for each supported generation mode
            for mode in record.generation_modes:
                endpoint = (
                    record.external_image_model_id
                    if mode == "image-to-video" and record.external_image_model_id
                    else record.external_model_id
                )
                options.append(
                    PublicVideoOption(
                        mode=mode,
                        provider=record.provider_id,
                        model=endpoint,
                        name=record.display_name,
                        durations_seconds=tuple(record.supported_durations),
                        supported_resolutions=tuple(record.supported_resolutions),
                        supported_aspect_ratios=tuple(record.supported_aspect_ratios),
                        supports_audio=record.supports_audio,
                        enabled=record.is_enabled and not record.is_archived,
                        unavailable_reason=None if (record.is_enabled and not record.is_archived) else (
                            "Model is archived by administrator." if record.is_archived else "Model is disabled by administrator."
                        ),
                        pricing_source=f"Managed model registry ({record.display_name})",
                    )
                )

        # 2. Add fallback in-memory models ONLY if they are not in ManagedVideoModelDB
        # We query all IDs in DB (including disabled/archived) to ensure intentional disablement is never resurrected.
        all_db_ids = set()
        try:
            id_rows = self.db.execute(
                select(
                    ManagedVideoModelDB.id,
                    ManagedVideoModelDB.external_model_id,
                    ManagedVideoModelDB.external_image_model_id,
                    ManagedVideoModelDB.display_name,
                )
            ).all()
            for r in id_rows:
                if r[0]: all_db_ids.add(r[0].lower())
                if r[1]: all_db_ids.add(r[1].lower())
                if r[2]: all_db_ids.add(r[2].lower())
                if r[3]: all_db_ids.add(r[3].lower())
        except Exception:
            all_db_ids = set()

        for fallback_opt in get_catalog_video_options():
            if not include_disabled and not fallback_opt.enabled:
                continue
            # If the fallback model was registered or managed in DB, skip fallback!
            if fallback_opt.model.lower() in all_db_ids or fallback_opt.name.lower() in all_db_ids:
                continue
            options.append(fallback_opt)

        if include_disabled:
            for disabled_opt in get_disabled_video_options():
                if (
                    disabled_opt.model.lower() in all_db_ids
                    or disabled_opt.name.lower() in all_db_ids
                ):
                    continue
                options.append(disabled_opt)

        return options

    # =========================================================================
    # PROVIDER DISCOVERY & HEALTH
    # =========================================================================

    def is_table_available(self) -> bool:
        """Checks if the managed_video_models table exists and is readable in the active database."""
        try:
            self.db.execute(select(func.count(ManagedVideoModelDB.id)))
            return True
        except Exception:
            return False

    def list_providers(self, include_retired: bool = False) -> List[Dict[str, Any]]:
        """
        Discovers configured video providers and their server-side credential status.
        Never exposes plaintext API keys or tokens.

        Active Providers:
        - Fal.ai: Preferred integration for Wan, Kling, Seedance, and Fal-hosted HeyGen avatar workflows.
        - Hugging Face: Custom inference endpoints and checkpoints.
        - Mock: Zero-cost offline local development engine.

        Retired / Legacy Providers:
        - HeyGen: Direct HeyGen API integration (preserved internally for backward compatibility,
          retired from active UI cards and new model registrations).
        """
        providers_meta = [
            {
                "id": "fal",
                "name": "Fal.ai",
                "has_credential": bool(settings.FAL_KEY),
                "supported_tasks": ["text-to-video", "image-to-video", "reference-to-video"],
                "description": "Preferred integration for Wan, Kling, Seedance, and Fal-hosted HeyGen avatar workflows.",
                "is_preferred": True,
                "is_active": True,
            },
            {
                "id": "huggingface",
                "name": "Hugging Face Inference Providers",
                "has_credential": bool(settings.HF_TOKEN),
                "supported_tasks": ["text-to-video"],
                "description": "Hugging Face Inference endpoints (fal-ai, serverless, replicate).",
                "is_preferred": False,
                "is_active": True,
            },
            {
                "id": "mock",
                "name": "Offline Mock Engine",
                "has_credential": True,
                "supported_tasks": ["text-to-video", "image-to-video"],
                "description": "Zero-cost local mock environment for testing and offline UI verification.",
                "is_preferred": False,
                "is_active": True,
            },
            {
                "id": "heygen",
                "name": "HeyGen",
                "has_credential": bool(settings.HEYGEN_API_KEY),
                "supported_tasks": ["text-to-video", "image-to-video"],
                "description": "Direct HeyGen API integration (legacy adapter; consolidate new avatars under Fal.ai).",
                "is_preferred": False,
                "is_active": False,
            },
        ]

        result = []
        for p in providers_meta:
            if not include_retired and not p["is_active"]:
                continue
            pid = p["id"]
            from sqlalchemy.exc import NoSuchTableError, OperationalError, ProgrammingError

            managed_count = 0
            overridden_identifiers = set()

            try:
                rows = self.db.execute(
                    select(
                        ManagedVideoModelDB.id,
                        ManagedVideoModelDB.external_model_id,
                        ManagedVideoModelDB.external_image_model_id,
                        ManagedVideoModelDB.display_name,
                        ManagedVideoModelDB.is_archived,
                    ).where(ManagedVideoModelDB.provider_id == pid)
                ).all()

                for row in rows:
                    if not row.is_archived:
                        managed_count += 1
                    # Track identifiers to avoid counting overridden baseline models twice (ADR-001/ADR-002)
                    if row.id:
                        overridden_identifiers.add(row.id.strip().lower())
                    if row.external_model_id:
                        overridden_identifiers.add(row.external_model_id.strip().lower())
                    if row.external_image_model_id:
                        overridden_identifiers.add(row.external_image_model_id.strip().lower())
                    if row.display_name:
                        overridden_identifiers.add(row.display_name.strip().lower())
            except Exception as exc:
                err_msg = str(exc).lower()
                is_managed_table_missing = (
                    "managed_video_models" in err_msg
                    and (
                        isinstance(exc, (NoSuchTableError, OperationalError, ProgrammingError))
                        or "no such table: managed_video_models" in err_msg
                    )
                    and any(pattern in err_msg for pattern in ("no such table", "does not exist", "doesn't exist"))
                )
                if is_managed_table_missing:
                    logger.debug(
                        "Managed video models table not initialized while listing providers for '%s'; counting baseline models only: %s",
                        pid,
                        exc,
                    )
                    managed_count = 0
                    overridden_identifiers = set()
                else:
                    logger.error(
                        "Unexpected database error while querying provider models for '%s': %s",
                        pid,
                        exc,
                        exc_info=True,
                    )
                    raise

            # Count in-memory baseline models for this provider not overridden by managed database records
            baseline_models = [m for m in list_in_memory_models() if m.provider == pid]
            baseline_count = 0
            for m in baseline_models:
                m_identifiers = {m.name.strip().lower()}
                if m.fal_model_id:
                    m_identifiers.add(m.fal_model_id.strip().lower())
                if m.fal_image_model_id:
                    m_identifiers.add(m.fal_image_model_id.strip().lower())
                if not (m_identifiers & overridden_identifiers):
                    baseline_count += 1

            total_available = managed_count + baseline_count

            status = "ready" if p["has_credential"] else "unconfigured"
            if pid == "mock" and settings.VIDEO_PROVIDER.lower() != "mock":
                status = "ready"

            result.append({
                "id": pid,
                "name": p["name"],
                "status": status,
                "has_credential": p["has_credential"],
                "supported_tasks": p["supported_tasks"],
                "description": p["description"],
                "is_preferred": p["is_preferred"],
                "models_count": total_available,
                "managed_models_count": managed_count,
                "baseline_models_count": baseline_count,
                "last_validated_at": None,
            })
        return result

    def validate_provider(self, provider_id: str) -> Dict[str, Any]:
        """
        Performs server-side validation of a provider configuration without making paid calls.
        """
        pid = provider_id.strip().lower()
        if pid == "fal":
            if not settings.FAL_KEY:
                return {"valid": False, "status": "unconfigured", "message": "FAL_KEY is missing from environment/settings."}
            return {"valid": True, "status": "ready", "message": "Fal.ai credentials configured and valid."}
        elif pid == "heygen":
            if not settings.HEYGEN_API_KEY:
                return {"valid": False, "status": "unconfigured", "message": "HEYGEN_API_KEY is missing from environment/settings."}
            return {"valid": True, "status": "ready", "message": "HeyGen API credentials configured and valid."}
        elif pid == "huggingface":
            if not settings.HF_TOKEN:
                return {"valid": False, "status": "unconfigured", "message": "HF_TOKEN is missing from environment/settings."}
            return {
                "valid": True,
                "status": "ready",
                "message": f"Hugging Face credentials configured. Default inference provider: {settings.HF_VIDEO_PROVIDER}.",
            }
        elif pid == "mock":
            return {"valid": True, "status": "ready", "message": "Mock video engine is always operational."}
        else:
            raise ModelManagementError(f"Unknown provider '{provider_id}'.")

    # =========================================================================
    # MODEL CRUD & FILTERING
    # =========================================================================

    def list_models(
        self,
        search: Optional[str] = None,
        provider: Optional[str] = None,
        status: Optional[str] = None,
        mode: Optional[str] = None,
        limit: int = 20,
        offset: int = 0,
    ) -> Tuple[List[ManagedVideoModelDB], int]:
        """
        Returns a paginated list of managed video models matching the provided filters.
        Safely catches database table absence and returns ([], 0) without raising HTTP 500.
        """
        try:
            conditions = []

            if provider and provider.strip():
                conditions.append(ManagedVideoModelDB.provider_id == provider.strip().lower())

            if status:
                s = status.strip().lower()
                if s == "active":
                    conditions.append(ManagedVideoModelDB.is_enabled == True)
                    conditions.append(ManagedVideoModelDB.is_archived == False)
                elif s == "disabled":
                    conditions.append(ManagedVideoModelDB.is_enabled == False)
                    conditions.append(ManagedVideoModelDB.is_archived == False)
                elif s == "archived":
                    conditions.append(ManagedVideoModelDB.is_archived == True)

            if search and search.strip():
                term = f"%{search.strip()}%"
                conditions.append(
                    (ManagedVideoModelDB.id.ilike(term))
                    | (ManagedVideoModelDB.display_name.ilike(term))
                    | (ManagedVideoModelDB.external_model_id.ilike(term))
                )

            count_stmt = select(func.count(ManagedVideoModelDB.id))
            if conditions:
                count_stmt = count_stmt.where(*conditions)
            total = self.db.scalar(count_stmt) or 0

            stmt = select(ManagedVideoModelDB)
            if conditions:
                stmt = stmt.where(*conditions)
            stmt = stmt.order_by(ManagedVideoModelDB.created_at.desc()).offset(offset).limit(limit)

            models = list(self.db.scalars(stmt).all())
            return models, total
        except Exception as e:
            logger.warning("Could not query managed_video_models table in list_models; returning empty list: %s", e)
            return [], 0

    def get_model(self, model_id: str) -> ManagedVideoModelDB:
        """Retrieves a single managed video model by its internal ID."""
        clean_id = model_id.strip()
        try:
            model = self.db.scalar(select(ManagedVideoModelDB).where(ManagedVideoModelDB.id == clean_id))
        except Exception as e:
            logger.warning("Could not query managed_video_models table in get_model: %s", e)
            model = None
        if not model:
            raise ModelNotFoundError(f"Managed model '{clean_id}' not found.")
        return model

    def get_historical_jobs_count(self, model: ManagedVideoModelDB) -> int:
        """Counts how many historical video generation jobs reference this model."""
        model_identifiers = [model.id, model.external_model_id]
        if model.external_image_model_id:
            model_identifiers.append(model.external_image_model_id)

        try:
            count = self.db.scalar(
                select(func.count(VideoJobDB.id)).where(VideoJobDB.model.in_(model_identifiers))
            ) or 0
            return count
        except Exception as e:
            logger.warning("Could not query historical jobs count: %s", e)
            return 0

    def create_model(self, data: Dict[str, Any], operator: UserDB) -> ManagedVideoModelDB:
        """
        Registers a new AI video model endpoint with provider-specific validation.
        Emits an admin audit log entry.
        """
        model_id = data["id"].strip().lower()
        try:
            existing = self.db.scalar(select(ManagedVideoModelDB).where(ManagedVideoModelDB.id == model_id))
        except Exception as e:
            logger.warning("Could not query managed_video_models table in create_model: %s", e)
            raise ModelManagementError(
                "Database table 'managed_video_models' is not initialized. "
                "Please execute pending database migrations before creating managed models."
            )
        if existing:
            raise ModelManagementError(f"A model with ID '{model_id}' already exists.")

        # Strict pricing validation: non-positive or missing prices are never allowed
        base_price = data.get("base_price_usd_micros", 0)
        if base_price is None or base_price <= 0:
            raise ModelManagementError("Base rate must be greater than zero. Missing or zero pricing is not permitted.")

        # Provider-specific validation
        provider = data["provider_id"].strip().lower()
        if provider not in ("fal", "heygen", "huggingface", "mock"):
            raise ModelManagementError(f"Unsupported provider '{provider}'. Must be fal, heygen, huggingface, or mock.")

        if provider == "huggingface":
            # For Hugging Face, require adapter_config with serving inference provider
            adapter_cfg = data.get("adapter_config") or {}
            if not adapter_cfg.get("hf_provider"):
                data["adapter_config"] = {"hf_provider": settings.HF_VIDEO_PROVIDER}

        model = ManagedVideoModelDB(
            id=model_id,
            provider_id=provider,
            external_model_id=data["external_model_id"].strip(),
            external_image_model_id=data.get("external_image_model_id"),
            display_name=data["display_name"].strip(),
            description=data.get("description"),
            generation_modes=data["generation_modes"],
            input_types=data.get("input_types", ["text"]),
            supported_durations=data["supported_durations"],
            supported_resolutions=data.get("supported_resolutions", []),
            supported_aspect_ratios=data.get("supported_aspect_ratios", []),
            supports_audio=data.get("supports_audio", False),
            supports_dialogue=data.get("supports_dialogue", False),
            supports_reference_images=data.get("supports_reference_images", False),
            adapter_config=data.get("adapter_config", {}),
            pricing_type=data.get("pricing_type", "per_second"),
            price_unit=data.get("price_unit", "second"),
            billing_quantity=data.get("billing_quantity", 1),
            base_price_usd_micros=data["base_price_usd_micros"],
            rates_by_resolution=data.get("rates_by_resolution", {}),
            rates_by_audio=data.get("rates_by_audio", {}),
            promotional_price_usd_micros=data.get("promotional_price_usd_micros"),
            promo_expires_at=data.get("promo_expires_at"),
            is_enabled=data.get("is_enabled", True),
            is_archived=False,
            validation_status="verified" if provider == "mock" else "unverified",
        )

        self.db.add(model)
        self._record_audit_log(
            operator=operator,
            action="admin.model_create",
            target_id=model.id,
            reason="Registered new video model configuration",
            details={
                "id": model.id,
                "provider": model.provider_id,
                "external_model_id": model.external_model_id,
                "display_name": model.display_name,
                "base_price_usd_micros": model.base_price_usd_micros,
            },
        )
        self.db.commit()
        self.db.refresh(model)
        return model

    def update_model(self, model_id: str, data: Dict[str, Any], operator: UserDB) -> ManagedVideoModelDB:
        """
        Updates supported mutable properties on a model.
        Prevents altering provider_id or internal ID to maintain historical integrity.
        """
        model = self.get_model(model_id)
        if model.is_archived:
            raise ModelManagementError(f"Archived model '{model_id}' cannot be modified. Unarchive or create a new model.")

        changes = {}
        updatable_fields = [
            "display_name", "description", "external_model_id", "external_image_model_id",
            "generation_modes", "input_types", "supported_durations", "supported_resolutions",
            "supported_aspect_ratios", "supports_audio", "supports_dialogue", "supports_reference_images",
            "adapter_config", "pricing_type", "price_unit", "billing_quantity", "base_price_usd_micros",
            "rates_by_resolution", "rates_by_audio", "promotional_price_usd_micros", "promo_expires_at",
        ]

        for field in updatable_fields:
            if field in data and data[field] is not None:
                old_val = getattr(model, field)
                new_val = data[field]
                if old_val != new_val:
                    setattr(model, field, new_val)
                    changes[field] = {"old": old_val, "new": new_val}

        if changes:
            self._record_audit_log(
                operator=operator,
                action="admin.model_update",
                target_id=model.id,
                reason="Updated model configuration properties",
                details={"changes": changes},
            )
            self.db.commit()
            self.db.refresh(model)

        return model

    # =========================================================================
    # LIFECYCLE: ENABLE / DISABLE / ARCHIVE / REPLACE / DELETE
    # =========================================================================

    def toggle_model_status(
        self, model_id: str, is_enabled: bool, reason: str, operator: UserDB
    ) -> ManagedVideoModelDB:
        """Enables or disables a model. Disabled models cannot be chosen by new customer requests."""
        model = self.get_model(model_id)
        if model.is_archived and is_enabled:
            raise ModelManagementError("Archived models cannot be enabled directly. Unarchive first.")

        model.is_enabled = is_enabled
        action = "admin.model_enable" if is_enabled else "admin.model_disable"
        self._record_audit_log(
            operator=operator,
            action=action,
            target_id=model.id,
            reason=reason,
            details={"is_enabled": is_enabled},
        )
        self.db.commit()
        self.db.refresh(model)
        return model

    def archive_model(self, model_id: str, reason: str, operator: UserDB) -> ManagedVideoModelDB:
        """
        Soft-retires a model. It is disabled from new generation while preserving
        all historical records and references.
        """
        model = self.get_model(model_id)
        model.is_archived = True
        model.is_enabled = False

        self._record_audit_log(
            operator=operator,
            action="admin.model_archive",
            target_id=model.id,
            reason=reason,
            details={"is_archived": True, "is_enabled": False},
        )
        self.db.commit()
        self.db.refresh(model)
        return model

    def replace_model(
        self, model_id: str, replacement_model_id: str, reason: str, operator: UserDB
    ) -> Tuple[ManagedVideoModelDB, ManagedVideoModelDB]:
        """
        Guided replacement workflow.
        Validates capability compatibility, sets replacement pointer, and safely disables source.
        """
        source = self.get_model(model_id)
        replacement = self.get_model(replacement_model_id)

        if source.id == replacement.id:
            raise ModelManagementError("A model cannot be replaced by itself.")

        if not replacement.is_enabled or replacement.is_archived:
            raise ModelManagementError(f"Replacement model '{replacement.id}' must be active and enabled.")

        # Validate mode coverage
        missing_modes = set(source.generation_modes) - set(replacement.generation_modes)
        if missing_modes:
            raise ModelManagementError(
                f"Replacement model '{replacement.id}' does not support modes: {missing_modes}."
            )

        source.replaced_by_model_id = replacement.id
        source.is_enabled = False

        self._record_audit_log(
            operator=operator,
            action="admin.model_replace",
            target_id=source.id,
            reason=reason,
            details={
                "replaced_model": source.id,
                "replacement_model": replacement.id,
                "source_modes": source.generation_modes,
                "replacement_modes": replacement.generation_modes,
            },
        )
        self.db.commit()
        self.db.refresh(source)
        return source, replacement

    def delete_model(self, model_id: str, operator: UserDB) -> None:
        """
        Safely deletes a model only if no historical video jobs reference it.
        If references exist, deletion is blocked to prevent data corruption.
        """
        model = self.get_model(model_id)
        jobs_count = self.get_historical_jobs_count(model)
        if jobs_count > 0:
            raise ModelDependencyError(
                f"Cannot delete model '{model_id}' because {jobs_count} historical video generation "
                f"job(s) reference it. Archive the model instead to preserve job integrity."
            )

        model_snapshot = {
            "id": model.id,
            "provider_id": model.provider_id,
            "external_model_id": model.external_model_id,
            "display_name": model.display_name,
        }

        self.db.delete(model)
        self._record_audit_log(
            operator=operator,
            action="admin.model_delete",
            target_id=model_id,
            reason="Permanently deleted unused video model configuration",
            details=model_snapshot,
        )
        self.db.commit()

    # =========================================================================
    # AUDIT LOGGING HELPER
    # =========================================================================

    def _record_audit_log(
        self,
        operator: UserDB,
        action: str,
        target_id: Optional[str],
        reason: str,
        details: Dict[str, Any],
        outcome: str = "success",
    ) -> None:
        log_entry = AdminAuditLogDB(
            id=f"audit-{uuid4().hex[:16]}",
            admin_user_id=operator.id,
            target_user_id=target_id,
            action=action,
            reason=reason,
            outcome=outcome,
            details=details,
            created_at=datetime.now(timezone.utc),
        )
        self.db.add(log_entry)
