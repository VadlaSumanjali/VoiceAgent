"""Isolate backend unit tests from host developer backend/.env values."""

import pytest

from app.core.config import Settings, get_settings


@pytest.fixture(autouse=True, scope="session")
def _isolate_tests_from_dotenv():
    original_env_file = Settings.model_config.get("env_file")
    Settings.model_config["env_file"] = None
    get_settings.cache_clear()
    try:
        yield
    finally:
        Settings.model_config["env_file"] = original_env_file
        get_settings.cache_clear()
