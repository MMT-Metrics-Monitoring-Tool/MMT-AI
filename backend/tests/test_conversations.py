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
