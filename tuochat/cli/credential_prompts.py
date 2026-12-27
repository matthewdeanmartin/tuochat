"""Prompts shared by first-run setup, `tuochat auth login` and `tuochat openrouter login`."""

from __future__ import annotations

import sys
from pathlib import Path

from tuochat.cli.prompts import prompt_bool, prompt_nonempty, prompt_text
from tuochat.cli.provider_choice import install_command_lines, openrouter_sdk_installed
from tuochat.config import validate_gitlab_host
from tuochat.security.credential_check import STATUS_OK, STATUS_REJECTED, check_openrouter_key, openrouter_model_exists
from tuochat.security.credentials import keyring_available, keyring_installed

DEFAULT_OPENROUTER_MODEL = "openai/gpt-4.1-mini"


class SetupStopped(RuntimeError):
    """The user chose to stop setup, or input ended before it was finished."""


def recommend_extras(config_file: Path, *, for_openrouter: bool) -> None:
    """Warn about missing optional packages before a credential is typed in.

    Raises SetupStopped when the user takes the advice to stop and install them.
    """
    needs_sdk = for_openrouter and not openrouter_sdk_installed()
    has_secret_store = keyring_available()
    if not needs_sdk and has_secret_store:
        return

    print()
    if needs_sdk:
        print(
            "OpenRouter needs the optional `openrouter` package, which is not installed. Chatting will fail without it."
        )
    if not has_secret_store:
        if keyring_installed():
            print("This computer has no working OS secret store.")
        else:
            print("The optional `keyring` package, which keeps credentials in the OS secret store, is not installed.")
        print(f"Your credential would be saved as plain text in {config_file}")

    if needs_sdk or not keyring_installed():
        # Name every extra still wanted: installing again replaces the earlier list.
        extras = ["openrouter"] if for_openrouter or openrouter_sdk_installed() else []
        print("Recommended: stop here, install the missing packages, then run this again.")
        for line in install_command_lines(*extras, "keyring"):
            print(line)
    else:
        print("Recommended: stop here and supply the credential in an environment variable instead.")

    if not prompt_bool("Continue anyway?", default=False):
        raise SetupStopped("Stopped before asking for a credential.")


def prompt_gitlab_host(default: str = "https://gitlab.com") -> str:
    """Ask for the GitLab address until a valid one is given."""
    while True:
        raw = prompt_text(f"GitLab server URL [{default}]: ", default=default)
        try:
            return validate_gitlab_host(raw)
        except ValueError as exc:
            print(exc, file=sys.stderr)


def prompt_openrouter_key(base_url: str) -> str:
    """Ask for an OpenRouter key until the service stops rejecting it."""
    print("Get an API key from https://openrouter.ai/keys")
    while True:
        api_key = prompt_nonempty("OpenRouter API key (input hidden): ", secret=True)
        check = check_openrouter_key(api_key, base_url)
        print(check.detail)
        if check.status == STATUS_REJECTED:
            print("Please try again, or press Ctrl+C to stop.")
            continue
        if check.status != STATUS_OK:
            print("Continuing with this key. `tuochat doctor` can check it again later.")
        return api_key


def prompt_openrouter_model(base_url: str, default: str = "") -> str:
    """Ask for a model ID and confirm that the service offers it."""
    print("Pick a model ID from https://openrouter.ai/models")
    shown = default or DEFAULT_OPENROUTER_MODEL
    while True:
        model = prompt_text(f"Model [{shown}]: ", default=shown)
        if openrouter_model_exists(model, base_url) is not False:
            return model
        print(f"{model!r} is not in the list of available models.", file=sys.stderr)
        if prompt_bool("Use it anyway?", default=False):
            return model


__all__ = [
    "DEFAULT_OPENROUTER_MODEL",
    "SetupStopped",
    "prompt_gitlab_host",
    "prompt_openrouter_key",
    "prompt_openrouter_model",
    "recommend_extras",
]
