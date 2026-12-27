"""Shared fixtures for the unit test suite."""

from __future__ import annotations

import socket

import pytest

import tuochat.cli.io as io_module


@pytest.fixture(autouse=True)
def isolate_from_machine(monkeypatch, tmp_path_factory):
    """Keep unit tests away from the network, the real secret store and the real config."""
    home = tmp_path_factory.mktemp("tuochat-home")
    monkeypatch.setenv("TUOCHAT_CONFIG_DIR", str(home / "config"))
    monkeypatch.setenv("TUOCHAT_DATA_DIR", str(home / "data"))
    for name in ("TUOCHAT_ENV_FILE", "OPENROUTER_API_KEY", "OPENROUTER_MODEL", "OPENROUTER_MODELS"):
        monkeypatch.delenv(name, raising=False)

    original = socket.create_connection

    def local_only(address, *args, **kwargs):
        if address[0] in {"127.0.0.1", "localhost", "::1"}:
            return original(address, *args, **kwargs)
        raise OSError(f"unit tests may not connect to {address}")

    monkeypatch.setattr(socket, "create_connection", local_only)


@pytest.fixture(autouse=True)
def reset_interactive_io_backend():
    """Keep a stub input backend from leaking between tests.

    tuochat.cli.io caches the selected backend in a module global.  A test that
    installs a fake one -- directly or via monkeypatch -- would otherwise leave
    it in place for every test that runs afterwards in the same process, and
    those tests fail far from the code that actually broke them.
    """
    yield
    io_module.reset_backend()
