# Feature: Add sort_options Parameter to Command

## Motivation
Large command-line interfaces with many options benefit from alphabetical sorting in help screens to make options easier for users to locate.

## Public Interface
- `Command.__init__(..., sort_options: bool = False)`
- `Command._get_option_sort_key(option)` (Internal helper method used to compute the sort key for an option based on its display name/flags)

## Required Behaviour
1. The `Command` class accepts a new `sort_options` boolean parameter defaulting to `False` to preserve existing declaration order, and sets `cli.sort_options` accordingly.
2. When `sort_options=True`, the generated help text formats and lists options alphabetically by their primary display name rather than their order of declaration in the command definition.
3. The help sections for arguments and subcommands remain unaffected by this setting.
4. If options have multiple flags, sorting uses the first long option name or primary flag string.
5. Hidden options are sorted alongside visible options according to their display names when help generation includes them.
6. An internal method `_get_option_sort_key(option)` should be implemented to support determining the sort key for each option.

## Example
```python
@click.command(sort_options=True)
@click.option("--zebra")
@click.option("--apple")
def cli():
    pass
```
