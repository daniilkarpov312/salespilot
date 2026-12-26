import re

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import Activity, Deal, Pipeline
from app.services.accounts import get_active_membership
from app.services.permissions import has_permission


def _default_stages(organization) -> list[dict]:
    return list(organization.pipeline_stages or [
        {"key": "new", "label": "Новый"},
        {"key": "contacted", "label": "Связались"},
        {"key": "negotiation", "label": "Переговоры"},
        {"key": "proposal", "label": "Предложение"},
        {"key": "won", "label": "Успешно"},
        {"key": "lost", "label": "Проиграно"},
    ])


async def get_default_pipeline(session: AsyncSession, organization) -> Pipeline:
    pipeline = (await session.execute(
        select(Pipeline).where(
            Pipeline.organization_id == organization.id,
            Pipeline.is_default.is_(True),
        ).order_by(Pipeline.id).limit(1)
    )).scalar_one_or_none()
    if pipeline is None:
        pipeline = Pipeline(
            organization_id=organization.id,
            name="Основная",
            stages=_default_stages(organization),
            is_default=True,
        )
        session.add(pipeline)
        await session.flush()
    return pipeline


async def get_pipeline_for_user(
    session: AsyncSession, telegram_id: int, pipeline_id: int | None = None
) -> tuple[object, object, Pipeline] | None:
    context = await get_active_membership(session, telegram_id)
    if context is None:
        return None
    user, membership, organization = context
    if not (has_permission(membership, "pipelines.view") or has_permission(membership, "pipelines.manage")):
        return None
    if pipeline_id is None:
        pipeline = await get_default_pipeline(session, organization)
    else:
        pipeline = (await session.execute(
            select(Pipeline).where(
                Pipeline.id == pipeline_id,
                Pipeline.organization_id == organization.id,
            )
        )).scalar_one_or_none()
        if pipeline is None:
            return None
    return user, membership, pipeline


async def list_pipelines(session: AsyncSession, telegram_id: int) -> list[Pipeline]:
    context = await get_active_membership(session, telegram_id)
    if context is None:
        return []
    _, membership, organization = context
    if not (has_permission(membership, "pipelines.view") or has_permission(membership, "pipelines.manage")):
        return []
    await get_default_pipeline(session, organization)
    await session.commit()
    result = await session.execute(
        select(Pipeline).where(Pipeline.organization_id == organization.id)
        .order_by(Pipeline.is_default.desc(), Pipeline.id)
    )
    return list(result.scalars().all())


async def create_pipeline(session: AsyncSession, telegram_id: int, name: str) -> Pipeline:
    context = await get_active_membership(session, telegram_id)
    if context is None:
        raise ValueError("Сначала выполни /start.")
    user, membership, organization = context
    if not has_permission(membership, "pipelines.manage"):
        raise PermissionError("Только владелец или администратор может создавать воронки.")
    name = name.strip()
    if not 2 <= len(name) <= 100:
        raise ValueError("Название воронки должно содержать от 2 до 100 символов.")
    duplicate = await session.scalar(select(Pipeline.id).where(
        Pipeline.organization_id == organization.id,
        Pipeline.name == name,
    ).limit(1))
    if duplicate is not None:
        raise ValueError("Воронка с таким названием уже существует.")
    await get_default_pipeline(session, organization)
    stages = [
        {"key": "new", "label": "Новый"},
        {"key": "contacted", "label": "Связались"},
        {"key": "negotiation", "label": "Переговоры"},
        {"key": "proposal", "label": "Предложение"},
        {"key": "won", "label": "Успешно"},
        {"key": "lost", "label": "Проиграно"},
    ]
    pipeline = Pipeline(organization_id=organization.id, name=name, stages=stages, is_default=False)
    session.add(pipeline)
    await session.flush()
    session.add(Activity(
        organization_id=organization.id, actor_user_id=user.id,
        action="pipeline.created", details=f"Создана воронка: {name}",
    ))
    await session.commit()
    return pipeline


async def list_pipeline_stages(
    session: AsyncSession, telegram_id: int, pipeline_id: int | None = None
) -> list[dict]:
    context = await get_pipeline_for_user(session, telegram_id, pipeline_id)
    if context is None:
        return []
    return list(context[2].stages or [])


async def add_pipeline_stage(
    session: AsyncSession, telegram_id: int, key: str, label: str,
    pipeline_id: int | None = None,
) -> list[dict]:
    context = await get_active_membership(session, telegram_id)
    if context is None:
        raise ValueError("Сначала выполни /start.")
    user, membership, organization = context
    if not has_permission(membership, "pipelines.manage"):
        raise PermissionError("Только владелец или администратор может менять этапы воронки.")
    pipeline = await get_default_pipeline(session, organization) if pipeline_id is None else (
        await session.execute(select(Pipeline).where(
            Pipeline.id == pipeline_id, Pipeline.organization_id == organization.id
        ))
    ).scalar_one_or_none()
    if pipeline is None:
        raise ValueError("Воронка не найдена в вашем рабочем пространстве.")
    key, label = key.strip().lower(), label.strip()
    if not re.fullmatch(r"[a-z][a-z0-9_]{1,24}", key):
        raise ValueError("Ключ этапа: латинские буквы, цифры и _, от 2 до 25 символов.")
    if not 2 <= len(label) <= 60:
        raise ValueError("Название этапа должно содержать от 2 до 60 символов.")
    stages = list(pipeline.stages or [])
    if any(item.get("key") == key for item in stages):
        raise ValueError("Этап с таким ключом уже существует.")
    insert_at = next((i for i, item in enumerate(stages) if item.get("key") in {"won", "lost"}), len(stages))
    stages.insert(insert_at, {"key": key, "label": label})
    pipeline.stages = stages
    if pipeline.is_default:
        organization.pipeline_stages = stages
    session.add(Activity(
        organization_id=organization.id, actor_user_id=user.id,
        action="pipeline.stage_added", details=f"Воронка {pipeline.name}: добавлен этап {key}: {label}",
    ))
    await session.commit()
    return stages


async def remove_pipeline_stage(
    session: AsyncSession, telegram_id: int, key: str, pipeline_id: int | None = None
) -> bool:
    context = await get_active_membership(session, telegram_id)
    if context is None:
        return False
    user, membership, organization = context
    if not has_permission(membership, "pipelines.manage"):
        raise PermissionError("Только владелец или администратор может менять этапы воронки.")
    pipeline = await get_default_pipeline(session, organization) if pipeline_id is None else (
        await session.execute(select(Pipeline).where(
            Pipeline.id == pipeline_id, Pipeline.organization_id == organization.id
        ))
    ).scalar_one_or_none()
    if pipeline is None:
        return False
    key = key.strip().lower()
    if key in {"new", "won", "lost"}:
        raise ValueError("Системные этапы «Новый», «Успешно» и «Проиграно» удалить нельзя.")
    stages = list(pipeline.stages or [])
    if not any(item.get("key") == key for item in stages):
        return False
    used = await session.scalar(select(Deal.id).where(
        Deal.organization_id == organization.id,
        Deal.pipeline_id == pipeline.id,
        Deal.stage == key,
    ).limit(1))
    if used is not None:
        raise ValueError("Нельзя удалить этап, на котором есть сделки. Сначала переведи их на другой этап.")
    pipeline.stages = [item for item in stages if item.get("key") != key]
    if pipeline.is_default:
        organization.pipeline_stages = pipeline.stages
    session.add(Activity(
        organization_id=organization.id, actor_user_id=user.id,
        action="pipeline.stage_removed", details=f"Воронка {pipeline.name}: удалён этап {key}",
    ))
    await session.commit()
    return True


async def move_pipeline_stage(
    session: AsyncSession, telegram_id: int, key: str, direction: str,
    pipeline_id: int | None = None,
) -> list[dict]:
    context = await get_active_membership(session, telegram_id)
    if context is None:
        raise ValueError("Сначала открой главное меню.")
    user, membership, organization = context
    if not has_permission(membership, "pipelines.manage"):
        raise PermissionError("Только владелец или администратор может менять этапы воронки.")
    pipeline = await get_default_pipeline(session, organization) if pipeline_id is None else (
        await session.execute(select(Pipeline).where(
            Pipeline.id == pipeline_id, Pipeline.organization_id == organization.id
        ))
    ).scalar_one_or_none()
    if pipeline is None:
        raise ValueError("Воронка не найдена в вашем рабочем пространстве.")
    if direction not in {"up", "down"}:
        raise ValueError("Неизвестное направление перемещения.")
    stages = list(pipeline.stages or [])
    index = next((i for i, item in enumerate(stages) if item.get("key") == key), None)
    if index is None:
        raise ValueError("Этап не найден.")
    if key == "new":
        raise ValueError("Системный этап «Новый» всегда остаётся первым воронки.")
    if key in {"won", "lost"}:
        raise ValueError("Системные этапы «Успешно» и «Проиграно» остаются в конце воронки.")
    target = index - 1 if direction == "up" else index + 1
    terminal_start = next((i for i, item in enumerate(stages) if item.get("key") in {"won", "lost"}), len(stages))
    first_custom_index = 1 if stages and stages[0].get("key") == "new" else 0
    if target < first_custom_index or target >= terminal_start:
        raise ValueError("Этап уже находится на этой границе списка.")
    stages[index], stages[target] = stages[target], stages[index]
    pipeline.stages = stages
    if pipeline.is_default:
        organization.pipeline_stages = stages
    session.add(Activity(
        organization_id=organization.id, actor_user_id=user.id,
        action="pipeline.stage_reordered", details=f"Воронка {pipeline.name}: изменён порядок этапа {key}: {direction}",
    ))
    await session.commit()
    return stages


STAGE_REQUIREMENT_FIELDS = {
    "amount": "Сумма сделки",
    "contact_person": "Контактное лицо",
    "next_step": "Следующий шаг",
    "proposal_sent_at": "Дата отправки предложения",
    "client_phone": "Телефон клиента (карточка клиента)",
    "client_email": "Email клиента (карточка клиента)",
}


async def set_pipeline_stage_requirements(
    session: AsyncSession,
    telegram_id: int,
    pipeline_id: int,
    stage_key: str,
    required_fields: list[str],
) -> dict[str, list[str]]:
    context = await get_active_membership(session, telegram_id)
    if context is None:
        raise ValueError("Сначала открой главное меню.")
    user, membership, organization = context
    if not has_permission(membership, "pipelines.manage"):
        raise PermissionError("Настраивать обязательные поля может только владелец или администратор.")
    pipeline = (await session.execute(select(Pipeline).where(
        Pipeline.id == pipeline_id,
        Pipeline.organization_id == organization.id,
    ))).scalar_one_or_none()
    if pipeline is None:
        raise ValueError("Воронка не найдена в вашем рабочем пространстве.")
    if stage_key not in {item.get("key") for item in (pipeline.stages or [])}:
        raise ValueError("Этап не найден в выбранной воронке.")
    clean_fields = list(dict.fromkeys(required_fields))
    unknown = set(clean_fields) - set(STAGE_REQUIREMENT_FIELDS)
    if unknown:
        raise ValueError("Выбраны неподдерживаемые поля.")
    requirements = dict(pipeline.stage_requirements or {})
    if clean_fields:
        requirements[stage_key] = clean_fields
    else:
        requirements.pop(stage_key, None)
    pipeline.stage_requirements = requirements
    session.add(Activity(
        organization_id=organization.id,
        actor_user_id=user.id,
        action="pipeline.stage_requirements_updated",
        details=f"Воронка {pipeline.name}: обязательные поля этапа {stage_key}: {', '.join(clean_fields) or 'не заданы'}",
    ))
    await session.commit()
    return requirements
