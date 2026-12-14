# Bannerlord Mod Check

[![CI](https://github.com/zip1337/bannerlord-mod-check/actions/workflows/ci.yml/badge.svg)](https://github.com/zip1337/bannerlord-mod-check/actions/workflows/ci.yml)
![License](https://img.shields.io/badge/license-MIT-blue.svg)
![Python](https://img.shields.io/badge/python-3.9+-blue.svg)

Finds packaging mistakes in Mount & Blade II: Bannerlord mods before your players do. It reads `SubModule.xml` and the module folder, and points to the exact line. It runs as a GitHub Action or on the command line, needs only Python and does not need the game.

**[Türkçe açıklama](#türkçe)**

```
MyMod/SubModule.xml:5: error: Version is v2.0.0 but v3.0.0 was expected [version-mismatch]
MyMod/SubModule.xml:22: error: ModuleData/itmes does not exist [missing-xml]
```

## GitHub Action

```yaml
name: Check mod
on: [push, pull_request]

jobs:
  check:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: zip1337/bannerlord-mod-check@v1
```

Findings appear as annotations on the changed files. To make sure a release tag matches the module version and the package is complete, run it on the built module:

```yaml
      - uses: zip1337/bannerlord-mod-check@v1
        with:
          path: dist/MyMod
          expect-version: ${{ github.ref_name }}
          require-binaries: true
```

| Input | Default | Description |
|---|---|---|
| `path` | `.` | Module folder, `SubModule.xml`, or a folder to search |
| `expect-version` | | Fail if the module has another version |
| `require-binaries` | `false` | Fail if a DLL named in `SubModule.xml` is missing |
| `strict` | `false` | Treat warnings as errors |

## Command line

```bash
pip install git+https://github.com/zip1337/bannerlord-mod-check@v1
bannerlord-mod-check path/to/MyMod
```

The options are `--expect-version`, `--require-binaries`, `--strict` and `--format text|github|json`. The exit code is `0` when no errors are found, `1` when there are errors and `2` when the path or options are wrong.

You can also copy `bannerlord_mod_check.py` into your project; it is a single file without dependencies.

## Checks

| Code | Level | Meaning |
|---|---|---|
| `invalid-xml` | error | `SubModule.xml`, or a file in `ModuleData` or `GUI`, is not well-formed |
| `wrong-root` | error | The root element is not `<Module>` |
| `missing-field` | error | A required element or attribute is missing or empty |
| `bad-version` | error | A version does not look like `v1.2.3` |
| `version-mismatch` | error | The version differs from `expect-version` |
| `bad-boolean` | error | A flag such as `<MultiplayerModule>` is not `true` or `false` |
| `self-dependency` | error | The module depends on itself |
| `bad-dll-name` | error | `DLLName` does not end with `.dll` |
| `missing-dll` | error | The DLL is in no `bin/<platform>` folder (with `require-binaries`) |
| `missing-xml` | error | A file declared in `<Xmls>` does not exist in `ModuleData` |
| `bundled-game-file` | error | A `TaleWorlds.*.dll` is shipped with the mod |
| `duplicate-dependency` | warning | The same dependency is listed twice |
| `id-with-spaces` | warning | The module Id contains spaces |
| `no-namespace` | warning | `SubModuleClassType` is not a full type name |

Values filled in by your build, such as `v$version$`, are accepted.

The tool checks packaging only. It does not load your code or prove that a mod works in the game.

## Contributing

Bug reports and new checks are welcome, see [CONTRIBUTING.md](CONTRIBUTING.md). If the tool reports something that works in the game, please open an issue.

## Türkçe

Bannerlord modlarındaki paketleme hatalarını yayından önce bulan küçük bir araç. `SubModule.xml` dosyasını ve modül klasörünü okur; yanlış sürüm, eksik dosya, bozuk XML ve yanlışlıkla eklenmiş oyun DLL'i gibi sorunları satır numarasıyla gösterir. Oyunun kurulu olması gerekmez.

```bash
pip install git+https://github.com/zip1337/bannerlord-mod-check@v1
bannerlord-mod-check ModKlasoru
```

GitHub'da kullanmak için yukarıdaki [GitHub Action](#github-action) örneğini deponun `.github/workflows/` klasörüne eklemen yeterli.

## License

[MIT](LICENSE). Unofficial tool, not affiliated with TaleWorlds Entertainment.
