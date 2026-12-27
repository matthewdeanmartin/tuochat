# Quick Start

This guide gets you from a fresh install to your first conversation in about five minutes.

______________________________________________________________________

## Step 1 - Install

```bash
uv tool install "tuochat[openrouter,keyring]"
```

See [Installation](installation.md) for other methods.

______________________________________________________________________

## Step 2 - Configure

Run the interactive setup wizard:

```bash
tuochat init
```

The wizard asks for:

- **Provider** - OpenRouter (recommended for personal use) or GitLab Duo
- **Credential** - an API key from [openrouter.ai/keys](https://openrouter.ai/keys), or a GitLab token
- **Model** - for OpenRouter, a model ID such as `openai/gpt-4.1-mini`
- **Screen reader mode** - yes or no

Then it saves, and offers to stop. The remaining settings are optional.

If the `openrouter` or `keyring` package is missing, the wizard recommends stopping to install it before
you type a credential.

#### GitLab Duo

Duo needs a Duo Pro or Enterprise seat. GitLab is withdrawing this kind of chat, and tuochat's support for
it is no longer tested live.

- **PAT**: create one at **User / Preferences / Access Tokens** with the `ai_features` scope.
- **OAuth**: create an application at **User / Preferences / Applications / Add New** with redirect URI
  `http://127.0.0.1:8765/callback`. Supply the app ID and secret when prompted (or via
  `TUOCHAT_OAUTH_APP_ID` / `TUOCHAT_OAUTH_SECRET` env vars before running the wizard).

#### Changing things later

```bash
tuochat init --force       # run the wizard again, keeping your current answers as defaults
tuochat openrouter login   # change the OpenRouter key
tuochat auth login         # change the GitLab credential
tuochat doctor             # test every stored credential
```

If you prefer to skip the wizard, create the config file manually. The location depends on your
platform:

| Platform | Path |
|---|---|
| Linux | `~/.config/tuochat/config.toml` |
| macOS | `~/Library/Application Support/tuochat/config.toml` |
| Windows | `%APPDATA%\tuochat\config.toml` |

Minimal config:

```toml
[openrouter]
api_key = "sk-or-..."
model = "openai/gpt-4.1-mini"
```

Or for GitLab Duo:

```toml
[gitlab]
host = "https://gitlab.com"
token = "glpat-xxxxxxxxxxxxxxxxxxxx"
token_type = "pat"
```

______________________________________________________________________

## Step 3 - Start chatting

```bash
tuochat repl
```

On your very first run, tuochat offers an optional interactive tutorial. Type your question at the
`>` prompt and press **Enter** to send.

To submit a **multi-line message**, use `Ctrl-D` (Linux/macOS) or `Ctrl-Z` then `Enter` (Windows)
instead of Enter alone.

If you want a one-shot non-interactive run instead of the REPL, use:

```bash
tuochat chat new "Explain this repository"
```

______________________________________________________________________

## Step 4 - Exit

Type `/quit` or `/exit` at the prompt, or press `Ctrl-C`.

______________________________________________________________________

## What just happened?

- Your conversation was saved to a local SQLite database.
- A markdown transcript was written to your data folder (see [Files and Data](files-and-data.md)).
- Any extracted named code files were written as `.check` files for your review.

______________________________________________________________________

## Next steps

| Topic | Guide |
|---|---|
| Full configuration reference | [Configuration](configuration.md) |
| Interactive terminal usage | [Terminal Chat](terminal-chat.md) |
| Graphical interface | [GUI](gui.md) |
| Non-interactive / scripting | [Advanced CLI](advanced-cli.md) |
| Slash commands reference | [Slash Commands](slash-commands.md) |
