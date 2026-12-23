from app.bot.handlers.crm import _client_card_keyboard, _parse_client_callback


CLIENT_FIELDS = (
    "name",
    "phone",
    "email",
    "company_name",
    "contact_name",
    "tax_id",
    "address",
    "industry",
    "source",
    "city",
    "comment",
    "status",
)


def test_every_client_field_callback_fits_telegram_limit_and_parses():
    client_id = 9_223_372_036_854_775_807

    for field in CLIENT_FIELDS:
        callback_data = f"client:field:{client_id}:{field}"

        assert len(callback_data.encode("utf-8")) <= 64
        assert _parse_client_callback(callback_data) == ("field", client_id, field)


def test_client_callback_parser_rejects_unknown_fields_and_malformed_ids():
    assert _parse_client_callback("client:field:12:unknown") is None
    assert _parse_client_callback("client:field:not-a-number:name") is None
    assert _parse_client_callback("client:archive:12:extra") is None
    assert _parse_client_callback("other:open:12") is None


def test_client_card_keyboard_hides_actions_without_permissions():
    markup = _client_card_keyboard(
        12,
        can_edit=False,
        can_note=False,
        can_archive=False,
        can_followup=False,
    )
    labels = [button.text for row in markup.inline_keyboard for button in row]

    assert "✏️ Редактировать" not in labels
    assert "📝 Добавить заметку" not in labels
    assert "🗂 В архив" not in labels
    assert "📅 Запланировать контакт" not in labels
    assert "📚 История" in labels
    assert "📒 Заметки" in labels
    assert "⬅️ К списку клиентов" in labels


def test_archived_client_card_offers_restore_not_archive_or_edit():
    markup = _client_card_keyboard(12, archived=True)
    labels = [button.text for row in markup.inline_keyboard for button in row]

    assert "↩️ Восстановить из архива" in labels
    assert "🗂 В архив" not in labels
    assert "✏️ Редактировать" not in labels
    assert "📝 Добавить заметку" not in labels
    assert "📅 Запланировать контакт" not in labels
