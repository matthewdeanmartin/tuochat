"""What the Duo provider does when a stream breaks. GitLab itself is faked throughout."""

from __future__ import annotations

import json
from typing import Any

import pytest

from tuochat.provider import duo, incomplete_reason
from tuochat.provider.duo import DuoAPIError, DuoProvider


def chunk(content: str, chunk_id: int | None) -> str:
    """Build one Action Cable message carrying answer text."""
    response = {"content": content, "chunkId": chunk_id, "errors": None}
    return json.dumps({"message": {"result": {"data": {"aiCompletionResponse": response}}}})


class FakeSocket:
    """A WebSocket that replays a script, then stays silent."""

    script: list[Any] = []

    def __init__(self, *_args: Any, **_kwargs: Any) -> None:
        opening = [json.dumps({"type": "welcome"}), json.dumps({"type": "confirm_subscription"})]
        self.queue = [*opening, *FakeSocket.script]

    def connect(self) -> None:
        """Pretend to connect."""

    def close(self) -> None:
        """Pretend to close."""

    def send(self, _message: str) -> None:
        """Ignore outgoing messages."""

    def set_recv_timeout(self, _timeout: float) -> None:
        """Ignore the timeout."""

    def recv(self) -> str | None:
        """Return the next scripted item."""
        if not self.queue:
            raise TimeoutError
        item = self.queue.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


class FakeGitLab:
    """Answers GraphQL calls and counts how often the question was asked."""

    def __init__(self, *, saved_answer: str | None = None, chat_available: bool = True) -> None:
        self.saved_answer = saved_answer
        self.chat_available = chat_available
        self.questions: list[str] = []
        self.action_result: dict[str, Any] | Exception = {"data": {"aiAction": {"requestId": "r1", "errors": []}}}

    def graphql(self, query: str, variables: dict[str, Any] | None = None) -> dict[str, Any]:
        """Stand in for DuoProvider.graphql."""
        if "currentUser" in query:
            user = {"id": "u1", "username": "me", "duoChatAvailable": self.chat_available}
            return {"data": {"currentUser": user}}
        if "aiMessages" in query:
            nodes = [{"content": self.saved_answer}] if self.saved_answer else []
            return {"data": {"aiMessages": {"nodes": nodes}}}
        self.questions.append((variables or {})["question"])
        if isinstance(self.action_result, Exception):
            raise self.action_result
        return self.action_result


@pytest.fixture
def connect(monkeypatch):
    """Return a function that wires a provider to a script and a fake GitLab."""
    monkeypatch.setattr(duo, "WebSocketClient", FakeSocket)
    monkeypatch.setattr(duo.time, "sleep", lambda _seconds: None)

    def build(script: list[Any], gitlab: FakeGitLab, timeout: int = 5) -> DuoProvider:
        monkeypatch.setattr(FakeSocket, "script", script)
        provider = DuoProvider("https://gitlab.example.com", "glpat-x", timeout=timeout)
        monkeypatch.setattr(provider, "graphql", gitlab.graphql)
        return provider

    return build


BREAKS = [None, ConnectionError("reset"), json.dumps({"type": "disconnect", "reason": "restart"})]


@pytest.mark.parametrize("broken", BREAKS)
def test_rest_of_a_broken_answer_is_fetched_without_asking_twice(connect, broken):
    gitlab = FakeGitLab(saved_answer="Hello world, in full")
    provider = connect([chunk("Hello", 1), chunk("Hello wor", 2), broken], gitlab)

    assert "".join(provider.chat("q")) == "Hello world, in full"
    assert incomplete_reason(provider) is None
    assert gitlab.questions == ["q"]


@pytest.mark.parametrize("broken", BREAKS)
def test_a_broken_answer_that_cannot_be_recovered_is_marked_incomplete(connect, broken):
    gitlab = FakeGitLab()
    provider = connect([chunk("Hello", 1), chunk("Hello wor", 2), broken], gitlab)

    assert "".join(provider.chat("q")) == "Hello wor"
    assert incomplete_reason(provider)
    assert gitlab.questions == ["q"]


def test_a_single_chunk_is_not_lost_when_the_connection_closes(connect):
    provider = connect([chunk("Hello", 1), None], FakeGitLab())

    assert list(provider.chat("q")) == ["Hello"]
    assert incomplete_reason(provider) == "the connection closed early"


def test_no_text_at_all_is_an_error_not_an_empty_answer(connect):
    provider = connect([None], FakeGitLab())

    with pytest.raises(DuoAPIError, match="No answer arrived"):
        list(provider.chat("q"))


def test_a_silent_server_hits_the_timeout(connect):
    provider = connect([], FakeGitLab(), timeout=0)

    with pytest.raises(DuoAPIError, match="timed out"):
        list(provider.chat("q"))


def test_the_warning_is_cleared_by_the_next_complete_answer(connect):
    provider = connect([chunk("Hel", 1), None], FakeGitLab())
    list(provider.chat("q"))
    assert incomplete_reason(provider)

    FakeSocket.script = [chunk("Fine", None)]
    assert list(provider.chat("q")) == ["Fine"]
    assert incomplete_reason(provider) is None


def test_question_is_not_resent_when_the_request_fails_part_way(connect):
    gitlab = FakeGitLab(saved_answer="should not be used")
    gitlab.action_result = TimeoutError("read timed out")
    provider = connect([], gitlab)

    with pytest.raises(ConnectionError, match="not sent a second time"):
        list(provider.chat("q"))
    assert gitlab.questions == ["q"]


def test_a_withdrawn_api_is_reported_in_plain_words(connect):
    gitlab = FakeGitLab(chat_available=False)
    gitlab.action_result = {"data": None, "errors": [{"message": "InputObject 'AiActionInput' has no field 'chat'"}]}
    provider = connect([], gitlab)

    with pytest.raises(DuoAPIError, match="no field 'chat'.*not available to this account.*OpenRouter"):
        list(provider.chat("q"))
