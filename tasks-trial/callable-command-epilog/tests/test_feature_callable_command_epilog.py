import click
import pytest

def test_callable_epilog_simple(runner):
    def get_epilog(ctx):
        return f"Dynamic Epilog for {ctx.info_name}"

    @click.command(epilog=get_epilog)
    def cli():
        pass

    result = runner.invoke(cli, ["--help"])
    assert not result.exception
    assert "Dynamic Epilog for cli" in result.output

def test_callable_epilog_returns_none(runner):
    def get_epilog(ctx):
        return None

    @click.command(epilog=get_epilog)
    def cli():
        pass

    result = runner.invoke(cli, ["--help"])
    assert not result.exception
    assert "Options:" in result.output
    assert "None" not in result.output

def test_callable_epilog_returns_empty_string(runner):
    @click.command(epilog=lambda ctx: "")
    def cli():
        pass

    result = runner.invoke(cli, ["--help"])
    assert not result.exception
    assert result.output.strip().endswith("exit.")

def test_callable_epilog_accesses_obj(runner):
    def get_epilog(ctx):
        return f"User: {ctx.obj['user']}"

    @click.group(epilog=get_epilog)
    @click.pass_context
    def cli(ctx):
        ctx.obj = {"user": "pallets"}

    @cli.command()
    def sub():
        pass

    result = runner.invoke(cli, ["--help"], obj={"user": "pallets"})
    assert "User: pallets" in result.output

def test_callable_epilog_cleandoc(runner):
    def get_epilog(ctx):
        return """
        This is a multi-line
        epilog text.
        """

    @click.command(epilog=get_epilog)
    def cli():
        pass

    result = runner.invoke(cli, ["--help"])
    assert "This is a multi-line epilog text." in result.output
