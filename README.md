# tuochat

[Homepage](https://matthewdeanmartin.github.io/tuochat/) · [Documentation](https://tuochat.readthedocs.io/en/latest/) · [Source](https://github.com/matthewdeanmartin/tuochat)

A careful AI chat client for programmers, for OpenRouter and GitLab Duo. This is Claude Code(TM) for the overly
cautious, for people who are rightfully afraid of what an LLM will do who want a feature set somewhere between a text box
in a browser and Claude Code(TM) or OpenCode. It helps you write code with AI without the bot doing it all for you.

![Tuochat showing a conversation with the built-in Eliza provider and the chat input controls](https://raw.githubusercontent.com/matthewdeanmartin/tuochat/main/docs/images/eliza-chat.png)

## Which AI provider?

| Provider | Use it if | State |
|---|---|---|
| **OpenRouter** | You are choosing for yourself. One pay-as-you-go key reaches many models. | Recommended |
| **GitLab Duo** | Your organization still has Duo Pro or Enterprise seats. | Works blind, see below |
| **Eliza** | You want to try the interface with no account. She is a toy, not an AI. | Built in |

**About GitLab Duo.** Tuochat began as a Duo client, but Duo is no longer a first-class provider. GitLab
[removed non-agentic chat](https://docs.gitlab.com/user/gitlab_duo_chat/) from Duo Core in May 2026 and
[no longer sells](https://docs.gitlab.com/subscriptions/subscription-add-ons/) Duo Pro or Enterprise to new customers.
The maintainer has no Duo account any more, so Duo support is only tested against a fake server. If it breaks for you,
please open an issue and include the output of `tuochat doctor`.

This client is aggressively conservative about security.

- Minimally agentic. This means no tools in the usual sense, no file editing.
- The user is the "tool" and always will be. Even with non-agentic chat, LLM can ask the user to `rm -rf /` the disks or
  ask the user to "run this script and give me the results". Agentic is when the LLM can do it quietly with no human in
  the loop.
  - Installable extra of in memory execution of Lua/Javascript. User approves execution and approves attaching
    results.
- No files written in executable form. Executables are written with .check extension, eg. `hello.py.check`
- LLM does not directly execute any tools, not shell and not filesystem operations. So how did `hello.py.check` get on
  the file
  system? When enabled, fenced code is written to file system either in a quarantine folder or in current folder, but
  without the ability to overwrite a file.
- Warnings on sending high entropy strings, secrets, or words signaling classification.
- File browsing? On client side, it is easy for the user to send the directory or a rollup of files. LLM does not choose
  what files to read or browse.
- Web browsing? With `[web]` extra, there is client side URL fetch and transformation into Markdown. LLM does not choose URL.

Some features inspired by US federal, state and local government and military. That this tool exists, on its own doesn't
mean any organization approves or endorses it. If you aren't authorized to pip install from pypi or git clone arbitrary
repos on Gitlab (for example if you are an IT worker), you probably can't use this without getting permission. Follow
your organizations policies regarding the open source usage.

It is aggressively eager to do classification and records keeping.

- Asks for classification.
- Injects record keeping metadata on files.
- Includes provenance metadata.
- Basic classification and record keeping features, like headers on files.

It is aggressively accessible.

The CLI interface is accessible enough for the blind. HTML on roadmap because many real blind people report HTML is more
accessible than terminal.

Work flows

- Just ask and just read. Ordinary chat workflow. Conversations saved to folder and searchable in sqlite.
- Copy to window, copy from window. Same thing we've been doing since ChatGPT got famous.
- Write and diff workflow. For example, files are written to current folder, with `.check` extensions. The tool makes
  best guess at where to put the file so it lands next to the file that a LLM would have edited. You then use a
  diff tool to apply the LLMs suggested changes. LLM never edits code or writes an actually executable file to file
  system.
- Batch-attach-and-chat. map and code map slash commands to attach large chunks of code without attaching them one by
  one.

Other safety features

- Nothing but Python is required, so if your organization allows the use of python, you can run without other libraries.
  Without extras you can use GitLab Duo or Eliza. OpenRouter needs the `openrouter` extra.
- Tkinter support available without extra dependencies
- Web support with only libraries for html-to-markdown processing.
- Optional BagIt-based archive change detection so it is obvious when saved AI output was later edited by a human.
- selfcheck and self package update utility to check integrity and safety of installed components

See below for more design goals.

## Installation

You will need Python 3.11 or newer.

Three ways to install from pypi or your organization's package repo proxy. Pick one!

```bash
uv tool install "tuochat[openrouter,keyring]"   # recommended
pipx install "tuochat[openrouter,keyring]"
```

If you can't get uv or pipx working, you can use raw pip, but it will install to your global python.

```bash
pip install "tuochat[openrouter,keyring]" # install into system or currently active python venv
```

Name the extras! Python packages can't turn extras on by default, so a plain `pip install tuochat` gives you the version
with no third-party packages: no OpenRouter, and credentials kept in a plain text file. Setup warns you before it asks for
a credential.

### Run from a git clone, without installing

This needs only Python and tkinter: no pip, no virtual environment and no access to PyPI.

```bash
git clone https://github.com/matthewdeanmartin/tuochat.git
cd tuochat
python -m tuochat init   # first time only; asks questions in the terminal
python -m tuochat gui    # or: python -m tuochat repl
```

No git? Download the ZIP from the project page, unzip it, and run the commands in that folder.

Run this way, tuochat has no third-party packages. That means GitLab Duo or Eliza only, because OpenRouter needs its
package, and credentials are kept in the config file or environment variables.

### Optional extras

The two that matter most are `openrouter` and `keyring`. Extras are never installed unless you name them, so list every
one you want each time you install. For example, `"tuochat[openrouter,keyring,web]"` adds better web page rendering.
[Installation](https://github.com/matthewdeanmartin/tuochat/blob/main/docs/installation.md#optional-extras) lists them all.

### Very Advanced Install: You can clone the code and build a docker images

The safest way to try this out if you are evaluating it is to run in a docker container, which given the design and
capabilities is overkill, but if that is your organization's policy, see the Dockerfile and the scripts/ folder.

I won't be supporting a hosted docker image you can pull because I can't keep up with the rebuild schedule. Better to
pull the base image yourself.

### Advance Install: Fork

If your organization doesn't like the idea of using a opensource tool, fork it to your private namespace, edit it to
your standards, publish it to gitlab's python package repo or other pypi compatible private repo.

## Setup

Run the interactive setup wizard:

```bash
tuochat init   # first-time setup; add --force to change an existing setup
# or
tuochat repl   # runs init and an optional tutorial on first run
```

It asks for a provider, a credential and whether you use a screen reader. That is enough to start chatting. The other
settings are optional, and it offers to stop before asking about them. Credentials and model names are checked with the
service as you enter them.

Check your setup at any time. This contacts each service to test the credential, and exits with 1 if one does not work:

```bash
tuochat doctor
```

### OpenRouter

Get a key from [openrouter.ai/keys](https://openrouter.ai/keys). To change it later:

```bash
tuochat openrouter login
```

The model lives in the config file:

```toml
[openrouter]
model = "openai/gpt-4.1-mini"
```

### GitLab Duo

You need a Duo Pro or Enterprise seat, and either a Personal Access Token (PAT) or an OAuth application.

#### PAT

Create a PAT at **User / Preferences / Access Tokens** with the `ai_features` scope. Paste it
when the wizard asks.

#### OAuth

Create an application at **User / Preferences / Applications / Add New**. Set the redirect URI
to `http://127.0.0.1:8765/callback` (or whatever port you like — just match it in the env var
below). Note the application ID and secret.

Supply OAuth app credentials via environment variables before running the wizard:

```bash
export TUOCHAT_OAUTH_APP_ID=<app-id>
export TUOCHAT_OAUTH_SECRET=<app-secret>
export TUOCHAT_OAUTH_REDIRECT=http://127.0.0.1:8765/callback  # optional, this is the default
```

Or omit them and the wizard will prompt for them interactively.

#### Auth management commands

```bash
tuochat auth login    # re-run the PAT-or-OAuth / keyring-or-config picker
tuochat auth status   # show what credentials are currently configured
tuochat auth logout   # remove stored credentials
tuochat auth refresh  # exchange a refresh token for a new access token
```

### Using both

OpenRouter is used when both are set up. Change that with `default_model = "duo"` under `[chat]` in the config file, or
pick one per run with `--model duo`. In a chat, use `/model duo` or the GUI Model menu.

### Environment variable reference

Credentials can be supplied via environment instead of the config file:

```bash
OPENROUTER_API_KEY=<sk-or-…>
OPENROUTER_MODEL=openai/gpt-4.1-mini

TUOCHAT_GITLAB_HOST=https://gitlab.com
TUOCHAT_GITLAB_TOKEN=<glpat-…>          # PAT path

TUOCHAT_OAUTH_APP_ID=<app-id>           # OAuth path
TUOCHAT_OAUTH_SECRET=<app-secret>
TUOCHAT_OAUTH_REDIRECT=http://127.0.0.1:8765/callback
```

A `.env` file in the current directory is **not** loaded, because a repository you cloned could use one to send your key
to somebody else's server. To load a file you wrote yourself, set `TUOCHAT_ENV_FILE` to its path.

## Usage

Start the interactive chat:

```bash
tuochat repl
```

Ask one question from a script or the shell. `tuochat chat` on its own only prints help:

```bash
tuochat chat new "What does this function do?" --include src/auth.py
```

Start the minimal Tkinter GUI:

```bash
tuochat gui
```

To support multiline editing without additional 3rd party libraries **use `Ctrl-D` (Linux/macOS) or `Ctrl-Z`
then `Enter` (Windows).** instead of just the enter key.

The GUI keeps the same chat/session behavior but replaces terminal I/O with a scrolling transcript and multiline input
box. The first pass includes `Alt+S` to send, `Alt+H` for help, `Alt+T` for status, and `Alt+Q` to quit.

### Bundled templates

Tuochat ships with bundled `/template` prompts:

- `explain`
- `refactor`

The `ATTACHED_CODE` token reads a file from the current working directory. In the terminal, `/template` asks for a file
path. In the GUI, it opens a file picker. Safe auto-filled tokens include `DATE`, `TIME`, `DATE_TIME`, `USER_NAME`,
`USER_OS`, `WORKING_DIRECTORY`, `DIRECTORY_LISTING`, `GIT_REPO_STATUS`, `GIT_REPO_NAME`, and `GIT_REPO_ROOT`.

### Stopping the client

To exit the chat, `/quit`, or `/exit`.

## Features

- **No required third-party dependencies** (on Python 3.11+). OpenRouter and OS keyring support are optional extras.
- **Streaming support**: See responses as they are generated.
- **Honest about broken answers**: If a reply is cut off, tuochat says so, saves it as partial, and scripts get exit code 1.
- **Persistent history**: Conversations are saved locally in SQLite.
- **Fast and lightweight**: Minimal overhead, built with standard libraries.

## Design Goals

- Core features all accessible in a terminal.
- Not agentic. Doesn't have loops, tools or ability to overwrite files.
- Excellent chat ergonomics
- Don't lose anything

## Permissioning System

### Chat

A non agentic LLM has always been able to ask the user to copy paste test out of the window and run it.

### Undirected file writing to a data folder

The data folder is just an empty folder.

If an LLM's text is written to a folder, then the LLM can encourage the user to run the code. Tuochat will look for any
markdown fences, infer a file type and split them out from the main markdown file. This is different from regular tool
usage in that the LLM can only hint at a file name, can't control the path and can't control the file extension.

To defend against mischief, the files are either .md/.txt or affixed with .check, e.g. hello.py.check. So now it takes a
human decision to run a file, not an accidental click. This safety behavior is on by default and can be changed with the
`chat.safety_check_extension_for_executable_files` config setting.

### File writing to the CWD (current directory)

The goal here is to allow users to do prompt-diff-repeat workflows. You ask the LLM to suggest edits to a file, the LLM
replies with a markdown fenced file contents, for example

hello.py
`print("hello")`

This is then written to the CDW so the file is next to the original. The user can now do prompt-diff-repeat.

hello.py.check
`print("hello")`

The app will refuse to overwrite pre-existing files and number name clashes, e.g. hello.py.check1, hello.py.check2

This is as close as you agentic as you can get before the LLM takes the human out of the loop.

## Legal

Tuochat is about 99% written by ChatGPT, Codex, Copilot, Gemini, Claude Code. As such, the copyrightability of the code
is indeterimined and if the law says it is not copyrightable, then the code is Public Domain. Anything that is not
public domain is MIT.

GitLab is a trademark of GitLab.

ChatGPT is trademark of OpenAI.

Claude Code is trademark of Anthropic.

Tuochat is not endorsed or related to GitLab, OpenRouter, OpenAI, Anthropic or any person or organization.
