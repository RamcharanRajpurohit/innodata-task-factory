# Feature: Add `required_if` Parameter to `Option`

## Motivation
CLI tools often require certain flags or options only when specific parent flags, configuration switches, or interdependent options are supplied. The `required_if` constraint allows developers to declaratively enforce that an option becomes mandatory whenever one or more conditioning parameters are present and non-empty.

## Public Interface

- **`click.Option`**: Accepts a new parameter `required_if`.
  - `required_if`: `str | cabc.Sequence[str] | None = None`
    Representing another parameter name, option flag, or sequence of parameter names that conditionally require this option.

## Required Behaviour

1. **Conditional Requirement**: During argument processing and validation in `Command.parse_args()`, if an option with `required_if` is missing, Click checks whether any of the referenced parameters are present and non-empty.
2. **Resolution of References**: Referenced parameter names may be specified as internal storage names (e.g., `foo`) or option flags (e.g., `--foo`, `-f`).
3. **Present and Non-Emptiness Check**: A conditioning parameter is considered present and non-empty if its parsed value in `ctx.params` is not `UNSET`, not `None`, not an empty string (`""`), and not an empty collection (`()`, `[]`, `{}`).
4. **Error Raising**: If any referenced condition parameter is present and non-empty while the target option is missing, Click raises a `MissingParameter` error pointing to the dependent option.
5. **Optional Fallback**: If none of the conditioning parameters are present or non-empty, the target option remains optional and no error is raised.
6. **Multiple Conditions**: When `required_if` specifies multiple parameters (as a sequence or list), missing the dependent option when *any* of the conditions are met triggers a `MissingParameter` error.

## Example

```python
import click

@click.command()
@click.option("--mode")
@click.option("--output", required_if="mode")
def cli(mode, output):
    pass
```

Invoking `cli --mode json` without `--output` raises a `MissingParameter` error.
