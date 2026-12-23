"""
Main CLI entry point for 404-debug.

Command tree
════════════
  404 run [--mode concept|guide] [--deep] [--silent] <command…>
      Wrap and execute a shell command.  On non-zero exit ask the AI,
      log the error to the project graph, and optionally do deep analysis.

  404 config init       — first-time interactive setup wizard
  404 config update     — change provider, model, or API key
  404 config show       — display current settings (key redacted)

  404 graph show        — render the project's error graph table
  404 graph analyze     — send FULL graph to AI for holistic analysis
  404 graph mark-fixed  — manually mark an error ID as fixed
  404 graph clear       — wipe the project's error graph

  404 info              — show tool info and attribution
  404 --version / -v    — print version string and exit
"""

from __future__ import annotations

import json
import sys
from typing import Optional

import typer
from rich import box
from rich.panel import Panel
from rich.prompt import Confirm, IntPrompt, Prompt
from rich.rule import Rule
from rich.status import Status
from rich.table import Table

from debug404 import __author__, __org__, __version__, ai, explain_cache, runner
from debug404 import config as cfg
from debug404 import graph as gph
from debug404.error_parser import parse_error
from debug404.ui import (
    S_DEEP,
    console,
    err_console,
    print_error,
    print_error_exit,
    print_info,
    print_run_header,
    print_step,
    print_success,
    print_success_exit,
    print_version_banner,
    print_welcome_banner,
    render_ai_response,
    render_graph_summary,
    render_graph_table,
)

# ── Top-level app ─────────────────────────────────────────────────────────────

app = typer.Typer(
    name="f404",
    help="[bold red]404-debug[/bold red] — Wrap commands. Understand errors. Ship faster.",
    rich_markup_mode="rich",
    no_args_is_help=True,
    add_completion=True,
    pretty_exceptions_enable=True,
)

config_app = typer.Typer(
    name="config",
    help="Manage your AI provider and API key.",
    rich_markup_mode="rich",
    no_args_is_help=True,
)
app.add_typer(config_app, name="config")

graph_app = typer.Typer(
    name="graph",
    help="Manage the project error graph.",
    rich_markup_mode="rich",
    no_args_is_help=True,
)
app.add_typer(graph_app, name="graph")


# ── --version callback ────────────────────────────────────────────────────────

def _version_callback(value: bool) -> None:
    if value:
        print_version_banner(__version__, __author__, __org__)
        raise typer.Exit()


@app.callback()
def _root(
    # Typer evaluates these annotations at runtime, and `bool | None` is not
    # valid at runtime on Python 3.9.
    version: Optional[bool] = typer.Option(  # noqa: UP045
        None, "--version", "-v",
        help="Show version and attribution, then exit.",
        callback=_version_callback,
        is_eager=True,
    ),
) -> None:
    """404-debug: wrap any shell command and get AI-powered error explanations."""


# ── `404 info` ────────────────────────────────────────────────────────────────

@app.command("info")
def info_cmd() -> None:
    """Show detailed tool information and attribution."""
    table = Table(box=box.ROUNDED, show_header=False, border_style="bright_blue", padding=(0, 1))
    table.add_column("Key",   style="bold cyan",  no_wrap=True)
    table.add_column("Value", style="white")
    table.add_row("Tool",          "404-debug")
    table.add_row("Version",       __version__)
    table.add_row("Author",        __author__)
    table.add_row("Organisation",  __org__)
    table.add_row("Purpose",       "AI-powered error explainer for student developers")
    table.add_row("Providers",     "Groq (free) · Gemini · DeepSeek · OpenAI · Anthropic")
    table.add_row("Modes",
                  "[yellow]concept[/yellow] (why it broke)  ·  "
                  "[green]guide[/green] (step-by-step fix)  ·  "
                  "[magenta]deep[/magenta] (full project history)")
    table.add_row("Graph file",    str(gph.graph_path()))
    table.add_row("Config file",   str(cfg.get_config_path()))
    console.print(
        Panel(table, title="[bold red]404-debug[/bold red]  Info",
              border_style="red", padding=(1, 2))
    )


# ── Core run logic ────────────────────────────────────────────────────────────

def _do_run(command: str, mode: str, silent: bool) -> None:
    """Execute *command* and trigger AI explanation on non-zero exit.

    Configuration is only needed to explain a failure, so successful and
    ``--silent`` runs work before ``f404 config init``.
    """
    print_run_header(command)
    exit_code, stderr_text = runner.run_command(command)

    if exit_code == 0:
        print_success_exit(command, exit_code)
        g = gph.load_graph()
        fixed_ids = gph.auto_mark_fixed_on_success(g, command)
        if fixed_ids:
            gph.save_graph(g)
            print_info(
                f"[bold]{len(fixed_ids)}[/bold] previous error(s) for this command marked as fixed."
            )
        raise typer.Exit(code=0)

    print_error_exit(exit_code, silent=silent)

    if silent:
        raise typer.Exit(code=exit_code)

    if not stderr_text.strip():
        print_info("No stderr captured — nothing to send to the AI.")
        raise typer.Exit(code=exit_code)

    if not cfg.config_exists():
        print_error(
            "No configuration found, so this error cannot be explained.  "
            "Run [bold cyan]f404 config init[/bold cyan] to set up an AI provider."
        )
        raise typer.Exit(code=exit_code)

    try:
        loaded_cfg = cfg.load_config()
    except FileNotFoundError as exc:
        print_error(str(exc))
        raise typer.Exit(code=1) from exc

    parsed = parse_error(stderr_text, command)
    g = gph.load_graph()

    deep_context: str | None = None
    if mode == "deep":
        deep_context = gph.build_deep_context(g, stderr_text, command)

    model_label = loaded_cfg.get("model", "?")
    spinner_msg = (
        f"[bold magenta]Deep-analysing with full project context ({model_label})…[/bold magenta]"
        if mode == "deep"
        else f"[bold cyan]Asking AI ({model_label})…[/bold cyan]"
    )

    # Deep mode is never cached: its prompt carries the changing project history.
    cache_key: str | None = None
    if explain_cache.is_cacheable(mode):
        cache_key = explain_cache.make_key(
            fingerprint=parsed.fingerprint,
            stderr=stderr_text,
            command=command,
            mode=mode,
            provider=str(loaded_cfg.get("provider", "")),
            model=str(loaded_cfg.get("model", "")),
        )
    explanation = explain_cache.lookup(cache_key) if cache_key else None

    if explanation is not None:
        print_info("Same failure as before — reusing the saved explanation.")
    else:
        with Status(spinner_msg, spinner="dots", console=console):
            try:
                explanation = ai.get_explanation(
                    stderr=stderr_text,
                    command=command,
                    exit_code=exit_code,
                    mode=mode,
                    config=loaded_cfg,
                    deep_context=deep_context,
                )
            except Exception as exc:  # noqa: BLE001
                print_error(f"AI call failed: {exc}")
                raise typer.Exit(code=1) from exc
        if cache_key:
            explain_cache.store(cache_key, explanation)

    g = gph.add_error(
        graph=g,
        command=command,
        exit_code=exit_code,
        stderr=stderr_text,
        parsed=parsed,
        ai_explanation=explanation,
        mode_used=mode,
    )
    gph.save_graph(g)

    console.print()
    render_ai_response(explanation, mode)
    render_graph_summary(gph.get_stats(g))
    raise typer.Exit(code=exit_code)


# ── Machine-readable run (`f404 run --json`) ────────────────────────────────

JSON_SCHEMA_VERSION = 1


def _diagnostic_to_dict(stderr_text: str, command: str) -> dict | None:
    """The locally parsed diagnostic for a failure, or None without stderr."""
    if not stderr_text.strip():
        return None
    parsed = parse_error(stderr_text, command)
    return {
        "error_type":  parsed.error_type,
        "language":    parsed.language,
        "file":        parsed.file_hint,
        "line":        parsed.line_hint,
        "summary":     parsed.summary,
        "fingerprint": parsed.fingerprint,
    }


def _do_run_json(command: str) -> None:
    """
    Execute *command* and print exactly one JSON object on stdout.

    The child's stdout and stderr are both streamed live to our stderr, so
    stdout can be fed straight to a JSON parser.  The diagnostic comes from
    the local parser only: no configuration, AI request or graph write is
    involved, so this works on a fresh install.  Our exit status is the
    child's.
    """
    exit_code, stderr_text = runner.run_command(command, stdout_to_stderr=True)
    result = {
        "version":   JSON_SCHEMA_VERSION,
        "command":   command,
        "exit_code": exit_code,
        "diagnostic": None if exit_code == 0 else _diagnostic_to_dict(stderr_text, command),
    }
    sys.stdout.write(json.dumps(result) + "\n")
    sys.stdout.flush()
    raise typer.Exit(code=exit_code)


# ── Mode precedence ───────────────────────────────────────────────────────────

_MODES = ("concept", "guide", "deep")
_DEFAULT_MODE = "concept"


def _resolve_mode(mode: str | None, deep: bool) -> str:
    """
    Pick the explanation mode for a run.

    ``--deep`` wins, then an explicit ``--mode``, then the mode saved in the
    configuration, then the built-in default.  An explicit mode that is not
    known is an error; an unknown saved mode falls back to the default.
    """
    if mode is not None and mode not in _MODES:
        print_error(
            f"Unknown mode '{mode}'.  Choose [yellow]concept[/yellow], "
            "[green]guide[/green], or [magenta]deep[/magenta]."
        )
        raise typer.Exit(code=1)
    if deep:
        return "deep"
    if mode is not None:
        return mode
    if cfg.config_exists():
        try:
            saved = cfg.load_config().get("mode")
        except (OSError, ValueError):
            saved = None
        if saved in _MODES:
            return saved
    return _DEFAULT_MODE


# ── `f404 run` (explicit subcommand, supports --mode / --deep / --silent) ─────

@app.command(
    "run",
    # Options are only read before the command; everything from the first
    # command word on (e.g. the -m in `python -m pytest`) belongs to it.
    context_settings={
        "allow_extra_args": True,
        "ignore_unknown_options": True,
        "allow_interspersed_args": False,
    },
)
def run_cmd(
    ctx: typer.Context,
    # None means --mode was not given, so the saved default applies.
    mode: Optional[str] = typer.Option(  # noqa: UP045
        None, "--mode", "-m",
        show_default=False,
        help=(
            "AI mode (defaults to the mode saved by [bold]f404 config init[/bold]):\n\n"
            "  [yellow]concept[/yellow] — mentor explains WHY (built-in default)\n\n"
            "  [green]guide[/green]   — direct step-by-step fix\n\n"
            "  [magenta]deep[/magenta]    — full project error graph context"
        ),
    ),
    deep: bool = typer.Option(
        False, "--deep", "-d",
        help="Activate deep mode: pass the full project error graph to the AI.",
    ),
    silent: bool = typer.Option(
        False, "--silent", "-s",
        help="Run the command normally — skip AI analysis.",
    ),
    json_output: bool = typer.Option(
        False, "--json",
        help=(
            "Print one JSON result (command, exit code, parsed diagnostic) on "
            "stdout and stream the command's own output to stderr.  No AI call."
        ),
    ),
) -> None:
    """
    Wrap and execute a command.  On error, AI explains what went wrong.

    [bold]Examples:[/bold]

      [cyan]f404 python script.py[/cyan]                 (implicit — same as run)

      [cyan]f404 run --mode guide g++ main.cpp -o out[/cyan]

      [cyan]f404 run --deep python main.py[/cyan]

      [cyan]f404 run "make build && ./run_tests.sh"[/cyan]

      [cyan]f404 run --json python main.py[/cyan]
    """
    if not ctx.args:
        if json_output:
            # Keep stdout empty rather than printing a styled message on it.
            err_console.print("No command provided.  Usage: f404 run --json <command>")
        else:
            print_error("No command provided.  Usage: [bold]f404 run <command>[/bold]")
        raise typer.Exit(code=1)

    if json_output:
        if mode is not None or deep:
            raise typer.BadParameter(
                "--json reports the local diagnostic only and takes no AI mode.",
                param_hint="--json",
            )
        _do_run_json(" ".join(ctx.args))

    effective_mode = _resolve_mode(mode, deep)
    _do_run(" ".join(ctx.args), effective_mode, silent)


# ── config sub-commands ───────────────────────────────────────────────────────

@config_app.callback()
def _config_root() -> None:
    """Manage your AI provider and API key configuration."""


@config_app.command("init")
def config_init() -> None:
    """Run the first-time setup wizard."""
    if cfg.config_exists():
        overwrite = Confirm.ask(
            "[yellow]A configuration already exists.  Overwrite it?[/yellow]",
            default=False, console=console,
        )
        if not overwrite:
            print_info("Setup cancelled.")
            raise typer.Exit()

    print_welcome_banner()
    _run_config_wizard(updating=False)


@config_app.command("update")
def config_update() -> None:
    """Update provider, model, or API key."""
    if not cfg.config_exists():
        print_error("No configuration found.  Run [bold]404 config init[/bold] first.")
        raise typer.Exit(code=1)
    console.print()
    print_info("Updating [bold red]404-debug[/bold red] configuration.\n")
    _run_config_wizard(updating=True)


@config_app.command("show")
def config_show() -> None:
    """Display the current configuration (API key is redacted)."""
    try:
        data = cfg.load_config()
    except FileNotFoundError as exc:
        print_error(str(exc))
        raise typer.Exit(code=1) from exc

    table = Table(box=box.ROUNDED, show_header=False, border_style="cyan", padding=(0, 1))
    table.add_column("Setting", style="bold cyan")
    table.add_column("Value",   style="white")
    table.add_row("Provider",     data.get("provider", "—"))
    table.add_row("Model",        data.get("model",    "—"))
    table.add_row("API Key",      _redact_key(data.get("api_key", "")))
    table.add_row("Default Mode", data.get("mode", "concept"))
    table.add_row("Config file",  str(cfg.get_config_path()))
    console.print(Panel(table, title="Current Configuration", border_style="cyan", padding=(1, 2)))


# ── graph sub-commands ────────────────────────────────────────────────────────

@graph_app.callback()
def _graph_root() -> None:
    """Manage and analyse the project error graph."""


@graph_app.command("show")
def graph_show(
    all_errors: bool = typer.Option(False, "--all", "-a",
                                     help="Include fixed errors (default: only open)."),
) -> None:
    """Display the project error graph as a table."""
    g = gph.load_graph()
    nodes = g.get("nodes", [])
    if not all_errors:
        nodes = [n for n in nodes if n.get("state") != "fixed"]
    render_graph_table(
        nodes,
        title="Open Errors" if not all_errors else "All Errors",
    )
    stats = gph.get_stats(g)
    render_graph_summary(stats)
    print_info(
        f"Graph file: [dim]{gph.graph_path()}[/dim]"
    )


@graph_app.command("analyze")
def graph_analyze() -> None:
    """
    Send the FULL project error graph to the AI for a holistic analysis.

    This is the deep-analysis mode without needing a new failing command —
    useful for a periodic review of all open errors.
    """
    if not cfg.config_exists():
        print_error("No configuration found.  Run [bold]404 config init[/bold] first.")
        raise typer.Exit(code=1)

    g = gph.load_graph()
    stats = gph.get_stats(g)

    if stats["open"] == 0 and stats["recurring"] == 0:
        print_success("No open errors in the project graph.  Nothing to analyse.")
        raise typer.Exit()

    print_info(
        f"Sending graph ({stats['total']} total, {stats['open']} open) to AI…"
    )

    context = gph.build_deep_context(g, "", "— standalone graph analysis —")
    loaded_cfg = cfg.load_config()

    with Status(
        f"[{S_DEEP}]**  Analysing full project error history…[/{S_DEEP}]",
        spinner="dots2",
        console=console,
    ):
        try:
            explanation = ai.get_explanation(
                stderr="",
                command="— standalone graph analysis —",
                exit_code=0,
                mode="deep",
                config=loaded_cfg,
                deep_context=context,
            )
        except Exception as exc:  # noqa: BLE001
            print_error(f"AI call failed: {exc}")
            raise typer.Exit(code=1) from exc

    console.print()
    render_ai_response(explanation, "deep")


@graph_app.command("mark-fixed")
def graph_mark_fixed(
    error_id: str = typer.Argument(..., help="Error ID from `404 graph show` (e.g. e3f9ab)."),
) -> None:
    """Manually mark an error as fixed."""
    g = gph.load_graph()
    if gph.mark_fixed(g, error_id):
        gph.save_graph(g)
        print_success(f"Error [bold]{error_id}[/bold] marked as fixed.")
    else:
        print_error(f"Error ID [bold]{error_id}[/bold] not found in the project graph.")
        raise typer.Exit(code=1)


@graph_app.command("clear")
def graph_clear(
    force: bool = typer.Option(False, "--force", "-f",
                                help="Skip confirmation prompt."),
) -> None:
    """Wipe the project error graph (irreversible)."""
    path = gph.graph_path()
    if not path.exists():
        print_info("No graph file found — nothing to clear.")
        raise typer.Exit()

    if not force:
        confirm = Confirm.ask(
            "[bold red]This will permanently delete the project error graph.  Continue?[/bold red]",
            default=False, console=console,
        )
        if not confirm:
            print_info("Aborted.")
            raise typer.Exit()

    path.unlink()
    print_success("Project error graph cleared.")


# ── Config wizard ─────────────────────────────────────────────────────────────

def _run_config_wizard(updating: bool = False) -> None:
    """Interactive multi-step configuration wizard used by init and update."""
    existing: dict = {}
    if updating and cfg.config_exists():
        existing = cfg.load_config()

    providers = list(cfg.PROVIDERS.keys())

    # ── Step 1: Provider ──────────────────────────────────────────────────────
    print_step(1, 4, "Choose your AI provider")

    console.print(
        "  [dim]Tip: start with [bold cyan]Groq[/bold cyan] — it's completely free "
        "with no credit card required.[/dim]\n"
    )

    table = Table(box=box.SIMPLE_HEAVY, show_header=True, border_style="dim cyan", padding=(0, 1))
    table.add_column("#",       style="bold cyan", no_wrap=True, width=3)
    table.add_column("Provider",style="bold white", width=18)
    table.add_column("Badge",   no_wrap=True, width=16)
    table.add_column("Note",    style="dim white")

    for i, key in enumerate(providers, 1):
        info = cfg.PROVIDERS[key]
        table.add_row(str(i), key.capitalize(), info["badge"], info["cost_note"])

    console.print(table)
    console.print()

    default_idx = (
        providers.index(existing["provider"]) + 1
        if existing.get("provider") in providers else 1
    )
    raw = IntPrompt.ask(f"  Enter number [1–{len(providers)}]",
                        default=default_idx, console=console)
    if not 1 <= raw <= len(providers):
        print_error(f"Invalid choice.  Enter a number between 1 and {len(providers)}.")
        raise typer.Exit(code=1)

    provider_key  = providers[raw - 1]
    provider_info = cfg.PROVIDERS[provider_key]
    print_success(f"Selected: [bold]{provider_key.capitalize()}[/bold]  {provider_info['badge']}")

    # ── Step 2: Model ─────────────────────────────────────────────────────────
    print_step(2, 4, "Choose a model")

    model_labels = list(provider_info["models"].keys())
    for i, label in enumerate(model_labels, 1):
        mid = provider_info["models"][label]
        console.print(f"  [bold cyan]{i}.[/bold cyan]  {label}  [dim]({mid})[/dim]")

    console.print()
    mc = IntPrompt.ask(f"  Enter number [1–{len(model_labels)}]",
                       default=1, console=console)
    if not 1 <= mc <= len(model_labels):
        print_error("Invalid model choice.")
        raise typer.Exit(code=1)

    model_string = provider_info["models"][model_labels[mc - 1]]
    print_success(f"Model: [bold cyan]{model_string}[/bold cyan]")

    # ── Step 3: API Key ───────────────────────────────────────────────────────
    print_step(3, 4, "Enter your API key")

    console.print(f"  [dim]{provider_info['key_hint']}[/dim]\n")

    if updating and existing.get("api_key"):
        keep = Confirm.ask("  Keep the existing API key?", default=True, console=console)
        api_key = existing["api_key"] if keep else Prompt.ask(
            "  API Key", password=True, console=console)
    else:
        api_key = Prompt.ask("  API Key", password=True, console=console)

    if not api_key.strip():
        print_error("API key cannot be empty.")
        raise typer.Exit(code=1)

    print_success("API key saved.")

    # ── Step 4: Default mode ──────────────────────────────────────────────────
    print_step(4, 4, "Choose your default explanation mode")

    console.print(
        "  [bold cyan]1.[/bold cyan]  [yellow]concept[/yellow]  — "
        "mentor mode: explains WHY, no code fix  [dim](best for learning)[/dim]"
    )
    console.print(
        "  [bold cyan]2.[/bold cyan]  [green]guide[/green]    — "
        "step-by-step fix with corrected code  [dim](faster fix)[/dim]"
    )
    console.print(
        "  [bold cyan]3.[/bold cyan]  [magenta]deep[/magenta]     — "
        "full project history context  [dim](most powerful, uses more tokens)[/dim]"
    )
    console.print()

    default_mode_map = {"concept": 1, "guide": 2, "deep": 3}
    default_mode_idx = default_mode_map.get(existing.get("mode", "concept"), 1)

    mode_choice = IntPrompt.ask("  Enter number [1–3]",
                                 default=default_mode_idx, console=console)
    default_mode = {1: "concept", 2: "guide", 3: "deep"}.get(mode_choice, "concept")

    # ── Persist ───────────────────────────────────────────────────────────────
    cfg.save_config({
        "provider": provider_key,
        "model":    model_string,
        "api_key":  api_key.strip(),
        "mode":     default_mode,
    })

    console.print()
    console.print(Rule(style="dim green"))
    print_success(
        f"All set!  [bold]{provider_key.capitalize()}[/bold] · "
        f"[cyan]{model_string}[/cyan] · mode: [cyan]{default_mode}[/cyan]"
    )
    console.print(
        f"  [dim]Config at: {cfg.get_config_path()}[/dim]"
    )
    console.print()
    console.print(
        "  [dim]Run your first command:  "
        "[bold]f404 python your_script.py[/bold][/dim]\n"
    )


def _redact_key(key: str) -> str:
    if len(key) <= 4:
        return "****"
    return f"{'*' * (len(key) - 4)}{key[-4:]}"


# ── Entry point ───────────────────────────────────────────────────────────────

_SUBCOMMANDS = {"run", "config", "graph", "info"}


def main() -> None:
    """
    Real CLI entry point used by both the pip-installed command and the exe.

    If the first argument is not a known subcommand, prepend 'run' so that
    bare commands like `f404 python script.py` or `f404 g++ main.cpp` work
    without requiring the explicit `run` keyword.
    """
    import sys as _sys

    if (
        len(_sys.argv) > 1
        and not _sys.argv[1].startswith("-")
        and _sys.argv[1] not in _SUBCOMMANDS
    ):
        _sys.argv.insert(1, "run")

    app()


if __name__ == "__main__":
    main()
