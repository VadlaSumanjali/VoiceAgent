"""Repository dependency container supporting swappable local and RLS cloud backends."""

from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from app.core.config import Settings
from app.repositories.interfaces import (
    ApprovalRepository,
    AuditLogRepository,
    CalendarRepository,
    ConversationRepository,
    EmailRepository,
    FitnessRepository,
    HabitRepository,
    IdempotencyRepository,
    IntegrationRepository,
    NotificationRepository,
    NutritionRepository,
    ProfileRepository,
    SettingsRepository,
    TaskRepository,
    VoicePreferencesRepository,
)
from app.repositories.local_store import (
    LocalApprovalRepository,
    LocalAuditLogRepository,
    LocalCalendarRepository,
    LocalConversationRepository,
    LocalEmailRepository,
    LocalFitnessRepository,
    LocalHabitRepository,
    LocalIdempotencyRepository,
    LocalIntegrationRepository,
    LocalJsonStore,
    LocalNotificationRepository,
    LocalNutritionRepository,
    LocalProfileRepository,
    LocalSettingsRepository,
    LocalTaskRepository,
    LocalVoicePreferencesRepository,
)


@dataclass
class RepositoryContainer:
    tasks: TaskRepository
    calendar: CalendarRepository
    habits: HabitRepository
    fitness: FitnessRepository
    nutrition: NutritionRepository
    email: EmailRepository
    notifications: NotificationRepository
    conversations: ConversationRepository
    settings: SettingsRepository
    approvals: ApprovalRepository
    profiles: Optional[ProfileRepository] = None
    voice_preferences: Optional[VoicePreferencesRepository] = None
    integrations: Optional[IntegrationRepository] = None
    idempotency: Optional[IdempotencyRepository] = None
    audit_logs: Optional[AuditLogRepository] = None


def create_local_repositories(storage_path: Optional[Path] = None) -> RepositoryContainer:
    """Instantiate local development repositories backed by LocalJsonStore."""
    store = LocalJsonStore(storage_path)
    return RepositoryContainer(
        tasks=LocalTaskRepository(store),
        calendar=LocalCalendarRepository(store),
        habits=LocalHabitRepository(store),
        fitness=LocalFitnessRepository(store),
        nutrition=LocalNutritionRepository(store),
        email=LocalEmailRepository(store),
        notifications=LocalNotificationRepository(store),
        conversations=LocalConversationRepository(store),
        settings=LocalSettingsRepository(store),
        approvals=LocalApprovalRepository(store),
        profiles=LocalProfileRepository(store),
        voice_preferences=LocalVoicePreferencesRepository(store),
        integrations=LocalIntegrationRepository(store),
        idempotency=LocalIdempotencyRepository(store),
        audit_logs=LocalAuditLogRepository(store),
    )


def create_supabase_repositories(settings: Settings) -> RepositoryContainer:
    """Instantiate user-scoped Supabase PostgREST repositories (forward user JWT for RLS)."""
    from app.repositories.supabase_store import (
        SupabaseApprovalRepository,
        SupabaseAuditLogRepository,
        SupabaseCalendarRepository,
        SupabaseConversationRepository,
        SupabaseEmailRepository,
        SupabaseFitnessRepository,
        SupabaseHabitRepository,
        SupabaseIdempotencyRepository,
        SupabaseIntegrationRepository,
        SupabaseNotificationRepository,
        SupabaseNutritionRepository,
        SupabaseProfileRepository,
        SupabaseRestClient,
        SupabaseSettingsRepository,
        SupabaseTaskRepository,
        SupabaseVoicePreferencesRepository,
    )

    if settings.supabase_auth_required:
        # Never substitute service_role_key on user-scoped RLS operations.
        api_key = settings.supabase_anon_key.strip()
        if not settings.supabase_url.strip() or not api_key:
            raise ValueError(
                "SUPABASE_URL and SUPABASE_ANON_KEY are required when SUPABASE_AUTH_REQUIRED=true and STORAGE_BACKEND=supabase."
            )
    else:
        api_key = (
            settings.supabase_anon_key.strip()
            or settings.supabase_service_role_key.strip()
        )
        if not settings.supabase_url.strip() or not api_key:
            raise ValueError(
                "SUPABASE_URL and SUPABASE_ANON_KEY must be set when STORAGE_BACKEND=supabase."
            )

    user_client = SupabaseRestClient(
        settings.supabase_url,
        api_key,
        require_user_jwt=settings.supabase_auth_required,
        allow_static_bearer=not settings.supabase_auth_required,
    )
    return RepositoryContainer(
        tasks=SupabaseTaskRepository(user_client),
        calendar=SupabaseCalendarRepository(user_client),
        habits=SupabaseHabitRepository(user_client),
        fitness=SupabaseFitnessRepository(user_client),
        nutrition=SupabaseNutritionRepository(user_client),
        email=SupabaseEmailRepository(user_client),
        notifications=SupabaseNotificationRepository(user_client),
        conversations=SupabaseConversationRepository(user_client),
        settings=SupabaseSettingsRepository(user_client),
        approvals=SupabaseApprovalRepository(user_client),
        profiles=SupabaseProfileRepository(user_client),
        voice_preferences=SupabaseVoicePreferencesRepository(user_client),
        integrations=SupabaseIntegrationRepository(user_client),
        idempotency=SupabaseIdempotencyRepository(user_client),
        audit_logs=SupabaseAuditLogRepository(user_client),
    )


def create_repositories(
    settings: Settings, *, local_storage_path: Optional[Path] = None
) -> RepositoryContainer:
    if settings.storage_backend == "supabase":
        return create_supabase_repositories(settings)
    return create_local_repositories(local_storage_path)
