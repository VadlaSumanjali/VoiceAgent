"""Service container assembling application services over repository interfaces."""

from dataclasses import dataclass
from typing import Any, Optional

from app.agents.gemini_agent import GeminiAgentOrchestrator
from app.core.config import Settings
from app.mcp.client.mcp_client import MCPClientManager
from app.mcp.servers.calendar_server import build_calendar_mcp_server
from app.mcp.servers.email_server import build_email_mcp_server
from app.mcp.servers.fitness_server import build_fitness_mcp_server
from app.mcp.servers.habit_server import build_habit_mcp_server
from app.mcp.servers.notification_server import build_notification_mcp_server
from app.mcp.servers.nutrition_server import build_nutrition_mcp_server
from app.mcp.servers.task_server import build_task_mcp_server
from app.repositories.container import RepositoryContainer
from app.services.approval_service import ApprovalService
from app.services.audit_service import AuditService
from app.services.calendar_service import CalendarService
from app.services.conversation_service import ConversationService
from app.services.dashboard_service import DashboardService
from app.services.email_service import EmailService
from app.services.fitness_service import FitnessService
from app.services.habit_service import HabitService
from app.services.health_service import HealthService
from app.services.integrations.google_providers import (
    GmailApiProvider,
    GoogleCalendarApiProvider,
    GoogleOAuthService,
)
from app.services.integrations.whatsapp_provider import WhatsAppBusinessProvider
from app.services.notification_service import NotificationService
from app.services.nutrition_service import NutritionService
from app.services.settings_service import SettingsService
from app.services.task_service import TaskService
from app.services.voice.stt_service import (
    GeminiSpeechToTextProvider,
    SpeechToTextService,
)
from app.services.voice.tts_service import TextToSpeechService
from app.services.voice.voice_service import VoiceService


@dataclass
class ServiceContainer:
    health: HealthService
    tasks: TaskService
    calendar: CalendarService
    habits: HabitService
    fitness: FitnessService
    nutrition: NutritionService
    approvals: ApprovalService
    email: EmailService
    notifications: NotificationService
    settings: SettingsService
    dashboard: DashboardService
    conversations: ConversationService
    stt: SpeechToTextService
    tts: TextToSpeechService
    voice: VoiceService
    mcp_client: MCPClientManager
    agent: GeminiAgentOrchestrator
    google_oauth: GoogleOAuthService
    google_calendar: GoogleCalendarApiProvider
    whatsapp_provider: WhatsAppBusinessProvider
    profiles: Optional[Any] = None
    voice_preferences: Optional[Any] = None
    integrations_repo: Optional[Any] = None
    audit: Optional[AuditService] = None


def create_services(
    *,
    repos: RepositoryContainer,
    app_settings: Settings,
    started_at: float,
) -> ServiceContainer:
    health = HealthService(settings=app_settings, started_at=started_at)
    tasks = TaskService(repos.tasks)
    calendar = CalendarService(repos.calendar)
    habits = HabitService(repos.habits)
    fitness = FitnessService(repos.fitness)
    nutrition = NutritionService(repos.nutrition)
    approvals = ApprovalService(repos.approvals)
    google_oauth = GoogleOAuthService(app_settings)
    gmail_provider = GmailApiProvider(google_oauth)
    google_calendar = GoogleCalendarApiProvider(google_oauth)
    whatsapp_provider = WhatsAppBusinessProvider(app_settings)
    email = EmailService(repos.email, approvals, provider=gmail_provider)
    notifications = NotificationService(repos.notifications)
    notifications.set_provider("whatsapp", whatsapp_provider)
    settings = SettingsService(repos.settings, app_settings)
    dashboard = DashboardService(
        tasks=tasks,
        calendar=calendar,
        habits=habits,
        fitness=fitness,
        nutrition=nutrition,
        notifications=notifications,
    )
    conversations = ConversationService(repos.conversations)
    stt = SpeechToTextService(
        GeminiSpeechToTextProvider(
            api_key=app_settings.gemini_api_key,
            model=app_settings.gemini_model,
        )
    )
    tts = TextToSpeechService()
    voice = VoiceService(stt=stt, tts=tts, settings=app_settings)
    mcp_client = MCPClientManager(
        {
            "task-mcp-server": build_task_mcp_server(tasks),
            "calendar-mcp-server": build_calendar_mcp_server(calendar),
            "habit-mcp-server": build_habit_mcp_server(habits),
            "fitness-mcp-server": build_fitness_mcp_server(fitness),
            "nutrition-mcp-server": build_nutrition_mcp_server(nutrition),
            "notification-mcp-server": build_notification_mcp_server(notifications),
            "email-mcp-server": build_email_mcp_server(email),
        }
    )
    agent = GeminiAgentOrchestrator(
        settings=app_settings,
        mcp_client=mcp_client,
        conversations=conversations,
        idempotency_repo=repos.idempotency,
    )
    audit = AuditService(repos.audit_logs)
    return ServiceContainer(
        health=health,
        tasks=tasks,
        calendar=calendar,
        habits=habits,
        fitness=fitness,
        nutrition=nutrition,
        approvals=approvals,
        email=email,
        notifications=notifications,
        settings=settings,
        dashboard=dashboard,
        conversations=conversations,
        stt=stt,
        tts=tts,
        voice=voice,
        mcp_client=mcp_client,
        agent=agent,
        google_oauth=google_oauth,
        google_calendar=google_calendar,
        whatsapp_provider=whatsapp_provider,
        profiles=repos.profiles,
        voice_preferences=repos.voice_preferences,
        integrations_repo=repos.integrations,
        audit=audit,
    )
