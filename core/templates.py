"""Canonical project templates renderer and repository governance auditor."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from rich.console import Console
from rich.prompt import Prompt

from core.config import resolve_templates_dir
from core.repositories import iter_git_repositories
from utils.common import is_dry_run
from utils.console import ask_yes_no, clear_screen, ui_table, wait_for_menu

console = Console()

PLACEHOLDER_RE = re.compile(r"\{\{([A-Z0-9_]+)\}\}")
DEFAULT_GITHUB_OWNER = "nlabrazi"
DEFAULT_COPYRIGHT_HOLDER = "Nabil Labrazi"
DEFAULT_LINKEDIN_URL = "https://www.linkedin.com/in/nabil-labrazi/"

TEMPLATE_FILES = {
    "readme": "README.template.md",
    "changelog": "CHANGELOG.template.md",
    "license_mit": "LICENSE-MIT.template",
    "license_proprietary": "LICENSE-PROPRIETARY.template",
}


@dataclass(frozen=True)
class GovernanceAuditResult:
    repo_name: str
    repo_path: str
    has_readme: bool
    has_changelog: bool
    changelog_kac: bool
    license_kind: str
    package_json_license: str | None
    issues: list[str] = field(default_factory=list)

    @property
    def is_clean(self) -> bool:
        return not self.issues


def load_template(template_key: str, templates_dir: str | Path | None = None) -> str:
    if template_key not in TEMPLATE_FILES:
        raise KeyError(f"Unknown template key: {template_key}")
    base_dir = Path(templates_dir) if templates_dir else Path(resolve_templates_dir())
    template_path = base_dir / TEMPLATE_FILES[template_key]
    if not template_path.is_file():
        raise FileNotFoundError(f"Template not found: {template_path}")
    return template_path.read_text(encoding="utf-8")


def find_unresolved_placeholders(content: str) -> list[str]:
    return sorted(set(PLACEHOLDER_RE.findall(content)))


def render_template(
    template_text: str,
    values: dict[str, str],
    *,
    strict: bool = False,
) -> str:
    def _replace(match: re.Match[str]) -> str:
        key = match.group(1)
        if key in values:
            return str(values[key])
        return match.group(0)

    rendered = PLACEHOLDER_RE.sub(_replace, template_text)
    if strict:
        remaining = find_unresolved_placeholders(rendered)
        if remaining:
            raise ValueError(f"Unresolved template placeholders: {', '.join(remaining)}")
    return rendered


def build_shields(
    *,
    github_owner: str,
    repo_slug: str,
    license_kind: str,
    visibility: str = "public",
    linkedin_url: str = DEFAULT_LINKEDIN_URL,
) -> tuple[str, str]:
    normalized_license = license_kind.lower().strip()
    is_mit = normalized_license == "mit"
    license_label = "MIT" if is_mit else "Proprietary"
    license_color = "green" if is_mit else "red"
    license_badge_alt = "MIT License" if is_mit else "Proprietary License"

    if visibility.lower().strip() == "private":
        shields_block = "\n".join(
            [
                "[![Private Repository][private-shield]][repo-url]",
                f"[![{license_badge_alt}][license-shield]][license-url]",
                "[![LinkedIn][linkedin-shield]][linkedin-url]",
            ]
        )
        shields_links = "\n".join(
            [
                "[private-shield]: https://img.shields.io/badge/visibility-private-64748b?style=for-the-badge",
                f"[repo-url]: https://github.com/{github_owner}/{repo_slug}",
                f"[license-shield]: https://img.shields.io/badge/license-{license_label}-{license_color}?style=for-the-badge",
                "[license-url]: LICENSE",
                "[linkedin-shield]: https://img.shields.io/badge/-LinkedIn-black.svg?style=for-the-badge&logo=linkedin&colorB=555",
                f"[linkedin-url]: {linkedin_url}",
            ]
        )
        return shields_block, shields_links

    shields_block = "\n".join(
        [
            "[![Contributors][contributors-shield]][contributors-url]",
            "[![Forks][forks-shield]][forks-url]",
            "[![Stargazers][stars-shield]][stars-url]",
            "[![Issues][issues-shield]][issues-url]",
            f"[![{license_badge_alt}][license-shield]][license-url]",
            "[![LinkedIn][linkedin-shield]][linkedin-url]",
        ]
    )
    shields_links = "\n".join(
        [
            f"[contributors-shield]: https://img.shields.io/github/contributors/{github_owner}/{repo_slug}.svg?style=for-the-badge",
            f"[contributors-url]: https://github.com/{github_owner}/{repo_slug}/graphs/contributors",
            f"[forks-shield]: https://img.shields.io/github/forks/{github_owner}/{repo_slug}.svg?style=for-the-badge",
            f"[forks-url]: https://github.com/{github_owner}/{repo_slug}/network/members",
            f"[stars-shield]: https://img.shields.io/github/stars/{github_owner}/{repo_slug}.svg?style=for-the-badge",
            f"[stars-url]: https://github.com/{github_owner}/{repo_slug}/stargazers",
            f"[issues-shield]: https://img.shields.io/github/issues/{github_owner}/{repo_slug}.svg?style=for-the-badge",
            f"[issues-url]: https://github.com/{github_owner}/{repo_slug}/issues",
            f"[license-shield]: https://img.shields.io/badge/license-{license_label}-{license_color}?style=for-the-badge",
            "[license-url]: LICENSE",
            "[linkedin-shield]: https://img.shields.io/badge/-LinkedIn-black.svg?style=for-the-badge&logo=linkedin&colorB=555",
            f"[linkedin-url]: {linkedin_url}",
        ]
    )
    return shields_block, shields_links


def build_contributing_section(license_kind: str) -> str:
    if license_kind.lower().strip() == "proprietary":
        return (
            "This is a proprietary repository. External contributions and Pull Requests "
            "are not accepted."
        )
    return "\n".join(
        [
            "Contributions are welcome. Keep changes focused, documented, and backed by tests when applicable.",
            "",
            "1. Fork the repository",
            "2. Create a feature branch (`git checkout -b feat/my-feature`)",
            "3. Commit using [Conventional Commits](https://www.conventionalcommits.org/) (`git commit -m \"feat: add my feature\"`)",
            "4. Push your branch (`git push origin feat/my-feature`)",
            "5. Open a Pull Request",
        ]
    )


def build_license_section(
    license_kind: str,
    *,
    third_party_note: str | None = None,
) -> str:
    if license_kind.lower().strip() == "proprietary":
        base = (
            "This project is proprietary software (**All Rights Reserved**). "
            "See [`LICENSE`](LICENSE) for full terms."
        )
    else:
        base = "Distributed under the **MIT License**. See [`LICENSE`](LICENSE) for full terms."

    if third_party_note:
        return f"{base}\n\n> **Third-Party Assets & Components:** {third_party_note}"
    return base


def render_license(
    *,
    project_name: str,
    license_kind: str,
    year: int | None = None,
    copyright_holder: str = DEFAULT_COPYRIGHT_HOLDER,
    templates_dir: str | Path | None = None,
) -> str:
    key = "license_mit" if license_kind.lower().strip() == "mit" else "license_proprietary"
    template = load_template(key, templates_dir=templates_dir)
    return render_template(
        template,
        {
            "PROJECT_NAME": project_name,
            "YEAR": str(year or datetime.now().year),
            "COPYRIGHT_HOLDER": copyright_holder,
        },
        strict=True,
    )


def render_changelog_starter(
    *,
    project_name: str,
    templates_dir: str | Path | None = None,
) -> str:
    template = load_template("changelog", templates_dir=templates_dir)
    return render_template(template, {"PROJECT_NAME": project_name}, strict=True)


def render_readme(
    *,
    project_name: str,
    repo_slug: str,
    short_description: str,
    license_kind: str = "mit",
    visibility: str = "public",
    github_owner: str = DEFAULT_GITHUB_OWNER,
    project_url: str | None = None,
    screenshot_path: str = "public/screenshot.png",
    screenshot_alt: str | None = None,
    highlights: str = "- Core functionality overview.",
    planned_features: str = "- Upcoming improvements.",
    built_with_badges: str = "* [![TypeScript][TypeScript.io]][TypeScript-url]",
    built_with_links: str = "[TypeScript.io]: https://img.shields.io/badge/TypeScript-3178C6?style=for-the-badge&logo=typescript&logoColor=white\n[TypeScript-url]: https://www.typescriptlang.org/",
    prerequisites: str = "- Git",
    install_commands: str | None = None,
    configuration_section: str = "No additional configuration required.",
    usage_commands: str = "# Run the project",
    test_commands: str = "# Run the test suite",
    third_party_note: str | None = None,
    templates_dir: str | Path | None = None,
) -> str:
    template = load_template("readme", templates_dir=templates_dir)
    shields_block, shields_links = build_shields(
        github_owner=github_owner,
        repo_slug=repo_slug,
        license_kind=license_kind,
        visibility=visibility,
    )
    resolved_url = project_url or f"https://github.com/{github_owner}/{repo_slug}"
    resolved_install = (
        install_commands
        or f"git clone https://github.com/{github_owner}/{repo_slug}.git\ncd {repo_slug}"
    )
    values = {
        "SHIELDS_BLOCK": shields_block,
        "SHIELDS_LINKS": shields_links,
        "PROJECT_NAME": project_name,
        "REPO_SLUG": repo_slug,
        "GITHUB_OWNER": github_owner,
        "PROJECT_URL": resolved_url,
        "SCREENSHOT_PATH": screenshot_path,
        "SCREENSHOT_ALT": screenshot_alt or f"{project_name} Screenshot",
        "SHORT_DESCRIPTION": short_description,
        "HIGHLIGHTS": highlights,
        "PLANNED_FEATURES": planned_features,
        "BUILT_WITH_BADGES": built_with_badges,
        "BUILT_WITH_LINKS": built_with_links.strip(),
        "PREREQUISITES": prerequisites,
        "INSTALL_COMMANDS": resolved_install,
        "CONFIGURATION_SECTION": configuration_section,
        "USAGE_COMMANDS": usage_commands,
        "TEST_COMMANDS": test_commands,
        "CONTRIBUTING_SECTION": build_contributing_section(license_kind),
        "LICENSE_SECTION": build_license_section(license_kind, third_party_note=third_party_note),
    }
    return render_template(template, values, strict=True).rstrip() + "\n"


def detect_license_kind(repo_path: str | Path) -> str:
    license_path = Path(repo_path) / "LICENSE"
    if not license_path.is_file():
        return "missing"
    content = license_path.read_text(encoding="utf-8", errors="replace").strip()
    if not content:
        return "empty"
    lowered = content.lower()
    if "mit license" in lowered:
        return "mit"
    if "proprietary" in lowered or "all rights reserved" in lowered:
        return "proprietary"
    return "other"


def audit_repo_governance(repo_path: str | Path) -> GovernanceAuditResult:
    path = Path(repo_path)
    repo_name = path.name
    issues: list[str] = []

    readme_path = path / "README.md"
    has_readme = readme_path.is_file() and readme_path.stat().st_size > 0
    if not has_readme:
        issues.append("Missing README.md")
    else:
        readme_text = readme_path.read_text(encoding="utf-8", errors="replace")
        if "LICENSE.txt" in readme_text:
            issues.append("README references broken LICENSE.txt")

    changelog_path = path / "CHANGELOG.md"
    has_changelog = changelog_path.is_file() and changelog_path.stat().st_size > 0
    changelog_kac = False
    if not has_changelog:
        issues.append("Missing CHANGELOG.md")
    else:
        ch_text = changelog_path.read_text(encoding="utf-8", errors="replace")
        changelog_kac = ch_text.lstrip().startswith("# Changelog") and "Keep a Changelog" in ch_text
        if not changelog_kac:
            issues.append("CHANGELOG.md is not in Keep a Changelog format")

    license_kind = detect_license_kind(path)
    if license_kind in {"missing", "empty"}:
        issues.append(f"LICENSE is {license_kind}")

    pkg_license: str | None = None
    pkg_path = path / "package.json"
    if pkg_path.is_file():
        try:
            pkg_data = json.loads(pkg_path.read_text(encoding="utf-8"))
            raw_lic = pkg_data.get("license")
            pkg_license = str(raw_lic) if raw_lic is not None else None
        except (OSError, json.JSONDecodeError):
            issues.append("Invalid package.json")

        expected_pkg_license = (
            "MIT" if license_kind == "mit" else ("UNLICENSED" if license_kind == "proprietary" else None)
        )
        if expected_pkg_license and pkg_license != expected_pkg_license:
            issues.append(
                f"package.json license ({pkg_license or 'missing'}) != {expected_pkg_license}"
            )

    return GovernanceAuditResult(
        repo_name=repo_name,
        repo_path=str(path),
        has_readme=has_readme,
        has_changelog=has_changelog,
        changelog_kac=changelog_kac,
        license_kind=license_kind,
        package_json_license=pkg_license,
        issues=issues,
    )


def write_rendered_file(target_path: Path, content: str) -> str:
    if target_path.exists() and target_path.read_text(encoding="utf-8", errors="replace") == content:
        return "noop"
    if is_dry_run():
        return "dry-run"
    target_path.write_text(content, encoding="utf-8")
    return "written"


def run_templates_workflow(root_dirs: list[str]) -> None:
    """Interactive CLI workflow to audit governance files and scaffold from dev-platform templates."""
    templates_dir = resolve_templates_dir()
    repos: list[tuple[str, str]] = []
    for root_dir in root_dirs:
        repos.extend(iter_git_repositories(root_dir))

    if not repos:
        console.print("[yellow]⚠️ No repositories found.[/]")
        wait_for_menu(console)
        return

    action = Prompt.ask(
        "\nAction ([1] Audit all repos, [2] Scaffold LICENSE/CHANGELOG/README for one repo, [q] Back)",
        choices=["1", "2", "q"],
        default="1",
    )
    if action == "q":
        return

    clear_screen(console)
    if action == "1":
        table = ui_table(title="Repository Governance Audit")
        table.add_column("Repository", style="bold", no_wrap=True)
        table.add_column("README", justify="center")
        table.add_column("CHANGELOG", justify="center")
        table.add_column("LICENSE", justify="center")
        table.add_column("pkg.license", justify="center")
        table.add_column("Issues", style="yellow")

        for _, repo_path in repos:
            res = audit_repo_governance(repo_path)
            table.add_row(
                res.repo_name,
                "✅" if res.has_readme else "❌",
                "✅" if res.changelog_kac else ("⚠️" if res.has_changelog else "❌"),
                res.license_kind,
                res.package_json_license or "-",
                "; ".join(res.issues) if res.issues else "[green]OK[/]",
            )
        console.print(table)
        wait_for_menu(console)
        return

    console.print(f"Template directory: {templates_dir}", style="dim", markup=False)
    for idx, (name, path) in enumerate(repos, start=1):
        console.print(f"  [{idx}] {name} [dim]({path})[/]")
    choice = Prompt.ask("Select repository number (or q)", default="q").strip()
    if choice.lower() == "q" or not choice.isdigit():
        return
    idx = int(choice) - 1
    if not (0 <= idx < len(repos)):
        console.print("[yellow]Invalid selection.[/]")
        wait_for_menu(console)
        return

    repo_name, repo_path = repos[idx]
    project_name = Prompt.ask("Project display name", default=repo_name)
    license_kind = Prompt.ask("License", choices=["mit", "proprietary"], default="mit")
    visibility = Prompt.ask("GitHub visibility", choices=["public", "private"], default="public")

    target_dir = Path(repo_path)
    if ask_yes_no("Generate/update LICENSE from template?", default="y"):
        rendered = render_license(
            project_name=project_name,
            license_kind=license_kind,
            templates_dir=templates_dir,
        )
        status = write_rendered_file(target_dir / "LICENSE", rendered)
        console.print(f"  LICENSE: [bold]{status}[/]")

    if ask_yes_no("Generate starter CHANGELOG.md if missing?", default="y"):
        ch_path = target_dir / "CHANGELOG.md"
        if ch_path.exists():
            console.print("  CHANGELOG.md already exists (use Changelog workflow to update/backfill).")
        else:
            rendered = render_changelog_starter(project_name=project_name, templates_dir=templates_dir)
            status = write_rendered_file(ch_path, rendered)
            console.print(f"  CHANGELOG.md: [bold]{status}[/]")

    if ask_yes_no("Generate starter README.md from template?", default="n"):
        desc = Prompt.ask("Short description", default=f"{project_name} project.")
        rendered = render_readme(
            project_name=project_name,
            repo_slug=repo_name,
            short_description=desc,
            license_kind=license_kind,
            visibility=visibility,
            templates_dir=templates_dir,
        )
        status = write_rendered_file(target_dir / "README.md", rendered)
        console.print(f"  README.md: [bold]{status}[/]")

    wait_for_menu(console)
