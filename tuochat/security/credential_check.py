"""Ask the configured services whether the stored credentials actually work."""

# pylint: disable=import-outside-toplevel
from __future__ import annotations

import json
import logging
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any
from urllib.parse import urlparse

if TYPE_CHECKING:
    from tuochat.config import TuochatConfig

logger = logging.getLogger("tuochat.security.credential_check")

CHECK_TIMEOUT_SECONDS = 15

STATUS_OK = "ok"
STATUS_REJECTED = "rejected"
STATUS_NO_ACCESS = "no-access"
STATUS_UNREACHABLE = "unreachable"
STATUS_UNKNOWN = "unknown"


@dataclass(frozen=True)
class CredentialCheck:
    """The outcome of checking one service's credentials."""

    provider: str
    status: str
    detail: str

    @property
    def failed(self) -> bool:
        """Return True when chatting with this provider is known not to work right now."""
        return self.status in {STATUS_REJECTED, STATUS_NO_ACCESS, STATUS_UNREACHABLE}

    def as_dict(self) -> dict[str, str]:
        """Return a JSON-friendly form."""
        return {"provider": self.provider, "status": self.status, "detail": self.detail}


class RefuseRedirects(urllib.request.HTTPRedirectHandler):
    """Do not follow redirects, because urllib would forward the Authorization header."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: D102
        """Return None so the redirect surfaces as an HTTPError."""
        return None


def safe_to_send_key(url: str) -> bool:
    """Return True for https, or plain http to this machine only."""
    parsed = urlparse(url)
    if parsed.scheme == "https":
        return bool(parsed.hostname)
    return parsed.scheme == "http" and parsed.hostname in {"localhost", "127.0.0.1", "::1"}


def get_json(url: str, api_key: str = "") -> Any:
    """GET a JSON document, optionally with a bearer key."""
    if not safe_to_send_key(url):
        raise ValueError(f"refusing to contact {url} because it is not https")
    headers = {"Accept": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    request = urllib.request.Request(url, headers=headers)
    opener = urllib.request.build_opener(RefuseRedirects())
    with opener.open(request, timeout=CHECK_TIMEOUT_SECONDS) as response:
        return json.loads(response.read())


def check_openrouter_key(api_key: str, base_url: str) -> CredentialCheck:
    """Check an OpenRouter key without spending any credit."""
    try:
        payload = get_json(f"{base_url.rstrip('/')}/key", api_key)
    except urllib.error.HTTPError as exc:
        if exc.code in {401, 403}:
            return CredentialCheck("openrouter", STATUS_REJECTED, f"The API key was rejected (HTTP {exc.code}).")
        return CredentialCheck(
            "openrouter", STATUS_UNKNOWN, f"{base_url} answered HTTP {exc.code}, so the key could not be checked."
        )
    except json.JSONDecodeError:
        return CredentialCheck("openrouter", STATUS_UNKNOWN, f"{base_url} did not answer the key check with JSON.")
    except (OSError, ValueError) as exc:
        return CredentialCheck("openrouter", STATUS_UNREACHABLE, f"Could not check the key: {exc}")
    data = payload.get("data") if isinstance(payload, dict) else None
    remaining = data.get("limit_remaining") if isinstance(data, dict) else None
    if isinstance(remaining, (int, float)):
        if remaining <= 0:
            return CredentialCheck(
                "openrouter", STATUS_NO_ACCESS, "The API key works, but its spending limit is used up."
            )
        return CredentialCheck("openrouter", STATUS_OK, f"The API key works (${remaining:.2f} left on its limit).")
    return CredentialCheck("openrouter", STATUS_OK, "The API key works.")


def openrouter_model_exists(model: str, base_url: str) -> bool | None:
    """Return whether the service lists a model, or None when that cannot be determined."""
    try:
        payload = get_json(f"{base_url.rstrip('/')}/models")
        listed = {str(item["id"]) for item in payload["data"]}
    except (OSError, ValueError, KeyError, TypeError) as exc:
        logger.debug("could not list models: %s", exc)
        return None
    # Routing suffixes such as ":free" or ":online" are not always listed.
    return model in listed or model.rsplit(":", 1)[0] in listed


def check_gitlab(cfg: TuochatConfig) -> CredentialCheck:
    """Check the GitLab token, and whether GitLab still offers this account Duo Chat."""
    from tuochat.cli.bootstrap import build_provider
    from tuochat.provider.duo import DuoAPIError

    try:
        user = build_provider(cfg, timeout_override=CHECK_TIMEOUT_SECONDS).get_current_user()
    except DuoAPIError as exc:
        if exc.status_code is not None and exc.status_code not in {401, 403}:
            return CredentialCheck("duo", STATUS_UNKNOWN, f"{cfg.gitlab.host} answered HTTP {exc.status_code}.")
        return CredentialCheck("duo", STATUS_REJECTED, f"{cfg.gitlab.host} did not accept the token: {exc}"[:300])
    except (OSError, ValueError) as exc:
        return CredentialCheck("duo", STATUS_UNREACHABLE, f"Could not reach {cfg.gitlab.host}: {exc}")
    if not user.duo_chat_available:
        return CredentialCheck(
            "duo",
            STATUS_NO_ACCESS,
            f"The token works for @{user.username}, but GitLab reports that Duo Chat is not available to this account.",
        )
    return CredentialCheck("duo", STATUS_OK, f"The token works for @{user.username}, and Duo Chat is available.")


def check_configured_credentials(cfg: TuochatConfig) -> list[CredentialCheck]:
    """Check every provider that has a credential."""
    checks: list[CredentialCheck] = []
    if cfg.openrouter.api_key:
        checks.append(check_openrouter_key(cfg.openrouter.api_key, cfg.openrouter.base_url))
    if cfg.duo_configured():
        checks.append(check_gitlab(cfg))
    return checks


__all__ = [
    "STATUS_NO_ACCESS",
    "STATUS_OK",
    "STATUS_REJECTED",
    "STATUS_UNKNOWN",
    "STATUS_UNREACHABLE",
    "CredentialCheck",
    "check_configured_credentials",
    "check_gitlab",
    "check_openrouter_key",
    "openrouter_model_exists",
]
