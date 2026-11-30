# Add `click.hr()`

Add a public function `click.hr(char="-", width=None, err=False)` that prints a horizontal rule.

- It prints `char` repeated `width` times, followed by a newline, using `click.echo` (so `err=True` writes to stderr).
- When `width` is `None`, use the terminal width (`shutil.get_terminal_size().columns`).
- Raise `ValueError` if `char` is not exactly one character or if `width` is negative.
- Export it from the `click` package.
