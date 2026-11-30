# Support callables for command epilog help text

CLI applications often need dynamic epilog content that depends on runtime context state, environment variables, or availability of external tools. This feature enables the `epilog` parameter on `Command` and its subclasses to accept a callable in addition to a static string.

### Public Interface

- `click.Command(..., epilog: str | t.Callable[[Context], str | None] | None = None, ...)`
- The same applies to `@click.command(epilog=...)`, `@click.group(epilog=...)`, and other command factory decorators.

### Required Behaviour

1. The `epilog` parameter for `click.Command` (and all subclasses like `Group`) now accepts a callable with the signature `(ctx: click.Context) -> str | None`.
2. When generating help text (e.g., via `--help` or `ctx.get_help()`), if `epilog` is a callable, Click must invoke it passing the current `Context` object.
3. The string returned by the callable must be processed with `inspect.cleandoc` (consistent with static epilogs) and rendered at the end of the help output.
4. If the callable returns `None` or an empty string, the epilog section must be omitted entirely from the help output.
5. If `epilog` is a static string, it must continue to work as it did previously.
6. The `to_info_dict` method on the command should include the raw callable or string in its output.

### Example

```python
def dynamic_epilog(ctx):
    return f"Current command: {ctx.info_name}"

@click.command(epilog=dynamic_epilog)
def cli():
    pass
```
