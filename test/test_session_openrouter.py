"""Tests for the OpenRouter wiring in tuochat.cli.session."""

from __future__ import annotations

from pathlib import Path

import pytest

from tuochat.cli import session
from tuochat.cli.models import ReplState
from tuochat.cli.session import build_openrouter_provider, conversation_history_for_openrouter
from tuochat.config import TuochatConfig
from tuochat.models import Conversation
from tuochat.persistence.store import NullConversationStore
from tuochat.provider.eliza import ElizaProvider
from tuochat.provider.openrouter import OpenRouterAPIError


def make_state_stub(conversation: Conversation) -> ReplState:
    """Build a typed state object exposing the conversation history."""
    cfg = TuochatConfig()
    return ReplState(
        conv=conversation,
        store=NullConversationStore(Path("unused.db")),
        provider=ElizaProvider(),
        cfg=cfg,
        streaming=True,
    )


def test_build_openrouter_provider_requires_api_key():
    cfg = TuochatConfig()
    cfg.openrouter.api_key = ""
    cfg.openrouter.models = ["openai/gpt-4.1-mini"]
    with pytest.raises(OpenRouterAPIError, match="API key"):
        build_openrouter_provider(cfg)


def test_build_openrouter_provider_requires_models():
    cfg = TuochatConfig()
    cfg.openrouter.api_key = "sk-test"
    cfg.openrouter.model = ""
    cfg.openrouter.models = []
    with pytest.raises(OpenRouterAPIError, match="model"):
        build_openrouter_provider(cfg)


def test_build_openrouter_provider_uses_effective_models_and_rotation():
    cfg = TuochatConfig()
    cfg.openrouter.api_key = "sk-test"
    cfg.openrouter.models = ["openai/gpt-4.1-mini", "openrouter/free"]
    cfg.openrouter.rotate_models = True
    cfg.openrouter.base_url = "https://router.example.test/v1"
    provider = build_openrouter_provider(cfg)
    assert provider.models == ["openai/gpt-4.1-mini", "openrouter/free"]
    assert provider.rotate_models is True
    assert provider.base_url == "https://router.example.test/v1"


def test_build_openrouter_provider_override_pins_single_model_and_disables_rotation():
    cfg = TuochatConfig()
    cfg.openrouter.api_key = "sk-test"
    cfg.openrouter.models = ["a", "b", "c"]
    cfg.openrouter.rotate_models = True
    provider = build_openrouter_provider(cfg, model_override="explicit")
    assert provider.models == ["explicit"]
    assert provider.rotate_models is False


def test_conversation_history_for_openrouter_filters_and_orders_messages():
    conv = Conversation()
    conv.add_message("user", "hello")
    conv.add_message("assistant", "hi there")
    conv.add_message("system", "background")
    conv.add_message("tool", "ignored")
    conv.add_message("user", "")  # empty content stripped
    state = make_state_stub(conv)
    history = conversation_history_for_openrouter(state)
    assert history == [
        {"role": "user", "content": "hello"},
        {"role": "assistant", "content": "hi there"},
        {"role": "system", "content": "background"},
    ]


def test_conversation_history_empty_for_new_conversation():
    state = make_state_stub(Conversation())
    assert conversation_history_for_openrouter(state) == []


def send_with_answer(monkeypatch, tmp_path, *chunks: str, cut_off: str | None = None) -> ReplState:
    """Send one REPL turn to an OpenRouter provider with a scripted answer."""

    class Scripted:
        last_model_used = "some/model"
        last_incomplete_reason: str | None = None

        def chat(self, *_args, **_kwargs):
            """Yield the scripted chunks."""
            yield from chunks
            self.last_incomplete_reason = cut_off

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(session, "build_openrouter_provider", lambda *_args, **_kwargs: Scripted())
    state = make_state_stub(Conversation())
    state.cfg.data_dir = tmp_path / "data"
    state.cfg.openrouter.api_key = "my-very-own-api-key"
    state.active_model = "openrouter"
    state.mask_output = True
    session.send_chat_turn(state, "please explain retry logic to me")
    return state


def test_repl_masks_secrets_in_openrouter_answers(monkeypatch, tmp_path, capsys):
    state = send_with_answer(monkeypatch, tmp_path, "the key is my-very-", "own-api-key, keep it safe. ", "x" * 200)

    out = capsys.readouterr().out
    assert "my-very-own-api-key" not in out
    assert "keep it safe." in out
    assert state.conv.messages[-1].status == "complete"


def test_repl_marks_a_cut_off_openrouter_answer(monkeypatch, tmp_path, capsys):
    state = send_with_answer(monkeypatch, tmp_path, "half an answer", cut_off="the connection closed")

    captured = capsys.readouterr()
    assert "half an answer" in captured.out
    assert "this answer is incomplete: the connection closed" in captured.err
    assert state.conv.messages[-1].status == "partial"
