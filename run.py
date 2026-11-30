import argparse
import os
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pyfiglet import figlet_format
from rich import print
from rich.console import Console
from rich.prompt import Prompt

from utils.console import (
    clear_screen,
    resolve_console_command,
    ui_banner,
    ui_panel,
    ui_table,
)

console = Console()
REVIEW_TARGET_CHOICES = ("1", "2", "3", "4", "5", "q")


@dataclass(frozen=True)
class WorkflowMenuItem:
    key: str
    title: str
    description: str
    handler: Callable[..., Any] | None = None


class HelpFormatter(argparse.RawDescriptionHelpFormatter):
    pass


def load_env_file(path: str | Path | None = None) -> None:
    env_path = Path(path) if path is not None else Path(__file__).resolve().parent / ".env"
    if not env_path.exists():
        return

    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export ") :].strip()
        if "=" not in line:
            continue

        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if not key or key in os.environ:
            continue

        if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
            value = value[1:-1]

        os.environ[key] = value


def build_parser() -> argparse.ArgumentParser:
    from core.config import (
        DEFAULT_HEAD_BRANCH,
        DEFAULT_REMOTE,
        DEFAULT_TEMPLATES_DIR,
        ROOT_DIRS,
        describe_base_branch_strategy,
    )
    from core.ollama import (
        DEFAULT_DEBUG_MAX_CHARS,
        DEFAULT_HOST,
        DEFAULT_MODEL,
        DEFAULT_TIMEOUT,
    )
    from core.review import DEFAULT_REVIEW_DIFF_MAX_CHARS, DEFAULT_REVIEW_FILE_MAX_CHARS
    from utils.git import DEFAULT_GIT_TIMEOUT

    root_dirs_preview = ", ".join(ROOT_DIRS) if ROOT_DIRS else "(none)"
    help_epilog = f"""Examples:
  py run.py --prod
  py run.py --dry-run
  py run.py --help

Main environment variables:
  DEVTOOLS_ROOT_DIRS            Repositories roots to scan. Current value: {root_dirs_preview}
  DEVTOOLS_REMOTE               Git remote name. Current default: {DEFAULT_REMOTE}
  DEVTOOLS_HEAD_BRANCH          Integration branch. Current default: {DEFAULT_HEAD_BRANCH}
  DEVTOOLS_BASE_BRANCH          Force a base branch instead of resolving origin/HEAD
  DEVTOOLS_TEMPLATES_DIR        Canonical templates directory. Current value: {DEFAULT_TEMPLATES_DIR}
  DEVTOOLS_GIT_TIMEOUT          Git command timeout in seconds. Default: {DEFAULT_GIT_TIMEOUT}
  DEVTOOLS_NO_CLEAR             Set to 1 to disable screen clearing transitions
  GH_PR_MERGE_TIMEOUT           Wait for effective PR merge. Default: 90

Ollama:
  ENABLE_OLLAMA                 1 enabled, 0 disabled
  OLLAMA_HOST                   Default: {DEFAULT_HOST}
  OLLAMA_MODEL                  Default: {DEFAULT_MODEL}
  OLLAMA_TIMEOUT                Default: {DEFAULT_TIMEOUT}
  OLLAMA_NUM_CTX                Optional context size >= 512
  OLLAMA_MAX_FILES              Files sent to commit prompt. Default: 80
  OLLAMA_MAX_DIFF_CHARS         Diff chars sent to commit prompt. Default: 4500
  OLLAMA_MAX_PR_SUMMARY_CHARS   Summary chars sent to PR prompt. Default: 5000
  OLLAMA_MAX_REVIEW_DIFF_CHARS  Diff chars sent to review prompt. Default: {DEFAULT_REVIEW_DIFF_MAX_CHARS}
  OLLAMA_MAX_REVIEW_FILE_CHARS  File chars sent to review prompt. Default: {DEFAULT_REVIEW_FILE_MAX_CHARS}
  OLLAMA_ALLOW_REMOTE           Allow non-local Ollama host
  OLLAMA_ALLOW_REMOTE_CONTEXT   Allow sending git diffs/commit summaries to remote host
  OLLAMA_DEBUG                  0, 1, or full
  OLLAMA_DEBUG_MAX_CHARS        Truncated debug preview length. Default: {DEFAULT_DEBUG_MAX_CHARS}

Notes:
  - run.py auto-loads a local .env file if present.
  - shell environment variables override .env values.
  - Base branch strategy: {describe_base_branch_strategy(DEFAULT_REMOTE)}."""

    parser = argparse.ArgumentParser(
        description="Interactive runner for multi-repo Git workflows.",
        epilog=help_epilog,
        formatter_class=HelpFormatter,
    )

    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--dry-run", action="store_true", help="Simulate actions without mutating repositories")
    group.add_argument("--prod", action="store_true", help="Execute real actions")

    return parser


def section_title(title: str, emoji: str) -> None:
    if not clear_screen(console, label=title):
        print("\n")
    console.print(
        ui_panel(
            f"{emoji}  [bold white]{title.upper()}[/]",
            title="Workflow",
            compact=True,
        )
    )


def _handle_auto_commit(*, root_dirs: list[str], head_branch: str, **_: Any) -> None:
    from core.commit import auto_commit_repository

    section_title(f"Auto-Commit {head_branch}", "🔧")
    selected_repo = ask_action_repository(root_dirs, "Auto Commit")
    if selected_repo is not None:
        auto_commit_repository(selected_repo[1], repo_name=selected_repo[0])


def _handle_merge(*, root_dirs: list[str], base_branch_strategy: str, **_: Any) -> None:
    import core.merge as merge

    section_title("Merge Into Base Branches", "🔁")
    console.print(ui_panel(f"Strategy: {base_branch_strategy}", title="Merge Target", compact=True))
    selected_repo = ask_action_repository(root_dirs, "Merge")
    if selected_repo is not None:
        merge.merge_repository(selected_repo[1], repo_name=selected_repo[0])


def _handle_review(*, root_dirs: list[str], **_: Any) -> None:
    run_review_workflow(root_dirs)


def _handle_comment(*, root_dirs: list[str], **_: Any) -> None:
    run_comment_workflow(root_dirs)


def _handle_changelog(*, root_dirs: list[str], **_: Any) -> None:
    from core.changelog import update_all_repos_interactive

    section_title("Update Changelogs", "📝")
    update_all_repos_interactive(root_dirs)


def _handle_sync(*, root_dirs: list[str], **_: Any) -> None:
    import core.sync as sync

    section_title("Sync Base Branches", "⏳")
    console.print(ui_panel(sync.describe_sync_plan(), title="Sync Plan", compact=True))
    sync.main(root_dirs)


def _handle_maintenance(*, root_dirs: list[str], **_: Any) -> None:
    from core.maintenance import (
        run_dependency_maintenance_for_all_repos,
        run_dependency_maintenance_for_repo,
    )

    section_title("Dependency Maintenance", "📦")
    selected = ask_action_repository(root_dirs, "Dependency Maintenance", allow_all=True)
    if isinstance(selected, list):
        run_dependency_maintenance_for_all_repos(selected)
    elif selected is not None:
        run_dependency_maintenance_for_repo(selected[0], selected[1])


def _handle_coverage(*, root_dirs: list[str], **_: Any) -> None:
    from core.coverage import run_coverage_workflow

    run_coverage_workflow(root_dirs)


def _handle_templates(*, root_dirs: list[str], **_: Any) -> None:
    from core.templates import run_templates_workflow

    section_title("Governance & Templates", "📄")
    run_templates_workflow(root_dirs)


WORKFLOW_ITEMS: tuple[WorkflowMenuItem, ...] = (
    WorkflowMenuItem("1", "Auto Commit", "Build, confirm, commit and push staged changes.", _handle_auto_commit),
    WorkflowMenuItem("2", "Merge", "Create and auto-merge release pull requests.", _handle_merge),
    WorkflowMenuItem("3", "Review Code", "Explain selected code context in French.", _handle_review),
    WorkflowMenuItem("4", "Comment Code", "Preview and optionally apply source comments.", _handle_comment),
    WorkflowMenuItem("5", "Changelog", "Update Keep a Changelog files from Conventional Commits.", _handle_changelog),
    WorkflowMenuItem("6", "Sync", "Fast-forward local base branches.", _handle_sync),
    WorkflowMenuItem("7", "Dependency Maintenance", "Audit stacks, Renovate PRs with Ollama, and runtime alignment.", _handle_maintenance),
    WorkflowMenuItem("8", "Code Coverage", "Audit coverage, check gitignores, and run test suites.", _handle_coverage),
    WorkflowMenuItem("9", "Governance & Templates", "Audit README/CHANGELOG/LICENSE and scaffold from dev-platform templates.", _handle_templates),
    WorkflowMenuItem("q", "Quit", "Return to your shell.", None),
)

MENU_CHOICES: tuple[str, ...] = tuple(item.key for item in WORKFLOW_ITEMS)
MENU_ALIASES: dict[str, str] = {
    "commit": "1",
    "merge": "2",
    "pr": "2",
    "review": "3",
    "comment": "4",
    "changelog": "5",
    "sync": "6",
    "maintenance": "7",
    "deps": "7",
    "bump": "7",
    "coverage": "8",
    "cov": "8",
    "templates": "9",
    "docs": "9",
    "license": "9",
    "quit": "q",
    "exit": "q",
}
WORKFLOW_DISPATCH: dict[str, Callable[..., Any]] = {
    item.key: item.handler for item in WORKFLOW_ITEMS if item.handler is not None
}


def render_main_menu(
    *,
    mode_label: str,
    root_dirs: list[str],
    head_branch: str,
    base_branch_strategy: str,
) -> None:
    root_count = len(root_dirs)
    root_label = "root" if root_count == 1 else "roots"

    console.print(
        ui_banner(
            "Dev Tools Control Deck",
            mode=mode_label,
            status_items=[
                f"[bright_green]{root_count} {root_label}[/]",
                f"head [white]{head_branch}[/]",
                f"[dim]{base_branch_strategy}[/]",
            ],
        )
    )

    table = ui_table(
        caption="Tapez un chiffre (1-9) ou une commande (commit, merge, deps, coverage, templates, sync, q).",
    )
    table.add_column("Key", justify="center", style="bold bright_yellow", no_wrap=True)
    table.add_column("Workflow", style="bold bright_green", no_wrap=True)
    table.add_column("What it does", style="white")

    for item in WORKFLOW_ITEMS:
        table.add_row(item.key, item.title, item.description)

    console.print(table)


def ask_main_action() -> str:
    while True:
        raw = Prompt.ask(
            "\n[bold bright_yellow]dev-tools[/][bold bright_green]>[/]",
            default="q",
            show_default=False,
        )
        resolved = resolve_console_command(
            raw,
            valid_choices=MENU_CHOICES,
            aliases=MENU_ALIASES,
            default="q",
        )
        if resolved is not None:
            return resolved
        console.print(
            f"  [bright_yellow]Commande inconnue '{raw.strip()}'. Utilisez 1-9, commit, merge, deps, sync, coverage, templates ou q.[/]"
        )


def render_repository_picker(
    repositories: list[tuple[str, str]],
    *,
    title: str = "Step 1/2 · Repository",
    caption: str = "Select the repository containing the code to inspect.",
    allow_all: bool = False,
) -> None:
    table = ui_table(
        title=title,
        caption=caption,
    )
    table.add_column("Key", justify="center", style="bold cyan", no_wrap=True)
    table.add_column("Repository", style="bold white", no_wrap=True)
    table.add_column("Path", style="dim")

    if allow_all:
        table.add_row(
            "a",
            "[bold green]ALL[/]",
            f"All {len(repositories)} repositories",
        )
    for index, (repo_name, repo_path) in enumerate(repositories, start=1):
        table.add_row(str(index), repo_name, repo_path)
    table.add_row("q", "Back", "Return to main menu")

    console.print(table)


def ask_repository(
    repositories: list[tuple[str, str]],
    *,
    title: str = "Step 1/2 · Repository",
    caption: str = "Select the repository containing the code to inspect.",
    allow_all: bool = False,
) -> tuple[str, str] | list[tuple[str, str]] | None:
    if not repositories:
        return None

    if len(repositories) == 1:
        repo_name, repo_path = repositories[0]
        console.print(
            ui_panel(
                f"[bold white]Repository:[/] [cyan]{repo_name}[/]\n[dim]{repo_path}[/]",
                title=title,
                compact=True,
            )
        )
        return repositories[0]

    repositories = sorted(repositories, key=lambda repo: repo[0].casefold())
    render_repository_picker(repositories, title=title, caption=caption, allow_all=allow_all)
    choices = (["a"] if allow_all else []) + [str(index) for index in range(1, len(repositories) + 1)] + ["q"]
    selected = Prompt.ask(
        "\n[bold white]Repository[/]",
        choices=choices,
        default="q",
        show_choices=False,
    ).lower()

    if selected == "q":
        return None
    if allow_all and selected == "a":
        return repositories
    return repositories[int(selected) - 1]


def ask_review_repository(repositories: list[tuple[str, str]]) -> tuple[str, str] | None:
    selected = ask_repository(repositories)
    return selected if isinstance(selected, tuple) else None


def ask_action_repository(
    root_dirs: list[str],
    action: str,
    *,
    allow_all: bool = False,
) -> tuple[str, str] | list[tuple[str, str]] | None:
    from core.repositories import collect_repositories

    repositories = collect_repositories(root_dirs)
    if not repositories:
        console.print(
            ui_panel(
                "No Git repositories were found in the configured root directories.",
                title="No Repositories",
                tone="warning",
            )
        )
        return None

    return ask_repository(
        repositories,
        title=f"{action} · Repository",
        caption=(
            f"Select a repository or ALL for {action}."
            if allow_all
            else f"Select the repository for {action}."
        ),
        allow_all=allow_all,
    )


def render_review_target_menu() -> None:
    table = ui_table(
        title="Step 2/2 · Scope",
        caption="Current changes are recommended when resuming unfinished work.",
    )
    table.add_column("Key", justify="center", style="bold cyan", no_wrap=True)
    table.add_column("Scope", style="bold white", no_wrap=True)
    table.add_column("Use when", style="white")
    table.add_row("1", "Current changes", "You want to understand unfinished work.")
    table.add_row("2", "Staged changes", "You only want the next commit content.")
    table.add_row("3", "Compare with branch", "You want a feature branch overview.")
    table.add_row("4", "Specific commit/ref", "You want to revisit older work.")
    table.add_row("5", "Specific file", "You want focused file context.")
    table.add_row("q", "Back", "Return to the main menu.")
    console.print(table)


def ask_review_target() -> tuple[str, str | None] | None:
    from core.review import (
        REVIEW_TARGET_BRANCH,
        REVIEW_TARGET_COMMIT,
        REVIEW_TARGET_FILE,
        REVIEW_TARGET_STAGED,
        REVIEW_TARGET_WORKTREE,
    )

    render_review_target_menu()
    selected = Prompt.ask(
        "\n[bold white]Review scope[/]",
        choices=list(REVIEW_TARGET_CHOICES),
        default="1",
        show_choices=False,
    ).lower()

    if selected == "q":
        return None
    if selected == "1":
        return REVIEW_TARGET_WORKTREE, None
    if selected == "2":
        return REVIEW_TARGET_STAGED, None
    if selected == "3":
        ref = Prompt.ask("[bold white]Base branch[/]", default="main").strip()
        return REVIEW_TARGET_BRANCH, ref
    if selected == "5":
        path = Prompt.ask("[bold white]Relative file path[/]").strip()
        return REVIEW_TARGET_FILE, path

    ref = Prompt.ask("[bold white]Commit or ref[/]", default="HEAD~1").strip()
    return REVIEW_TARGET_COMMIT, ref


def render_review_setup(repo_name: str, context) -> None:
    file_count = len(context.files)
    file_label = "file" if file_count == 1 else "files"
    console.print(
        ui_panel(
            (
                f"[bold white]Repository:[/] [cyan]{repo_name}[/]\n"
                f"[bold white]Scope:[/] {context.label}\n"
                f"[bold white]Files:[/] [cyan]{file_count} {file_label}[/]\n"
                "[dim]Read-only · French output[/]"
            ),
            title="Review Setup",
            compact=True,
        )
    )


def render_code_review_explanation(repo_name: str, context, explanation) -> None:
    files_label = ", ".join(context.files[:5]) if context.files else "(none)"
    if len(context.files) > 5:
        files_label += f", +{len(context.files) - 5} more"

    console.print(
        ui_panel(
            (
                f"[bold white]Repository:[/] [cyan]{repo_name}[/]\n"
                f"[bold white]Scope:[/] {context.label}\n"
                f"[bold white]Files:[/] {files_label}\n\n"
                f"[bold cyan]{explanation.title or 'Explication du contexte'}[/]\n\n"
                f"{explanation.overview or 'Aucune synthèse fournie.'}\n\n"
                f"{explanation.technical_context or ''}"
            ).strip(),
            title="Review Result",
        )
    )

    sections = [
        ("Important Files", explanation.important_files, "info"),
        ("Behavior", explanation.behavior, "success"),
        ("Points To Check", explanation.points_to_check, "warning"),
        ("Risks", explanation.risks, "danger"),
    ]
    for title, items, tone in sections:
        if not items:
            continue
        body = "\n".join(f"- {item}" for item in items)
        console.print(ui_panel(body, title=title, tone=tone))


def render_comment_plan(repo_name: str, context, plan) -> None:
    files_label = ", ".join(context.files[:5]) if context.files else "(none)"
    if len(context.files) > 5:
        files_label += f", +{len(context.files) - 5} more"

    console.print(
        ui_panel(
            (
                f"[bold white]Repository:[/] [cyan]{repo_name}[/]\n"
                f"[bold white]Target:[/] {context.label}\n"
                f"[bold white]Changed files:[/] {files_label}\n\n"
                f"{plan.summary or 'No summary provided.'}"
            ),
            title="Comment Preview",
        )
    )

    if not plan.has_comments:
        console.print(
            ui_panel(
                "No useful code comments were proposed for this context.",
                title="No Comments Proposed",
                tone="warning",
            )
        )
        return

    for index, suggestion in enumerate(plan.comments, start=1):
        console.print(
            ui_panel(
                (
                    f"[bold white]File:[/] [cyan]{suggestion.file}[/]\n"
                    f"[bold white]Placement:[/] {suggestion.placement} anchor\n"
                    f"[bold white]Anchor:[/] {suggestion.anchor}\n\n"
                    f"[bold white]Comment to insert:[/]\n{suggestion.comment}\n\n"
                    f"[bold white]Why:[/] {suggestion.reason or 'Not specified.'}"
                ),
                title=f"Suggested Comment {index}",
                tone="success",
            )
        )

    console.print(
        ui_panel(
            "Review each suggestion before applying. No source file has been modified yet.",
            title="Confirmation Required",
            tone="accent",
            compact=True,
        )
    )


def render_comment_application_report(report) -> None:
    table = ui_table(title="Application Report", show_lines=True)
    table.add_column("File", style="bold white", no_wrap=True)
    table.add_column("Status", justify="center", no_wrap=True)
    table.add_column("Details", style="white")

    status_styles = {
        "applied": "green",
        "dry-run": "cyan",
        "skipped": "yellow",
        "failed": "red",
    }
    for result in report.results:
        style = status_styles.get(result.status, "white")
        table.add_row(
            result.suggestion.file,
            f"[{style}]{result.status.upper()}[/]",
            result.message,
        )

    console.print(table)

    if report.modified_files:
        files = ", ".join(report.modified_files)
        console.print(
            ui_panel(
                f"Updated source files: {files}",
                title="Comments Applied",
                tone="success",
                compact=True,
            )
        )
    elif report.simulated_files:
        files = ", ".join(report.simulated_files)
        console.print(
            ui_panel(
                f"Dry-run only. Files that would be updated: {files}",
                title="Simulation Complete",
                compact=True,
            )
        )
    else:
        console.print(
            ui_panel(
                "No source file was modified.",
                title="No Changes Applied",
                tone="warning",
                compact=True,
            )
        )


def run_review_workflow(root_dirs: list[str]) -> None:
    from core.repositories import collect_repositories
    from core.review import ReviewContextError, collect_review_context, generate_code_review

    section_title("Review Code", "🔎")

    repositories = collect_repositories(root_dirs)
    if not repositories:
        console.print(
            ui_panel(
                "No Git repositories were found in the configured root directories.",
                title="Nothing To Review",
                tone="warning",
            )
        )
        return

    selected_repo = ask_review_repository(repositories)
    if selected_repo is None:
        return

    repo_name, repo_path = selected_repo
    selected_target = ask_review_target()
    if selected_target is None:
        return

    target, ref = selected_target

    try:
        context = collect_review_context(repo_path, target, ref)
    except ReviewContextError as error:
        console.print(
            ui_panel(
                str(error),
                title="Review Context Error",
                tone="danger",
            )
        )
        return

    render_review_setup(repo_name, context)

    with console.status("[bold cyan]Generating French review explanation...[/]", spinner="dots"):
        explanation = generate_code_review(repo_name, context)

    clear_screen(console, label=f"Review · {repo_name}")
    render_code_review_explanation(repo_name, context, explanation)


def run_comment_workflow(root_dirs: list[str]) -> None:
    from core.repositories import collect_repositories
    from core.review import (
        ReviewContextError,
        apply_review_comments,
        collect_review_context,
        generate_review_comments,
    )
    from utils.console import ask_yes_no

    section_title("Comment Code", "💬")

    repositories = collect_repositories(root_dirs)
    if not repositories:
        console.print(
            ui_panel(
                "No Git repositories were found in the configured root directories.",
                title="Nothing To Comment",
                tone="warning",
            )
        )
        return

    selected_repo = ask_review_repository(repositories)
    if selected_repo is None:
        return

    repo_name, repo_path = selected_repo
    selected_target = ask_review_target()
    if selected_target is None:
        return

    target, ref = selected_target

    try:
        context = collect_review_context(repo_path, target, ref)
    except ReviewContextError as error:
        console.print(
            ui_panel(
                str(error),
                title="Comment Context Error",
                tone="danger",
            )
        )
        return

    with console.status("[bold cyan]Generating source comment suggestions...[/]", spinner="dots"):
        plan = generate_review_comments(repo_name, context)

    clear_screen(console, label=f"Comments · {repo_name}")
    render_comment_plan(repo_name, context, plan)

    if not plan.has_comments:
        return
    if not ask_yes_no("Apply these comments to source files?", default="n"):
        console.print(
            ui_panel(
                "Comment application cancelled. No source file was modified.",
                title="Cancelled",
                tone="warning",
                compact=True,
            )
        )
        return

    report = apply_review_comments(repo_path, context, plan)
    render_comment_application_report(report)


def run_selected_action(
    choice: str,
    *,
    root_dirs: list[str],
    head_branch: str,
    base_branch_strategy: str,
) -> bool:
    if choice == "q":
        return False

    handler = WORKFLOW_DISPATCH.get(choice)
    if handler is not None:
        handler(
            root_dirs=root_dirs,
            head_branch=head_branch,
            base_branch_strategy=base_branch_strategy,
        )
        return True

    return True


def main(argv: list[str] | None = None) -> None:
    load_env_file()
    parser = build_parser()
    args = parser.parse_args(argv)

    from utils.common import set_dry_run
    from core.config import (
        DEFAULT_HEAD_BRANCH,
        DEFAULT_REMOTE,
        ROOT_DIRS,
        describe_base_branch_strategy,
    )

    if args.dry_run:
        set_dry_run(True)
    elif args.prod:
        set_dry_run(False)

    # Banner
    print(f"\n[bold green]{figlet_format('Dev Tools', font='slant')}[/]")

    mode_label = "DRY RUN" if args.dry_run else "PRODUCTION"
    base_branch_strategy = describe_base_branch_strategy(DEFAULT_REMOTE)

    while True:
        render_main_menu(
            mode_label=mode_label,
            root_dirs=ROOT_DIRS,
            head_branch=DEFAULT_HEAD_BRANCH,
            base_branch_strategy=base_branch_strategy,
        )
        choice = ask_main_action()
        should_continue = run_selected_action(
            choice,
            root_dirs=ROOT_DIRS,
            head_branch=DEFAULT_HEAD_BRANCH,
            base_branch_strategy=base_branch_strategy,
        )
        if not should_continue:
            break

    print(f"\n[bold cyan]{figlet_format('All Done!', font='slant')}[/]")

if __name__ == "__main__":
    main()
