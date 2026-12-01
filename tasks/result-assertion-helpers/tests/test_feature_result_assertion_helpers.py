import pytest
import sys
import click
from click.testing import CliRunner


def test_result_assert_success_pass():
    @click.command()
    def cli():
        click.echo("success")

    runner = CliRunner()
    result = runner.invoke(cli)
    assert result.assert_success() is result
    result.assert_success().assert_output("success")


def test_result_assert_success_fail():
    @click.command()
    def cli():
        click.echo("error", err=True)
        sys.exit(2)

    runner = CliRunner()
    result = runner.invoke(cli)
    with pytest.raises(AssertionError) as exc_info:
        result.assert_success()
    assert "Expected exit code 0, got 2" in str(exc_info.value)


def test_result_assert_exit_code():
    @click.command()
    def cli():
        raise SystemExit(3)

    runner = CliRunner()
    result = runner.invoke(cli)
    assert result.assert_exit_code(3) is result

    with pytest.raises(AssertionError):
        result.assert_exit_code(0)


def test_result_assert_output():
    @click.command()
    def cli():
        click.echo("Hello World")

    runner = CliRunner()
    result = runner.invoke(cli)
    assert result.assert_output("Hello") is result

    with pytest.raises(AssertionError) as exc_info:
        result.assert_output("Missing")
    assert "Expected substring" in str(exc_info.value)
    assert "Hello World" in str(exc_info.value)


def test_result_method_chaining():
    @click.command()
    def cli():
        click.echo("ping")

    runner = CliRunner()
    result = runner.invoke(cli)
    res = result.assert_success().assert_exit_code(0).assert_output("ping")
    assert res is result


def test_result_assert_output_not_found_message():
    @click.command()
    def cli():
        click.echo("hello")

    runner = CliRunner()
    result = runner.invoke(cli)
    with pytest.raises(AssertionError) as exc_info:
        result.assert_output("missing")
    assert "not found" in str(exc_info.value)


def test_result_assert_output_checks_combined_output():
    @click.command()
    def cli():
        click.echo("error output", err=True)

    runner = CliRunner()
    result = runner.invoke(cli)
    assert result.assert_output("error output") is result


def test_result_assertion_failure_includes_full_details():
    @click.command()
    def cli():
        click.echo("out text")
        click.echo("err text", err=True)
        raise ValueError("boom")

    runner = CliRunner()
    result = runner.invoke(cli)
    with pytest.raises(AssertionError) as exc_info:
        result.assert_exit_code(99)
    msg = str(exc_info.value)
    assert "stdout:" in msg
    assert "stderr:" in msg
    assert "exception:" in msg
