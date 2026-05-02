"""
Centralised Rich + pyfiglet UI layer for 404-debug.

All terminal output flows through this module.  Nothing outside ui.py
should import Console or create Rich renderables directly — route everything
here so the visual language stays consistent.

Color / style contract
══════════════════════
  RED      → errors, failures, things that need immediate attention
  GREEN    → success, fixed states, guide-mode AI output
  YELLOW   → warnings, concept-mode AI output, recurring errors
  CYAN     → informational, commands being run, graph stats
  MAGENTA  → deep-analysis mode, graph headers
  WHITE    → body text, neutral content
  DIM      → secondary information, hints, timestamps
"""

from __future__ import annotations

import shutil
from typing import Literal

import pyfiglet
from rich import box
from rich.columns import Columns
from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel
from rich.rule import Rule
from rich.table import Table
from rich.text import Text

# ── Shared console instances ──────────────────────────────────────────────────
console     = Console(stderr=False, highlight=True)
err_console = Console(stderr=True)

# ── Style constants ───────────────────────────────────────────────────────────
S_SUCCESS   = "bold green"
S_ERROR     = "bold red"
S_INFO      = "bold cyan"
S_WARNING   = "bold yellow"
S_DIM       = "dim white"
S_COMMAND   = "bold bright_white"
S_FIXED     = "bold green"
S_OPEN      = "bold red"
S_RECURRING = "bold yellow"
S_DEEP      = "bold magenta"


# ── ASCII banners ─────────────────────────────────────────────────────────────

def _figlet(text: str, font: str = "slant", color: str = "bold red") -> Text:
    """Render *text* as a pyfiglet ASCII art string wrapped in a Rich Text."""
    width = min(shutil.get_terminal_size((80, 24)).columns, 120)
    try:
        art = pyfiglet.figlet_format(text, font=font, width=width)
    except pyfiglet.FontNotFound:
        art = pyfiglet.figlet_format(text, font="standard", width=width)
    return Text(art, style=color, justify="center")


def print_welcome_banner() -> None:
    """
    Full-width welcome banner shown on `404 config init`.

    Uses pyfiglet 'slant' font for the main title and 'digital' for the tagline.
    Deliberately loud — this is the one moment we want students to notice the tool.
    """
    console.print()

    # Main title: "404" in red, "debug" in white
    title_404   = _figlet("404",   font="slant", color="bold red")
    title_debug = _figlet("debug", font="slant", color="bold white")

    combined = Text(justify="center")
    combined.append_text(title_404)
    combined.append_text(title_debug)

    console.print(
        Panel(
            combined,
            border_style="red",
            padding=(0, 4),
        )
    )

    # Tagline row
    tagline = Table.grid(expand=True)
    tagline.add_column(justify="center")
    tagline.add_row(
        Text(
            "AI-powered error explainer for student developers",
            style="bold white",
            justify="center",
        )
    )
    tagline.add_row(
        Text(
            "Developed by Umer @ Inventix  ·  404 Squad — ACM CUI Lahore",
            style="dim cyan",
            justify="center",
        )
    )
    console.print(tagline)
    console.print()


def print_version_banner(version: str, author: str, org: str) -> None:
    """Compact banner for `404 --version`."""
    art = _figlet("404-debug", font="digital", color="bold red")
    console.print(Panel(art, border_style="red", expand=False, padding=(0, 2)))
    console.print(
        f"  [bold white]v{version}[/bold white]  "
        f"[dim]·  Developed by [cyan]{author}[/cyan] "
        f"for the [yellow]{org}[/yellow][/dim]\n"
    )


def print_run_header(command: str) -> None:
    """Stylised header printed before a wrapped command runs."""
    console.print()
    console.print(Rule(style="dim white"))
    console.print(
        f"  [{S_COMMAND}]$ {command}[/{S_COMMAND}]  "
        f"[dim]← running via 404-debug[/dim]"
    )
    console.print(Rule(style="dim white"))
    console.print()


def print_success_exit(command: str, exit_code: int) -> None:
    console.print()
    console.print(Rule(style="dim green"))
    console.print(
        f"  [{S_SUCCESS}]✔  EXIT 0[/{S_SUCCESS}]  "
        f"[dim white]Command finished cleanly.[/dim white]"
    )
    console.print(Rule(style="dim green"))
    console.print()


def print_error_exit(exit_code: int, silent: bool = False) -> None:
    console.print()
    console.print(Rule(style="red"))
    suffix = "[dim]Skipping AI (silent mode).[/dim]" if silent else "[dim]Sending to AI…[/dim]"
    console.print(
        f"  [{S_ERROR}]✖  EXIT {exit_code}[/{S_ERROR}]  {suffix}"
    )
    console.print(Rule(style="red"))
    console.print()


def render_ai_response(markdown_text: str, mode: str) -> None:
    """Render the LLM Markdown response in a styled panel."""
    if mode == "guide":
        title  = f"[{S_SUCCESS}]>>  Guide Mode — Step-by-step Fix[/{S_SUCCESS}]"
        border = "green"
    elif mode == "deep":
        title  = f"[{S_DEEP}]**  Deep Analysis — Full Project Context[/{S_DEEP}]"
        border = "magenta"
    else:
        title  = f"[{S_WARNING}]??  Concept Mode — Understanding the Error[/{S_WARNING}]"
        border = "yellow"

    md = Markdown(markdown_text, code_theme="monokai")
    console.print(
        Panel(md, title=title, border_style=border, padding=(1, 2))
    )
    console.print()


def render_graph_summary(stats: dict) -> None:
    """Print a compact one-liner graph status after an error is logged."""
    total     = stats.get("total", 0)
    open_c    = stats.get("open", 0)
    fixed_c   = stats.get("fixed", 0)
    recurring = stats.get("recurring", 0)

    console.print(
        f"  [dim cyan][#] Project graph:[/dim cyan]  "
        f"[{S_ERROR}]{open_c} open[/{S_ERROR}]  "
        f"[{S_FIXED}]{fixed_c} fixed[/{S_FIXED}]  "
        f"[{S_RECURRING}]{recurring} recurring[/{S_RECURRING}]  "
        f"[dim]({total} total errors logged)[/dim]"
    )
    console.print()


def render_graph_table(nodes: list[dict], title: str = "Project Error Graph") -> None:
    """Render a Rich table of all graph nodes."""
    if not nodes:
        console.print(
            Panel(
                "[dim]No errors logged yet.  Run [bold]f404 <command>[/bold] to get started.[/dim]",
                title=f"[bold cyan]{title}[/bold cyan]",
                border_style="cyan",
            )
        )
        return

    table = Table(
        box=box.ROUNDED,
        border_style="cyan",
        header_style="bold cyan",
        show_lines=True,
        expand=True,
    )
    table.add_column("ID",        style="dim",          no_wrap=True, width=6)
    table.add_column("Date",      style="dim",          no_wrap=True, width=12)
    table.add_column("Type",      style="bold",         no_wrap=True, width=18)
    table.add_column("File:Line", style="cyan",         no_wrap=True, width=20)
    table.add_column("Command",   style="bright_white", no_wrap=True, width=28)
    table.add_column("State",     style="bold",         no_wrap=True, width=11)

    state_styles = {
        "fixed":     f"[{S_FIXED}]✔ fixed[/{S_FIXED}]",
        "open":      f"[{S_OPEN}]● open[/{S_OPEN}]",
        "recurring": f"[{S_RECURRING}]↻ recurring[/{S_RECURRING}]",
    }

    for n in sorted(nodes, key=lambda x: x.get("timestamp", ""), reverse=True):
        date_str = n.get("timestamp", "")[:10]
        file_str = n.get("file_hint") or "?"
        line_str = n.get("line_hint")
        loc      = f"{file_str}:{line_str}" if line_str else file_str
        cmd      = n.get("command", "?")[:26]
        state    = n.get("state", "open")
        err_type = n.get("error_type", "UnknownError")

        table.add_row(
            n.get("id", "?")[-5:],
            date_str,
            err_type,
            loc,
            cmd,
            state_styles.get(state, state),
        )

    console.print(Panel(table, title=f"[bold cyan]{title}[/bold cyan]", border_style="cyan"))


def print_victory(command: str) -> None:
    """Celebrate when a previously-failing command now passes."""
    console.print()
    console.print(
        Panel(
            Text("^^  Errors resolved!  Great debugging.", style="bold green", justify="center"),
            border_style="green",
            expand=False,
        )
    )
    console.print()


def print_error(message: str) -> None:
    err_console.print(f"[{S_ERROR}]✖  Error:[/{S_ERROR}]  {message}")


def print_success(message: str) -> None:
    console.print(f"[{S_SUCCESS}]✔[/{S_SUCCESS}]  {message}")


def print_info(message: str) -> None:
    console.print(f"[{S_INFO}]ℹ[/{S_INFO}]  {message}")


def print_warning(message: str) -> None:
    console.print(f"[{S_WARNING}]⚠[/{S_WARNING}]  {message}")


def print_step(n: int, total: int, message: str) -> None:
    """Print a numbered wizard step header."""
    console.print()
    console.print(Rule(
        f"[bold cyan] Step {n} of {total} — {message} [/bold cyan]",
        style="dim cyan",
    ))
    console.print()
