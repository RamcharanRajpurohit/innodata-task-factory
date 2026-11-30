# Feature: Add max_attempts parameter to prompt

## Motivation
Interactive prompts should not trap users in infinite loops when entering invalid data, allowing scripts to fail cleanly after a bounded number of incorrect tries.

## Public Interface
```python
def prompt(
    text: str,
    default: V | str | None = None,
    hide_input: bool = False,
    confirmation_prompt: bool | str = False,
    type: ParamType[V, str] | type[V] | None = None,
    value_proc: t.Callable[[str], V] | None = None,
    prompt_suffix: str = ": ",
    show_default: bool | str = True,
    err: bool = False,
    show_choices: bool = True,
    max_attempts: int | None = None,
) -> V:
```

## Required Behaviour
1. The `prompt` function accepts an integer `max_attempts` parameter defaulting to `None` for unlimited attempts.
2. When user input fails type conversion or custom validation via `value_proc` or type checks, or when confirmation prompts do not match, Click re-prompt the user up to `max_attempts` times.
3. Each failed attempt prints the validation error message to the error stream before re-prompting.
4. If the user exhausts all `max_attempts` without providing valid input, Click raises a `BadParameter` exception.
5. If `max_attempts` is `None`, prompts continue indefinitely upon invalid input as before.

## Example
```python
value = click.prompt("Enter an integer", type=int, max_attempts=3)
```
