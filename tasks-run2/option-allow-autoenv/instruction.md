Enable individual options to opt-out of automatic environment variable lookup when using `auto_envvar_prefix`.

When a `Context` is configured with an `auto_envvar_prefix`, Click automatically attempts to find environment variables for all options following the pattern `PREFIX_OPTIONNAME`. This task adds an `allow_autoenv` parameter to the `Option` class to control this behavior on a per-option basis.

### Public Interface
- Add (or rename) the `allow_autoenv` boolean parameter in the `click.Option` constructor, defaulting to `True`.

### Requirements
1. By default (`allow_autoenv=True`), options are automatically populated from environment variables if an `auto_envvar_prefix` is set on the context and no explicit `envvar` overrides it.
2. When `allow_autoenv=False` is set on an `Option`, Click must NOT attempt to derive an environment variable name from the `auto_envvar_prefix` for that specific option.
3. Setting `allow_autoenv=False` does not disable explicit `envvar` lookup. If an option specifies an explicit `envvar` (e.g., `@click.option('--foo', envvar='FOO')`), that environment variable will still be checked even if `allow_autoenv=False` is set.
4. If `show_envvar=True` is enabled for help text, the automatically derived environment variable should only be displayed if `allow_autoenv` is `True`.
5. To avoid breaking existing metadata consumers, do not add the `allow_autoenv` state to the dictionary returned by `to_info_dict()`.
