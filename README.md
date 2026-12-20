# Justamcp Module Tests

<p align="center"><img src=".github/readme/card.png" width="100%" alt="MCP server module tests for Blazium Engine"></p>

**MCP server:** An MCP server in the editor (port 6506) and in running games (6507), so AI agents can inspect and edit the project.

Main classes: `JustAMCP tool groups for scenes`, `scripts`, `debugger`, `export and more`.

## Watch it run

<a href="https://github.com/blazium-games/blazium-assets/blob/main/Marketing/Videos/modules/module-justamcp-walkthrough.mp4"><img src=".github/readme/results.png" width="100%" alt="The MCP server tests running on Blazium 0.9.83"></a>

Recorded on 2026-12-19 with the released Blazium 0.9.83 editor for Windows (Godot 4.8 line): **The smoke test reported errors.** [Watch the walkthrough](https://github.com/blazium-games/blazium-assets/blob/main/Marketing/Videos/modules/module-justamcp-walkthrough.mp4) (33 s). It shows the test files, the code of one test and the real run, with nothing typed by hand.

> **Known issue:** On 0.9.83 the run crashes with an access violation in `test_catalog_sweep.gd` (`test_required_tools_refuse_empty_args_and_others_survive_hostile_payloads`, inside `execute_tool_direct`). The crash is in the engine module, not in this project, and is being followed up.

Run the same tests yourself from this folder. The [Blazium CLI](https://blazium.app/download/cli) downloads the exact editor version and gives you its path, so you test on the same build as the recording:

```bash
blazium-cli install 0.9.83
"$(blazium-cli editors path 0.9.83)" --headless --path . -s run_tests.gd
```

In PowerShell:

```powershell
blazium-cli install 0.9.83
& (blazium-cli editors path 0.9.83) --headless --path . -s run_tests.gd
```

To try another build, install it by version number (`blazium-cli install <version>`) and pass that number to `editors path`. `blazium-cli editors` lists what you have installed.

Read more: [MCP server on the Blazium blog](https://blazium.app/news/mcp-module).

A test suite and example project for the **Justamcp** module built for the Blazium Engine.

## Features

- Fully integrated with the native C++ **Autowork** testing framework.
- Executes tests in headless mode.
- Covers editor MCP on port **6506** and project-owned tools registered from `res://mcp`.
- Documents the game HTTP host on **6507** (editor port + 1) and the opt-in `--enable-mcp` flags.

## Running Tests

To run the test suite natively:

```bash
blazium --headless -s run_tests.gd
```

Autowork (`--aw-*`), `--test`, and `--export*` skip MCP unless you also pass `--enable-mcp` or `--enable-mcp-game-control`. This project's runner starts the editor host itself when needed.

## Project-owned MCP tools

JustAMCP loads `register.gd` and/or `register.luau` from `blazium/justamcp/project_mcp_dir` (default `res://mcp`) when the **game** HTTP host starts. Scripts implement `register()` and call:

```gdscript
extends Node

func register() -> void:
    JustAMCPRuntime.register_tool("echo", "Echo text", {
        "type": "object",
        "properties": {"text": {"type": "string"}},
    }, func(args):
        return args.get("text", "")
    )
    JustAMCPRuntime.register_prompt("hello", "Greet the player", func(args):
        return "hello " + str(args.get("name", "world"))
    )
```

`register_custom_command` stays on the TCP game-control bridge. MCP clients should point the editor host at `http://127.0.0.1:6506/mcp` and the game host at `http://127.0.0.1:6507/mcp`.
