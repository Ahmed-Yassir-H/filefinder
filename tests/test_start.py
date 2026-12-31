"""Starting the app: port choice and listening address."""

import socket

import pytest

from filefinder.__main__ import chosen_port, open_socket


def test_port_defaults_to_any_free_port(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("FILEFINDER_PORT", raising=False)
    assert chosen_port() == 0


@pytest.mark.parametrize("value", ["abc", "-1", "65536", ""])
def test_bad_port_gives_a_clear_message(monkeypatch: pytest.MonkeyPatch, value: str) -> None:
    monkeypatch.setenv("FILEFINDER_PORT", value)
    with pytest.raises(SystemExit, match="FILEFINDER_PORT must be a number"):
        chosen_port()


def test_server_listens_on_this_computer_only() -> None:
    with open_socket(0) as sock:
        address, port = sock.getsockname()
        assert address == "127.0.0.1"
        assert port > 0


def test_busy_port_gives_a_clear_message() -> None:
    with open_socket(0) as sock, pytest.raises(SystemExit, match="is not available"):
        open_socket(sock.getsockname()[1])


def test_early_connections_wait_instead_of_failing() -> None:
    with open_socket(0) as sock, socket.create_connection(sock.getsockname(), timeout=5):
        pass
