import importlib


def test_bot_application_modules_import(monkeypatch):
    monkeypatch.setenv("BOT_TOKEN", "123456:TEST_TOKEN")
    from app.config import get_settings

    get_settings.cache_clear()
    importlib.import_module("main")
    importlib.import_module("app.bot.handlers.router")
    importlib.import_module("app.scheduler")
