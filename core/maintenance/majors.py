import json
import os
import re
from datetime import datetime
from pathlib import Path
from typing import Any

from core.maintenance.models import (
    STATUS_FAIL,
    STATUS_PASS,
    STATUS_PENDING,
    STATUS_UNKNOWN,
    AuditReport,
    RenovateUpdateItem,
)
from utils.common import is_dry_run

DOCKER_SERVICE_IMAGES = frozenset({"postgres", "redis", "mysql", "mariadb", "mongo", "nginx"})
SEMVER_LEADING_RE = re.compile(r"^v?(\d+(?:\.\d+){0,2})")


def resolve_pending_majors_export_path(explicit_path: str | Path | None = None) -> Path:
    if explicit_path is not None and str(explicit_path).strip():
        return Path(os.path.expanduser(str(explicit_path).strip()))

    env_override = os.getenv("DEVTOOLS_MAJORS_EXPORT_PATH", "").strip()
    if env_override:
        return Path(os.path.expanduser(env_override))

    sibling_dev_skills = Path(__file__).resolve().parents[3] / "dev-skills"
    if sibling_dev_skills.is_dir():
        return sibling_dev_skills / ".local" / "pending-majors.json"

    return Path.home() / "code" / "bricolage" / "dev-skills" / ".local" / "pending-majors.json"


def canonical_package_name(package: str) -> str:
    cleaned = (package or "").strip()
    if cleaned.startswith("docker.io/library/"):
        return cleaned[len("docker.io/library/") :]
    return cleaned


def normalize_ecosystem(manager: str, package: str = "") -> str:
    mgr = (manager or "").strip().lower()
    canon = canonical_package_name(package).lower()
    if mgr in {"docker-compose", "dockerfile"}:
        return "docker"
    if mgr == "github-actions":
        return "docker" if canon in DOCKER_SERVICE_IMAGES else "github-actions"
    if mgr in {"npm", "nvm", "nodenv"}:
        return "npm"
    if mgr in {"pip_requirements", "pep621", "poetry", "pyenv"}:
        return "python"
    if mgr in {"gradle", "gradle-wrapper"}:
        return "gradle"
    if mgr == "bundler":
        return "ruby"
    if canon in DOCKER_SERVICE_IMAGES:
        return "docker"
    return mgr or "other"


def combine_ci_status(report: AuditReport) -> str:
    ci = report.ci_summary
    active_statuses: list[str] = []
    if ci.jenkins_file:
        active_statuses.append(ci.jenkins_status)
    if ci.github_actions_workflows:
        active_statuses.append(ci.github_actions_status)
    if not active_statuses:
        if ci.github_actions_status != STATUS_UNKNOWN:
            return ci.github_actions_status
        if ci.jenkins_status != STATUS_UNKNOWN:
            return ci.jenkins_status
        return "N/A"
    if STATUS_FAIL in active_statuses:
        return STATUS_FAIL
    if STATUS_PENDING in active_statuses:
        return STATUS_PENDING
    if STATUS_PASS in active_statuses:
        return STATUS_PASS
    return STATUS_UNKNOWN


def collect_repo_major_updates(report: AuditReport) -> list[RenovateUpdateItem]:
    items: list[RenovateUpdateItem] = []
    seen: set[tuple[str, str, str, str]] = set()

    for upd in report.dashboard.detected_updates:
        if upd.update_type != "major":
            continue
        key = (canonical_package_name(upd.package), upd.file, upd.from_version, upd.to_version)
        if key in seen:
            continue
        seen.add(key)
        items.append(upd)

    for pr in report.open_prs:
        if pr.is_onboarding:
            continue
        pr_file = pr.changed_files[0] if pr.changed_files else ""
        for upd in pr.updates:
            if upd.update_type != "major":
                continue
            key = (canonical_package_name(upd.package), upd.file or pr_file, upd.from_version, upd.to_version)
            if key in seen:
                continue
            seen.add(key)
            items.append(
                RenovateUpdateItem(
                    package=upd.package,
                    update_type=upd.update_type,
                    from_version=upd.from_version,
                    to_version=upd.to_version,
                    raw_change=upd.raw_change,
                    manager=upd.manager,
                    file=upd.file or pr_file,
                    replacement=upd.replacement,
                    branch=upd.branch or pr.head_branch,
                )
            )

    return items


def collect_repo_zero_x_minors(report: AuditReport) -> list[RenovateUpdateItem]:
    items: list[RenovateUpdateItem] = []
    seen: set[tuple[str, str, str, str]] = set()

    for upd in report.dashboard.detected_updates:
        if upd.update_type != "minor":
            continue
        if upd.package.startswith("@nlabrazi/"):
            continue
        if not upd.from_version.startswith("0."):
            continue
        key = (canonical_package_name(upd.package), upd.file, upd.from_version, upd.to_version)
        if key in seen:
            continue
        seen.add(key)
        items.append(upd)

    return items


def _strip_variant_for_target(ver: str) -> str:
    match = SEMVER_LEADING_RE.match((ver or "").strip())
    return match.group(1) if match else (ver or "").strip()


def _aggregate_updates_by_package(
    reports: list[AuditReport],
    collector,
) -> list[dict[str, Any]]:
    grouped: dict[tuple[str, str], dict[str, Any]] = {}

    for report in reports:
        for upd in collector(report):
            canon_pkg = canonical_package_name(upd.package)
            ecosystem = normalize_ecosystem(upd.manager, upd.package)
            key = (canon_pkg, ecosystem)
            entry = grouped.get(key)
            if entry is None:
                entry = {
                    "package": canon_pkg,
                    "ecosystem": ecosystem,
                    "managers": [],
                    "from_versions": [],
                    "to_versions": [],
                    "target_version": "",
                    "replacement": "",
                    "repos": [],
                    "occurrences": [],
                }
                grouped[key] = entry

            if upd.manager and upd.manager not in entry["managers"]:
                entry["managers"].append(upd.manager)
            if upd.from_version and upd.from_version not in entry["from_versions"]:
                entry["from_versions"].append(upd.from_version)
            if upd.to_version and upd.to_version not in entry["to_versions"]:
                entry["to_versions"].append(upd.to_version)
            if upd.replacement and not entry["replacement"]:
                entry["replacement"] = upd.replacement
            if report.repo_name not in entry["repos"]:
                entry["repos"].append(report.repo_name)

            occ: dict[str, Any] = {
                "repo": report.repo_name,
                "from": upd.from_version,
                "to": upd.to_version,
            }
            if upd.package != canon_pkg:
                occ["raw_package"] = upd.package
            if upd.manager:
                occ["manager"] = upd.manager
            if upd.file:
                occ["file"] = upd.file
            if upd.branch:
                occ["branch"] = upd.branch
            if upd.replacement:
                occ["replacement"] = upd.replacement
            entry["occurrences"].append(occ)

    results: list[dict[str, Any]] = []
    for entry in grouped.values():
        entry["managers"].sort()
        entry["repos"].sort(key=str.casefold)
        entry["from_versions"].sort()
        entry["to_versions"].sort()
        entry["occurrences"].sort(
            key=lambda o: (o["repo"].casefold(), o.get("file", ""), o["from"], o["to"])
        )
        entry["repos_count"] = len(entry["repos"])
        normalized_targets = sorted({_strip_variant_for_target(v) for v in entry["to_versions"] if v})
        entry["target_version"] = normalized_targets[-1] if normalized_targets else ""
        if not entry["replacement"]:
            entry.pop("replacement")
        results.append(entry)

    results.sort(key=lambda item: (-item["repos_count"], item["ecosystem"], item["package"].casefold()))
    return results


def summarize_fleet_majors(reports: list[AuditReport]) -> list[dict[str, Any]]:
    return _aggregate_updates_by_package(reports, collect_repo_major_updates)


def summarize_fleet_zero_x_minors(reports: list[AuditReport]) -> list[dict[str, Any]]:
    return _aggregate_updates_by_package(reports, collect_repo_zero_x_minors)


def build_pending_majors_snapshot(
    reports: list[AuditReport],
    *,
    skipped_non_renovate: list[str] | None = None,
    failed_repos: list[tuple[str, str]] | None = None,
    now: datetime | None = None,
) -> dict[str, Any]:
    timestamp = (now or datetime.now().astimezone()).isoformat(timespec="seconds")
    skipped = sorted(skipped_non_renovate or [], key=str.casefold)
    failures = [
        {"repo": name, "error": err}
        for name, err in sorted(failed_repos or [], key=lambda pair: pair[0].casefold())
    ]

    major_packages = summarize_fleet_majors(reports)
    zero_x_packages = summarize_fleet_zero_x_minors(reports)

    repos_meta: dict[str, dict[str, Any]] = {}
    deprecations: list[dict[str, Any]] = []
    repos_with_majors = 0

    for report in sorted(reports, key=lambda r: r.repo_name.casefold()):
        repo_majors = collect_repo_major_updates(report)
        if repo_majors:
            repos_with_majors += 1

        meta: dict[str, Any] = {
            "path": report.repo_path,
            "branch": report.git_state.branch,
            "renovate_mode": report.renovate_config.mode,
            "ci_status": combine_ci_status(report),
            "dashboard_issue": report.dashboard.issue_number,
            "dashboard_state": report.dashboard.state,
            "open_prs": len(report.open_prs),
            "pending_approvals": len(report.dashboard.pending_approval_items),
            "pending_status_checks": len(report.dashboard.pending_status_check_items),
            "major_count": len(repo_majors),
        }
        if report.dashboard.updated_at:
            meta["dashboard_updated_at"] = report.dashboard.updated_at
        repos_meta[report.repo_name] = meta

        for dep in report.dashboard.deprecations:
            if isinstance(dep, dict) and dep.get("package"):
                deprecations.append(
                    {
                        "repo": report.repo_name,
                        "datasource": dep.get("datasource", ""),
                        "package": dep.get("package", ""),
                        "replacement_available": bool(dep.get("replacement_available")),
                    }
                )

    deprecations.sort(key=lambda d: (d["repo"].casefold(), d["package"].casefold()))

    total_major_occurrences = sum(len(pkg["occurrences"]) for pkg in major_packages)
    total_zero_x_occurrences = sum(len(pkg["occurrences"]) for pkg in zero_x_packages)

    return {
        "schema_version": 1,
        "generated_at": timestamp,
        "source": "dev-tools",
        "summary": {
            "repos_scanned": len(reports),
            "repos_with_majors": repos_with_majors,
            "repos_skipped_non_renovate": len(skipped),
            "repos_failed": len(failures),
            "total_major_occurrences": total_major_occurrences,
            "unique_major_packages": len(major_packages),
            "total_zero_x_minors": total_zero_x_occurrences,
            "total_deprecations": len(deprecations),
        },
        "skipped_non_renovate": skipped,
        "failed_repos": failures,
        "repos": repos_meta,
        "packages": major_packages,
        "zero_x_minors": zero_x_packages,
        "deprecations": deprecations,
    }


def write_pending_majors_snapshot(
    snapshot: dict[str, Any],
    output_path: str | Path | None = None,
) -> tuple[str, Path]:
    target = resolve_pending_majors_export_path(output_path)
    if is_dry_run():
        return "dry-run", target

    target.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(snapshot, indent=2, ensure_ascii=False) + "\n"
    tmp_path = target.with_suffix(target.suffix + ".tmp")
    tmp_path.write_text(payload, encoding="utf-8")
    try:
        os.chmod(tmp_path, 0o600)
    except OSError:
        pass
    os.replace(tmp_path, target)
    return "saved", target
