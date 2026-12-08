import json
from pathlib import Path

from rich.console import Console

from core.maintenance.models import (
    DRIFT_ACCEPTED,
    DRIFT_ALIGNED,
    DRIFT_PROBLEMATIC,
    RENOVATE_MODE_AUTO,
    RENOVATE_MODE_MANUAL,
    RISK_BLOCKED,
    RISK_BREAKING,
    RISK_LOW,
    RISK_REVIEW,
    STATUS_FAIL,
    STATUS_PASS,
    STATUS_PENDING,
    AuditReport,
    DeploymentChecklist,
    MaintenanceSessionJournal,
    MigrationApplicationResult,
    MigrationPlan,
    PostDeployVerificationReport,
    ProductionEnvironmentInfo,
    ProposedFileChange,
    RenovateConfigInfo,
    RenovatePRInfo,
    UpdateRiskAssessment,
    ValidationReport,
)
from core.maintenance.analyzer import parse_dashboard_pending_update
from core.maintenance.journal import get_resume_recommendation
from core.maintenance.majors import (
    collect_repo_major_updates,
    combine_ci_status,
    summarize_fleet_majors,
)
from utils.common import is_dry_run
from utils.console import ui_banner, ui_panel, ui_step_line, ui_table

console = Console()


def _status_badge(status: str) -> str:
    upper = (status or "UNKNOWN").upper()
    styles = {
        STATUS_PASS: "bold green",
        "OK": "bold green",
        STATUS_FAIL: "bold red",
        STATUS_PENDING: "bold yellow",
        "SKIPPED": "bold yellow",
        "N/A": "dim",
        "UNKNOWN": "dim",
    }
    style = styles.get(upper, "white")
    return f"[{style}]{upper}[/]"


def _renovate_mode_badge(rc: RenovateConfigInfo, *, with_prefix: bool = False) -> str:
    prefix = "Renovate " if with_prefix else ""
    if not rc.exists:
        return f"[bold red]{prefix}❌ Absent[/]"
    if not rc.valid_json:
        return f"[bold red]{prefix}❌ JSON invalide[/]"
    if rc.mode == RENOVATE_MODE_AUTO:
        return f"[bright_green]{prefix}⚡ Auto[/]"
    if rc.mode == RENOVATE_MODE_MANUAL or rc.extends_dev_platform:
        return f"[cyan]{prefix}🖐 Manuel[/]"
    return f"[yellow]{prefix}🟡 Local[/]"


def _risk_badge(risk: str) -> str:
    upper = (risk or "UNKNOWN").upper()
    styles = {
        RISK_LOW: "bold green",
        RISK_REVIEW: "bold yellow",
        RISK_BREAKING: "bold red",
        RISK_BLOCKED: "bold red",
    }
    style = styles.get(upper, "cyan")
    return f"[{style}]{upper}[/]"


def _drift_badge(drift: str) -> str:
    styles = {
        DRIFT_ALIGNED: "green",
        DRIFT_ACCEPTED: "cyan",
        DRIFT_PROBLEMATIC: "bold red",
    }
    style = styles.get(drift, "yellow")
    return f"[{style}]{drift}[/]"


def format_pr_decision_badge(pr: RenovatePRInfo) -> str:
    analysis = pr.analysis
    if pr.ci_status == STATUS_FAIL or (analysis and analysis.risk_level == RISK_BLOCKED):
        return "[bold red]🔴 BLOQUÉ (CI FAIL)[/]"
    if analysis and (analysis.breaking_change or analysis.risk_level == RISK_BREAKING):
        return "[bold red]🔴 BREAKING CHANGE[/]"
    if pr.is_onboarding:
        return "[bold yellow]🟡 ONBOARDING RENOVATE[/]"
    if analysis and analysis.risk_level == RISK_LOW and pr.ci_status == STATUS_PASS:
        return "[bold green]🟢 AUCUN RISQUE (SAFE TO BUMP)[/]"
    return "[bold yellow]🟡 À VÉRIFIER[/]"


def render_project_dashboard(report: AuditReport, *, target_console: Console | None = None) -> None:
    """Show the latest audit and its available actions."""
    out = target_console or console
    gs = report.git_state
    rc = report.renovate_config
    db = report.dashboard

    branch_state = (
        "[bright_green]propre[/]"
        if gs.is_clean
        else f"[bright_yellow]modifié ({gs.staged_count + gs.unstaged_count}m/{gs.untracked_count}u)[/]"
    )
    renovate_chip = _renovate_mode_badge(rc, with_prefix=True)

    ci_parts: list[str] = []
    if report.ci_summary.jenkins_file:
        ci_parts.append(f"Jenkins {_status_badge(report.ci_summary.jenkins_status)}")
    if report.ci_summary.github_actions_workflows or not ci_parts:
        ci_parts.append(f"GHA {_status_badge(report.ci_summary.github_actions_status)}")
    ci_chip = " · ".join(ci_parts)

    mode_label = "DRY RUN" if is_dry_run() else "PROD"
    banner_tone = "danger" if (
        not rc.exists
        or any(r.drift_status == DRIFT_PROBLEMATIC for r in report.env_matrix)
        or bool(db.lookup_warnings)
    ) else ("warning" if (report.open_prs or db.pending_or_rate_limited_items or db.detected_updates) else "info")

    out.print(
        ui_banner(
            f"{report.repo_name} · Dernier audit",
            mode=mode_label,
            status_items=[
                f"[default]{gs.branch}[/] ({branch_state})",
                renovate_chip,
            ],
            tone=banner_tone,
        )
    )

    body_lines: list[str] = []

    # 1. Runtimes & CI on ONE compact line
    if report.env_matrix:
        rt_chips: list[str] = []
        for row in report.env_matrix:
            known = [
                val
                for val in (row.local, row.docker, row.jenkins, row.github_actions, row.production)
                if val not in {"UNKNOWN", "N/A", ""}
            ]
            ver = known[0] if known else "?"
            if row.drift_status == DRIFT_ALIGNED:
                dot = "🟢"
            elif row.drift_status == DRIFT_ACCEPTED:
                dot = "🔵"
            elif row.drift_status == DRIFT_PROBLEMATIC:
                dot = "🔴"
            else:
                dot = "⚪"
            rt_chips.append(f"[default]{row.component}[/] [cyan]{ver}[/] {dot}")
        body_lines.append(f"  [bold]Runtimes[/]   {'  ·  '.join(rt_chips)}   [dim]│[/]   [bold]CI[/] {ci_chip}")
    else:
        body_lines.append(f"  [bold]CI[/]         {ci_chip}")

    # 2. Updates (open PRs, explicit Detected Dependencies updates, or pending items)
    if report.open_prs:
        body_lines.append(f"  [bold]PRs ({len(report.open_prs)})[/]")
        for pr in report.open_prs[:6]:
            badge = format_pr_decision_badge(pr)
            pkg_summary = (
                ", ".join(f"{u.package} ({u.from_version} → {u.to_version})" for u in pr.updates)
                if pr.updates
                else pr.title
            )
            body_lines.append(f"    • [bold]#{pr.number}[/] {badge} [default]{pkg_summary}[/]")
    elif db.detected_updates:
        shown = db.detected_updates[:6]
        extra = f" [dim](+{len(db.detected_updates) - 6} autre(s))[/]" if len(db.detected_updates) > 6 else ""
        body_lines.append(f"  [bold]Mises à jour[/] ({len(db.detected_updates)} détectée(s)){extra}")
        for upd in shown:
            tag = "[bold red]MAJOR[/]" if upd.update_type == "major" else f"[cyan]{upd.update_type.upper()}[/]"
            body_lines.append(
                f"    • [default]{upd.package}[/]  [dim]{upd.from_version} →[/] [bold]{upd.to_version}[/]  ({tag})"
            )
    elif db.pending_or_rate_limited_items:
        body_lines.append(
            f"  [bold]En attente[/]   {len(db.pending_or_rate_limited_items)} item(s) sur Dashboard #{db.issue_number or '?'}"
        )
        for raw_item in db.pending_or_rate_limited_items[:5]:
            pkg, from_ver, to_ver, upd_type = parse_dashboard_pending_update(raw_item)
            if to_ver == "UNKNOWN":
                body_lines.append(f"    • [default]{raw_item[:95]}[/]")
            else:
                ver_label = f"{from_ver} → {to_ver}" if from_ver != "UNKNOWN" else f"→ {to_ver}"
                body_lines.append(f"    • [default]{pkg}[/] [dim]({ver_label}, {upd_type})[/]")

    # 3. Renovate lookup warnings (if any)
    if db.lookup_warnings:
        body_lines.append(
            f"  [bold red]Renovate ⚠️[/]  Lookup échoué : [default]{', '.join(db.lookup_warnings[:4])}[/]"
        )

    # 4. Crisp action hint(s) — zero duplication
    hints: list[str] = []
    if not rc.exists or not rc.extends_dev_platform:
        hints.append("[bold cyan][1][/] Aligner Renovate")
    for row in report.env_matrix:
        if row.drift_status == DRIFT_PROBLEMATIC:
            hints.append(f"[bold red]Drift {row.component}[/] ({row.drift_details}) → [bold cyan][1][/]")
    if gs.venv_exists and gs.venv_has_pip is False and any("pip install" in r for r in report.reservations):
        hints.append("Migrer deploy.sh vers uv pip → [bold cyan][1][/]")
    if gs.untracked_venv_entries:
        hints.append(f"Exclure {', '.join(gs.untracked_venv_entries)} → [bold cyan][1][/]")
    if report.open_prs or db.pending_or_rate_limited_items or db.detected_updates:
        hints.append("[bold cyan][2][/] Bumper sur staging")

    if hints:
        body_lines.append(f"  [bold]À faire[/]    {'  │  '.join(hints)}")
    elif not db.lookup_warnings:
        body_lines.append("  [dim]Aucune mise à jour listée dans cet audit.[/]")

    out.print("\n".join(body_lines))


_OVERALL_STATUS_PRIORITY = {
    "ACTION REQUIRED (DRIFT OR HIGH-RISK PR)": 0,
    "RENOVATE NOT CONFIGURED": 1,
    "MAINTENANCE IN PROGRESS (OPEN OR PENDING UPDATES)": 2,
    "AWAITING FINAL RUNTIME / CI CHECK": 3,
    "UP TO DATE": 4,
}


def _overall_status_badge(status: str) -> str:
    badges = {
        "ACTION REQUIRED (DRIFT OR HIGH-RISK PR)": "[bold red]🔴 ACTION REQUISE[/]",
        "RENOVATE NOT CONFIGURED": "[bold red]❌ RENOVATE ABSENT[/]",
        "MAINTENANCE IN PROGRESS (OPEN OR PENDING UPDATES)": "[bold yellow]🟠 MISES À JOUR[/]",
        "AWAITING FINAL RUNTIME / CI CHECK": "[bold yellow]🟡 À VÉRIFIER[/]",
        "UP TO DATE": "[bold green]✅ À JOUR[/]",
    }
    return badges.get(status, f"[default]{status}[/]")


def _format_fleet_versions(pkg_entry: dict[str, object]) -> str:
    from_vers = [str(v) for v in (pkg_entry.get("from_versions") or [])]
    to_vers = [str(v) for v in (pkg_entry.get("to_versions") or [])]
    target = str(pkg_entry.get("target_version") or (to_vers[-1] if to_vers else "?"))

    if not from_vers:
        from_label = "?"
    elif len(from_vers) <= 2:
        from_label = " / ".join(from_vers)
    else:
        from_label = f"{from_vers[0]} .. {from_vers[-1]}"
    return f"[dim]{from_label} →[/] [bold magenta]{target}[/]"


def render_fleet_majors_table(
    reports: list[AuditReport],
    *,
    target_console: Console | None = None,
) -> list[dict[str, object]]:
    out = target_console or console
    fleet_majors = summarize_fleet_majors(reports)
    if not fleet_majors:
        out.print(
            ui_panel(
                "Aucune mise à jour majeure en attente sur la flotte Renovate.",
                title="Mises à jour majeures · Vue Flotte",
                tone="success",
                compact=True,
            )
        )
        return []

    total_occurrences = sum(len(item["occurrences"]) for item in fleet_majors)
    pkg_word = "paquet" if len(fleet_majors) == 1 else "paquets"
    occ_word = "occurrence" if total_occurrences == 1 else "occurrences"
    table = ui_table(
        title=f"Mises à jour majeures · Vue Flotte ({len(fleet_majors)} {pkg_word} · {total_occurrences} {occ_word})",
        caption="Dédupliqué par paquet et écosystème (trié par nombre de dépôts impactés).",
        show_lines=False,
    )
    table.add_column("Paquet", style="bold")
    table.add_column("Écosystème", style="cyan", no_wrap=True)
    table.add_column("Versions", no_wrap=True)
    table.add_column("Dépôts")

    for entry in fleet_majors:
        pkg_label = str(entry["package"])
        replacement = str(entry.get("replacement") or "")
        if replacement:
            pkg_label += f" [cyan](→ {replacement})[/]"
        repos = [str(r) for r in entry["repos"]]
        repos_label = f"[bold]{len(repos)}[/] · {', '.join(repos)}"
        table.add_row(
            pkg_label,
            str(entry["ecosystem"]),
            _format_fleet_versions(entry),
            repos_label,
        )

    out.print()
    out.print(table)
    return fleet_majors


def render_all_repos_maintenance_summary(
    reports: list[AuditReport],
    *,
    failed_repos: list[tuple[str, str]] | None = None,
    skipped_non_renovate: list[str] | None = None,
    export_result: tuple[str, Path] | None = None,
    target_console: Console | None = None,
) -> None:
    out = target_console or console
    failures = failed_repos or []
    skipped = sorted(skipped_non_renovate or [], key=str.casefold)

    sorted_reports = sorted(
        reports,
        key=lambda r: (_OVERALL_STATUS_PRIORITY.get(r.overall_status, 99), r.repo_name.casefold()),
    )

    caption_parts = ["Trié par priorité (urgences et mises à jour en tête)."]
    if skipped:
        caption_parts.append(f"Hors Renovate ignorés ({len(skipped)}) : {', '.join(skipped)}.")

    table = ui_table(
        title=f"Bilan Global · Dependency Maintenance ({len(reports) + len(failures)} dépôts Renovate)",
        caption=" ".join(caption_parts),
        show_lines=True,
    )
    table.add_column("Dépôt", style="bold", no_wrap=True)
    table.add_column("Renovate", no_wrap=True)
    table.add_column("Runtimes")
    table.add_column("Majeures", justify="center", no_wrap=True)
    table.add_column("PRs / Pending", justify="center", no_wrap=True)
    table.add_column("CI", justify="center", no_wrap=True)
    table.add_column("Statut", no_wrap=True)

    for repo_name, error_msg in failures:
        table.add_row(
            repo_name,
            "[dim]-[/]",
            f"[red]{error_msg}[/]",
            "[dim]-[/]",
            "[dim]-[/]",
            "[dim]-[/]",
            "[bold red]✖ ERREUR SCAN[/]",
        )

    counts = {"urgent": len(failures), "updates": 0, "check": 0, "ok": 0}
    total_majors = 0
    for report in sorted_reports:
        rc = report.renovate_config
        renovate_cell = _renovate_mode_badge(rc)

        drifted = [row.component for row in report.env_matrix if row.drift_status == DRIFT_PROBLEMATIC]
        if drifted:
            runtime_cell = f"[bold red]🔴 Désaligné ({', '.join(drifted)})[/]"
        elif report.env_matrix and all(row.drift_status in {DRIFT_ALIGNED, DRIFT_ACCEPTED} for row in report.env_matrix):
            runtime_cell = "[green]🟢 Aligné[/]"
        elif report.env_matrix:
            runtime_cell = "[dim]⚪ Partiel[/]"
        else:
            runtime_cell = "[dim]-[/]"

        repo_majors = collect_repo_major_updates(report)
        total_majors += len(repo_majors)
        majors_cell = f"[bold magenta]{len(repo_majors)} maj[/]" if repo_majors else "[green]0[/]"

        open_count = len(report.open_prs)
        pending_count = len(report.dashboard.pending_or_rate_limited_items)
        checks_count = len(report.dashboard.pending_status_check_items)
        parts: list[str] = []
        if open_count:
            parts.append(f"[bold cyan]{open_count} PR[/]")
        if pending_count:
            parts.append(f"[yellow]{pending_count} appr[/]")
        if checks_count:
            parts.append(f"[dim]{checks_count} auto[/]")
        updates_cell = " · ".join(parts) if parts else "[green]0[/]"

        ci_cell = _status_badge(combine_ci_status(report))
        status_cell = _overall_status_badge(report.overall_status)

        if report.overall_status in {"ACTION REQUIRED (DRIFT OR HIGH-RISK PR)", "RENOVATE NOT CONFIGURED"}:
            counts["urgent"] += 1
        elif report.overall_status == "MAINTENANCE IN PROGRESS (OPEN OR PENDING UPDATES)":
            counts["updates"] += 1
        elif report.overall_status == "UP TO DATE":
            counts["ok"] += 1
        else:
            counts["check"] += 1

        table.add_row(
            report.repo_name,
            renovate_cell,
            runtime_cell,
            majors_cell,
            updates_cell,
            ci_cell,
            status_cell,
        )

    out.print()
    out.print(table)

    summary_lines = [
        (
            f"[bold red]🔴 {counts['urgent']} urgent(s)[/]   "
            f"[bold yellow]🟠 {counts['updates']} à mettre à jour[/]   "
            f"[yellow]🟡 {counts['check']} à vérifier[/]   "
            f"[bold green]✅ {counts['ok']} à jour[/]   "
            f"[bold magenta]📦 {total_majors} majeure(s)[/]"
        )
    ]
    if export_result is not None:
        exp_status, exp_path = export_result
        if exp_status == "saved":
            summary_lines.append(f"[green]Snapshot JSON exporté[/] : [cyan]{exp_path}[/]")
        else:
            summary_lines.append(f"[dim]Dry-run : snapshot JSON simulé → {exp_path}[/]")

    tone = "danger" if counts["urgent"] else ("warning" if (counts["updates"] or counts["check"]) else "success")
    out.print(ui_panel("\n".join(summary_lines), title="Synthèse Globale Dépendances", tone=tone, compact=True))

    if reports:
        render_fleet_majors_table(reports, target_console=out)


def render_renovate_pr_analysis(pr: RenovatePRInfo, *, target_console: Console | None = None) -> None:
    out = target_console or console
    analysis = pr.analysis
    if analysis is None:
        return

    tone_map = {
        RISK_LOW: "success",
        RISK_REVIEW: "warning",
        RISK_BREAKING: "danger",
        RISK_BLOCKED: "danger",
    }
    tone = tone_map.get(analysis.risk_level, "info")
    breaking_label = "[bold red]OUI ⚠️[/]" if analysis.breaking_change else "[bold green]NON ✅[/]"
    source_label = "🤖 Ollama IA + Contrôles déterministes" if analysis.source == "ollama" else "🔎 Analyse déterministe"
    updates_str = (
        ", ".join(f"{u.package} ({u.raw_change}, {u.update_type})" for u in pr.updates)
        if pr.updates
        else "(aucune table de dépendances)"
    )

    lines = [
        f"[bold]PR #{pr.number}:[/] [cyan]{pr.title}[/]",
        f"[bold]Branches:[/] {pr.head_branch} → {pr.base_branch}  [dim]|[/]  [bold]CI:[/] {_status_badge(pr.ci_status)}  [dim]|[/]  [bold]Source:[/] {source_label}",
        f"[bold]Dépendances:[/] {updates_str}",
        f"[bold]Niveau de risque:[/] {_risk_badge(analysis.risk_level)}  [dim]|[/]  [bold]Breaking change:[/] {breaking_label}",
        "",
        f"[bold cyan]Synthèse[/]\n{analysis.summary}",
        "",
        f"[bold cyan]Analyse Breaking Change[/]\n{analysis.breaking_summary}",
    ]

    if analysis.key_changes:
        lines.append("")
        lines.append("[bold cyan]Changements clés[/]")
        lines.extend(f"- {item}" for item in analysis.key_changes)

    if analysis.project_impacts:
        lines.append("")
        lines.append("[bold yellow]Impacts sur le projet / CI / Environnements[/]")
        lines.extend(f"- {item}" for item in analysis.project_impacts)

    if analysis.checks_before_merge:
        lines.append("")
        lines.append("[bold magenta]À vérifier avant de merger[/]")
        lines.extend(f"- {item}" for item in analysis.checks_before_merge)

    if analysis.verdict:
        lines.append("")
        lines.append(f"[bold]Verdict:[/] {analysis.verdict}")

    out.print(
        ui_panel(
            "\n".join(lines),
            title=f"Analyse PR Renovate #{pr.number}",
            tone=tone,
        )
    )


def render_audit_report(report: AuditReport, *, target_console: Console | None = None) -> None:
    out = target_console or console
    gs = report.git_state

    clean_label = "[green]CLEAN[/]" if gs.is_clean else f"[yellow]DIRTY ({gs.staged_count} staged, {gs.unstaged_count} unstaged, {gs.untracked_count} untracked)[/]"
    venv_desc = "not present"
    if gs.venv_exists:
        if gs.venv_is_symlink:
            venv_desc = f"symlink → {gs.venv_target or '?'}"
        else:
            venv_desc = "directory"
        if gs.venv_has_pip is False:
            venv_desc += " (no pip binary)"

    ahead_behind_str = "unknown"
    if gs.ahead_of_base is not None and gs.behind_base is not None:
        ahead_behind_str = f"ahead {gs.ahead_of_base}, behind {gs.behind_base}"

    out.print(
        ui_panel(
            (
                f"[bold]Repository:[/] [cyan]{report.repo_name}[/] [dim]({report.repo_path})[/]\n"
                f"[bold]Current branch:[/] [cyan]{gs.branch}[/]  [dim]|[/]  "
                f"[bold]Base branch:[/] [cyan]{gs.base_branch or 'unresolved'}[/] [dim]({gs.base_branch_resolution})[/]\n"
                f"[bold]Working tree:[/] {clean_label}  [dim]|[/]  [bold]staging vs base:[/] {ahead_behind_str}\n"
                f"[bold]Virtualenv (.venv):[/] {venv_desc}"
            ),
            title="1 · Repository & Git State",
        )
    )

    stack_table = ui_table(title="2 · Detected Technical Stack")
    stack_table.add_column("Ecosystem", style="bold cyan", no_wrap=True)
    stack_table.add_column("Manager", style="default", no_wrap=True)
    stack_table.add_column("Files", style="default")
    stack_table.add_column("Notes / Hygiene", style="yellow")

    if report.stacks:
        for st in report.stacks:
            notes = "; ".join(st.details) if st.details else "OK"
            files_preview = ", ".join(st.files[:5])
            if len(st.files) > 5:
                files_preview += f" (+{len(st.files) - 5} more)"
            stack_table.add_row(st.name, st.manager, files_preview, notes)
    else:
        stack_table.add_row("(none detected)", "-", "-", "No standard manifest detected")
    out.print(stack_table)

    rc = report.renovate_config
    db = report.dashboard
    if not rc.exists:
        renovate_label = "[bold red]MISSING[/] (no renovate.json)"
        renovate_tone = "warning"
    elif not rc.valid_json:
        renovate_label = "[bold red]INVALID JSON[/]"
        renovate_tone = "danger"
    elif rc.extends_dev_platform:
        renovate_label = "[bold green]OK[/] (inherits Dev Platform preset)"
        renovate_tone = "success"
    else:
        renovate_label = "[bold yellow]CUSTOM CONFIG[/] (does not extend Dev Platform preset)"
        renovate_tone = "warning"

    dashboard_line = db.details or db.status
    if db.issue_number:
        dashboard_line = f"Issue #{db.issue_number} ({db.state}) — {db.details}"

    renovate_lines = [
        f"[bold]Configuration ({rc.path}):[/] {renovate_label}",
        f"[bold]Extends:[/] {', '.join(rc.extends) if rc.extends else '(none)'}",
        f"[bold]Local overrides:[/] {', '.join(rc.local_overrides) if rc.local_overrides else '(none)'}",
        f"[bold]Private registries:[/] {', '.join(rc.private_registries) if rc.private_registries else '(none)'}",
        f"[bold]Dependency Dashboard:[/] {dashboard_line}",
    ]
    if rc.issues:
        renovate_lines.append("[bold yellow]Config warnings:[/] " + " | ".join(rc.issues))

    out.print(
        ui_panel(
            "\n".join(renovate_lines),
            title="3 · Renovate & Dependency Dashboard",
            tone=renovate_tone,
        )
    )

    matrix_table = ui_table(
        title="4 · Environment Version Matrix",
        caption="Les écarts de version PostgreSQL sont évalués sans mise à jour forcée du serveur DB.",
        show_lines=True,
    )
    matrix_table.add_column("Component", style="bold", no_wrap=True)
    matrix_table.add_column("Local", justify="center")
    matrix_table.add_column("GitHub Actions", justify="center")
    matrix_table.add_column("Jenkins", justify="center")
    matrix_table.add_column("Docker", justify="center")
    matrix_table.add_column("Production", justify="center")
    matrix_table.add_column("Alignment & Sources", style="default")

    if report.env_matrix:
        for row in report.env_matrix:
            sources_str = "\n".join(f"• {s}" for s in row.sources)
            details_cell = f"{_drift_badge(row.drift_status)}\n{row.drift_details}"
            if sources_str:
                details_cell += f"\n[dim]{sources_str}[/]"
            matrix_table.add_row(
                row.component,
                row.local,
                row.github_actions,
                row.jenkins,
                row.docker,
                row.production,
                details_cell,
            )
    else:
        matrix_table.add_row("(none)", "UNKNOWN", "UNKNOWN", "UNKNOWN", "UNKNOWN", "UNKNOWN", "No runtime versions declared")
    out.print(matrix_table)

    if report.open_prs:
        pr_table = ui_table(title="5 · Open Dependency Pull Requests", show_lines=True)
        pr_table.add_column("PR", justify="center", style="bold cyan", no_wrap=True)
        pr_table.add_column("Title", style="bold")
        pr_table.add_column("Target", justify="center", no_wrap=True)
        pr_table.add_column("CI", justify="center", no_wrap=True)
        pr_table.add_column("Risk", justify="center", no_wrap=True)
        pr_table.add_column("Breaking?", justify="center", no_wrap=True)

        for pr in report.open_prs:
            risk_val = pr.analysis.risk_level if pr.analysis else "UNKNOWN"
            brk_val = (
                "[bold red]YES[/]"
                if (pr.analysis and pr.analysis.breaking_change)
                else "[green]NO[/]"
            )
            pr_table.add_row(
                f"#{pr.number}",
                pr.title,
                f"{pr.head_branch} → {pr.base_branch}",
                _status_badge(pr.ci_status),
                _risk_badge(risk_val),
                brk_val,
            )
        out.print(pr_table)

        for pr in report.open_prs:
            render_renovate_pr_analysis(pr, target_console=out)
    else:
        out.print(
            ui_panel(
                "Aucune Pull Request Renovate/dépendance ouverte actuellement sur ce dépôt.",
                title="5 · Open Dependency Pull Requests",
                tone="success",
                compact=True,
            )
        )

    out.print(
        ui_panel(
            format_executive_summary_text(report),
            title="Final Maintenance Summary",
            tone="warning" if report.reservations else "success",
        )
    )


def render_risk_assessments(
    assessments: list[UpdateRiskAssessment],
    *,
    target_console: Console | None = None,
) -> None:
    out = target_console or console
    table = ui_table(
        title="6 · Risk Classification & Target Versions",
        caption="Vue synthétique des risques, versions cibles et recommandations.",
        show_lines=True,
    )
    table.add_column("Sujet & Versions", style="bold")
    table.add_column("Risque", justify="center", no_wrap=True)
    table.add_column("Décision & Fichiers", style="default")

    if not assessments:
        table.add_row("(aucun)", _risk_badge(RISK_LOW), "Aucun risque identifié.")
        out.print(table)
        return

    for item in assessments:
        subject_cell = (
            f"[bold]{item.subject}[/]\n"
            f"[dim]{item.current_version} →[/] [cyan]{item.target_version}[/]"
        )
        details_lines = [item.recommendation]
        if item.affected_files:
            details_lines.append(f"[bold yellow]Fichiers :[/] {', '.join(item.affected_files)}")
        if item.breaking_change:
            details_lines.append("[bold red]⚠️ Breaking change détecté[/]")

        table.add_row(
            subject_cell,
            _risk_badge(item.risk_level),
            "\n".join(details_lines),
        )
    out.print(table)


def render_migration_plan(
    plan: MigrationPlan,
    *,
    target_console: Console | None = None,
) -> None:
    out = target_console or console

    if plan.files_to_review:
        file_table = ui_table(title="7 · Files to Review / Modify", show_lines=True)
        file_table.add_column("File", style="bold cyan", no_wrap=True)
        file_table.add_column("Category", justify="center", style="default", no_wrap=True)
        file_table.add_column("Reason", style="yellow")
        file_table.add_column("Suggested Action", style="default")
        for target in plan.files_to_review:
            file_table.add_row(target.path, target.category, target.reason, target.suggested_change)
        out.print(file_table)

    plan_lines = [f"[bold]{plan.summary}[/]"]
    if plan.target_versions:
        plan_lines.append("")
        plan_lines.append("[bold cyan]Target Versions[/]")
        for comp, ver in plan.target_versions.items():
            plan_lines.append(f"- [bold]{comp}:[/] {ver}")

    if plan.ordered_steps:
        plan_lines.append("")
        plan_lines.append("[bold cyan]Migration Steps[/]")
        plan_lines.extend(plan.ordered_steps)

    if plan.validation_steps:
        plan_lines.append("")
        plan_lines.append("[bold cyan]Validation Checklist[/]")
        plan_lines.extend(f"- {step}" for step in plan.validation_steps)

    rb = plan.rollback_plan
    plan_lines.append("")
    plan_lines.append(f"[bold magenta]Rollback Plan ({rb.strategy} · backup: {rb.backup_target})[/]")
    for pre in rb.preconditions:
        plan_lines.append(f"- [dim]Precondition:[/] {pre}")
    for step in rb.steps:
        plan_lines.append(f"- {step}")

    if plan.uncertainties:
        plan_lines.append("")
        plan_lines.append("[bold yellow]Known Uncertainties[/]")
        for unc in plan.uncertainties:
            plan_lines.append(f"- {unc}")

    out.print(
        ui_panel(
            "\n".join(plan_lines),
            title="8 · Migration & Rollback Plan",
            tone="info",
        )
    )


def render_proposed_changes_preview(
    changes: list[ProposedFileChange],
    *,
    target_console: Console | None = None,
) -> None:
    out = target_console or console
    if not changes:
        out.print(
            ui_panel(
                "No automatic local file adaptations needed for this repository.",
                title="Migration Changes Preview",
                tone="success",
                compact=True,
            )
        )
        return

    for idx, change in enumerate(changes, start=1):
        body = (
            f"[bold]File:[/] [cyan]{change.path}[/]  [dim]|[/]  [bold]Action:[/] {change.action}\n"
            f"[bold]Reason:[/] {change.reason}\n\n"
            f"[dim]{change.preview_diff}[/]"
        )
        out.print(
            ui_panel(
                body,
                title=f"Proposed Change #{idx} · {change.path}",
                tone="info",
            )
        )


def render_migration_application_result(
    result: MigrationApplicationResult,
    *,
    target_console: Console | None = None,
) -> None:
    out = target_console or console
    tone_map = {
        "applied": "success",
        "dry-run": "info",
        "no-op": "info",
        "aborted": "danger",
    }
    tone = tone_map.get(result.status, "warning")
    lines = [f"[bold]Status:[/] {result.status.upper()}"]
    if result.applied_files:
        lines.append("[bold green]Files:[/] " + ", ".join(result.applied_files))
    if result.skipped_files:
        lines.append("[bold yellow]Skipped:[/] " + ", ".join(result.skipped_files))
    for msg in result.messages:
        lines.append(f"- {msg}")
    out.print(ui_panel("\n".join(lines), title="Migration Changes Result", tone=tone, compact=True))


def render_validation_report(
    report: ValidationReport,
    *,
    target_console: Console | None = None,
) -> None:
    out = target_console or console
    lines = [
        ui_step_line(
            chk.name,
            status=chk.status,
            detail=f"{chk.details}" + (f" · {chk.command}" if chk.command else ""),
        )
        for chk in report.checks
    ]
    tone = "danger" if report.counts_by_status.get(STATUS_FAIL) else (
        "success" if report.overall_status == STATUS_PASS else "warning"
    )
    lines.append(f"\n  [bold]Bilan :[/] {_status_badge(report.overall_status)}")
    out.print(
        ui_panel(
            "\n".join(lines),
            title=f"Validation Report · {report.repo_name}",
            tone=tone,
            compact=True,
        )
    )

    c = report.counts_by_status
    summary_lines = [
        f"[bold]Overall Validation Status:[/] {_status_badge(report.overall_status)}",
        (
            f"[bold green]PASS:[/] {c.get('PASS', 0)}  |  "
            f"[bold red]FAIL:[/] {c.get('FAIL', 0)}  |  "
            f"[bold yellow]SKIPPED:[/] {c.get('SKIPPED', 0)}  |  "
            f"[bold yellow]PENDING:[/] {c.get('PENDING', 0)}  |  "
            f"[dim]UNKNOWN:[/] {c.get('UNKNOWN', 0)}"
        ),
    ]
    if report.reservations:
        summary_lines.append("")
        summary_lines.append("[bold yellow]Validation Reservations:[/]")
        for res in report.reservations:
            summary_lines.append(f"- {res}")

    tone = "success" if report.overall_status == STATUS_PASS else ("danger" if report.overall_status == STATUS_FAIL else "warning")
    out.print(ui_panel("\n".join(summary_lines), title="Validation Summary", tone=tone))


def render_production_environment_info(
    prod_info: ProductionEnvironmentInfo,
    *,
    target_console: Console | None = None,
) -> None:
    out = target_console or console
    if not prod_info.configured:
        out.print(
            ui_panel(
                prod_info.details or "Production access is not configured.",
                title="Production Environment Inspection",
                tone="info",
                compact=True,
            )
        )
        return

    tone = "success" if (prod_info.reachable and not prod_info.issues) else ("danger" if not prod_info.reachable else "warning")
    lines = [
        f"[bold]Access mode:[/] {prod_info.access_mode}  [dim]|[/]  [bold]Reachable:[/] {'YES' if prod_info.reachable else 'NO'}",
        f"[bold]Application path:[/] [cyan]{prod_info.app_path}[/]",
    ]
    if prod_info.runtime_versions:
        runtimes = ", ".join(f"{k}: {v}" for k, v in prod_info.runtime_versions.items())
        lines.append(f"[bold]Detected runtimes:[/] {runtimes}")
    if prod_info.venv_path:
        venv_desc = f"symlink → {prod_info.venv_target}" if prod_info.venv_is_symlink else "directory"
        if prod_info.venv_has_pip is False:
            venv_desc += " (no pip binary)"
        lines.append(f"[bold]Production .venv:[/] {venv_desc}")
    if prod_info.backup_venvs:
        lines.append(f"[bold]Backup virtualenvs:[/] {', '.join(prod_info.backup_venvs)}")
    if prod_info.issues:
        lines.append("")
        lines.append("[bold yellow]Production Alerts:[/]")
        for issue in prod_info.issues:
            lines.append(f"- {issue}")

    out.print(ui_panel("\n".join(lines), title="Production Environment Inspection", tone=tone))


def render_deployment_checklist(
    checklist: DeploymentChecklist,
    *,
    target_console: Console | None = None,
) -> None:
    out = target_console or console
    table = ui_table(
        title=f"Production Deployment & Rollback Checklist · {checklist.repo_name}",
        caption="No automatic deployment, DB migration, or backup deletion is ever triggered without human confirmation.",
        show_lines=True,
    )
    table.add_column("Precondition", style="bold")
    table.add_column("Status", justify="center", no_wrap=True)
    table.add_column("Details", style="default")
    for item in checklist.items:
        table.add_row(item.name, _status_badge(item.status), item.details)
    out.print(table)

    ready_label = "[bold green]READY FOR MANUAL DEPLOY[/]" if checklist.ready_to_deploy else "[bold red]BLOCKED — RESOLVE ISSUES FIRST[/]"
    lines = [f"[bold]Deployment Readiness:[/] {ready_label}"]
    if checklist.blockers:
        lines.append("")
        lines.append("[bold red]Blockers:[/]")
        for blk in checklist.blockers:
            lines.append(f"- {blk}")

    lines.append("")
    lines.append("[bold cyan]Rollback Procedure:[/]")
    for step in checklist.rollback_steps:
        lines.append(f"- {step}")

    lines.append("")
    lines.append("[bold yellow]Mandatory Safety Rules:[/]")
    for rule in checklist.safety_rules:
        lines.append(f"- {rule}")

    tone = "success" if checklist.ready_to_deploy else "danger"
    out.print(ui_panel("\n".join(lines), title="Deployment & Rollback Summary", tone=tone))


def render_post_deploy_verification(
    report: PostDeployVerificationReport,
    *,
    target_console: Console | None = None,
) -> None:
    out = target_console or console
    lines = [
        f"[bold]Repository:[/] [cyan]{report.repo_name}[/]  [dim]({report.generated_at})[/]",
        f"[bold]Service status:[/] {_status_badge(report.service_status)}",
        f"[bold]Database connectivity:[/] {_status_badge(report.database_status)}",
        f"[bold]Scheduled jobs (Cron / Sentinel):[/] [bold yellow]{report.scheduled_jobs_status}[/]",
        f"[bold]Overall Post-Deploy Status:[/] [bold cyan]{report.overall_status}[/]",
    ]
    if report.notes:
        lines.append("")
        lines.append("[bold yellow]Verification Notes:[/]")
        for note in report.notes:
            lines.append(f"- {note}")

    tone = "success" if report.overall_status == "VERIFIED IN PRODUCTION" else ("danger" if report.overall_status == STATUS_FAIL else "warning")
    out.print(ui_panel("\n".join(lines), title="Post-Deployment & Sentinel Verification", tone=tone))


def render_maintenance_journal(
    journal: MaintenanceSessionJournal,
    *,
    target_console: Console | None = None,
) -> None:
    out = target_console or console
    rec_key, rec_desc = get_resume_recommendation(journal)
    lines = [
        f"[bold]Repository:[/] [cyan]{journal.repo_name}[/]  [dim]|[/]  [bold]Last updated:[/] {journal.updated_at}",
        f"[bold]Last completed stage:[/] [bold yellow]{journal.current_stage}[/]  [dim]|[/]  [bold]Session complete:[/] {'YES' if journal.is_complete else 'NO'}",
    ]
    if journal.completed_steps:
        recent = journal.completed_steps[-4:]
        lines.append("")
        lines.append("[bold cyan]Recent Operations:[/]")
        for entry in recent:
            detail_suffix = f" — {entry.details}" if entry.details else ""
            lines.append(f"- [{entry.timestamp}] [bold]{entry.step}[/] ({entry.status}){detail_suffix}")
    if journal.pending_actions:
        lines.append("")
        lines.append("[bold yellow]Pending Actions / Reservations:[/]")
        for item in journal.pending_actions[:5]:
            lines.append(f"- {item}")
    lines.append("")
    lines.append(f"[bold cyan]Recommended next action (menu [{rec_key}]):[/] {rec_desc}")

    out.print(
        ui_panel(
            "\n".join(lines),
            title="Interrupted Maintenance Session Detected · Resume Guide",
            tone="info" if journal.is_complete else "warning",
        )
    )





def format_executive_summary_text(report: AuditReport) -> str:
    rc = report.renovate_config
    if not rc.exists:
        renovate_state = "MISSING"
    elif not rc.valid_json:
        renovate_state = "INVALID"
    elif rc.extends_dev_platform:
        renovate_state = "OK (Dev Platform preset)"
    else:
        renovate_state = "OK (custom local config)"

    pending_count = len(report.dashboard.pending_or_rate_limited_items)
    lines = [
        f"Repository: {report.repo_name}",
        "",
        f"Renovate: {renovate_state}",
        f"Open dependency PRs: {len(report.open_prs)}",
        f"Pending updates: {pending_count}",
        "",
        f"GitHub Actions: {report.ci_summary.github_actions_status}",
        f"Jenkins: {report.ci_summary.jenkins_status}",
    ]

    if report.env_matrix:
        lines.append("")
        for row in report.env_matrix:
            ci_vals = [v for v in (row.github_actions, row.jenkins, row.docker) if v not in {"UNKNOWN", "N/A"}]
            ci_summary = ", ".join(dict.fromkeys(ci_vals)) if ci_vals else "UNKNOWN"
            lines.append(f"{row.component} CI: {ci_summary}")
            lines.append(f"{row.component} production: {row.production}")
            lines.append(f"{row.component} compatibility: {row.drift_status}")

    if report.reservations:
        lines.append("")
        lines.append("Reservations & Points to verify:")
        for res in report.reservations:
            lines.append(f"- {res}")

    lines.extend(
        [
            "",
            "Maintenance status:",
            report.overall_status,
        ]
    )
    return "\n".join(lines)


def format_report_json(report: AuditReport) -> str:
    return json.dumps(report.to_dict(), indent=2, ensure_ascii=False) + "\n"


def format_report_markdown(report: AuditReport) -> str:
    lines = [
        f"# Dependency Maintenance Audit — `{report.repo_name}`",
        "",
        f"- **Generated at**: `{report.generated_at}`",
        f"- **Repository path**: `{report.repo_path}`",
        f"- **Branch**: `{report.git_state.branch}` (base: `{report.git_state.base_branch or 'unresolved'}`)",
        f"- **Working tree clean**: `{'YES' if report.git_state.is_clean else 'NO'}`",
        f"- **Overall status**: `{report.overall_status}`",
        "",
        "## Executive Summary",
        "",
        "```text",
        format_executive_summary_text(report),
        "```",
        "",
        "## Environment Version Matrix",
        "",
        "| Component | Local | GitHub Actions | Jenkins | Docker | Production | Status |",
        "|---|---|---|---|---|---|---|",
    ]
    for row in report.env_matrix:
        lines.append(
            f"| {row.component} | {row.local} | {row.github_actions} | {row.jenkins} | {row.docker} | {row.production} | {row.drift_status} |"
        )

    if report.open_prs:
        lines.extend(["", "## Open Dependency Pull Requests", ""])
        for pr in report.open_prs:
            lines.append(f"### PR #{pr.number} — {pr.title}")
            lines.append(f"- **Branches**: `{pr.head_branch}` → `{pr.base_branch}`")
            lines.append(f"- **CI Status**: `{pr.ci_status}`")
            if pr.analysis:
                lines.append(f"- **Risk Level**: `{pr.analysis.risk_level}`")
                lines.append(f"- **Breaking Change**: `{'YES' if pr.analysis.breaking_change else 'NO'}` ({pr.analysis.breaking_summary})")
                lines.append(f"- **Summary**: {pr.analysis.summary}")
                lines.append(f"- **Verdict**: {pr.analysis.verdict}")
                if pr.analysis.project_impacts:
                    lines.append("- **Project Impacts**:")
                    for imp in pr.analysis.project_impacts:
                        lines.append(f"  - {imp}")
                if pr.analysis.checks_before_merge:
                    lines.append("- **Checks Before Merge**:")
                    for chk in pr.analysis.checks_before_merge:
                        lines.append(f"  - {chk}")
            lines.append("")

    if report.reservations:
        lines.extend(["## Reservations & Open Items", ""])
        for item in report.reservations:
            lines.append(f"- {item}")
        lines.append("")

    if report.migration_plan is not None:
        mp = report.migration_plan
        lines.extend(["## Migration & Rollback Plan", "", mp.summary, ""])
        if mp.files_to_review:
            lines.extend(
                [
                    "### Files to Review",
                    "",
                    "| File | Category | Reason | Suggested Action |",
                    "|---|---|---|---|",
                ]
            )
            for f_target in mp.files_to_review:
                lines.append(
                    f"| `{f_target.path}` | {f_target.category} | {f_target.reason} | {f_target.suggested_change} |"
                )
            lines.append("")
        if mp.ordered_steps:
            lines.extend(["### Migration Steps", ""])
            for step in mp.ordered_steps:
                lines.append(f"- {step}")
            lines.append("")
        if mp.validation_steps:
            lines.extend(["### Validation Steps", ""])
            for v_step in mp.validation_steps:
                lines.append(f"- {v_step}")
            lines.append("")
        lines.extend(
            [
                f"### Rollback Plan (`{mp.rollback_plan.strategy}` — `{mp.rollback_plan.backup_target}`)",
                "",
            ]
        )
        for rb_step in mp.rollback_plan.steps:
            lines.append(f"- {rb_step}")
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def save_audit_report(
    report: AuditReport,
    output_dir: str | Path | None = None,
) -> tuple[str, list[str]]:
    target_dir = Path(output_dir) if output_dir is not None else Path(report.repo_path)
    json_path = target_dir / f"{report.repo_name}-maintenance-audit.json"
    md_path = target_dir / f"{report.repo_name}-maintenance-audit.md"
    paths = [str(json_path), str(md_path)]

    if is_dry_run():
        return "dry-run", paths

    target_dir.mkdir(parents=True, exist_ok=True)
    json_path.write_text(format_report_json(report), encoding="utf-8")
    md_path.write_text(format_report_markdown(report), encoding="utf-8")
    return "saved", paths
