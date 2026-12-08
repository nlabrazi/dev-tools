import io
import os
import tempfile
import unittest
from contextlib import nullcontext
from pathlib import Path
from unittest.mock import patch

from rich.console import Console

from core.review import (
    COMMENT_APPLICATION_APPLIED,
    CodeReviewExplanation,
    ReviewCommentApplication,
    ReviewCommentApplicationReport,
    ReviewCommentPlan,
    ReviewCommentSuggestion,
    ReviewContext,
)
import run


class RunConfigTests(unittest.TestCase):
    def test_load_env_file_sets_missing_values_only(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            env_file = Path(tmp_dir) / ".env"
            env_file.write_text(
                "\n".join(
                    [
                        "DEVTOOLS_REMOTE=fork",
                        "export DEVTOOLS_HEAD_BRANCH=release",
                        'OLLAMA_HOST="http://localhost:11434"',
                    ]
                ),
                encoding="utf-8",
            )

            with patch.dict(os.environ, {"DEVTOOLS_REMOTE": "origin"}, clear=True):
                run.load_env_file(env_file)

                self.assertEqual(os.environ["DEVTOOLS_REMOTE"], "origin")
                self.assertEqual(os.environ["DEVTOOLS_HEAD_BRANCH"], "release")
                self.assertEqual(os.environ["OLLAMA_HOST"], "http://localhost:11434")

    def test_build_parser_help_mentions_env_and_dotenv_support(self) -> None:
        with patch.dict(os.environ, {}, clear=True):
            parser = run.build_parser()

        help_text = parser.format_help()
        self.assertIn("DEVTOOLS_ROOT_DIRS", help_text)
        self.assertIn("OLLAMA_ALLOW_REMOTE_CONTEXT", help_text)
        self.assertIn("OLLAMA_MAX_REVIEW_DIFF_CHARS", help_text)
        self.assertIn("OLLAMA_MAX_REVIEW_FILE_CHARS", help_text)
        self.assertIn("run.py auto-loads a local .env file", help_text)
        self.assertIn("--dry-run", help_text)
        self.assertIn("--prod", help_text)
        self.assertIn("--export-majors", help_text)
        self.assertIn("DEVTOOLS_MAJORS_EXPORT_PATH", help_text)

    def test_render_main_menu_includes_review_and_comment_without_status_noise(self) -> None:
        buffer = io.StringIO()
        test_console = Console(file=buffer, force_terminal=False, color_system=None, width=120)

        with patch("run.console", test_console):
            run.render_main_menu(mode_label="DRY RUN")

        output = buffer.getvalue()
        self.assertIn("Workflows", output)
        self.assertIn("[DRY RUN]", output)
        self.assertIn("Review Code", output)
        self.assertIn("Comment Code", output)
        self.assertIn("Dependency Maintenance", output)
        self.assertIn("Code Coverage", output)
        self.assertNotIn("optionally apply", output)
        self.assertIn("Command help", output)
        with patch("run.console", test_console):
            run.render_main_menu(mode_label="PRODUCTION", detailed=True)
        self.assertIn("optionally apply", buffer.getvalue())
        self.assertIn("merge, pr", buffer.getvalue())
        self.assertNotIn("Status", output)
        self.assertNotIn("Ready", output)

    def test_main_menu_types_the_workflow_names_with_one_shared_time_budget(self) -> None:
        stream = io.StringIO()
        out = Console(file=stream, force_terminal=True, force_interactive=True, color_system=None)
        partial_lines = []
        with patch("run.console", out), patch.object(stream, "isatty", return_value=True), patch(
            "sys.stdin.isatty", return_value=True
        ), patch.dict(os.environ, {"TERM": "xterm", "DEVTOOLS_NO_CLEAR": "", "DEVTOOLS_NO_ANIMATION": ""}), patch(
            "utils.console.time.sleep", side_effect=lambda _: partial_lines.append(stream.getvalue().rsplit("\n", 1)[-1])
        ) as sleep:
            run.render_main_menu(mode_label="DRY RUN")
            for item in run.WORKFLOW_ITEMS:
                line = f"{item.key} {item.title}"
                self.assertTrue(any(line.startswith(part) and len(item.key) + 1 < len(part) < len(line)
                                    for part in partial_lines), line)
            self.assertLessEqual(sum(call.args[0] for call in sleep.call_args_list), 0.301)
            animated = stream.getvalue()
            sleep.reset_mock()
            stream.seek(0)
            stream.truncate()
            with patch.dict(os.environ, {"DEVTOOLS_NO_ANIMATION": "1"}):
                run.render_main_menu(mode_label="DRY RUN")
            self.assertEqual(stream.getvalue(), animated)
            run.render_main_menu(mode_label="DRY RUN", detailed=True)
            sleep.assert_not_called()

    def test_ask_main_action_returns_prompt_choice(self) -> None:
        with patch("builtins.input", return_value="3") as prompt:
            choice = run.ask_main_action()

        self.assertEqual(choice, "3")
        prompt.assert_called_once()

        with patch("builtins.input", return_value="deps"):
            self.assertEqual(run.ask_main_action(), "7")

    def test_ask_review_repository_returns_selected_repo(self) -> None:
        repositories = [("api", "/tmp/api"), ("web", "/tmp/web")]

        with patch("run.Prompt.ask", return_value="2"), patch("run.console.print"):
            selected = run.ask_review_repository(repositories)

        self.assertEqual(selected, ("web", "/tmp/web"))

    def test_ask_review_repository_auto_selects_single_repo(self) -> None:
        repositories = [("api", "/tmp/api")]

        with patch("run.Prompt.ask") as prompt, patch("run.console.print"):
            selected = run.ask_review_repository(repositories)

        self.assertEqual(selected, ("api", "/tmp/api"))
        prompt.assert_not_called()

    def test_ask_review_target_supports_branch_ref(self) -> None:
        with patch("run.render_review_target_menu"), patch(
            "run.Prompt.ask",
            side_effect=["3", "develop"],
        ):
            target = run.ask_review_target()

        self.assertEqual(target, ("branch", "develop"))

    def test_ask_review_target_supports_specific_file_path(self) -> None:
        with patch("run.render_review_target_menu"), patch(
            "run.Prompt.ask",
            side_effect=["5", "src/app.ts"],
        ):
            target = run.ask_review_target()

        self.assertEqual(target, ("file", "src/app.ts"))

    def test_render_code_review_explanation_outputs_french_model_content(self) -> None:
        buffer = io.StringIO()
        test_console = Console(file=buffer, force_terminal=False, color_system=None, width=120)
        context = ReviewContext(
            repo_path="/tmp/repo",
            target="worktree",
            label="worktree changes",
            files=["src/app.ts"],
            diff="diff --git",
        )
        explanation = CodeReviewExplanation(
            title="Comprendre le payload API",
            overview="Ce fichier prépare les données envoyées à l'API.",
            technical_context="Il centralise la normalisation avant l'appel réseau.",
            important_files=["src/app.ts contient la logique principale."],
            behavior=["La modification rend le payload plus stable."],
            points_to_check=["Vérifier les cas de retry."],
            risks=["Un ordre incorrect peut casser la signature."],
        )

        with patch("run.console", test_console):
            run.render_code_review_explanation("repo", context, explanation)

        output = buffer.getvalue()
        self.assertIn("Review Result", output)
        self.assertIn("Comprendre le payload API", output)
        self.assertIn("Vérifier les cas de retry", output)

    def test_render_comment_plan_outputs_suggestions(self) -> None:
        buffer = io.StringIO()
        test_console = Console(file=buffer, force_terminal=False, color_system=None, width=120)
        context = ReviewContext(
            repo_path="/tmp/repo",
            target="worktree",
            label="worktree changes",
            files=["src/app.ts"],
            diff="diff --git",
        )
        plan = ReviewCommentPlan(
            summary="Clarify payload normalization.",
            comments=[
                ReviewCommentSuggestion(
                    file="src/app.ts",
                    anchor="function buildPayload(input) {",
                    placement="before",
                    comment="// Normalize before signing so retries stay stable.",
                    reason="Order-sensitive behavior.",
                )
            ],
        )

        with patch("run.console", test_console):
            run.render_comment_plan("repo", context, plan)

        output = buffer.getvalue()
        self.assertIn("Comment Preview", output)
        self.assertIn("Suggested Comment 1", output)
        self.assertIn("Confirmation Required", output)

    def test_render_comment_application_report_outputs_modified_files(self) -> None:
        buffer = io.StringIO()
        test_console = Console(file=buffer, force_terminal=False, color_system=None, width=120)
        suggestion = ReviewCommentSuggestion(
            file="src/app.ts",
            anchor="function buildPayload(input) {",
            placement="before",
            comment="// Normalize before signing.",
            reason="Order-sensitive behavior.",
        )
        report = ReviewCommentApplicationReport(
            results=[
                ReviewCommentApplication(
                    suggestion=suggestion,
                    status=COMMENT_APPLICATION_APPLIED,
                    message="Comment inserted before the anchor.",
                )
            ]
        )

        with patch("run.console", test_console):
            run.render_comment_application_report(report)

        output = buffer.getvalue()
        self.assertIn("APPLIED", output)
        self.assertIn("Comments Applied", output)
        self.assertIn("src/app.ts", output)

    def test_run_review_workflow_collects_generates_and_renders_explanation(self) -> None:
        context = ReviewContext(
            repo_path="/tmp/repo",
            target="worktree",
            label="worktree changes",
            files=["src/app.ts"],
            diff="diff --git",
        )
        explanation = CodeReviewExplanation(
            title="Titre",
            overview="Synthèse",
            technical_context="Contexte",
            important_files=[],
            behavior=[],
            points_to_check=[],
            risks=[],
        )

        with patch(
            "core.repositories.iter_git_repositories",
            return_value=[("repo", "/tmp/repo")],
        ), patch("run.render_repository_picker"), patch(
            "run.ask_review_repository",
            return_value=("repo", "/tmp/repo"),
        ), patch(
            "run.ask_review_target",
            return_value=("worktree", None),
        ), patch(
            "core.review.collect_review_context",
            return_value=context,
        ) as collect_review_context, patch(
            "core.review.generate_code_review",
            return_value=explanation,
        ) as generate_code_review, patch(
            "run.render_review_setup"
        ) as render_review_setup, patch(
            "run.render_code_review_explanation"
        ) as render_code_review_explanation, patch(
            "run.console.status",
            return_value=nullcontext(),
        ), patch("run.section_title"):
            run.run_review_workflow(["/tmp/root"])

        collect_review_context.assert_called_once_with("/tmp/repo", "worktree", None)
        render_review_setup.assert_called_once_with("repo", context)
        generate_code_review.assert_called_once_with("repo", context)
        render_code_review_explanation.assert_called_once_with("repo", context, explanation)

    def test_run_comment_workflow_collects_generates_and_renders_comment_preview(self) -> None:
        context = ReviewContext(
            repo_path="/tmp/repo",
            target="worktree",
            label="worktree changes",
            files=["src/app.ts"],
            diff="diff --git",
        )
        plan = ReviewCommentPlan(summary="Summary", comments=[])

        with patch(
            "core.repositories.iter_git_repositories",
            return_value=[("repo", "/tmp/repo")],
        ), patch(
            "run.ask_review_repository",
            return_value=("repo", "/tmp/repo"),
        ), patch(
            "run.ask_review_target",
            return_value=("worktree", None),
        ), patch(
            "core.review.collect_review_context",
            return_value=context,
        ) as collect_review_context, patch(
            "core.review.generate_review_comments",
            return_value=plan,
        ) as generate_review_comments, patch(
            "run.render_comment_plan"
        ) as render_comment_plan, patch(
            "run.console.status",
            return_value=nullcontext(),
        ), patch("run.section_title"):
            run.run_comment_workflow(["/tmp/root"])

        collect_review_context.assert_called_once_with("/tmp/repo", "worktree", None)
        generate_review_comments.assert_called_once_with("repo", context)
        render_comment_plan.assert_called_once_with("repo", context, plan)

    def test_run_comment_workflow_applies_confirmed_comments(self) -> None:
        context = ReviewContext(
            repo_path="/tmp/repo",
            target="worktree",
            label="worktree changes",
            files=["src/app.ts"],
            diff="diff --git",
        )
        suggestion = ReviewCommentSuggestion(
            file="src/app.ts",
            anchor="function buildPayload(input) {",
            placement="before",
            comment="// Normalize before signing.",
            reason="Order-sensitive behavior.",
        )
        plan = ReviewCommentPlan(summary="Summary", comments=[suggestion])
        report = ReviewCommentApplicationReport(
            results=[
                ReviewCommentApplication(
                    suggestion=suggestion,
                    status=COMMENT_APPLICATION_APPLIED,
                    message="Comment inserted before the anchor.",
                )
            ]
        )

        with patch(
            "core.repositories.iter_git_repositories",
            return_value=[("repo", "/tmp/repo")],
        ), patch(
            "run.ask_review_repository",
            return_value=("repo", "/tmp/repo"),
        ), patch(
            "run.ask_review_target",
            return_value=("worktree", None),
        ), patch(
            "core.review.collect_review_context",
            return_value=context,
        ), patch(
            "core.review.generate_review_comments",
            return_value=plan,
        ), patch(
            "core.review.apply_review_comments",
            return_value=report,
        ) as apply_review_comments, patch(
            "utils.console.ask_yes_no",
            return_value=True,
        ) as ask_yes_no, patch(
            "run.render_comment_plan"
        ), patch(
            "run.render_comment_application_report"
        ) as render_comment_application_report, patch(
            "run.console.status",
            return_value=nullcontext(),
        ), patch("run.section_title"):
            run.run_comment_workflow(["/tmp/root"])

        ask_yes_no.assert_called_once_with(
            "Apply these comments to source files?",
            default="n",
        )
        apply_review_comments.assert_called_once_with("/tmp/repo", context, plan)
        render_comment_application_report.assert_called_once_with(report)

    def test_run_comment_workflow_does_not_apply_cancelled_comments(self) -> None:
        context = ReviewContext(
            repo_path="/tmp/repo",
            target="worktree",
            label="worktree changes",
            files=["src/app.ts"],
            diff="diff --git",
        )
        plan = ReviewCommentPlan(
            summary="Summary",
            comments=[
                ReviewCommentSuggestion(
                    file="src/app.ts",
                    anchor="function buildPayload(input) {",
                    placement="before",
                    comment="// Normalize before signing.",
                    reason="Order-sensitive behavior.",
                )
            ],
        )

        with patch(
            "core.repositories.iter_git_repositories",
            return_value=[("repo", "/tmp/repo")],
        ), patch(
            "run.ask_review_repository",
            return_value=("repo", "/tmp/repo"),
        ), patch(
            "run.ask_review_target",
            return_value=("worktree", None),
        ), patch(
            "core.review.collect_review_context",
            return_value=context,
        ), patch(
            "core.review.generate_review_comments",
            return_value=plan,
        ), patch(
            "core.review.apply_review_comments",
        ) as apply_review_comments, patch(
            "utils.console.ask_yes_no",
            return_value=False,
        ), patch(
            "run.render_comment_plan"
        ), patch(
            "run.console.status",
            return_value=nullcontext(),
        ), patch("run.section_title"), patch("run.console.print"):
            run.run_comment_workflow(["/tmp/root"])

        apply_review_comments.assert_not_called()

    def test_run_selected_action_dispatches_review_workflow(self) -> None:
        with patch("run.run_review_workflow") as run_review_workflow:
            should_continue = run.run_selected_action(
                "3",
                root_dirs=["/tmp/root"],
                head_branch="staging",
                base_branch_strategy="strategy",
            )

        self.assertTrue(should_continue)
        run_review_workflow.assert_called_once_with(["/tmp/root"])

    def test_commit_and_merge_dispatch_only_the_selected_repository(self) -> None:
        for choice, workflow in [("1", "core.commit.auto_commit_repository"), ("2", "core.merge.merge_repository")]:
            with self.subTest(choice=choice), patch(
                "core.repositories.iter_git_repositories",
                side_effect=[[("api", "/tmp/first/api")], [("web", "/tmp/second/web")]],
            ), patch("run.Prompt.ask", return_value="2"), patch(workflow) as execute, patch(
                "run.section_title"
            ), patch("run.console.print"):
                should_continue = run.run_selected_action(
                    choice,
                    root_dirs=["/tmp/first", "/tmp/second"],
                    head_branch="staging",
                    base_branch_strategy="strategy",
                )

                self.assertTrue(should_continue)
                execute.assert_called_once_with("/tmp/second/web", repo_name="web")

    def test_commit_and_merge_return_without_action_when_selection_is_cancelled(self) -> None:
        for choice, workflow in [("1", "core.commit.auto_commit_repository"), ("2", "core.merge.merge_repository")]:
            with self.subTest(choice=choice), patch(
                "core.repositories.iter_git_repositories",
                return_value=[("api", "/tmp/api"), ("web", "/tmp/web")],
            ), patch("run.Prompt.ask", return_value="q"), patch(workflow) as execute, patch(
                "run.section_title"
            ), patch("run.console.print"):
                should_continue = run.run_selected_action(
                    choice,
                    root_dirs=["/tmp/root"],
                    head_branch="staging",
                    base_branch_strategy="strategy",
                )

                self.assertTrue(should_continue)
                execute.assert_not_called()

    def test_commit_and_merge_handle_no_repositories_without_action(self) -> None:
        for choice, workflow in [("1", "core.commit.auto_commit_repository"), ("2", "core.merge.merge_repository")]:
            with self.subTest(choice=choice), patch(
                "core.repositories.iter_git_repositories", return_value=[]
            ), patch("run.Prompt.ask") as prompt, patch(workflow) as execute, patch(
                "run.section_title"
            ), patch("run.console.print"):
                should_continue = run.run_selected_action(
                    choice,
                    root_dirs=["/tmp/root"],
                    head_branch="staging",
                    base_branch_strategy="strategy",
                )

                self.assertTrue(should_continue)
                prompt.assert_not_called()
                execute.assert_not_called()

    def test_run_selected_action_dispatches_comment_workflow(self) -> None:
        with patch("run.run_comment_workflow") as run_comment_workflow:
            should_continue = run.run_selected_action(
                "4",
                root_dirs=["/tmp/root"],
                head_branch="staging",
                base_branch_strategy="strategy",
            )

        self.assertTrue(should_continue)
        run_comment_workflow.assert_called_once_with(["/tmp/root"])

    def test_ask_repository_supports_all_option_when_enabled(self) -> None:
        repositories = [("web", "/tmp/web"), ("api", "/tmp/api")]
        buffer = io.StringIO()
        test_console = Console(file=buffer, force_terminal=False, color_system=None, width=120)

        with patch("run.console", test_console), patch("run.Prompt.ask", return_value="a") as prompt:
            selected = run.ask_repository(repositories, allow_all=True)

        self.assertEqual(selected, [("api", "/tmp/api"), ("web", "/tmp/web")])
        self.assertIn("ALL", buffer.getvalue())
        self.assertIn("a", prompt.call_args.kwargs["choices"])

    def test_ask_repository_hides_all_option_by_default(self) -> None:
        repositories = [("web", "/tmp/web"), ("api", "/tmp/api")]
        buffer = io.StringIO()
        test_console = Console(file=buffer, force_terminal=False, color_system=None, width=120)

        with patch("run.console", test_console), patch("run.Prompt.ask", return_value="1") as prompt:
            selected = run.ask_repository(repositories)

        self.assertEqual(selected, ("api", "/tmp/api"))
        self.assertNotIn("ALL", buffer.getvalue())
        self.assertNotIn("a", prompt.call_args.kwargs["choices"])

    def test_run_selected_action_dispatches_dependency_maintenance_workflow(self) -> None:
        with patch(
            "run.ask_action_repository",
            return_value=("sjvtdm", "/tmp/root/sjvtdm"),
        ) as ask_repo, patch(
            "core.maintenance.run_dependency_maintenance_for_repo"
        ) as run_maintenance, patch("run.section_title"):
            should_continue = run.run_selected_action(
                "7",
                root_dirs=["/tmp/root"],
                head_branch="staging",
                base_branch_strategy="strategy",
            )

        self.assertTrue(should_continue)
        ask_repo.assert_called_once_with(["/tmp/root"], "Dependency Maintenance", allow_all=True)
        run_maintenance.assert_called_once_with("sjvtdm", "/tmp/root/sjvtdm")

    def test_run_selected_action_dispatches_dependency_maintenance_all_repos(self) -> None:
        all_repos = [("api", "/tmp/root/api"), ("web", "/tmp/root/web")]
        with patch(
            "run.ask_action_repository",
            return_value=all_repos,
        ) as ask_repo, patch(
            "core.maintenance.run_dependency_maintenance_for_all_repos"
        ) as run_all_maintenance, patch(
            "core.maintenance.run_dependency_maintenance_for_repo"
        ) as run_single_maintenance, patch("run.section_title"):
            should_continue = run.run_selected_action(
                "7",
                root_dirs=["/tmp/root"],
                head_branch="staging",
                base_branch_strategy="strategy",
            )

        self.assertTrue(should_continue)
        ask_repo.assert_called_once_with(["/tmp/root"], "Dependency Maintenance", allow_all=True)
        run_all_maintenance.assert_called_once_with(all_repos)
        run_single_maintenance.assert_not_called()

    def test_dependency_maintenance_returns_without_action_when_selection_is_cancelled(self) -> None:
        with patch(
            "run.ask_action_repository",
            return_value=None,
        ), patch(
            "core.maintenance.run_dependency_maintenance_for_repo"
        ) as run_maintenance, patch("run.section_title"):
            should_continue = run.run_selected_action(
                "7",
                root_dirs=["/tmp/root"],
                head_branch="staging",
                base_branch_strategy="strategy",
            )

        self.assertTrue(should_continue)
        run_maintenance.assert_not_called()

    def test_run_selected_action_dispatches_coverage_workflow(self) -> None:
        with patch("core.coverage.run_coverage_workflow") as workflow:
            run.run_selected_action(
                "8",
                root_dirs=["/tmp/root"],
                head_branch="staging",
                base_branch_strategy="origin/HEAD default branch",
            )
        workflow.assert_called_once_with(["/tmp/root"])

    def test_run_selected_action_quit_stops_menu_loop(self) -> None:
        should_continue = run.run_selected_action(
            "q",
            root_dirs=["/tmp/root"],
            head_branch="staging",
            base_branch_strategy="strategy",
        )

        self.assertFalse(should_continue)

    def test_git_result_stays_visible_until_enter_then_main_menu_starts_clean(self) -> None:
        for command, workflow in (("1", "core.commit.auto_commit_repository"), ("2", "core.merge.merge_repository")):
            with self.subTest(command=command):
                stream = io.StringIO()
                out = Console(file=stream, force_terminal=True, force_interactive=True, color_system=None)

                def acknowledge():
                    visible = stream.getvalue().rsplit("\x1b[2J", 1)[-1]
                    self.assertIn("Git result", visible)
                    self.assertIn("Enter ↵", visible)
                    self.assertNotIn("Workflows", visible)
                    return ""

                with patch("run.load_env_file"), patch("run.console", out), patch.object(
                    stream, "isatty", return_value=True
                ), patch("sys.stdin.isatty", return_value=True), patch.dict(
                    os.environ, {"TERM": "xterm", "DEVTOOLS_NO_CLEAR": "", "DEVTOOLS_NO_ANIMATION": "1"}
                ), patch("run.ask_main_action", side_effect=[command, "q"]), patch(
                    "run.ask_action_repository", return_value=("demo", "/tmp/demo")
                ), patch(workflow, side_effect=lambda *a, **kw: out.print("Git result")), patch(
                    "builtins.input", side_effect=acknowledge
                ) as read:
                    run.main(["--dry-run"])

                read.assert_called_once()
                visible = stream.getvalue().rsplit("\x1b[2J", 1)[-1]
                self.assertIn("Workflows", visible)
                self.assertNotIn("Git result", visible)

    def test_main_quits_from_menu_without_running_workflows(self) -> None:
        with patch("run.load_env_file"), patch("run.render_main_menu") as render_main_menu, patch(
            "run.ask_main_action",
            return_value="q",
        ), patch(
            "run.run_selected_action",
            return_value=False,
        ) as run_selected_action:
            run.main(["--dry-run"])

        render_main_menu.assert_called_once()
        run_selected_action.assert_called_once()

    def test_main_export_majors_flag_runs_non_interactively_and_exits(self) -> None:
        fake_repos = [("argandici", "/tmp/argandici")]
        with patch("run.load_env_file"), patch(
            "core.repositories.collect_repositories", return_value=fake_repos
        ), patch("core.maintenance.run_dependency_maintenance_for_all_repos") as run_all, patch(
            "run.render_main_menu"
        ) as render_menu:
            run.main(["--dry-run", "--export-majors", "--output", "/tmp/custom-majors.json"])

        render_menu.assert_not_called()
        run_all.assert_called_once_with(
            fake_repos,
            include_ollama_analysis=False,
            export_majors=True,
            export_path="/tmp/custom-majors.json",
            target_console=run.console,
        )


if __name__ == "__main__":
    unittest.main()
