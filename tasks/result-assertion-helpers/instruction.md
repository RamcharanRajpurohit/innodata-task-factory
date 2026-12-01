# Instruction: Add Convenience Assertion Helper Methods to Result in click.testing

## Motivation
Test suites for Click CLIs frequently write repetitive assertions on `result.exit_code == 0` and `substring in result.output`, which can be streamlined with clean built-in test helpers on the `Result` class.

## Public Interface
The `Result` class in `click.testing` gains three new public helper methods:

- `assert_success(self) -> Result`: Asserts that `exit_code` is `0`. If not, raises an `AssertionError` and returns `self` upon success.
- `assert_exit_code(self, code: int) -> Result`: Asserts that `exit_code` matches the expected integer `code`. If not, raises an `AssertionError` and returns `self` upon success.
- `assert_output(self, substring: str) -> Result`: Asserts that the given `substring` is present in `output`. If not, raises an `AssertionError` and returns `self` upon success.

## Required Behaviour
1. **Method Chaining**: All three methods return the `Result` instance itself (`self`) when assertions pass, allowing method chaining (e.g. `result.assert_success().assert_output("hello")`).
2. **Clear Failure Messages**: When an assertion fails, an `AssertionError` is raised with a clear message. Exit code assertions must include the text "Expected exit code {expected}, got {actual}". Output assertions must include the text "Expected substring". Furthermore, failure messages must explicitly include fields labeled `stdout:`, `stderr:`, and `exception:` alongside any relevant exception or output details.
3. **Edge Cases**: Edge cases such as empty output, empty stderr, or unexpected exceptions are formatted cleanly and robustly without raising formatting errors.

## Example
```python
runner = CliRunner()
result = runner.invoke(cli, ["--help"])
result.assert_success().assert_output("Usage:")
```
