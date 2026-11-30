import pytest

import click


def test_hr_uses_given_width(runner):
    @click.command()
    def cli():
        click.hr(width=5)

    result = runner.invoke(cli)
    assert result.output == "-----\n"


def test_hr_custom_char(runner):
    @click.command()
    def cli():
        click.hr("=", width=3)

    assert runner.invoke(cli).output == "===\n"


def test_hr_to_stderr(runner):
    @click.command()
    def cli():
        click.hr(width=2, err=True)

    result = runner.invoke(cli)
    assert result.stdout == ""
    assert result.stderr == "--\n"


@pytest.mark.parametrize("char", ["", "ab"])
def test_hr_rejects_bad_char(char):
    with pytest.raises(ValueError):
        click.hr(char, width=3)


def test_hr_rejects_negative_width():
    with pytest.raises(ValueError):
        click.hr(width=-1)
