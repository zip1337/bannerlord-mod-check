# Contributing

## Reporting problems

A false finding is a bug. Open an issue with the part of `SubModule.xml` that triggers it and what the game does with it. Issues in Turkish are welcome too.

## Adding a check

1. Add it to `ModuleChecker` in `bannerlord_mod_check.py`. Use `error` only if the mod fails to load, breaks or must not be published; otherwise use `warning`.
2. Add a test to `tests/test_check.py` and a row to the table in `README.md`.
3. Add an entry to `CHANGELOG.md`.

The tool must stay a single file that only uses the Python standard library.

## Running the tests

```bash
pip install pytest
python -m pytest
```

## Releases

Releases follow [Semantic Versioning](https://semver.org/). The `v1` tag always points to the latest `v1.x.y` release, so a new check that can fail existing builds needs a minor version and a clear changelog entry.

Contributions are released under the [MIT license](LICENSE).
