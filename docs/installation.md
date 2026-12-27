# Installation

Tuochat requires Python 3.11 or later and nothing else. Most people want two extras: `openrouter`, to
use OpenRouter, and `keyring`, to keep credentials in the OS secret store instead of a plain text file.

______________________________________________________________________

## Recommended: uv

[uv](https://docs.astral.sh/uv/) is the recommended way to install tuochat. It handles isolated
environments automatically.

```bash
uv tool install "tuochat[openrouter,keyring]"
```

This installs tuochat as a globally available tool in an isolated environment.

______________________________________________________________________

## pip / pipx

```bash
pip install "tuochat[openrouter,keyring]"    # into the current environment or system Python
pipx install "tuochat[openrouter,keyring]"   # isolated global install via pipx
```

______________________________________________________________________

## From source

```bash
git clone https://github.com/matthewdeanmartin/tuochat.git
cd tuochat
python -m tuochat repl
```

No virtual environment is required to run from source if you are on Python 3.11+. Without the
`openrouter` package you can use GitLab Duo or the built-in Eliza toy.

______________________________________________________________________

## Optional extras

Some features require optional dependencies. Install them with the appropriate extra:

| Extra | What it enables | Install command |
|---|---|---|
| `keyring` | Credentials in the OS secret store instead of a plain text file | `pip install "tuochat[keyring]"` |
| `gitlab` | GitLab project discovery and `/gl` artifact commands via `python-gitlab` | `pip install "tuochat[gitlab]"` |
| `jira` | Jira project and issue browsing via `/jira` | `pip install "tuochat[jira]"` |
| `openrouter` | OpenRouter models in the terminal, headless CLI, and GUI | `pip install "tuochat[openrouter]"` |
| `web` | Richer `/web` and `/web-preview` rendering engines | `pip install "tuochat[web]"` |
| `antitamper` | BagIt-based archive change diagnostics | `pip install "tuochat[antitamper]"` |
| `fast` | Faster TOML parsing (`rtoml`) | `pip install "tuochat[fast]"` |
| `selfcheck` | `pip-audit` startup security scanning support | `pip install "tuochat[selfcheck]"` |
| `code-interpreters` | Sandboxed JavaScript and Lua execution support | `pip install "tuochat[code-interpreters]"` |
| `js-miniracer` | JavaScript sandbox via MiniRacer only | `pip install "tuochat[js-miniracer]"` |
| `js-dukpy` | JavaScript sandbox via DukPy only | `pip install "tuochat[js-dukpy]"` |
| `lua` | Lua sandbox via Lupa only | `pip install "tuochat[lua]"` |
| `all` | All bundled optional extras, including OpenRouter | `pip install "tuochat[all]"` |

With `uv tool` and `pipx`, installing again replaces the earlier list of extras, so name all of them each
time.

Installing `selfcheck` only makes the `pip-audit` integration available. The startup audit is still
**disabled by default** until you enable `[features].startup_audit = true` in your config.

______________________________________________________________________

## Platform notes

Tuochat runs on Linux, macOS, and Windows. The GUI (`tuochat gui`) requires Tkinter, which is
included in most Python distributions. On some Linux systems you may need to install it separately:

```bash
# Debian/Ubuntu
sudo apt install python3-tk

# Fedora/RHEL
sudo dnf install python3-tkinter
```

______________________________________________________________________

## Verifying the installation

```bash
tuochat --version
tuochat doctor
```

`doctor` checks the local configuration, paths, environment variables, and code-interpreter runtime
availability. It also contacts each service you have a credential for, and exits with 1 if one does not
work.
