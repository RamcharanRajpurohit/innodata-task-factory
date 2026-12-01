import click

def test_sort_options_default(runner):
    @click.command(sort_options=False)
    @click.option("--zebra")
    @click.option("--apple")
    def cli():
        pass

    result = runner.invoke(cli, ["--help"])
    assert not result.exception
    lines = result.output.splitlines()
    zebra_idx = next(i for i, l in enumerate(lines) if "--zebra" in l)
    apple_idx = next(i for i, l in enumerate(lines) if "--apple" in l)
    assert zebra_idx < apple_idx

def test_sort_options_default_value():
    @click.command()
    def cli():
        pass
    assert cli.sort_options is False

def test_sort_options_enabled(runner):
    @click.command(sort_options=True)
    @click.option("--zebra")
    @click.option("--apple")
    def cli():
        pass

    result = runner.invoke(cli, ["--help"])
    assert not result.exception
    lines = result.output.splitlines()
    apple_idx = next(i for i, l in enumerate(lines) if "--apple" in l)
    zebra_idx = next(i for i, l in enumerate(lines) if "--zebra" in l)
    assert apple_idx < zebra_idx

def test_sort_options_multiple_flags(runner):
    @click.command(sort_options=True)
    @click.option("-z", "--zebra")
    @click.option("-a", "--apple")
    def cli():
        pass

    result = runner.invoke(cli, ["--help"])
    assert not result.exception
    lines = result.output.splitlines()
    apple_idx = next(i for i, l in enumerate(lines) if "--apple" in l)
    zebra_idx = next(i for i, l in enumerate(lines) if "--zebra" in l)
    assert apple_idx < zebra_idx

def test_sort_options_short_flags_only(runner):
    @click.command(sort_options=True)
    @click.option("-z")
    @click.option("-a")
    def cli():
        pass

    result = runner.invoke(cli, ["--help"])
    assert not result.exception
    lines = result.output.splitlines()
    apple_idx = next(i for i, l in enumerate(lines) if "-a" in l)
    zebra_idx = next(i for i, l in enumerate(lines) if "-z" in l)
    assert apple_idx < zebra_idx

def test_sort_options_name_vs_flag(runner):
    @click.command(sort_options=True)
    @click.option("--zebra", "zebra_param")
    @click.option("--alpha", "apple_param")
    def cli():
        pass

    result = runner.invoke(cli, ["--help"])
    assert not result.exception
    lines = result.output.splitlines()
    alpha_idx = next(i for i, l in enumerate(lines) if "--alpha" in l)
    zebra_idx = next(i for i, l in enumerate(lines) if "--zebra" in l)
    assert alpha_idx < zebra_idx

def test_sort_options_name_vs_flag_reversed(runner):
    @click.command(sort_options=True)
    @click.option("--alpha", "zebra_name")
    @click.option("--zebra", "alpha_name")
    def cli():
        pass

    result = runner.invoke(cli, ["--help"])
    assert not result.exception
    lines = result.output.splitlines()
    alpha_idx = next(i for i, l in enumerate(lines) if "--alpha" in l)
    zebra_idx = next(i for i, l in enumerate(lines) if "--zebra" in l)
    assert alpha_idx < zebra_idx

def test_sort_options_arguments_unaffected(runner):
    @click.command(sort_options=True)
    @click.argument("zebra")
    @click.argument("apple")
    @click.option("--beta")
    @click.option("--alpha")
    def cli(zebra, apple, beta, alpha):
        pass

    result = runner.invoke(cli, ["--help"])
    assert not result.exception
    output = result.output
    alpha_pos = output.index("--alpha")
    beta_pos = output.index("--beta")
    zebra_pos = output.index("ZEBRA")
    apple_pos = output.index("APPLE")
    assert alpha_pos < beta_pos
    assert zebra_pos < apple_pos

def test_sort_options_hidden_options(runner):
    @click.command(sort_options=True)
    @click.option("--zebra")
    @click.option("--hidden-beta", hidden=True)
    @click.option("--apple")
    def cli():
        pass

    opt_zebra = cli.params[0]
    opt_hidden = cli.params[1]
    opt_apple = cli.params[2]
    assert cli._get_option_sort_key(opt_apple) < cli._get_option_sort_key(opt_hidden)
    assert cli._get_option_sort_key(opt_hidden) < cli._get_option_sort_key(opt_zebra)
