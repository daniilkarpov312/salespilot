from aiogram.types import BotCommand


BOT_COMMANDS = [
    BotCommand(command="start", description="Открыть SalesPilot"),
    BotCommand(command="help", description="Список команд"),
    BotCommand(command="addclient", description="Добавить физлицо"),
    BotCommand(command="addcompany", description="Добавить компанию"),
    BotCommand(command="clients", description="Мои клиенты"),
    BotCommand(command="search", description="Найти клиента"),
    BotCommand(command="archive", description="В архив клиента"),
    BotCommand(command="restore", description="Восстановить клиента"),
    BotCommand(command="import", description="Импортировать CSV/XLSX"),
    BotCommand(command="export", description="Экспортировать клиентов"),
    BotCommand(command="adddeal", description="Создать сделку"),
    BotCommand(command="deals", description="Мои сделки"),
    BotCommand(command="stage", description="Изменить этап сделки"),
    BotCommand(command="addtask", description="Создать задачу"),
    BotCommand(command="tasks", description="Мои задачи"),
    BotCommand(command="done", description="Завершить задачу"),
    BotCommand(command="timezone", description="Часовой пояс и напоминания"),
    BotCommand(command="orgs", description="Рабочие пространства"),
    BotCommand(command="orgcreate", description="Создать организацию"),
    BotCommand(command="switch", description="Переключить организацию"),
    BotCommand(command="invite", description="Пригласить сотрудника"),
    BotCommand(command="members", description="Команда и роли"),
    BotCommand(command="grant", description="Изменить право сотрудника"),
    BotCommand(command="setrole", description="Изменить роль сотрудника"),
]
