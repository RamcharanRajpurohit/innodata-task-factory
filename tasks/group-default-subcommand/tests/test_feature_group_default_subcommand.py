import click


def test_default_subcommand_basic(runner):
    @click.group(default_subcommand="run")
    def cli():
        pass

    @cli.command()
    def run():
        click.echo("run default")

    @cli.command()
    def other():
        click.echo("other subcommand")

    result = runner.invoke(cli, [])
    assert not result.exception
    assert result.output == "run default\n"


def test_default_subcommand_with_args_and_options(runner):
    @click.group(default_subcommand="greet")
    @click.option("--global-opt", is_flag=True)
    def cli(global_opt):
        if global_opt:
            click.echo("global")

    @cli.command()
    @click.argument("name")
    def greet(name):
        click.echo(f"Hello {name}")

    result = runner.invoke(cli, ["--global-opt", "World"])
    assert not result.exception
    assert result.output == "global\nHello World\n"


def test_explicit_subcommand_takes_precedence(runner):
    @click.group(default_subcommand="run")
    def cli():
        pass

    @cli.command()
    def run():
        click.echo("run default")

    @cli.command()
    def alt():
        click.echo("alt subcommand")

    result = runner.invoke(cli, ["alt"])
    assert not result.exception
    assert result.output == "alt subcommand\n"


def test_nonexistent_default_subcommand_raises_usage_error(runner):
    @click.group(default_subcommand="nonexistent")
    def cli():
        pass

    @cli.command()
    def run():
        pass

    result = runner.invoke(cli, [])
    assert result.exit_code == 2
    assert "No such subcommand" in result.output


def test_default_subcommand_missing_added_later(runner):
    cli = click.Group(default_subcommand="later")

    @cli.command()
    def later():
        click.echo("later ran")

    result = runner.invoke(cli, [])
    assert not result.exception
    assert result.output == "later ran\n"
