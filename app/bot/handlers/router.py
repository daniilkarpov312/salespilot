from aiogram import Router

from app.bot.handlers.audit import router as audit_router
from app.bot.handlers.crm import router as crm_router
from app.bot.handlers.dashboard import router as dashboard_router
from app.bot.handlers.dentistry import router as dentistry_router
from app.bot.handlers.deals import router as deals_router
from app.bot.handlers.help import router as help_router
from app.bot.handlers.menus import router as menus_router
from app.bot.handlers.import_export import router as import_export_router
from app.bot.handlers.organizations import router as organizations_router
from app.bot.handlers.pipelines import router as pipelines_router
from app.bot.handlers.playbook import router as playbook_router
from app.bot.handlers.start import router as start_router
from app.bot.handlers.tasks import router as tasks_router
from app.bot.handlers.targets import router as targets_router
from app.bot.handlers.team import router as team_router
from app.bot.handlers.universal_search import router as universal_search_router
from app.bot.handlers.templates import router as templates_router

root_router = Router()
root_router.include_router(start_router)
root_router.include_router(help_router)
root_router.include_router(menus_router)
root_router.include_router(universal_search_router)
root_router.include_router(dentistry_router)
root_router.include_router(playbook_router)
root_router.include_router(organizations_router)
root_router.include_router(team_router)
root_router.include_router(dashboard_router)
root_router.include_router(import_export_router)
root_router.include_router(templates_router)
root_router.include_router(targets_router)
root_router.include_router(pipelines_router)
root_router.include_router(audit_router)
root_router.include_router(crm_router)
root_router.include_router(deals_router)
root_router.include_router(tasks_router)
