import os
import re
from collections import defaultdict
from datetime import datetime
from pathlib import Path

from rich import print
from rich.console import Console
from rich.panel import Panel

from core.config import CHANGELOG_FILENAME, DEFAULT_REMOTE, ROOT_DIRS
from core.conventional_commits import parse_conventional_commit
from core.repositories import iter_git_repositories
from core.versioning import compute_next_version_from_messages, get_last_semver_tag, parse_semver
from utils.common import is_dry_run
from utils.console import ask_yes_no
from utils.git import git_command_checked, git_output

console = Console()
CHANGELOG_TITLE = "# Changelog"
CHANGELOG_INTRO = (
    "All notable changes to this project will be documented in this file.\n\n"
    "The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),\n"
    "and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html)."
)
LEGACY_CHANGELOG_TITLES = ("# 📅 CHANGELOG", "# Change Log")
CHANGELOG_SECTION_RE = re.compile(
    r"^## \[(?P<label>[^\]]+)\](?: - (?P<date>\d{4}-\d{2}-\d{2}))?\s*$",
    re.MULTILINE,
)

KEEP_A_CHANGELOG_SECTIONS = (
    "Added",
    "Changed",
    "Deprecated",
    "Removed",
    "Fixed",
    "Security",
)

TYPE_TO_KAC_SECTION = {
    "feat": "Added",
    "fix": "Fixed",
    "perf": "Changed",
    "refactor": "Changed",
    "style": "Changed",
    "docs": "Changed",
    "test": "Changed",
    "chore": "Changed",
    "ci": "Changed",
    "build": "Changed",
}

EXCLUDED_KEYWORDS = [
    "changelog",
    "readme",
    "merge",
    "auto commit",
    "autocommit",
    "bump",
    "version",
    "initial commit",
]


def get_current_branch(path: str) -> str:
    return git_output(path, ["branch", "--show-current"])


def get_staged_files(path: str) -> list[str]:
    output = git_output(path, ["diff", "--cached", "--name-only"])
    return [line.strip() for line in output.splitlines() if line.strip()]


def get_last_tag(path: str) -> str | None:
    return get_last_semver_tag(path)


def get_semver_tags(path: str) -> list[str]:
    """Return SemVer tags (vX.Y.Z) sorted in ascending version order."""
    output = git_output(path, ["tag", "--list", "v*.*.*", "--sort=v:refname"])
    return [tag.strip() for tag in output.splitlines() if parse_semver(tag.strip())]


def get_tag_date(path: str, tag: str) -> str:
    date_str = git_output(path, ["log", "-1", "--format=%cs", tag]).strip()
    return date_str or datetime.now().strftime("%Y-%m-%d")


def read_changelog(repo_path: str) -> str:
    changelog_path = Path(repo_path) / CHANGELOG_FILENAME
    if not changelog_path.exists():
        return ""
    return changelog_path.read_text(encoding="utf-8")


def write_changelog(repo_path: str, content: str) -> None:
    changelog_path = Path(repo_path) / CHANGELOG_FILENAME
    changelog_path.write_text(content, encoding="utf-8")


def get_changelog_file_status(path: str) -> list[str]:
    output = git_output(path, ["status", "--porcelain", "--", CHANGELOG_FILENAME])
    return [line.rstrip() for line in output.splitlines() if line.strip()]


def changelog_has_any_changes(path: str) -> bool:
    return bool(get_changelog_file_status(path))


def unstage_changelog(path: str) -> None:
    git_command_checked(
        path,
        ["restore", "--staged", "--", CHANGELOG_FILENAME],
        context=f"unstage {CHANGELOG_FILENAME}",
    )


def get_commits_in_range(path: str, range_spec: str) -> list[str]:
    log_output = git_output(path, ["log", range_spec, "--pretty=format:%s", "--no-merges"])
    commits = log_output.splitlines()
    return [
        commit
        for commit in commits
        if commit and not any(keyword in commit.lower() for keyword in EXCLUDED_KEYWORDS)
    ]


def get_commits_since_tag(path: str, last_tag: str | None = None) -> list[str]:
    range_spec = f"{last_tag}..HEAD" if last_tag else "HEAD"
    return get_commits_in_range(path, range_spec)


def classify_commits(commits: list[str]) -> tuple[dict[str, list[str]], list[str]]:
    categorized: defaultdict[str, list[str]] = defaultdict(list)
    uncategorized: list[str] = []

    for commit in commits:
        parsed = parse_conventional_commit(commit)
        if not parsed:
            uncategorized.append(commit)
            continue
        categorized[parsed.normalized_type].append(parsed.subject)

    return categorized, uncategorized


def _normalize_label(label: str) -> str:
    cleaned = label.strip()
    if cleaned.lower() == "unreleased":
        return "unreleased"
    return cleaned.lstrip("v")


def has_changelog_section(content: str, version_label: str) -> bool:
    target = _normalize_label(version_label)
    return any(
        _normalize_label(match.group("label")) == target
        for match in CHANGELOG_SECTION_RE.finditer(content or "")
    )


def split_changelog_sections(content: str) -> tuple[str, list[tuple[str, str]]]:
    normalized = (content or "").replace("\r\n", "\n")
    matches = list(CHANGELOG_SECTION_RE.finditer(normalized))
    if not matches:
        return normalized, []

    prefix = normalized[: matches[0].start()]
    sections: list[tuple[str, str]] = []
    for index, match in enumerate(matches):
        start = match.start()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(normalized)
        label = match.group("label").strip()
        section_text = normalized[start:end].strip()
        sections.append((label, section_text))

    return prefix, sections


def _normalize_prefix(prefix: str) -> str:
    prefix_block = (prefix or "").strip()
    for legacy_title in LEGACY_CHANGELOG_TITLES:
        if prefix_block == legacy_title:
            prefix_block = ""
        elif prefix_block.startswith(f"{legacy_title}\n"):
            prefix_block = prefix_block[len(legacy_title) :].strip()

    if not prefix_block:
        return f"{CHANGELOG_TITLE}\n\n{CHANGELOG_INTRO}"

    if prefix_block.startswith(CHANGELOG_TITLE):
        return prefix_block

    return f"{CHANGELOG_TITLE}\n\n{prefix_block}"


def compose_changelog(prefix: str, sections: list[tuple[str, str]]) -> str:
    parts = [_normalize_prefix(prefix)]
    for _, section_text in sections:
        cleaned = section_text.strip()
        if cleaned:
            parts.append(cleaned)

    return "\n\n".join(parts).rstrip() + "\n"


def upsert_changelog_section(existing_content: str, section_content: str, version_label: str) -> str:
    prefix, sections = split_changelog_sections(existing_content)
    target = _normalize_label(version_label)
    remaining_sections = [
        (label, text) for label, text in sections if _normalize_label(label) != target
    ]

    insert_index = 0
    if target != "unreleased":
        for index, (label, _) in enumerate(remaining_sections):
            if _normalize_label(label) == "unreleased":
                insert_index = index + 1
                break

    remaining_sections.insert(insert_index, (version_label, section_content.strip()))
    return compose_changelog(prefix, remaining_sections)


def resolve_changelog_version_label(repo_path: str, commits: list[str], existing_content: str) -> str:
    if has_changelog_section(existing_content, "Unreleased"):
        return "Unreleased"

    last_tag = get_last_tag(repo_path)
    if not last_tag:
        return "Unreleased"

    return compute_next_version_from_messages(repo_path, commits, default_first="v0.1.0")


def _route_subject_to_kac_section(commit_type: str | None, subject: str) -> str:
    lowered = subject.lower()
    if commit_type == "fix" and any(
        token in lowered for token in ("cve", "xss", "csrf", "vuln", "security", "sanitize", "secret")
    ):
        return "Security"
    if commit_type is None and lowered.startswith(("remove ", "delete ", "drop ")):
        return "Removed"
    if commit_type is None:
        return "Changed"
    return TYPE_TO_KAC_SECTION.get(commit_type, "Changed")


def _format_entry(message: str) -> str:
    cleaned = message.strip()
    if not cleaned:
        return ""
    if cleaned[0].islower():
        cleaned = cleaned[0].upper() + cleaned[1:]
    return cleaned


def generate_changelog(
    commits: list[str],
    version_label: str,
    release_date: str | None = None,
) -> str:
    categorized, uncategorized = classify_commits(commits)
    if _normalize_label(version_label) == "unreleased":
        header = "## [Unreleased]"
    else:
        date_str = release_date or datetime.now().strftime("%Y-%m-%d")
        header = f"## [{version_label}] - {date_str}"

    grouped: dict[str, list[str]] = {section: [] for section in KEEP_A_CHANGELOG_SECTIONS}
    seen_per_section: dict[str, set[str]] = {section: set() for section in KEEP_A_CHANGELOG_SECTIONS}

    def add_entry(section: str, raw_msg: str) -> None:
        formatted = _format_entry(raw_msg)
        if not formatted:
            return
        dedupe_key = formatted.lower()
        if dedupe_key not in seen_per_section[section]:
            seen_per_section[section].add(dedupe_key)
            grouped[section].append(formatted)

    for commit_type, messages in categorized.items():
        for msg in messages:
            section = _route_subject_to_kac_section(commit_type, msg)
            add_entry(section, msg)

    for msg in uncategorized:
        section = _route_subject_to_kac_section(None, msg)
        add_entry(section, msg)

    block = [header, ""]
    for section in KEEP_A_CHANGELOG_SECTIONS:
        entries = grouped[section]
        if not entries:
            continue
        block.append(f"### {section}")
        block.append("")
        for entry in entries:
            block.append(f"- {entry}")
        block.append("")

    return "\n".join(block).rstrip() + "\n"


def build_backfilled_changelog(repo_path: str, existing_content: str = "") -> str:
    """Backfill missing SemVer tag sections while preserving existing changelog entries."""
    content = existing_content
    tags = get_semver_tags(repo_path)

    previous_tag: str | None = None
    for tag in tags:
        range_spec = f"{previous_tag}..{tag}" if previous_tag else tag
        previous_tag = tag
        if has_changelog_section(content, tag):
            continue
        commits = get_commits_in_range(repo_path, range_spec)
        if not commits:
            continue
        tag_date = get_tag_date(repo_path, tag)
        section = generate_changelog(commits, tag, release_date=tag_date)
        content = upsert_changelog_section(content, section, tag)

    if not has_changelog_section(content, "Unreleased"):
        unreleased_commits = get_commits_since_tag(repo_path, tags[-1] if tags else None)
        if unreleased_commits:
            unreleased_section = generate_changelog(unreleased_commits, "Unreleased")
        else:
            unreleased_section = "## [Unreleased]\n"
        content = upsert_changelog_section(content, unreleased_section, "Unreleased")

    return content


def backfill_changelog_from_tags(repo_path: str) -> str:
    existing_content = read_changelog(repo_path)
    updated_content = build_backfilled_changelog(repo_path, existing_content)
    if updated_content == existing_content:
        return "noop"
    if is_dry_run():
        return "dry-run"
    write_changelog(repo_path, updated_content)
    return "updated"


def update_changelog(repo_path: str, changelog_content: str, version_label: str) -> str:
    existing_content = read_changelog(repo_path)
    updated_content = upsert_changelog_section(existing_content, changelog_content, version_label)
    if updated_content == existing_content:
        return "noop"
    if is_dry_run():
        return "dry-run"

    write_changelog(repo_path, updated_content)
    return "updated"


def commit_and_push_changelog(repo_path: str) -> bool:
    branch = get_current_branch(repo_path)
    if not branch:
        print("❌ Could not resolve the current branch. Changelog push skipped.")
        return False

    if is_dry_run():
        print(
            f"🧪 Dry-run: would stage, commit and push {CHANGELOG_FILENAME} "
            f"to {DEFAULT_REMOTE}/{branch}."
        )
        return False

    staged_files = set(get_staged_files(repo_path))
    extras = staged_files - {CHANGELOG_FILENAME}
    if extras:
        extras_list = ", ".join(sorted(extras))
        print(
            f"⚠️ Other staged files detected ({extras_list}). "
            "Commit aborted to avoid bundling unrelated changes."
        )
        return False

    changelog_already_staged = CHANGELOG_FILENAME in staged_files
    if not changelog_already_staged and not changelog_has_any_changes(repo_path):
        print("⚪ No changelog changes to commit.")
        return False

    with console.status("[bold green]Committing and pushing changelog...", spinner="dots"):
        staged_by_us = False
        committed = False
        try:
            if not changelog_already_staged:
                git_command_checked(
                    repo_path,
                    ["add", "--", CHANGELOG_FILENAME],
                    context=f"stage {CHANGELOG_FILENAME}",
                )
                staged_by_us = True

            staged_after = set(get_staged_files(repo_path))
            if staged_after != {CHANGELOG_FILENAME}:
                extras_after = ", ".join(sorted(staged_after - {CHANGELOG_FILENAME}))
                if staged_by_us:
                    unstage_changelog(repo_path)
                if staged_after:
                    print(
                        f"⚠️ Other staged files detected ({extras_after}). "
                        "Commit aborted to avoid bundling unrelated changes."
                    )
                else:
                    print("⚪ No changelog changes staged.")
                return False

            message = f"docs: update changelog ({datetime.now().strftime('%Y-%m-%d %H:%M')})"
            git_command_checked(
                repo_path,
                ["commit", "-m", message],
                context="commit changelog",
            )
            committed = True
            git_command_checked(
                repo_path,
                ["push", DEFAULT_REMOTE, branch],
                context=f"push changelog to {DEFAULT_REMOTE}/{branch}",
            )
        except Exception as exc:
            if staged_by_us and not committed:
                try:
                    unstage_changelog(repo_path)
                except Exception:
                    pass
            print(f"❌ {exc}")
            return False

    print("[green]✅ Changelog committed and pushed.[/green]")
    return True


def update_all_repos_interactive(root_dirs: list[str]) -> None:
    print("\n🔄 Scanning repos for changelog updates\n")

    for root_dir in root_dirs:
        print(f"\n📂 Scanning root directory: {root_dir}\n")
        if not os.path.isdir(root_dir):
            print(f"⚠️ Root directory not found: {root_dir}")
            continue

        found_repos = False
        for repo, repo_path in iter_git_repositories(root_dir):
            found_repos = True

            last_tag = get_last_tag(repo_path)
            existing_changelog = read_changelog(repo_path)
            commits = get_commits_since_tag(repo_path, last_tag)
            if not commits:
                if not existing_changelog.strip() and last_tag:
                    if ask_yes_no(
                        f"📚 {repo}: CHANGELOG.md is missing while tags exist (latest {last_tag}). Backfill from tags?",
                        default="n",
                    ):
                        status = backfill_changelog_from_tags(repo_path)
                        print(f"ℹ️ {repo}: backfill status = {status}")
                        continue
                print(f"⚪ {repo}: No new commits to update changelog")
                continue

            version_label = resolve_changelog_version_label(repo_path, commits, existing_changelog)
            changelog_preview = generate_changelog(commits, version_label)

            repo_panel = Panel.fit(
                changelog_preview,
                title=f"[bold green]{repo}[/]",
                subtitle=(
                    f"[bold blue]Last Release: {last_tag if last_tag else 'None'}"
                    f" | Target: {version_label}[/]"
                ),
                border_style="cyan",
            )
            console.print(repo_panel)

            if not ask_yes_no("✍️ Write changelog ?", default="n"):
                print("⏹️ Skipped changelog.")
                continue

            update_status = update_changelog(repo_path, changelog_preview, version_label)
            if update_status == "updated":
                print(f"✅ Changelog updated for {repo}")
            elif update_status == "dry-run":
                print(f"🧪 Dry-run: would update {CHANGELOG_FILENAME} for {repo}")
            elif update_status == "noop":
                print(f"⚪ {repo}: {CHANGELOG_FILENAME} already up to date")
            else:
                print(f"❌ Failed to update {CHANGELOG_FILENAME} for {repo}")

            if ask_yes_no("📤 Do you want to commit and push the changelog ?", default="n"):
                commit_and_push_changelog(repo_path)

        if not found_repos:
            print(f"⚠️ No repositories found in {root_dir}")


if __name__ == "__main__":
    update_all_repos_interactive(ROOT_DIRS)
