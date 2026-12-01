import sys
from io import StringIO
import pytest
import click
from click.exceptions import BadParameter


def test_prompt_max_attempts_success(monkeypatch):
    monkeypatch.setattr(sys, "stdin", StringIO("invalid\n42\n"))
    value = click.prompt("Enter number", type=int, max_attempts=3)
    assert value == 42


def test_prompt_max_attempts_exhausted(monkeypatch):
    monkeypatch.setattr(sys, "stdin", StringIO("bad1\nbad2\nbad3\n"))
    with pytest.raises(BadParameter) as exc_info:
        click.prompt("Enter number", type=int, max_attempts=3)
    assert "is not a valid integer" in str(exc_info.value)


def test_prompt_max_attempts_confirmation_failure(monkeypatch):
    monkeypatch.setattr(sys, "stdin", StringIO("secret\nwrong\nsecret\nwrong2\n"))
    with pytest.raises(BadParameter) as exc_info:
        click.prompt("Password", confirmation_prompt=True, max_attempts=2)
    assert "do not match" in str(exc_info.value)


def test_prompt_unlimited_attempts(monkeypatch):
    monkeypatch.setattr(sys, "stdin", StringIO("bad\nbad\nbad\n42\n"))
    value = click.prompt("Enter number", type=int, max_attempts=None)
    assert value == 42
