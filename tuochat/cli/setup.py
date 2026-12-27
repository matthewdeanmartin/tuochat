"""Interactive setup and classification helpers for the CLI."""

# ruff: noqa: E402,F401,F403,F811,F821,B010
from __future__ import annotations

import logging
import os
import sys
from pathlib import Path

from tuochat.cli.credential_prompts import (
    SetupStopped,
    prompt_gitlab_host,
    prompt_openrouter_key,
    prompt_openrouter_model,
    recommend_extras,
)
from tuochat.cli.prompts import (
    dedupe_preserve_order,
    prompt_bool,
    prompt_csv_list,
    prompt_input,
    prompt_int,
    prompt_pick_many,
    prompt_text,
    readprompt_input,
)
from tuochat.config import CURRENT_SETUP_VERSION, TuochatConfig
from tuochat.constants import (
    CLASSIFICATION_ANY,
    CLASSIFICATION_UNCLASSIFIED,
    CLASSIFICATION_UNKNOWN,
    ORG_MARKINGS,
    ORG_OPTIONS,
    canonical_classification_name,
    classification_display_label,
    classification_help_label,
)

logger = logging.getLogger("tuochat.cli")


def markings_for_orgs(orgs: list[str]) -> list[str]:
    """Return canned markings for the selected organizations."""
    values = (
        [marking for items in ORG_MARKINGS.values() for marking in items]
        if not orgs or "All" in orgs
        else [marking for org in orgs for marking in ORG_MARKINGS.get(org, [])]
    )
    return dedupe_preserve_order([CLASSIFICATION_UNCLASSIFIED, *values])


def configured_classifications(cfg: TuochatConfig) -> list[str]:
    """Return canonical configured classifications without the always-on built-ins duplicated."""
    raw_markings = list(getattr(getattr(cfg, "classification", None), "markings", None) or [])
    resolved: list[str] = []
    for raw in raw_markings:
        canonical = canonical_classification_name(str(raw))
        if not canonical:
            continue
        resolved.append(canonical)
    return [
        item
        for item in dedupe_preserve_order(resolved)
        if item not in {CLASSIFICATION_UNKNOWN, CLASSIFICATION_UNCLASSIFIED}
    ]


def get_valid_classifications(cfg: TuochatConfig) -> list[str]:
    """Return the list of valid classification choices, including always-on built-ins."""
    return dedupe_preserve_order(
        [CLASSIFICATION_UNKNOWN, CLASSIFICATION_UNCLASSIFIED, *configured_classifications(cfg)]
    )


def classification_rank_map(cfg: TuochatConfig) -> dict[str, int]:
    """Return the configured classification ordering."""
    markings = [CLASSIFICATION_UNCLASSIFIED, *configured_classifications(cfg)]
    return {marking.upper(): index for index, marking in enumerate(markings)}


def normalized_max_classifications(cfg: TuochatConfig) -> list[str]:
    """Return normalized configured max classifications."""
    raw_values = list(getattr(getattr(cfg, "classification", None), "max_markings", None) or [])
    if not raw_values:
        return []
    valid = get_valid_classifications(cfg)
    valid_by_upper = {item.upper(): item for item in valid}
    resolved: list[str] = []
    for raw in raw_values:
        text = str(raw).strip()
        if not text:
            continue
        if text.upper() == CLASSIFICATION_ANY.upper():
            return [CLASSIFICATION_ANY]
        resolved.append(valid_by_upper.get(text.upper(), canonical_classification_name(text) or text))
    return dedupe_preserve_order(resolved)


def classification_within_max(cfg: TuochatConfig, classification: str) -> bool:
    """Return whether a classification is at or below the configured maximum."""
    maximums = normalized_max_classifications(cfg)
    if not maximums or CLASSIFICATION_ANY in maximums:
        return True
    if classification == CLASSIFICATION_UNKNOWN:
        return True
    rank_map = classification_rank_map(cfg)
    chosen_rank = rank_map.get(classification.upper())
    if chosen_rank is None:
        return False
    allowed_ranks = [rank_map[item.upper()] for item in maximums if item.upper() in rank_map]
    if not allowed_ranks:
        return True
    return chosen_rank <= max(allowed_ranks)


def classification_limit_message(cfg: TuochatConfig) -> str:
    """Return the max-classification error text."""
    maximums = normalized_max_classifications(cfg)
    if not maximums or CLASSIFICATION_ANY in maximums:
        return ""
    return f"No classifications higher than {', '.join(classification_display_label(item) for item in maximums)}."


def resolve_classification_choice(cfg: TuochatConfig, raw: str) -> str | None:
    """Resolve a raw classification input to a configured value.

    Exact configured labels win before numbered-picker indexes so numeric
    markings such as ``2`` remain selectable.
    """
    text = raw.strip()
    if not text:
        return None
    options = get_valid_classifications(cfg)
    upper = text.upper()
    for opt in options:
        if opt.upper() == upper:
            return opt
    canonical_input = canonical_classification_name(text)
    for opt in options:
        canonical = canonical_classification_name(opt)
        if canonical is not None and canonical_input == canonical:
            return opt
    if text.isdigit():
        index = int(text) - 1
        if 0 <= index < len(options):
            return options[index]
        return None
    return None


def prompt_classification(
    cfg: TuochatConfig,
    *,
    current: str | None = None,
    upcoming: bool = False,
    default: str | None = None,
) -> str | None:
    """Interactively ask the user to pick a classification marking.

    Returns the chosen marking string, or None if cancelled.
    When *default* is set, pressing Enter without input returns that value.
    """
    options = get_valid_classifications(cfg)
    label = "the upcoming conversation" if upcoming else "this conversation"
    print(f"Document classification for {label}:")
    for idx, opt in enumerate(options, start=1):
        marker = " *" if opt == current else ""
        print(f"  [{idx}] {classification_help_label(opt)}{marker}")
    if default:
        print(f"  (press Enter to keep last: {classification_display_label(default)})")
    while True:
        raw = prompt_input("classify> ").strip()
        if not raw:
            return default
        chosen = resolve_classification_choice(cfg, raw)
        if chosen is None:
            if raw.isdigit():
                print("Selection out of range.", file=sys.stderr)
            else:
                print(f"Unknown classification '{raw}'. Pick from the list.", file=sys.stderr)
            continue
        if not classification_within_max(cfg, chosen):
            print(classification_limit_message(cfg), file=sys.stderr)
            continue
        return chosen


def format_default_prompt(prompt: str, default: str | None) -> str:
    """Render a prompt string with a visible default when useful."""
    if default is None or default == "":
        return f"{prompt}: "
    return f"{prompt} [{default}]: "


def print_resource_id_guidance() -> None:
    """Explain what the Duo resource id is and when users need it."""
    print("Default resource ID guidance:")
    print("  This is the GitLab project or group context sent to Duo Chat.")
    print("  If you do not know it, leave it blank. Tuochat works without a default resource ID.")
    print("  Only fill it in if your Duo setup expects a specific GitLab project/group context.")
    print("  If someone gave you one, it is usually a GitLab global ID or an internal app-specific resource string.")
    print()


def run_init_wizard(*, config_path: str | Path | None, force: bool) -> Path:
    """Interactively create or update the config file.

    Only what is needed to chat is asked first; everything else is optional.
    Raises SetupStopped when the user stops or input ends early.
    """
    from tuochat.config import load_config, save_config

    default_cfg = TuochatConfig()
    target = Path(config_path).expanduser() if config_path is not None else default_cfg.config_file
    if target.exists() and not force:
        raise FileExistsError(f"Config file already exists: {target}")
    cfg = load_config(str(target)) if target.exists() else default_cfg

    print("Tuochat guided setup")
    print(f"Config file: {target}")

    try:
        if prompt_provider(cfg) == "openrouter":
            set_up_openrouter(cfg, target)
        else:
            set_up_duo(cfg)
    except EOFError as exc:
        raise SetupStopped(f"Setup stopped: {exc}.") from exc
    except KeyboardInterrupt as exc:
        raise SetupStopped("Setup stopped.") from exc
    cfg.setup_version = CURRENT_SETUP_VERSION
    cfg.chat.no_banner = True

    print()
    cfg.chat.blind = prompt_bool("Enable blind-friendly / screen-reader mode?", default=cfg.chat.blind)

    path = save_config(cfg, target)
    print()
    print(f"Saved config: {path}")
    print("That is all tuochat needs. Start chatting with `tuochat repl` or `tuochat gui`.")
    print()
    if prompt_bool("Go through the optional settings too? (limits, warnings, classification)", default=False):
        prompt_optional_settings(cfg)
        path = save_config(cfg, target)
        print()
        print(f"Saved config: {path}")
    print("Change settings any time with `tuochat init --force`; review them with `tuochat config`.")
    return path


def prompt_provider(cfg: TuochatConfig) -> str:
    """Ask which AI provider to use and return its key."""
    print()
    print("Which AI provider do you want to use?")
    print("  [1] OpenRouter - recommended for personal use. Many models, pay as you go.")
    print("  [2] GitLab Duo - only for accounts that still have a Duo Pro or Enterprise seat.")
    print("      GitLab is withdrawing this kind of chat, and tuochat can no longer test it live.")
    default = "2" if cfg.duo_configured() and not cfg.openrouter_configured() else "1"
    while True:
        raw, ended = readprompt_input(f"provider [{default}]> ")
        choice = raw.strip().lower()
        if not choice and ended:
            raise EOFError("input ended before a provider was chosen")
        choice = choice or default
        if choice in {"1", "openrouter"}:
            return "openrouter"
        if choice in {"2", "duo", "gitlab"}:
            return "duo"
        print("Please enter 1 or 2.", file=sys.stderr)


def set_up_openrouter(cfg: TuochatConfig, target: Path) -> None:
    """Collect and store what OpenRouter needs."""
    from tuochat.cli.commands.openrouter_auth_cmd import keep_api_key  # noqa: PLC0415

    recommend_extras(target, for_openrouter=True)
    print()
    if not (cfg.openrouter.api_key and prompt_bool("Keep the OpenRouter key you already have?", default=True)):
        keep_api_key(cfg, prompt_openrouter_key(cfg.openrouter.base_url))
    current = cfg.openrouter.effective_models()
    model = prompt_openrouter_model(cfg.openrouter.base_url, current[0] if current else "")
    if not current or model != current[0]:
        cfg.openrouter.model = model
        cfg.openrouter.models = []
    cfg.chat.default_model = "openrouter"


def set_up_duo(cfg: TuochatConfig) -> None:
    """Collect and store what GitLab Duo needs."""
    from tuochat.cli.commands.auth_cmd import interactive_login  # noqa: PLC0415
    from tuochat.provider.oauth import OAuthError  # noqa: PLC0415

    print()
    previous_host = cfg.gitlab.host
    cfg.gitlab.host = prompt_gitlab_host(previous_host or "https://gitlab.com")
    cfg.chat.default_model = "duo"
    same_host = cfg.gitlab.host == previous_host
    if cfg.gitlab.token and same_host and prompt_bool("Keep the GitLab token you already have?", default=True):
        return
    cfg.gitlab.token = ""
    try:
        interactive_login(cfg)
    except OAuthError as exc:
        print(f"Credential setup failed: {exc}")
        print("You can finish setup later with `tuochat auth login`.")


def prompt_optional_settings(cfg: TuochatConfig) -> None:
    """Ask about every setting that has a sensible default."""
    print()
    print("AI response warnings")
    cfg.chat.response_footer_warning_enabled = prompt_bool(
        "Show a disclaimer footer after each AI response?",
        default=cfg.chat.response_footer_warning_enabled,
    )
    if cfg.chat.response_footer_warning_enabled:
        cfg.chat.response_footer_warning_text = prompt_text(
            format_default_prompt("Footer warning text", cfg.chat.response_footer_warning_text),
            default=cfg.chat.response_footer_warning_text,
        )

    print()
    print("Generated file headers")
    cfg.chat.generated_file_header_enabled = prompt_bool(
        "Add a generated-by header to AI-extracted code files?",
        default=cfg.chat.generated_file_header_enabled,
    )
    if cfg.chat.generated_file_header_enabled:
        cfg.chat.generated_file_header_text = prompt_text(
            format_default_prompt("Header text (`{date}` is supported)", cfg.chat.generated_file_header_text),
            default=cfg.chat.generated_file_header_text,
        )

    print()
    print("Request limits")
    cfg.chat.max_request_chars = prompt_int(
        "Max characters per request (limits context sent to AI)",
        default=cfg.chat.max_request_chars,
        minimum=1000,
    )
    cfg.chat.context_window_tokens = prompt_int(
        "Context window tokens (model limit, used for estimation)",
        default=cfg.chat.context_window_tokens,
        minimum=1000,
    )
    cfg.chat.conversation_expiration_days = prompt_int(
        "Auto-delete conversations older than N days (0 = keep forever)",
        default=cfg.chat.conversation_expiration_days,
        minimum=0,
    )
    cfg.chat.no_write = prompt_bool(
        "No-write mode — disable local conversation history?",
        default=cfg.chat.no_write,
    )

    print()
    print("Personalization")
    cfg.personalization.enabled = prompt_bool(
        "Inject your name and role into the first message of each conversation?",
        default=cfg.personalization.enabled,
    )
    if cfg.personalization.enabled:
        cfg.personalization.name = prompt_text(
            format_default_prompt("Name", cfg.personalization.name),
            default=cfg.personalization.name,
        )
        cfg.personalization.profession = prompt_text(
            format_default_prompt("Profession / role", cfg.personalization.profession),
            default=cfg.personalization.profession,
        )

    print()
    print("Document classifications")
    cfg.classification.enabled = prompt_bool(
        "Enable document classification prompts for each conversation?",
        default=cfg.classification.enabled,
    )
    if cfg.classification.enabled:
        cfg.classification.ask_per_conversation = prompt_bool(
            "Ask for a classification at the start of each new conversation?",
            default=cfg.classification.ask_per_conversation,
        )
        cfg.classification.organizations = prompt_pick_many(
            "Pick organizations whose classification markings you use:",
            ORG_OPTIONS,
            default=cfg.classification.organizations,
        )
        available_markings = markings_for_orgs(cfg.classification.organizations)
        cfg.classification.markings = prompt_pick_many(
            "Pick the classification markings allowed for your conversations:",
            ["All", *available_markings],
            default=cfg.classification.markings
            or (["All"] if available_markings and len(available_markings) == 1 else []),
        )
        if "All" in cfg.classification.markings:
            cfg.classification.markings = available_markings
        cfg.classification.max_markings = prompt_pick_many(
            "Pick the highest classification(s) you are allowed to use (Any = no limit):",
            [CLASSIFICATION_ANY, *cfg.classification.markings],
            default=cfg.classification.max_markings or [CLASSIFICATION_ANY],
        )
        if CLASSIFICATION_ANY in cfg.classification.max_markings:
            cfg.classification.max_markings = [CLASSIFICATION_ANY]
    else:
        cfg.classification.ask_per_conversation = False
        cfg.classification.max_markings = []

    print()
    print("Warn words")
    cfg.warn_words.enabled = prompt_bool(
        "Warn before sending if the message contains certain words or phrases?",
        default=cfg.warn_words.enabled,
    )
    if cfg.warn_words.enabled:
        cfg.warn_words.phrases = prompt_csv_list(
            "Warn words / phrases (comma-separated, blank keeps current)",
            default=cfg.warn_words.phrases,
        )

    print()
    print("Notifications")
    cfg.notifications.long_request_bell_enabled = prompt_bool(
        "Play a bell when a request takes a long time?",
        default=cfg.notifications.long_request_bell_enabled,
    )
    if cfg.notifications.long_request_bell_enabled:
        cfg.notifications.long_request_bell_seconds = prompt_int(
            "Bell after how many seconds?",
            default=cfg.notifications.long_request_bell_seconds,
            minimum=1,
        )

    print()
    advanced = prompt_bool("Configure advanced settings? (timeouts, streaming, masking, etc.)", default=False)
    if advanced:
        print()
        print("Advanced settings")
        print_resource_id_guidance()
        cfg.chat.default_resource_id = (
            prompt_text(
                format_default_prompt("Default resource ID (leave blank if unknown)", cfg.chat.default_resource_id),
                default=cfg.chat.default_resource_id,
            )
            or None
        )
        cfg.chat.timeout = prompt_int("Request timeout seconds", default=cfg.chat.timeout, minimum=1)
        cfg.chat.websocket_welcome_timeout = prompt_int(
            "WebSocket welcome timeout seconds",
            default=cfg.chat.websocket_welcome_timeout,
            minimum=1,
        )
        cfg.chat.websocket_subscription_timeout = prompt_int(
            "WebSocket subscription timeout seconds",
            default=cfg.chat.websocket_subscription_timeout,
            minimum=1,
        )
        cfg.chat.streaming = prompt_bool("Enable streaming replies?", default=cfg.chat.streaming)
        cfg.chat.mask_output = prompt_bool("Mask sensitive output on screen?", default=cfg.chat.mask_output)
        cfg.chat.dot_timer = prompt_bool("Show the dot timer during long requests?", default=cfg.chat.dot_timer)
        cfg.chat.quiet = prompt_bool("Use quiet mode?", default=cfg.chat.quiet)
        cfg.chat.no_banner = prompt_bool("Hide the startup banner?", default=cfg.chat.no_banner)
        cfg.chat.safety_check_extension_for_executable_files = prompt_bool(
            "Add .check to non-.txt/.md extracted files for safety?",
            default=cfg.chat.safety_check_extension_for_executable_files,
        )
        cfg.chat.tutorial_completed = prompt_bool("Mark the built-in tutorial as already completed?", default=False)


def is_first_run(cfg: TuochatConfig, *, config_path: str | Path | None = None) -> bool:
    """Return True when no usable config or env-backed credentials exist yet."""
    has_env_credentials = bool(os.environ.get("TUOCHAT_GITLAB_HOST") and os.environ.get("TUOCHAT_GITLAB_TOKEN"))
    target = Path(config_path).expanduser() if config_path else cfg.config_file
    return (
        not target.is_file()
        and not has_env_credentials
        and not cfg.gitlab.host
        and not cfg.gitlab.token
        and not cfg.openrouter_configured()
    )


def maybe_run_first_run_setup(cfg: TuochatConfig, *, config_path: str | Path | None = None) -> TuochatConfig:
    """Offer and run interactive setup on first use."""
    if not is_first_run(cfg, config_path=config_path):
        return cfg
    from tuochat.config import load_config

    target = Path(config_path).expanduser() if config_path else cfg.config_file
    print("No Tuochat config was found, so first-run setup is starting now.")
    return load_config(str(run_init_wizard(config_path=target, force=True)))


def should_offer_first_run_tutorial(cfg: TuochatConfig) -> bool:
    """Return whether the tutorial should auto-run."""
    return not bool(getattr(getattr(cfg, "chat", None), "tutorial_completed", False))


__all__ = [
    "SetupStopped",
    "classification_limit_message",
    "classification_rank_map",
    "classification_within_max",
    "format_default_prompt",
    "get_valid_classifications",
    "is_first_run",
    "markings_for_orgs",
    "maybe_run_first_run_setup",
    "normalized_max_classifications",
    "print_resource_id_guidance",
    "prompt_classification",
    "resolve_classification_choice",
    "run_init_wizard",
    "set_up_duo",
    "set_up_openrouter",
    "should_offer_first_run_tutorial",
]
