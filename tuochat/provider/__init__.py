"""Chat providers: OpenRouter, GitLab Duo (GraphQL + Action Cable) and Eliza."""

from tuochat.provider.duo import DuoProvider


def incomplete_reason(provider: object) -> str | None:
    """Return why a provider's last answer is missing its end, or None when it is complete."""
    reason = getattr(provider, "last_incomplete_reason", None)
    return reason if isinstance(reason, str) and reason else None


__all__ = ["DuoProvider", "incomplete_reason"]
