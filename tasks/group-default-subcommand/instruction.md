# Instruction: Add `default_subcommand` Parameter to `Group`

## Motivation
CLI applications often want a primary action (such as `run` or `status`) to execute automatically by default when users run the base command group without specifying any subcommand.

## Public Interface
- `click.Group.__init__(..., default_subcommand: str | None = None)`
  - Accepts a new `default_subcommand` string parameter specifying the name of the subcommand to invoke by default.

## Required Behaviour
1. **Default Execution**: When a user invokes a `Group` without specifying any subcommand and `invoke_without_command` is `False`, Click automatically resolves and invokes the subcommand matching `default_subcommand`, passing along any remaining command-line arguments and options.
2. **Missing Default Subcommand**: If the specified `default_subcommand` does not exist within the group (checked during initialization or parsing), Click raises a `UsageError`.
3. **Precedence**: If subcommands or arguments are explicitly provided by the user on the command line, normal subcommand resolution takes precedence and the default subcommand is bypassed. If the first positional token is not a registered subcommand but a default subcommand is configured, it is treated as an argument for the default subcommand.
4. **Help Interaction**: When `default_subcommand` is provided, `no_args_is_help` defaults to `False` (unless explicitly set by the user), allowing the default subcommand to execute instead of showing help when no arguments are passed.

## Example
```python
@click.group(default_subcommand="status")
@click.option("--verbose", is_flag=True)
def cli(verbose):
    pass

@cli.command()
def status():
    click.echo("Running status")
```
