import click
import pytest
from click.testing import CliRunner

def test_allow_autoenv_false(runner):
    @click.command()
    @click.option("--foo", allow_autoenv=False)
    def cli(foo):
        click.echo(f"foo={foo or 'None'}")

    # Setting allow_autoenv=False should ignore MYPROG_FOO even if prefix is set
    result = runner.invoke(cli, env={"MYPROG_FOO": "bar"}, auto_envvar_prefix="MYPROG")
    assert result.output == "foo=None\n"

def test_allow_autoenv_true(runner):
    @click.command()
    @click.option("--foo", allow_autoenv=True)
    def cli(foo):
        click.echo(f"foo={foo}")

    # Standard behavior: MYPROG_FOO should be picked up
    result = runner.invoke(cli, env={"MYPROG_FOO": "bar"}, auto_envvar_prefix="MYPROG")
    assert result.output == "foo=bar\n"

def test_allow_autoenv_false_with_explicit_envvar(runner):
    @click.command()
    @click.option("--foo", allow_autoenv=False, envvar="EXPLICIT")
    def cli(foo):
        click.echo(f"foo={foo}")

    # Should ignore MYPROG_FOO but still respect the explicit envvar name
    result = runner.invoke(cli, env={"MYPROG_FOO": "ignore", "EXPLICIT": "respect"}, auto_envvar_prefix="MYPROG")
    assert result.output == "foo=respect\n"

def test_allow_autoenv_help_text(runner):
    @click.command()
    @click.option("--foo", allow_autoenv=False, show_envvar=True)
    @click.option("--bar", allow_autoenv=True, show_envvar=True)
    def cli(foo, bar):
        pass

    result = runner.invoke(cli, ["--help"], auto_envvar_prefix="MYPROG")
    # FOO's automatic env var should be hidden from help
    assert "MYPROG_FOO" not in result.output
    # BAR's automatic env var should be visible
    assert "env var: MYPROG_BAR" in result.output

def test_allow_autoenv_bool_flag(runner):
    @click.command()
    @click.option("--debug/--no-debug", is_flag=True, allow_autoenv=False)
    def cli(debug):
        click.echo(f"debug={debug}")

    # Automatic prefix would set this to True, but allow_autoenv=False prevents it
    result = runner.invoke(cli, env={"MYPROG_DEBUG": "true"}, auto_envvar_prefix="MYPROG")
    assert result.output == "debug=False\n"
