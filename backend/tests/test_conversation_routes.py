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