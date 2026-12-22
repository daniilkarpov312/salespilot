from app.config import Settings


def test_settings_accept_sqlite_database_url():
    settings = Settings(bot_token="123456:TEST_TOKEN", database_url="sqlite+aiosqlite:///./test.db")
    assert settings.database_url.startswith("sqlite+aiosqlite:")
