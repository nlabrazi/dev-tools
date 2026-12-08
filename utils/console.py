import os
import sys
import time
from collections.abc import Iterable

from rich import box
from rich.console import Console
from rich.markup import escape
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

console = Console()

# Use terminal palette colors so both light and dark themes keep their own contrast.
UI_TONES = {
    "info": "cyan",
    "success": "green",
    "warning": "yellow",
    "danger": "red",
    "muted": "dim",
}


def ui_panel(
    content: str,
    *,
    title: str,
    tone: str = "info",
    border_style: str | None = None,
    compact: bool = False,
) -> Panel:
    style = UI_TONES.get(tone, UI_TONES["info"])
    options = {
        "title": Text(title, style=f"bold {style}"),
        "title_align": "left",
        "border_style": border_style or style,
        "box": box.SQUARE,
        "padding": (0, 1),
    }
    if compact:
        return Panel.fit(content, **options)
    return Panel(content, **options)


def ui_banner(
    breadcrumb: str,
    *,
    mode: str | None = None,
    status_items: Iterable[str] | None = None,
    tone: str = "info",
) -> Text:
    line = Text.assemble(("DEV-TOOLS", "bold"))
    if mode:
        mode_style = "cyan" if "DRY" in mode.upper() else "yellow"
        line.append(f"  [{mode}]", style=f"bold {mode_style}")
    if breadcrumb:
        line.append(f"  /  {breadcrumb}", style=UI_TONES[tone])
    for item in status_items or ():
        if item:
            line.append("  ·  ", style="dim")
            line.append_text(Text.from_markup(item))
    return line


def ui_command_bar(commands: Iterable[tuple[str, str]]) -> str:
    return "    ".join(f"[bold cyan]\\[{escape(key)}][/] {escape(label)}" for key, label in commands)


def ui_step_line(label: str, *, status: str = "OK", detail: str = "") -> str:
    upper = status.upper()
    if upper in {"OK", "PASS"}:
        badge = "[bold green]OK[/]"
    elif upper in {"FAIL", "ERROR"}:
        badge = "[bold red]FAIL[/]"
    else:
        badge = f"[bold yellow]{escape(upper)}[/]"
    suffix = f"  [dim]({escape(detail)})[/]" if detail else ""
    return f"  {escape(label):<30}  {badge}{suffix}"


def ui_table(
    *,
    title: str | None = None,
    caption: str | None = None,
    show_lines: bool = False,
) -> Table:
    return Table(
        title=Text(title, style="bold") if title else None,
        title_justify="left",
        caption=f"[dim]{caption}[/]" if caption else None,
        caption_justify="left",
        box=box.SIMPLE,
        show_lines=show_lines,
        header_style="bold",
        border_style="dim",
        padding=(0, 1),
    )


def ask_yes_no(question: str, default: str = "n") -> bool:
    """Ask for confirmation and make the default choice visible."""
    default = default.lower()
    suffix = "Y/n" if default == "y" else "y/N"

    console.print(
        f"[bold]{escape(question)}[/] [yellow]({suffix})[/] ",
        end="",
    )

    raw = input().strip().lower()

    if raw == "":
        raw = default

    return raw == "y"


def resolve_console_command(
    raw_input: str,
    *,
    valid_choices: Iterable[str],
    aliases: dict[str, str] | None = None,
    default: str = "q",
) -> str | None:
    """Normalize a user prompt entry (shortcut key or text command) into a canonical action."""
    cleaned = (raw_input or "").strip().lower()
    if not cleaned:
        return default
    allowed = {c.lower() for c in valid_choices}
    if cleaned in allowed:
        return cleaned
    if aliases:
        mapped = aliases.get(cleaned)
        if mapped is not None and mapped.lower() in allowed:
            return mapped.lower()
    return None


def ask_console_command(
    prompt_context: str,
    *,
    valid_choices: Iterable[str],
    aliases: dict[str, str] | None = None,
    default: str = "q",
    target_console: Console | None = None,
) -> str:
    """Interactive prompt loop (e.g. `argandici> `) accepting keys or text commands."""
    out = target_console or console
    allowed = {c.lower() for c in valid_choices}
    while True:
        out.print(f"\n[bold cyan]{escape(prompt_context)}>[/] ", end="")
        raw = input()
        resolved = resolve_console_command(
            raw,
            valid_choices=allowed,
            aliases=aliases,
            default=default,
        )
        if resolved is not None:
            return resolved
        out.print(
            f"  [yellow]Commande inconnue '{escape(raw.strip())}'. Tapez [bold]?[/bold] pour l'aide.[/]"
        )


def _flag_enabled(name: str) -> bool:
    return os.getenv(name, "").strip().lower() in {"1", "true", "yes", "on"}


def _uses_screens(out: Console) -> bool:
    return (
        out.is_interactive
        and not out.is_dumb_terminal
        and out.file.isatty()
        and sys.stdin is not None
        and sys.stdin.isatty()
        and not _flag_enabled("DEVTOOLS_NO_CLEAR")
    )


def clear_screen(target_console: Console | None = None) -> bool:
    out = target_console or console
    if not _uses_screens(out):
        return False
    out.clear()
    return True


def wait_for_menu(target_console: Console, menu: str = "Main menu") -> None:
    if _uses_screens(target_console):
        target_console.print(f"\n[bold cyan]Enter ↵[/]  {escape(menu)}", end=" ")
        input()


def reveal_text(text: str, target_console: Console, *, style: str = "", duration: float = 0.1) -> None:
    """Spend at most four beats on the opening characters, then print the rest."""
    if _uses_screens(target_console) and not _flag_enabled("DEVTOOLS_NO_ANIMATION"):
        prefix = text[:32].partition("\n")[0]
        chunk_size = max(1, (len(prefix) + 3) // 4)
        for offset in range(0, len(prefix), chunk_size):
            chunk = prefix[offset:offset + chunk_size]
            target_console.print(Text(chunk, style=style), end="", soft_wrap=True)
            time.sleep(duration / 4)
        text = text[len(prefix):]
    target_console.print(Text(text, style=style), soft_wrap=True)


def print_status(message: str, tone: str = "info") -> None:
    labels = {"info": "Info", "success": "OK", "warning": "Warning", "danger": "Error", "muted": "Skipped"}
    console.print(Text.assemble((labels[tone], f"bold {UI_TONES[tone]}"), "  ", message))
