import os

from utils.common import describe_command_failure, env_int, is_dry_run
from utils.console import ask_yes_no, console, print_status, reveal_text
from utils.git import git_command, git_output
from core.config import DEFAULT_HEAD_BRANCH, DEFAULT_REMOTE, ROOT_DIRS
from core.commit_message import generate_commit_message
from core.repositories import iter_git_repositories

DEFAULT_COMMIT_DIFF_MAX_CHARS = 4500


def get_commit_diff_max_chars() -> int:
    return env_int("OLLAMA_MAX_DIFF_CHARS", DEFAULT_COMMIT_DIFF_MAX_CHARS, minimum=800)


def _git_output_or_report(
    path: str,
    args: list[str],
    *,
    context: str,
    max_output_chars: int | None = None,
) -> str | None:
    result = git_command(
        path,
        args,
        silent=True,
        max_output_chars=max_output_chars,
    )
    if result.returncode != 0:
        print_status(f"{context} failed:\n{describe_command_failure(result)}", "danger")
        return None
    return (result.stdout or "").rstrip("\n")


def git_status_porcelain(path: str) -> list[str] | None:
    """
    Returns lines like:
      ' M file.txt' (unstaged)
      'M  file.txt' (staged)
      '?? file.txt' (untracked)
    """
    out = _git_output_or_report(path, ["status", "--porcelain"], context="git status --porcelain")
    if out is None:
        return None
    lines = [l.rstrip("\n") for l in out.splitlines() if l.strip()]
    return lines


def get_current_branch(path: str) -> str:
    return git_output(path, ["branch", "--show-current"])


def resolve_auto_commit_target(path: str) -> tuple[str, str] | None:
    target_branch = (DEFAULT_HEAD_BRANCH or "").strip()
    target_remote = (DEFAULT_REMOTE or "").strip()

    if not target_branch:
        print_status("Auto-commit target branch is empty. Check DEVTOOLS_HEAD_BRANCH.", "danger")
        return None
    if not target_remote:
        print_status("Auto-commit remote is empty. Check DEVTOOLS_REMOTE.", "danger")
        return None

    current_branch = get_current_branch(path)
    if not current_branch:
        print_status("Could not resolve the current branch. Auto-commit skipped.", "danger")
        return None
    if current_branch != target_branch:
        print_status(
            f"Auto-commit expects branch '{target_branch}', current branch is '{current_branch}'. "
            "Repo skipped to avoid committing on one branch and pushing another.",
            "warning",
        )
        return None

    remote_check = git_command(path, ["remote", "get-url", target_remote], silent=True)
    if remote_check.returncode != 0:
        print_status(f"Remote '{target_remote}' is not configured for this repo. Auto-commit skipped.", "danger")
        return None

    return target_remote, target_branch


def has_staged_changes(status_lines: list[str]) -> bool:
    # XY format. If X != ' ' then staged changes exist.
    for line in status_lines:
        if line.startswith("??"):
            continue
        if len(line) >= 2 and line[0] != " ":
            return True
    return False


def has_unstaged_changes(status_lines: list[str]) -> bool:
    # If Y != ' ' then unstaged changes exist (including untracked handled below)
    for line in status_lines:
        if line.startswith("??"):
            return True
        if len(line) >= 2 and line[1] != " ":
            return True
    return False


def get_diff_content_cached(path: str) -> str | None:
    return _git_output_or_report(
        path,
        ["diff", "--cached", "--no-ext-diff"],
        context="git diff --cached",
        max_output_chars=get_commit_diff_max_chars(),
    )


def get_diff_content_worktree(path: str) -> str | None:
    return _git_output_or_report(
        path,
        ["diff", "--no-ext-diff"],
        context="git diff",
        max_output_chars=get_commit_diff_max_chars(),
    )


def get_modified_files_names_cached(path: str) -> list[str] | None:
    out = _git_output_or_report(path, ["diff", "--cached", "--name-only"], context="git diff --cached --name-only")
    if out is None:
        return None
    return out.splitlines() if out else []


def get_modified_files_names_worktree(path: str) -> list[str] | None:
    out = _git_output_or_report(path, ["diff", "--name-only"], context="git diff --name-only")
    if out is None:
        return None
    return out.splitlines() if out else []


def commit_with_message(repo_path: str, full_message: str) -> str:
    """
    Commits with header + body without losing formatting.
    We do: git commit -m <header> -m <body>
    """
    lines = [l.rstrip() for l in full_message.splitlines()]
    header = lines[0].strip() if lines else ""
    body = "\n".join(lines[1:]).strip()

    if not header:
        print_status("Empty commit header, abort.", "danger")
        return "failed"

    if is_dry_run():
        print_status("Dry-run: would create the commit shown above.")
        return "dry-run"

    cmd = ["git", "commit", "-m", header]
    if body:
        cmd += ["-m", body]

    res = git_command(repo_path, cmd[1:])
    if res.returncode != 0:
        print_status(f"git commit failed:\n{describe_command_failure(res)}", "danger")
        return "failed"
    return "committed"


def push_head_to_branch(repo_path: str, remote: str, branch: str) -> str:
    if is_dry_run():
        print_status(f"Dry-run: would push HEAD to {remote}/{branch}.")
        return "dry-run"

    refspec = f"HEAD:refs/heads/{branch}"
    res = git_command(repo_path, ["push", remote, refspec])
    if res.returncode != 0:
        print_status(f"git push failed:\n{describe_command_failure(res)}", "danger")
        return "failed"
    return "pushed"


def auto_commit_repository(repo_path: str, repo_name: str | None = None) -> dict[str, int]:
    repo = repo_name or os.path.basename(os.path.normpath(repo_path))
    results = {"committed": 0, "pushed": 0}
    use_worktree_diff = False

    # 1) Status first (key fix)
    status_lines = git_status_porcelain(repo_path)
    if status_lines is None:
        return results

    if not status_lines:
        print_status(f"{repo}: Clean working tree")
        return results

    staged = has_staged_changes(status_lines)
    unstaged = has_unstaged_changes(status_lines)

    target = resolve_auto_commit_target(repo_path)
    if not target:
        return results
    target_remote, target_branch = target
    print_status(f"{repo} → {target_remote}/{target_branch}")

    if unstaged and not staged:
        print_status("Changes detected, but nothing is staged.", "warning")

        choice = ask_yes_no("➕ Stage ALL changes (git add -A) ?", default="n")
        if choice:
            if is_dry_run():
                print_status("Dry-run: would stage all changes with git add -A.")
                use_worktree_diff = True
            else:
                add_result = git_command(repo_path, ["add", "-A"])
                if add_result.returncode != 0:
                    print_status(f"git add failed:\n{describe_command_failure(add_result)}", "danger")
                    return results
            staged = True
        else:
            print_status("Nothing staged.", "muted")
            return results

    if not staged:
        print_status("No staged changes.", "muted")
        return results

    # 2) Now we can read cached diff
    diff_content = get_diff_content_worktree(repo_path) if use_worktree_diff else get_diff_content_cached(repo_path)
    if diff_content is None:
        return results
    if not diff_content:
        print_status(f"{repo}: No staged diff to commit")
        return results

    files = (
        get_modified_files_names_worktree(repo_path)
        if use_worktree_diff
        else get_modified_files_names_cached(repo_path)
    )
    if files is None:
        return results

    # 3) Generate message (LLM first, heuristic fallback second)
    commit_message = generate_commit_message(repo, files, diff_content)

    # 4) Preview
    console.print("\n[bold cyan]Commit preview[/]")
    reveal_text(commit_message, console)

    user_input = ask_yes_no("✍️ Do you want to commit this change?", default="n")
    if not user_input:
        print_status("Commit cancelled.", "muted")
        return results

    with console.status("[bold cyan]Committing changes...[/]", spinner="dots"):
        commit_status = commit_with_message(repo_path, commit_message)
        if commit_status == "failed":
            return results
        if commit_status == "committed":
            results["committed"] += 1

    if commit_status == "committed":
        print_status("Commit created.", "success")

    push_input = ask_yes_no(
        f"📤 Do you want to push current HEAD to {target_remote}/{target_branch} ?",
        default="n",
    )
    if push_input:
        with console.status("[bold cyan]Pushing...[/]", spinner="dots"):
            push_status = push_head_to_branch(repo_path, target_remote, target_branch)
            if push_status == "pushed":
                results["pushed"] += 1
                print_status(f"Pushed HEAD to {target_remote}/{target_branch}", "success")
    else:
        print_status("Push cancelled.", "muted")

    return results


def auto_commit_all_repos(root_dirs: list[str], *, selected_repo_path: str | None = None) -> dict[str, int]:
    if selected_repo_path is not None:
        return auto_commit_repository(selected_repo_path)

    print_status(f"Scanning repos in: {', '.join(root_dirs)}")
    results = {"committed": 0, "pushed": 0}

    for root_dir in root_dirs:
        print_status(f"Scanning root directory: {root_dir}")
        found_repos = False

        if not os.path.isdir(root_dir):
            print_status(f"Root directory not found: {root_dir}", "warning")
            continue

        for repo, repo_path in iter_git_repositories(root_dir):
            found_repos = True
            repo_results = auto_commit_repository(repo_path, repo)
            results["committed"] += repo_results["committed"]
            results["pushed"] += repo_results["pushed"]

        if not found_repos:
            print_status(f"No repositories found in {root_dir}", "warning")

    return results


if __name__ == "__main__":
    auto_commit_all_repos(ROOT_DIRS)
