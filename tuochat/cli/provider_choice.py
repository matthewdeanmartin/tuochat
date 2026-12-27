"""Decide which chat provider to use, and explain why one cannot be used."""

from __future__ import annotations

from importlib.util import find_spec
from typing import TYPE_CHECKING

from tuochat.constants import MODEL_LABELS

if TYPE_CHECKING:
    from tuochat.config import TuochatConfig

NO_PROVIDER_MESSAGE = (
    "No AI provider is set up yet. Run `tuochat init --force` to add one.\n"
    "  OpenRouter is recommended for personal use: https://openrouter.ai/keys\n"
    "  To look around without an account, use `--model eliza` (a toy, not an AI)."
)


def openrouter_sdk_installed() -> bool:
    """Return True when the optional OpenRouter SDK is installed."""
    return find_spec("openrouter") is not None


def install_command_lines(*extras: str) -> list[str]:
    """Return the commands that install tuochat with these extras, one per installer."""
    package = f'"tuochat[{",".join(extras)}]"'
    return [
        f"  uv:    uv tool install {package}",
        f"  pipx:  pipx install --force {package}",
        f"  pip:   pip install {package}",
    ]


def default_model(cfg: TuochatConfig) -> str | None:
    """Return the provider to start with, or None when none is configured.

    An explicit ``chat.default_model`` wins. Otherwise OpenRouter comes before
    Duo, because GitLab is withdrawing the chat API that Duo support relies on.
    """
    if cfg.chat.default_model in MODEL_LABELS:
        return cfg.chat.default_model
    if cfg.openrouter_configured():
        return "openrouter"
    if cfg.duo_configured():
        return "duo"
    return None


def model_problem(cfg: TuochatConfig, model: str | None) -> str | None:
    """Return why this provider cannot be used right now, or None when it can."""
    if model is None:
        return NO_PROVIDER_MESSAGE
    if model == "openrouter":
        if not cfg.openrouter.api_key:
            return "OpenRouter has no API key. Run `tuochat openrouter login` or `tuochat init --force`."
        if not cfg.openrouter.effective_models():
            return "OpenRouter has no model. Set `model` under [openrouter] in the config file, or OPENROUTER_MODEL."
        if not openrouter_sdk_installed():
            return "\n".join(
                [
                    "OpenRouter needs an optional package. Install it with:",
                    *install_command_lines("openrouter", "keyring"),
                ]
            )
    if model == "duo" and not cfg.duo_configured():
        return "GitLab Duo has no host or token. Run `tuochat auth login`, or use OpenRouter instead."
    return None


__all__ = [
    "NO_PROVIDER_MESSAGE",
    "default_model",
    "install_command_lines",
    "model_problem",
    "openrouter_sdk_installed",
]
