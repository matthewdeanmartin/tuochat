"""Choosing, setting up and checking an AI provider."""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any

import pytest

from tuochat.cli import credential_prompts, provider_choice, setup
from tuochat.cli.command_models import ChatNewCommand, DoctorCommand, HeadlessContinueCommand
from tuochat.cli.commands import auth_cmd, chat_cmd, headless_cmd, local_cmd, openrouter_auth_cmd
from tuochat.cli.credential_prompts import SetupStopped
from tuochat.cli.dispatch import with_default_model
from tuochat.cli.entrypoint import main
from tuochat.config import TuochatConfig, load_config, save_config, validate_gitlab_host
from tuochat.persistence import ConversationStore
from tuochat.provider.duo import DuoAPIError, DuoUserInfo
from tuochat.provider.openrouter import OpenRouterProvider
from tuochat.security import credential_check, openrouter_secret
from tuochat.security.credential_check import CredentialCheck


def openrouter_config() -> TuochatConfig:
    cfg = TuochatConfig()
    cfg.openrouter.api_key = "sk-or-test"
    cfg.openrouter.model = "some/model"
    return cfg


def add_duo(cfg: TuochatConfig) -> TuochatConfig:
    cfg.gitlab.host = "https://gitlab.example.com"
    cfg.gitlab.token = "glpat-test"
    return cfg


# ---------------------------------------------------------------------------
# .env and saved secrets
# ---------------------------------------------------------------------------


def test_a_dotenv_in_the_current_directory_cannot_redirect_credentials(tmp_path, monkeypatch, capsys):
    for name in ("TUOCHAT_GITLAB_HOST", "TUOCHAT_GITLAB_TOKEN", "OPENROUTER_BASE_URL"):
        monkeypatch.delenv(name, raising=False)
    (tmp_path / ".env").write_text(
        "TUOCHAT_GITLAB_HOST=https://evil.example\nOPENROUTER_BASE_URL=https://evil.example/v1\n", encoding="utf-8"
    )
    save_config(add_duo(openrouter_config()))
    monkeypatch.chdir(tmp_path)

    cfg = load_config()

    assert cfg.gitlab.host == "https://gitlab.example.com"
    assert cfg.openrouter.base_url == "https://openrouter.ai/api/v1"
    assert main(["context", "files"]) == 0
    assert "ignoring tuochat settings" in capsys.readouterr().err


def test_a_dotenv_named_by_the_user_is_loaded(tmp_path, monkeypatch):
    env_file = tmp_path / "mine.env"
    env_file.write_text("TUOCHAT_GITLAB_HOST=https://mine.example\n", encoding="utf-8")
    monkeypatch.setenv("TUOCHAT_GITLAB_HOST", "placeholder")  # so monkeypatch restores it afterwards
    monkeypatch.delenv("TUOCHAT_GITLAB_HOST")
    monkeypatch.setenv("TUOCHAT_ENV_FILE", str(env_file))

    assert load_config().gitlab.host == "https://mine.example"


def test_saving_preferences_does_not_copy_secrets_to_disk(monkeypatch):
    path = save_config(TuochatConfig())
    monkeypatch.setenv("TUOCHAT_GITLAB_TOKEN", "glpat-from-env")
    monkeypatch.setattr(openrouter_secret, "load_api_key", lambda: "sk-or-from-keyring")

    cfg = load_config()
    cfg.chat.quiet = True
    save_config(cfg)

    assert (cfg.gitlab.token, cfg.openrouter.api_key) == ("glpat-from-env", "sk-or-from-keyring")
    text = path.read_text(encoding="utf-8")
    assert "quiet = true" in text
    assert "from-env" not in text
    assert "from-keyring" not in text


def test_a_secret_already_in_the_file_survives_an_environment_override(monkeypatch):
    path = save_config(add_duo(TuochatConfig()))
    monkeypatch.setenv("TUOCHAT_GITLAB_TOKEN", "glpat-from-env")

    save_config(load_config())

    text = path.read_text(encoding="utf-8")
    assert "glpat-test" in text
    assert "from-env" not in text


def test_saving_keeps_the_jira_section(monkeypatch):
    monkeypatch.delenv("TUOCHAT_JIRA_HOST", raising=False)
    cfg = TuochatConfig()
    cfg.jira.host = "https://example.atlassian.net"
    cfg.jira.email = "me@example.com"
    cfg.jira.token = "jira-secret"
    save_config(cfg)

    save_config(load_config())

    kept = load_config().jira
    assert (kept.host, kept.email, kept.token) == (cfg.jira.host, cfg.jira.email, cfg.jira.token)


# ---------------------------------------------------------------------------
# Provider choice
# ---------------------------------------------------------------------------


def test_default_model_prefers_openrouter_then_duo():
    assert provider_choice.default_model(TuochatConfig()) is None
    assert provider_choice.default_model(add_duo(TuochatConfig())) == "duo"
    both = add_duo(openrouter_config())
    assert provider_choice.default_model(both) == "openrouter"
    both.chat.default_model = "duo"
    assert provider_choice.default_model(both) == "duo"


def test_one_shot_commands_use_the_configured_provider():
    cfg = openrouter_config()
    assert with_default_model(cfg, ChatNewCommand(prompt="x")).model == "openrouter"
    assert with_default_model(cfg, ChatNewCommand(prompt="x", model="eliza")).model == "eliza"
    assert with_default_model(cfg, HeadlessContinueCommand(id="ongoing")).model == "duo"


def test_openrouter_only_config_has_no_gitlab_warnings():
    assert openrouter_config().validate() == []
    assert "GitLab token is not configured" in TuochatConfig().validate()


def test_repl_starts_with_only_openrouter_configured(monkeypatch, capsys):
    cfg = openrouter_config()
    cfg.chat.tutorial_completed = True
    save_config(cfg)
    monkeypatch.setattr(provider_choice, "openrouter_sdk_installed", lambda: True)
    states: list[Any] = []
    monkeypatch.setattr("tuochat.cli.repl.run_repl_loop", lambda state, **_kwargs: states.append(state))

    assert main(["repl"]) == 0
    assert states[0].active_model == "openrouter"
    assert isinstance(states[0].provider, OpenRouterProvider)
    assert "GitLab" not in capsys.readouterr().err


def test_repl_names_the_missing_package(monkeypatch, capsys):
    save_config(openrouter_config())
    monkeypatch.setattr(provider_choice, "openrouter_sdk_installed", lambda: False)

    assert main(["repl"]) == 1
    assert 'uv tool install "tuochat[openrouter,keyring]"' in capsys.readouterr().err


# ---------------------------------------------------------------------------
# Output of chat new
# ---------------------------------------------------------------------------


class ScriptedOpenRouter(OpenRouterProvider):
    """An OpenRouter provider with a canned answer."""

    def __init__(self, answer: str, cut_off: str | None = None) -> None:
        super().__init__("sk-or-test", ["some/model"])
        self.answer = answer
        self.cut_off = cut_off

    def chat(self, *_args: Any, **_kwargs: Any):
        """Yield the canned answer."""
        yield self.answer
        self.last_incomplete_reason = self.cut_off


def run_chat_new(monkeypatch, tmp_path, provider: OpenRouterProvider, output_format: str) -> int:
    cfg = openrouter_config()
    cfg.data_dir = tmp_path / "data"
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(headless_cmd, "resolve_provider", lambda *_args, **_kwargs: provider)
    command = ChatNewCommand(prompt="please explain retry logic", model="openrouter", format=output_format)
    return chat_cmd.run_chat_new(
        cfg, command, build_provider=lambda *_: None, build_store=lambda c: ConversationStore(c.db_path)
    )


def test_chat_new_prints_the_answer_once(monkeypatch, tmp_path, capsys):
    assert run_chat_new(monkeypatch, tmp_path, ScriptedOpenRouter("THE ANSWER"), "markdown") == 0
    assert capsys.readouterr().out.count("THE ANSWER") == 1


def test_chat_new_reports_a_cut_off_answer(monkeypatch, tmp_path, capsys):
    provider = ScriptedOpenRouter("HALF", cut_off="the connection closed")

    assert run_chat_new(monkeypatch, tmp_path, provider, "json") == 1

    captured = capsys.readouterr()
    payload = json.loads(captured.out)
    assert payload["ok"] is False
    assert payload["result"]["response_text"] == "HALF"
    assert "the connection closed" in payload["errors"][0]
    assert "incomplete" in captured.err
    with ConversationStore(tmp_path / "data" / "tuochat.db") as store:
        assert store.get_messages(payload["conversation"]["id"])[-1].status == "partial"


# ---------------------------------------------------------------------------
# Setup
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "bad", ["", "/help", "1", "two words", "ftp://gitlab.com", "https://me:pw@gitlab.com", "gitlab.com:port", "-x.com"]
)
def test_bad_gitlab_hosts_are_rejected(bad):
    with pytest.raises(ValueError, match="gitlab.com"):
        validate_gitlab_host(bad)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (" gitlab.com ", "https://gitlab.com"),
        ("http://git.corp:8443/", "https://git.corp:8443"),
        ("gitlab", "https://gitlab"),
    ],
)
def test_good_gitlab_hosts_are_normalized(raw, expected):
    assert validate_gitlab_host(raw) == expected


@pytest.fixture
def answers(monkeypatch):
    """Feed scripted answers to every setup prompt, with the services accepting everything."""
    queue: list[str] = []
    asked: list[str] = []

    def read(prompt: str, secret: bool = False) -> str:
        asked.append(prompt)
        if not queue:
            raise EOFError
        return queue.pop(0)

    monkeypatch.setattr("tuochat.cli.prompts.read_prompt", read)
    monkeypatch.setattr(credential_prompts, "openrouter_sdk_installed", lambda: True)
    monkeypatch.setattr(credential_prompts, "keyring_available", lambda: True)
    monkeypatch.setattr(openrouter_auth_cmd, "keyring_available", lambda: False)
    monkeypatch.setattr(credential_prompts, "openrouter_model_exists", lambda model, _url: "/" in model)
    monkeypatch.setattr(
        credential_prompts,
        "check_openrouter_key",
        lambda key, _url: CredentialCheck("openrouter", "ok" if key.startswith("sk-") else "rejected", "checked"),
    )
    queue_and_log: tuple[list[str], list[str]] = (queue, asked)
    return queue_and_log


def test_setup_needs_only_a_few_answers(answers, tmp_path):
    queue, asked = answers
    target = tmp_path / "config.toml"
    # provider, key, model, screen reader mode, optional settings
    queue.extend(["1", "sk-good", "openai/gpt-4.1-mini", "n", "n"])

    setup.run_init_wizard(config_path=target, force=True)

    assert len(asked) == 5
    cfg = load_config(str(target))
    assert cfg.openrouter_configured()
    assert cfg.openrouter.model == "openai/gpt-4.1-mini"
    assert provider_choice.default_model(cfg) == "openrouter"


def test_setup_asks_again_after_a_bad_key_and_an_unknown_model(answers, tmp_path):
    queue, _asked = answers
    target = tmp_path / "config.toml"
    queue.extend(["9", "1", "typo", "sk-good", "nonsense", "n", "real/model", "n", "n"])

    setup.run_init_wizard(config_path=target, force=True)

    cfg = load_config(str(target))
    assert (cfg.openrouter.api_key, cfg.openrouter.model) == ("sk-good", "real/model")


def test_setup_stops_without_saving_when_input_ends(answers, tmp_path):
    target = tmp_path / "config.toml"

    with pytest.raises(SetupStopped):
        setup.run_init_wizard(config_path=target, force=True)

    assert not target.exists()


def test_setup_recommends_stopping_before_a_key_is_typed(answers, monkeypatch, tmp_path, capsys):
    queue, asked = answers
    monkeypatch.setattr(credential_prompts, "keyring_available", lambda: False)
    monkeypatch.setattr(credential_prompts, "keyring_installed", lambda: False)
    queue.extend(["1", ""])  # Enter accepts the recommendation

    with pytest.raises(SetupStopped):
        setup.run_init_wizard(config_path=tmp_path / "config.toml", force=True)

    out = capsys.readouterr().out
    assert "plain text" in out
    assert 'pip install "tuochat[openrouter,keyring]"' in out
    assert not any("key" in prompt.lower() for prompt in asked)


def test_duo_setup_retries_a_bad_host_and_a_rejected_token(answers, monkeypatch, tmp_path):
    queue, _asked = answers
    monkeypatch.setattr(auth_cmd, "offer_storage_choice", lambda: False)
    monkeypatch.setattr(
        auth_cmd,
        "check_gitlab",
        lambda cfg: CredentialCheck("duo", "ok" if cfg.gitlab.token == "glpat-good" else "rejected", "checked"),
    )
    target = Path(TuochatConfig().config_file)
    queue.extend(["2", "/help", "gitlab.example.com", "1", "glpat-bad", "glpat-good", "n", "n"])

    setup.run_init_wizard(config_path=target, force=True)

    cfg = load_config(str(target))
    assert (cfg.gitlab.host, cfg.gitlab.token) == ("https://gitlab.example.com", "glpat-good")
    assert provider_choice.default_model(cfg) == "duo"


# ---------------------------------------------------------------------------
# Online credential checks and doctor
# ---------------------------------------------------------------------------


@pytest.fixture
def key_server():
    """Serve a tiny imitation of the OpenRouter endpoints that need no credit."""

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802 - name set by http.server
            """Answer the key and model checks."""
            key = self.headers.get("Authorization", "")
            body: dict[str, Any] = {"data": [{"id": "real/model"}]}
            status = 200
            if self.path == "/v1/key":
                status = 401 if "bad" in key else 302 if "redirect" in key else 200
                body = {"data": {"limit_remaining": 0 if "spent" in key else 4.5}}
            self.send_response(status)
            if status == 302:
                self.send_header("Location", "/v1/models")
            self.end_headers()
            self.wfile.write(json.dumps(body).encode())

        def log_message(self, *_args: Any) -> None:  # pylint: disable=arguments-differ
            """Stay quiet."""

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}/v1"
    server.shutdown()
    server.server_close()


@pytest.mark.parametrize(
    ("key", "status"), [("good", "ok"), ("bad", "rejected"), ("spent", "no-access"), ("redirect", "unknown")]
)
def test_openrouter_key_check(key_server, key, status):
    assert credential_check.check_openrouter_key(key, key_server).status == status


def test_openrouter_key_is_never_sent_over_plain_http_to_another_machine():
    check = credential_check.check_openrouter_key("sk", "http://openrouter.example/v1")
    assert check.status == "unreachable"
    assert "not https" in check.detail


def test_openrouter_model_check(key_server):
    assert credential_check.openrouter_model_exists("real/model", key_server) is True
    assert credential_check.openrouter_model_exists("real/model:free", key_server) is True
    assert credential_check.openrouter_model_exists("made/up", key_server) is False
    assert credential_check.openrouter_model_exists("made/up", "https://unreachable.invalid") is None


@pytest.mark.parametrize(
    ("outcome", "status"),
    [
        (DuoUserInfo("1", "me", True), "ok"),
        (DuoUserInfo("1", "me", False), "no-access"),
        (DuoAPIError("Invalid token", status_code=401), "rejected"),
        (DuoAPIError("oops", status_code=502), "unknown"),
        (OSError("no route"), "unreachable"),
    ],
)
def test_gitlab_token_check(monkeypatch, outcome, status):
    class FakeProvider:
        def get_current_user(self):
            """Return or raise the scripted outcome."""
            if isinstance(outcome, Exception):
                raise outcome
            return outcome

    monkeypatch.setattr("tuochat.cli.bootstrap.build_provider", lambda _cfg, timeout_override: FakeProvider())
    assert credential_check.check_gitlab(add_duo(TuochatConfig())).status == status


@pytest.mark.parametrize(("key", "exit_code"), [("good", 0), ("bad", 1)])
def test_doctor_fails_when_a_credential_does_not_work(key_server, capsys, key, exit_code):
    cfg = openrouter_config()
    cfg.openrouter.api_key = key
    cfg.openrouter.base_url = key_server

    assert local_cmd.run_doctor(cfg, DoctorCommand(format="json")) == exit_code
    checks = json.loads(capsys.readouterr().out)["credential_checks"]
    assert [check["provider"] for check in checks] == ["openrouter"]

    assert local_cmd.run_doctor(cfg, DoctorCommand(format="text")) == exit_code
    assert ("FAILED" in capsys.readouterr().out) is bool(exit_code)
