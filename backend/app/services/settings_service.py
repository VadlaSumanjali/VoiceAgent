"""User settings service."""

from app.core.config import Settings
from app.repositories.interfaces import SettingsRepository
from app.schemas.modules import SettingsUpdate


class SettingsService:
    def __init__(self, repo: SettingsRepository, app_settings: Settings) -> None:
        self._repo = repo
        self._app_settings = app_settings

    def get_settings(self, user_id: str) -> dict:
        data = self._repo.get_settings(user_id)
        data["ai_model"] = self._app_settings.gemini_model
        data["gemini_configured"] = bool(self._app_settings.gemini_api_key)
        return data

    def update_settings(self, user_id: str, patch: SettingsUpdate) -> dict:
        current = self._repo.get_settings(user_id)
        updates = patch.model_dump(exclude_unset=True)
        merged = {**current, **updates}
        saved = self._repo.save_settings(user_id, merged)
        saved["ai_model"] = self._app_settings.gemini_model
        saved["gemini_configured"] = bool(self._app_settings.gemini_api_key)
        return saved
