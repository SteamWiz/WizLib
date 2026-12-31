# CHANGELOG

<!-- version list -->

## v5.1.0 (2026-12-31)

### Continuous Integration

- Pin steamwiz/actions workflows to v1.1.0 (#39) ([#40](https://github.com/SteamWiz/WizLib/pull/40),
  [`34726b5`](https://github.com/SteamWiz/WizLib/commit/34726b5b79ba2c43abb7fc8d24dc68d343b95d98))

### Features

- Declared input for the rest of the command line, Input(rest=True) (#41)
  ([#42](https://github.com/SteamWiz/WizLib/pull/42),
  [`96647dc`](https://github.com/SteamWiz/WizLib/commit/96647dced91b56d6cf3d328cbf2d317fec2e4b6c))


## Since v5.0.0: notes

### Features

- Pass-through arguments: an input declared with `Input(rest=True)` (a `list[str]`) takes the rest of the command line unchanged, including arguments that look like options and `--`, as `nargs=argparse.REMAINDER` did in WizLib 4.x. It comes after every other positional input, at most one per command (`TypeError` when the app starts otherwise), shows as `[name ...]` in the usage line, and is an array of strings in the protocol. See [Passing arguments through](https://wizlib.steamwiz.io/command.html#passing-arguments-through).

## v5.0.0 (2026-12-29)

### Bug Fixes

- Answer every protocol request, with strict JSON that always encodes
  ([#36](https://github.com/SteamWiz/WizLib/pull/36),
  [`298884a`](https://github.com/SteamWiz/WizLib/commit/298884a4f2fd9824f7bbac6fbd69c898f3044a3f))

- Read inputs safely on Python 3.14, reject duplicate input names and drop one-member exclusive
  groups ([#30](https://github.com/SteamWiz/WizLib/pull/30),
  [`a3c9f4c`](https://github.com/SteamWiz/WizLib/commit/a3c9f4cc95a12b440b0173c6a774b32c7d673f3c))

- Read recorded issues privately and refuse inputs that hide WizCommand members or handle_vals()
  ([#33](https://github.com/SteamWiz/WizLib/pull/33),
  [`a571e64`](https://github.com/SteamWiz/WizLib/commit/a571e64206865feeb3725255cd8d5b28e76460d6))

- Report unknown commands and leftover arguments in one line with exit status 2 (#18)
  ([#35](https://github.com/SteamWiz/WizLib/pull/35),
  [`9fb1a18`](https://github.com/SteamWiz/WizLib/commit/9fb1a18eaace38654c3cc287e98577b1ac8c0d97))

### Chores

- **deps**: Bump the actions group with 4 updates
  ([`76b1aab`](https://github.com/SteamWiz/WizLib/commit/76b1aab7541fde4a267d791e19d59d928c9f029d))

### Documentation

- Design note for a local MCP server in WizLib apps
  ([#20](https://github.com/SteamWiz/WizLib/pull/20),
  [`706b7ad`](https://github.com/SteamWiz/WizLib/commit/706b7ad8164f1f9e67cead2201ef9fea0e1bb26d))

- Design note for the WizLib app protocol ([#20](https://github.com/SteamWiz/WizLib/pull/20),
  [`706b7ad`](https://github.com/SteamWiz/WizLib/commit/706b7ad8164f1f9e67cead2201ef9fea0e1bb26d))

- Keep the MCP design note to the design ([#20](https://github.com/SteamWiz/WizLib/pull/20),
  [`706b7ad`](https://github.com/SteamWiz/WizLib/commit/706b7ad8164f1f9e67cead2201ef9fea0e1bb26d))

- Propose interface-neutral command inputs in the MCP design note
  ([#20](https://github.com/SteamWiz/WizLib/pull/20),
  [`706b7ad`](https://github.com/SteamWiz/WizLib/commit/706b7ad8164f1f9e67cead2201ef9fea0e1bb26d))

- Record the decisions on the app protocol note's open questions
  ([#20](https://github.com/SteamWiz/WizLib/pull/20),
  [`706b7ad`](https://github.com/SteamWiz/WizLib/commit/706b7ad8164f1f9e67cead2201ef9fea0e1bb26d))

- Redesign the note around a WizLib app protocol ([#20](https://github.com/SteamWiz/WizLib/pull/20),
  [`706b7ad`](https://github.com/SteamWiz/WizLib/commit/706b7ad8164f1f9e67cead2201ef9fea0e1bb26d))

- Specify app protocol version 1 with JSON Schemas (#21)
  ([#29](https://github.com/SteamWiz/WizLib/pull/29),
  [`65faaf4`](https://github.com/SteamWiz/WizLib/commit/65faaf47df10e8c4d9774e0073133e27381a986e))

- Unwrap hard-wrapped lines in the MCP design note
  ([#20](https://github.com/SteamWiz/WizLib/pull/20),
  [`706b7ad`](https://github.com/SteamWiz/WizLib/commit/706b7ad8164f1f9e67cead2201ef9fea0e1bb26d))

- WizLib 5.0 upgrade guide and changelog (#28) ([#37](https://github.com/SteamWiz/WizLib/pull/37),
  [`9d55505`](https://github.com/SteamWiz/WizLib/commit/9d555058c300b9fa016f0ccdb10af8606f07b808))

### Features

- Add app-level config_separator for single-string ConfigHandler lookups (#7)
  ([#19](https://github.com/SteamWiz/WizLib/pull/19),
  [`a382605`](https://github.com/SteamWiz/WizLib/commit/a382605fc3bb13fcb5b6345d8a3025a10aded361))

- Add protocol mode, JSON-RPC over stdin and stdout with describe and run
  ([#36](https://github.com/SteamWiz/WizLib/pull/36),
  [`298884a`](https://github.com/SteamWiz/WizLib/commit/298884a4f2fd9824f7bbac6fbd69c898f3044a3f))

- Add python -m wizlib.migrate codemod with an equivalence report (#24)
  ([#32](https://github.com/SteamWiz/WizLib/pull/32),
  [`f0c1352`](https://github.com/SteamWiz/WizLib/commit/f0c13528e419f12cff1d4ab01c8bbc2e07424f87))

- Declare command inputs with Input and NO_INPUT and render them to JSON Schema
  ([#30](https://github.com/SteamWiz/WizLib/pull/30),
  [`a3c9f4c`](https://github.com/SteamWiz/WizLib/commit/a3c9f4cc95a12b440b0173c6a774b32c7d673f3c))

- Declared inputs (Input, NO_INPUT) and JSON Schema rendering
  ([#30](https://github.com/SteamWiz/WizLib/pull/30),
  [`a3c9f4c`](https://github.com/SteamWiz/WizLib/commit/a3c9f4cc95a12b440b0173c6a774b32c7d673f3c))

- Prompt for needs at a terminal, add --yes, remove default commands (#26)
  ([#34](https://github.com/SteamWiz/WizLib/pull/34),
  [`2be3d61`](https://github.com/SteamWiz/WizLib/commit/2be3d61a6127c366d541b2bd8ddbd8507d2a1974))

- Protocol mode, JSON-RPC over stdin and stdout with describe and run
  ([#36](https://github.com/SteamWiz/WizLib/pull/36),
  [`298884a`](https://github.com/SteamWiz/WizLib/commit/298884a4f2fd9824f7bbac6fbd69c898f3044a3f))

- Render the CLI from declared inputs and remove add_args()
  ([#31](https://github.com/SteamWiz/WizLib/pull/31),
  [`7dcfb69`](https://github.com/SteamWiz/WizLib/commit/7dcfb69ef3cd4ee2f816e54b8e36847192051bda))

- Render the CLI from declared inputs in wizlib/cli.py and remove add_args()
  ([#31](https://github.com/SteamWiz/WizLib/pull/31),
  [`7dcfb69`](https://github.com/SteamWiz/WizLib/commit/7dcfb69ef3cd4ee2f816e54b8e36847192051bda))

- Two-phase commands and WizApp.perform() ([#33](https://github.com/SteamWiz/WizLib/pull/33),
  [`a571e64`](https://github.com/SteamWiz/WizLib/commit/a571e64206865feeb3725255cd8d5b28e76460d6))

- Two-phase commands with prepare(), need(), confirm(), by_position() and WizApp.perform()
  ([#33](https://github.com/SteamWiz/WizLib/pull/33),
  [`a571e64`](https://github.com/SteamWiz/WizLib/commit/a571e64206865feeb3725255cd8d5b28e76460d6))

### Testing

- Accept Python 3.13 argparse help format in CLI help tests
  ([#31](https://github.com/SteamWiz/WizLib/pull/31),
  [`7dcfb69`](https://github.com/SteamWiz/WizLib/commit/7dcfb69ef3cd4ee2f816e54b8e36847192051bda))


## v5.0.0: breaking changes and upgrade notes

WizLib 5.0 breaks every app built on 4.x. Apps stay on 4.x until they're migrated, following the [upgrade guide](https://wizlib.steamwiz.io/upgrading.html) (`docs/upgrading.md`).

WizLib 5.0 speaks **version 1 of the app protocol**, specified in [App protocol](https://wizlib.steamwiz.io/protocol.html) (`docs/protocol.md`). `describe` reports it as `"protocol": 1`.

### Breaking Changes

- `WizCommand.add_args()` and `Handler.add_args()` are removed. Commands and handlers declare their inputs as annotated `Input` attributes (`wizlib.inputs`), and the command line is rendered from the declarations. `Handler.default` is replaced by the default of the handler's declared option. `python -m wizlib.migrate module:AppClass` writes the declarations and checks them with an equivalence report.
- `handle_vals()` is replaced by `prepare()`, which has no lasting side effects; a command class that defines `handle_vals()` raises `TypeError` when it's created.
- Commands no longer prompt. They report what they need with `need()` (or `required=True` with `label=` on a declaration), ask for confirmation with `confirm()`, and call `by_position()` when they select by position. Only the command line calls `ui.get_text()` and `ui.get_option()`.
- A command that calls `confirm()` must declare `confirms = True` (`TypeError` otherwise). WizLib renders `--yes`/`-y` for such commands only, and an input of such a command can't be named `yes` or use `-y`.
- Default commands are removed, with the `default` attribute and the `dparser` fallback. Starting an app with no command starts protocol mode; `WizApp.run()` with no command prints the usage and returns 2.
- `WizApp.run()` performs the command with the new `WizApp.perform()` and returns an exit status. Per-run cleanup goes in `WizApp.cleanup()`.
- Without a terminal, a command that still needs something prints its issues to stderr and exits with status 2.
- Unknown commands, and arguments left over after a command's, are reported in one line to stderr with exit status 2, and nothing runs.
- The base `UI` declares `get_text()` and `get_option()`, which raise `NotImplementedError` unless a UI implements them.
- An unset `bool` input is `None`, not `False`, so `provided()` doesn't count it as given.
- An input can't use the attribute name of a `WizCommand` member (such as `issues` or `confirm`); use another attribute with `name=` for the external name.
- `RED` and `RESET` move from `wizlib.app` to `wizlib.cli`.

### Features

- Protocol mode: an app started without a command reads JSON-RPC 2.0 requests on stdin, one per line, and answers on stdout, with `describe` (the app, its options and its commands' inputs as JSON Schema) and `run` (outcomes `ok` and `needs`, and the errors `incomplete`, `failed`, `cancelled` and `interactive`).
- `WizApp.perform()` runs a command in two phases and returns an outcome (`wizlib.outcome`).
- At a terminal, the command line asks for what a command needs within the same run, so people keep their prompts and confirmations.
- `interactive = True` marks commands that need a person at a terminal; protocol mode refuses them.
- `WizApp.version` and `WizApp.description`, reported by `describe`.
- `WizLibTestCase.protocol()` runs a protocol session in-process for conformance tests, and `WizLibTestCase.patch_terminal()` simulates a person at the terminal.

## v4.1.0 (2026-10-17)

### Bug Fixes

- Name config key in secret errors, keep stripping plain values, add migration docs
  ([#9](https://github.com/SteamWiz/WizLib/pull/9),
  [`0d1b603`](https://github.com/SteamWiz/WizLib/commit/0d1b603186d0cc066c028965f6a2680d1fb142d1))

- Return None from ConfigHandler.get when a path runs through a non-dict value
  ([#4](https://github.com/SteamWiz/WizLib/pull/4),
  [`fac5068`](https://github.com/SteamWiz/WizLib/commit/fac5068511d48f5150e73e2e20a47664ab89e49f))

### Chores

- MIT license, copyright 2026 Francis Potter
  ([`cc6c98a`](https://github.com/SteamWiz/WizLib/commit/cc6c98a756b47de3a8a48b24fa9661c15e0da801))

- Use shared Dyngle operations from SteamWiz/Conf submodule
  ([`8832b89`](https://github.com/SteamWiz/WizLib/commit/8832b89427fb17fba493649d37bcd49b62dfc65f))

### Continuous Integration

- Name the pull-request workflow 'PR Checks'
  ([`dfcbf1a`](https://github.com/SteamWiz/WizLib/commit/dfcbf1a1dd83ba64490cd9aa2a9961904e48e366))

- Reference steamwiz/actions@v1
  ([`af65357`](https://github.com/SteamWiz/WizLib/commit/af653570e093ead9532ce6c9cd921fd118188bb2))

- Split PR checks from release; read-only PR token, one run per PR
  ([`80a508f`](https://github.com/SteamWiz/WizLib/commit/80a508fd8be38c02e326683e6b4d133eb4221596))

### Documentation

- Remove GitLab reference from changelog
  ([`53257b5`](https://github.com/SteamWiz/WizLib/commit/53257b5f8ae92b3d66d1f57813b1905da3c29c8f))

### Features

- Replace $(...) config substitution with 1Password secret references
  ([#9](https://github.com/SteamWiz/WizLib/pull/9),
  [`c777544`](https://github.com/SteamWiz/WizLib/commit/c77754492a9b28a5b7d4a40a360365f16323c0ff))

- Support explicit key paths in ConfigHandler.get so YAML keys can contain hyphens
  ([#5](https://github.com/SteamWiz/WizLib/pull/5),
  [`2cc6023`](https://github.com/SteamWiz/WizLib/commit/2cc602330dd13c81a8f179719dfd1ed0b619bea5))

### Refactoring

- Dispatch config value references by URI scheme
  ([`f299609`](https://github.com/SteamWiz/WizLib/commit/f299609c49690e26202a6bf1eea09a76c07e477c))

### Breaking Changes

- $(...) shell substitution in config values has been removed. Replace `$(op read "op://...")` with
  the bare `op://...` reference.


## v4.0.8 (2026-10-01)

### Continuous Integration

- Inline publish steps into ci.yml (PyPI reusable workflow OIDC not supported)
  ([`8adffc5`](https://github.com/SteamWiz/WizLib/commit/8adffc5b603dd376a542aebbce86e12d4e276337))

- Remove unused publish.yml and fix stale CI config reference
  ([`b51fc01`](https://github.com/SteamWiz/WizLib/commit/b51fc01c682b918759e8fc8553b1966e563a0989))


## v4.0.7 (2026-07-20)

### Continuous Integration

- Move build job to caller workflow to fix GitHub Actions reusable workflow if: bug
  ([`f35d1a5`](https://github.com/SteamWiz/WizLib/commit/f35d1a5d3b9a871c125e39ca1f6f715e20b28632))


## v4.0.6 (2026-07-20)


## v4.0.5 (2026-07-20)


## v4.0.4 (2026-07-20)


## v4.0.3 (2026-07-20)

### Continuous Integration

- Ignore push to main to prevent concurrency cancellation on PSR commits
  ([`90c891f`](https://github.com/SteamWiz/WizLib/commit/90c891f163ae691fb4f9c5949816b4c884407d38))


## v4.0.2 (2026-07-20)


## v4.0.1 (2026-07-20)

### Bug Fixes

- Grant id-token: write at workflow level for OIDC publish
  ([`437d122`](https://github.com/SteamWiz/WizLib/commit/437d122ee07fa14fe723489641671230a88e601d))

- Set build_command to empty string (PSR v10 requires string not bool)
  ([`2bd4527`](https://github.com/SteamWiz/WizLib/commit/2bd452753e08a44ae3f9d4c09fe7dee038e9c8c1))

### Continuous Integration

- Add publish workflow and align version + PSR config for v4.0.0
  ([`0909caf`](https://github.com/SteamWiz/WizLib/commit/0909cafbc059ab0392b978f9a3b13bddb7aeea26))


## v1.0.1 (2026-07-19)

### Bug Fixes

- Deploy artifact root, not book subdir
  ([`255e0ad`](https://github.com/SteamWiz/WizLib/commit/255e0ada785b34b2239d25648f8e1b6147fde120))

### Continuous Integration

- Trigger Docs workflow to test Cloudflare secrets
  ([`88de3a9`](https://github.com/SteamWiz/WizLib/commit/88de3a943d72a4aacfc5ac495c530bbade61786e))


## v1.0.0 (2026-07-19)

- Initial Release

## v3.4.2 (2026-07-19)

### Chores

- Add semantic_release config for GitHub Actions pipeline
  ([`5773261`](https://github.com/steamwiz/WizLib/commit/57732618f7f1d7905f2879ae2cdb9447dcd446bc))

### Continuous Integration

- Add checks: write permission for test result publishing
  ([`2b58c7c`](https://github.com/steamwiz/WizLib/commit/2b58c7c391b15dfbd86e5088d33ddc054e6d6566))

- Add GitHub Actions workflows for CI and docs
  ([`7d33178`](https://github.com/steamwiz/WizLib/commit/7d3317875c14866d29229b1a73fa2419bc807bb1))

- Add workflow_dispatch trigger with release-level input
  ([`628934a`](https://github.com/steamwiz/WizLib/commit/628934a4c4a1dc70bc84224da35680bb26fd76ed))

- Grant permissions required by reusable pipeline
  ([`5928e06`](https://github.com/steamwiz/WizLib/commit/5928e06afff9f5ec86eac217a9baa3d89a2f9e26))

- Set source-dir explicitly to wizlib (repo renamed to WizLib)
  ([`6b4b054`](https://github.com/steamwiz/WizLib/commit/6b4b054e34643cc0ddd44c5dc8f123e892d27a00))

- Switch to GitHub App credentials for release
  ([`e3f83df`](https://github.com/steamwiz/WizLib/commit/e3f83dfde3f20f28b708aaca21900ffc7c6c4571))

- Trigger after checks permission fix
  ([`43acdf9`](https://github.com/steamwiz/WizLib/commit/43acdf94fb9a04ec83b7a3c67db238ebefb514e6))

- Trigger after coverage checkout fix
  ([`b1c9564`](https://github.com/steamwiz/WizLib/commit/b1c95641a25f3c1ebd5ce6bc37b8001501fd93a0))

- Trigger after coverage path fix
  ([`af70f02`](https://github.com/steamwiz/WizLib/commit/af70f023dc250b3782230d75a1f35874489818dd))

- Trigger after hidden file fix
  ([`3a01a0d`](https://github.com/steamwiz/WizLib/commit/3a01a0d2c1613ccca176c93c54f44a6f2d65dee7))

- Trigger after pipeline rewrite
  ([`1952608`](https://github.com/steamwiz/WizLib/commit/19526087df8596c2f55fcef14db665f600e342fe))

- Trigger after poetry config ordering fix
  ([`878f9cc`](https://github.com/steamwiz/WizLib/commit/878f9ccbe30ee4cd6be043091242125174365886))

- Trigger after Poetry venv fix
  ([`1f64f66`](https://github.com/steamwiz/WizLib/commit/1f64f660bf2a23542320100d03c95e855bcaca07))

- Trigger after release checkout fix
  ([`69f1f17`](https://github.com/steamwiz/WizLib/commit/69f1f17c4be12ee66ca9f03a59ad8779bd2656c1))

- Trigger after removing cache step
  ([`eb9be64`](https://github.com/steamwiz/WizLib/commit/eb9be64e6d59899df0ca0a883dcd2a7d0101d94f))

- Trigger after venv path fix
  ([`1b60a6f`](https://github.com/steamwiz/WizLib/commit/1b60a6f23f35f0a2f0e590501a66d09c03f6527d))

- Trigger after workspace path fix
  ([`e2e6372`](https://github.com/steamwiz/WizLib/commit/e2e637247f73a4c6bfc6c61be4db1d68c431d712))

- Trigger debug run
  ([`b447227`](https://github.com/steamwiz/WizLib/commit/b447227106475257ffc485031bf96c120d288e2b))

- Trigger workflow after v1 tag
  ([`fc2780f`](https://github.com/steamwiz/WizLib/commit/fc2780fdb30bb09e37d09f441f9cb8ca6dd32c4c))


## v1.0.0 (2026-07-19)

- Initial Release
