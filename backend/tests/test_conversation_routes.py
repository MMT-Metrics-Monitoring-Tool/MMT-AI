from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from api import routes


class FakePrincipal:
    user_id = "user-1"

    def __init__(self, has_access=True):
        self.has_access = has_access

    def can_access(self, project_id):
        return self.has_access


def make_request(store):
    state = SimpleNamespace(
        chat_service=SimpleNamespace(store=store)
    )

    return SimpleNamespace(
        app=SimpleNamespace(state=state)
    )


def test_new_conversation_returns_created_conversation(monkeypatch):
    conversation_id = "new-conversation"
    calls = []

    class FakeStore:
        def create_conversation(self, user_id, project_id):
            calls.append((user_id, project_id))
            return conversation_id

    principal = FakePrincipal()

    monkeypatch.setattr(
        routes, "authenticate", lambda request: principal
    )

    request = make_request(FakeStore())
    body = routes.NewConversationRequest(project_id=123)

    response = routes.new_conversation_endpoint(body, request)

    assert response == {"conversationId": conversation_id}
    assert calls == [("user-1", 123)]


def test_new_conversation_forbidden_without_project_access(monkeypatch):
    class FakeStore:
        def create_conversation(self, user_id, project_id):
            raise AssertionError("Conversation should not be created")

    principal = FakePrincipal(has_access=False)

    monkeypatch.setattr(
        routes, "authenticate", lambda request: principal
    )

    request = make_request(FakeStore())
    body = routes.NewConversationRequest(project_id=123)

    with pytest.raises(HTTPException) as exc_info:
        routes.new_conversation_endpoint(body, request)

    assert exc_info.value.status_code == 403
    assert exc_info.value.detail == "No access to this project"


def test_new_conversation_uses_authenticated_user(monkeypatch):
    calls = []

    class FakeStore:
        def create_conversation(self, user_id, project_id):
            calls.append((user_id, project_id))
            return "conversation-123"

    principal = FakePrincipal()
    principal.user_id = "different-user"

    monkeypatch.setattr(
        routes, "authenticate", lambda request: principal
    )

    request = make_request(FakeStore())
    body = routes.NewConversationRequest(project_id=456)

    routes.new_conversation_endpoint(body, request)

    assert calls == [("different-user", 456)]

class FakeHistoryStore:
    def __init__(self, latest=None, messages=()):
        self.latest = latest
        self.messages = list(messages)
        self.calls = []

    def get_latest_conversation_id(self, user_id, project_id):
        self.calls.append(("latest", user_id, project_id))
        return self.latest

    def get_message_for_display(self, conversation_id, user_id, project_id):
        self.calls.append(("messages", conversation_id, user_id, project_id))
        return self.messages


MESSAGES = [{"id": "m1", "role": "user", "content": "q"}, {"id": "m2", "role": "assistant", "content": "a"}]


def test_history_returns_latest_conversation(monkeypatch):
    monkeypatch.setattr(routes, "authenticate", lambda request: FakePrincipal())
    store = FakeHistoryStore(latest="conv-1", messages=MESSAGES)

    response = routes.history_endpoint(123, make_request(store))

    assert response == {"conversationId": "conv-1", "messages": MESSAGES}
    assert store.calls == [("latest", "user-1", 123), ("messages", "conv-1", "user-1", 123)]


def test_history_uses_given_conversation(monkeypatch):
    monkeypatch.setattr(routes, "authenticate", lambda request: FakePrincipal())
    store = FakeHistoryStore(messages=MESSAGES)

    response = routes.history_endpoint(123, make_request(store), conversation_id="conv-2")

    assert response["conversationId"] == "conv-2"
    assert store.calls == [("messages", "conv-2", "user-1", 123)]


def test_history_is_empty_without_conversations(monkeypatch):
    monkeypatch.setattr(routes, "authenticate", lambda request: FakePrincipal())
    store = FakeHistoryStore()

    assert routes.history_endpoint(123, make_request(store)) == {"conversationId": None, "messages": []}
    assert store.calls == [("latest", "user-1", 123)]


def test_history_is_empty_for_another_users_conversation(monkeypatch):
    # The store checks ownership in its query and returns no messages for someone else's conversation.
    monkeypatch.setattr(routes, "authenticate", lambda request: FakePrincipal())
    store = FakeHistoryStore(messages=[])

    response = routes.history_endpoint(123, make_request(store), conversation_id="someone-elses")

    assert response == {"conversationId": None, "messages": []}


def test_history_forbidden_without_project_access(monkeypatch):
    monkeypatch.setattr(routes, "authenticate", lambda request: FakePrincipal(has_access=False))
    store = FakeHistoryStore(latest="conv-1", messages=MESSAGES)

    with pytest.raises(HTTPException) as exc_info:
        routes.history_endpoint(123, make_request(store))

    assert exc_info.value.status_code == 403
    assert store.calls == []
