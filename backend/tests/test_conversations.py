from database import conversations


def test_create_conversation_creates_new_when_none_exists(monkeypatch):
    executed = []
    fetch_calls = []

    def fake_fetch_all(query, params=None):
        fetch_calls.append((query, params))
        return []

    def fake_execute(query, params):
        executed.append((query, params))

    monkeypatch.setattr(conversations.db, "fetch_all", fake_fetch_all)
    monkeypatch.setattr(conversations.db, "execute", fake_execute)

    store = conversations.ConversationStore()
    conversation_id = store.create_conversation("user-1", 123)

    assert len(executed) == 1
    assert len(fetch_calls) == 1

    query, params = executed[0]
    assert "INSERT INTO chatbot_conversations" in query
    assert params == (conversation_id, "user-1", 123)

    assert fetch_calls[0][1] == ("user-1", 123)


def test_create_conversation_reuses_latest_empty_conversation(monkeypatch):
    latest_id = "existing-conversation"
    executed = []

    def fake_fetch_all(query, params=None):
        if "SELECT id FROM chatbot_conversations" in query:
            return [{"id": latest_id}]
        if "SELECT 1 FROM chatbot_messages" in query:
            return []
        raise AssertionError(f"Unexpected query: {query}")

    def fake_execute(query, params):
        executed.append((query, params))

    monkeypatch.setattr(conversations.db, "fetch_all", fake_fetch_all)
    monkeypatch.setattr(conversations.db, "execute", fake_execute)

    store = conversations.ConversationStore()
    conversation_id = store.create_conversation("user-1", 123)

    assert conversation_id == latest_id
    assert executed == []


def test_create_conversation_creates_new_when_latest_has_messages(monkeypatch):
    latest_id = "existing-conversation"
    executed = []

    def fake_fetch_all(query, params=None):
        if "SELECT id FROM chatbot_conversations" in query:
            return [{"id": latest_id}]
        if "SELECT 1 FROM chatbot_messages" in query:
            return [{"1": 1}]
        raise AssertionError(f"Unexpected query: {query}")

    def fake_execute(query, params):
        executed.append((query, params))

    monkeypatch.setattr(conversations.db, "fetch_all", fake_fetch_all)
    monkeypatch.setattr(conversations.db, "execute", fake_execute)

    store = conversations.ConversationStore()
    conversation_id = store.create_conversation("user-1", 123)

    assert conversation_id != latest_id
    assert len(executed) == 1

    query, params = executed[0]
    assert "INSERT INTO chatbot_conversations" in query
    assert params == (conversation_id, "user-1", 123)


def test_create_conversation_checks_latest_for_correct_user_and_project(monkeypatch):
    fetch_calls = []

    def fake_fetch_all(query, params=None):
        fetch_calls.append((query, params))
        return []

    def fake_execute(query, params):
        pass

    monkeypatch.setattr(conversations.db, "fetch_all", fake_fetch_all)
    monkeypatch.setattr(conversations.db, "execute", fake_execute)

    store = conversations.ConversationStore()
    store.create_conversation("user-2", 456)

    assert fetch_calls[0][1] == ("user-2", 456)

def test_get_or_create_reuses_latest_empty_conversation_when_no_id_given(monkeypatch):
    # After "New chat" and a page reload the widget has no conversation ID.
    # The empty conversation made by "New chat" must be used, not left behind.
    latest_id = "empty-new-chat"
    executed = []

    def fake_fetch_all(query, params=None):
        if "SELECT id FROM chatbot_conversations" in query:
            return [{"id": latest_id}]
        if "SELECT 1 FROM chatbot_messages" in query:
            return []
        raise AssertionError(f"Unexpected query: {query}")

    monkeypatch.setattr(conversations.db, "fetch_all", fake_fetch_all)
    monkeypatch.setattr(conversations.db, "execute", lambda query, params: executed.append((query, params)))

    store = conversations.ConversationStore()
    conversation_id = store.get_or_create_conversation(None, "user-1", 123)

    assert conversation_id == latest_id
    assert executed == []


def test_get_or_create_creates_new_when_no_id_given_and_latest_has_messages(monkeypatch):
    executed = []

    def fake_fetch_all(query, params=None):
        if "SELECT id FROM chatbot_conversations" in query:
            return [{"id": "old-conversation"}]
        if "SELECT 1 FROM chatbot_messages" in query:
            return [{"1": 1}]
        raise AssertionError(f"Unexpected query: {query}")

    monkeypatch.setattr(conversations.db, "fetch_all", fake_fetch_all)
    monkeypatch.setattr(conversations.db, "execute", lambda query, params: executed.append((query, params)))

    store = conversations.ConversationStore()
    conversation_id = store.get_or_create_conversation(None, "user-1", 123)

    assert conversation_id != "old-conversation"
    assert len(executed) == 1
    assert "INSERT INTO chatbot_conversations" in executed[0][0]
    assert executed[0][1] == (conversation_id, "user-1", 123)


def row(role, content, error=None, **extra):
    return {"role": role, "content": content, "error": error, **extra}


def test_answered_only_drops_failed_answers_and_unanswered_questions():
    rows = [
        row("user", "q1"), row("assistant", "a1"),
        row("user", "q2"), row("assistant", "partial", error="Client disconnected"),
        row("user", "q3"), row("assistant", "a3"),
        row("user", "q4"),  # answer still being generated, or never stored
    ]
    assert [r["content"] for r in conversations.answered_only(rows)] == ["q1", "a1", "q3", "a3"]


def test_answered_only_drops_question_followed_by_another_question():
    rows = [row("user", "q1"), row("user", "q2"), row("assistant", "a2")]
    assert [r["content"] for r in conversations.answered_only(rows)] == ["q2", "a2"]


def test_get_history_returns_answered_messages_oldest_first(monkeypatch):
    calls = []

    def fake_fetch_all(query, params=None):
        calls.append((query, params))
        # Newest first, as ordered by seq DESC.
        return [row("user", "q2"), row("assistant", "a1"), row("user", "q1")]

    monkeypatch.setattr(conversations.db, "fetch_all", fake_fetch_all)

    history = conversations.ConversationStore().get_history("conv-1", 10)

    assert history == [{"role": "user", "content": "q1"}, {"role": "assistant", "content": "a1"}]
    query, params = calls[0]
    assert "ORDER BY seq DESC" in query
    assert params == ("conv-1", 10)


def test_get_message_for_display_hides_unanswered_question(monkeypatch):
    import datetime
    created = datetime.datetime(2026, 12, 1, 12, 0)
    calls = []

    def fake_fetch_all(query, params=None):
        calls.append((query, params))
        return [
            row("assistant", "partial", error="Client disconnected", id="m4", created_at=created, rating=None),
            row("user", "q2", id="m3", created_at=created, rating=None),
            row("assistant", "a1", id="m2", created_at=created, rating=1),
            row("user", "q1", id="m1", created_at=created, rating=None),
        ]

    monkeypatch.setattr(conversations.db, "fetch_all", fake_fetch_all)

    messages = conversations.ConversationStore().get_message_for_display("conv-1", "user-1", 123)

    assert messages == [
        {"id": "m1", "role": "user", "content": "q1", "createdAt": created.isoformat(), "rating": None},
        {"id": "m2", "role": "assistant", "content": "a1", "createdAt": created.isoformat(), "rating": 1},
    ]
    query, params = calls[0]
    assert "c.user_id = %s AND c.project_id = %s" in query
    assert params == ("conv-1", "user-1", 123, 100)


def test_get_latest_conversation_id(monkeypatch):
    results = iter([[{"id": "conv-9"}], []])
    calls = []

    def fake_fetch_all(query, params=None):
        calls.append((query, params))
        return next(results)

    monkeypatch.setattr(conversations.db, "fetch_all", fake_fetch_all)
    store = conversations.ConversationStore()

    assert store.get_latest_conversation_id("user-1", 123) == "conv-9"
    assert store.get_latest_conversation_id("user-1", 123) is None
    assert "ORDER BY seq DESC" in calls[0][0]
    assert calls[0][1] == ("user-1", 123)
