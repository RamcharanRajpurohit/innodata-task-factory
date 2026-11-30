import pytest
import click


def test_required_if_basic(runner):
    @click.command()
    @click.option("--foo")
    @click.option("--bar", required_if="foo")
    def cli(foo, bar):
        click.echo(f"foo={foo} bar={bar}")

    result = runner.invoke(cli, [])
    assert result.exit_code == 0
    assert result.output == "foo=None bar=None\n"

    result = runner.invoke(cli, ["--foo", "test"])
    assert result.exit_code != 0

    result = runner.invoke(cli, ["--foo", "test", "--bar", "val"])
    assert result.exit_code == 0
    assert result.output == "foo=test bar=val\n"


def test_required_if_option_flag_reference(runner):
    @click.command()
    @click.option("--foo", is_flag=True)
    @click.option("--bar", required_if="--foo")
    def cli(foo, bar):
        click.echo("success")

    result = runner.invoke(cli, ["--foo"])
    assert result.exit_code != 0

    result = runner.invoke(cli, ["--foo", "--bar", "baz"])
    assert result.exit_code == 0


def test_required_if_multiple_conditions(runner):
    @click.command()
    @click.option("--foo")
    @click.option("--baz")
    @click.option("--bar", required_if=["foo", "baz"])
    def cli(foo, baz, bar):
        click.echo("success")

    result = runner.invoke(cli, [])
    assert result.exit_code == 0

    result = runner.invoke(cli, ["--foo", "a"])
    assert result.exit_code != 0

    result = runner.invoke(cli, ["--baz", "b"])
    assert result.exit_code != 0

    result = runner.invoke(cli, ["--foo", "a", "--baz", "b", "--bar", "c"])
    assert result.exit_code == 0


def test_required_if_empty_value_ignored(runner):
    @click.command()
    @click.option("--foo")
    @click.option("--bar", required_if="foo")
    def cli(foo, bar):
        click.echo("success")

    result = runner.invoke(cli, ["--foo", ""])
    assert result.exit_code == 0


def test_required_if_optional_when_condition_absent(runner):
    @click.command()
    @click.option("--foo")
    @click.option("--bar", required_if="foo")
    def cli(foo, bar):
        click.echo("success")

    result = runner.invoke(cli, [])
    assert result.exit_code == 0
