import re

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import Activity, Deal
from app.services.accounts import get_active_membership
from app.services.permissions import has_permission


async def list_pipeline_stages(session: AsyncSession, telegram_id: int) -> list[dict]:
    context = await get_active_membership(session, telegram_id)
    if context is None:
        return []
    _, membership, organization = context
    if not (has_permission(membership, "pipelines.view") or has_permission(membership, "pipelines.manage")):
        return []
    return list(organization.pipeline_stages or [])


async def add_pipeline_stage(
    session: AsyncSession, telegram_id: int, key: str, label: str
) -> list[dict]:
    context = await get_active_membership(session, telegram_id)
    if context is None:
        raise ValueError("Сначала выполни /start.")
    user, membership, organization = context
    if not has_permission(membership, "pipelines.manage"):
        raise PermissionError("Только владелец или администратор может менять этапы воронки.")
    key = key.strip().lower()
    label = label.strip()
    if not re.fullmatch(r"[a-z][a-z0-9_]{1,24}", key):
        raise ValueError("Ключ этапа: латинские буквы, цифры и _, от 2 до 25 символов.")
    if not 2 <= len(label) <= 60:
        raise ValueError("Название этапа должно содержать от 2 до 60 символов.")
    stages = list(organization.pipeline_stages or [])
    if any(item.get("key") == key for item in stages):
        raise ValueError("Этап с таким ключом уже существует.")
    new_stage = {"key": key, "label": label}
    insert_at = next((i for i, item in enumerate(stages) if item.get("key") in {"won", "lost"}), len(stages))
    stages.insert(insert_at, new_stage)
    organization.pipeline_stages = stages
    session.add(Activity(
        organization_id=organization.id,
        actor_user_id=user.id,
        action="pipeline.stage_added",
        details=f"Добавлен этап {key}: {label}",
    ))
    await session.commit()
    return stages


async def remove_pipeline_stage(session: AsyncSession, telegram_id: int, key: str) -> bool:
    context = await get_active_membership(session, telegram_id)
    if context is None:
        return False
    user, membership, organization = context
    if not has_permission(membership, "pipelines.manage"):
        raise PermissionError("Только владелец или администратор может менять этапы воронки.")
    key = key.strip().lower()
    if key in {"new", "won", "lost"}:
        raise ValueError("Системные этапы «Новый», «Успешно» и «Проиграно» удалить нельзя.")
    stages = list(organization.pipeline_stages or [])
    if not any(item.get("key") == key for item in stages):
        return False
    used = await session.scalar(
        select(Deal.id).where(
            Deal.organization_id == organization.id,
            Deal.stage == key,
        ).limit(1)
    )
    if used is not None:
        raise ValueError("Нельзя удалить этап, на котором есть сделки. Сначала переведи их на другой этап.")
    organization.pipeline_stages = [item for item in stages if item.get("key") != key]
    session.add(Activity(
        organization_id=organization.id,
        actor_user_id=user.id,
        action="pipeline.stage_removed",
        details=f"Удалён этап воронки: {key}",
    ))
    await session.commit()
    return True



async def move_pipeline_stage(
    session: AsyncSession, telegram_id: int, key: str, direction: str
) -> list[dict]:
    context = await get_active_membership(session, telegram_id)
    if context is None:
        raise ValueError("Сначала открой главное меню.")
    user, membership, organization = context
    if not has_permission(membership, "pipelines.manage"):
        raise PermissionError("Только владелец или администратор может менять этапы воронки.")
    if direction not in {"up", "down"}:
        raise ValueError("Неизвестное направление перемещения.")
    stages = list(organization.pipeline_stages or [])
    index = next((i for i, item in enumerate(stages) if item.get("key") == key), None)
    if index is None:
        raise ValueError("Этап не найден.")
    if key == "new":
        raise ValueError("Системный этап «Новый» всегда остаётся первым воронки.")
    if key in {"won", "lost"}:
        raise ValueError("Системные этапы «Успешно» и «Проиграно» остаются в конце воронки.")
    target = index - 1 if direction == "up" else index + 1
    terminal_start = next(
        (i for i, item in enumerate(stages) if item.get("key") in {"won", "lost"}),
        len(stages),
    )
    first_custom_index = 1 if stages and stages[0].get("key") == "new" else 0
    if target < first_custom_index or target >= terminal_start:
        raise ValueError("Этап уже находится на этой границе списка.")
    stages[index], stages[target] = stages[target], stages[index]
    organization.pipeline_stages = stages
    session.add(Activity(
        organization_id=organization.id,
        actor_user_id=user.id,
        action="pipeline.stage_reordered",
        details=f"Изменён порядок этапа {key}: {direction}",
    ))
    await session.commit()
    return stages
