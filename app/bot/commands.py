from aiogram.types import BotCommand


BOT_COMMANDS = [
    BotCommand(command="start", description="Открыть SalesPilot"),
    BotCommand(command="help", description="Список команд"),
    BotCommand(command="addclient", description="Добавить физлицо"),
    BotCommand(command="addcompany", description="Добавить компанию"),
    BotCommand(command="clients", description="Мои клиенты"),
    BotCommand(command="search", description="Найти клиента"),
    BotCommand(command="adddeal", description="Создать сделку"),
    BotCommand(command="deals", description="Мои сделки"),
    BotCommand(command="stage", description="Изменить этап сделки"),
    BotCommand(command="addtask", description="Создать задачу"),
    BotCommand(command="tasks", description="Мои задачи"),
    BotCommand(command="done", description="Завершить задачу"),
    BotCommand(command="orgs", description="Рабочие пространства"),
    BotCommand(command="orgcreate", description="Создать организацию"),
    BotCommand(command="invite", description="Пригласить сотрудника"),
    BotCommand(command="members", description="Команда и роли"),
]
