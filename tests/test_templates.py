import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from core.templates import (
    audit_repo_governance,
    detect_license_kind,
    find_unresolved_placeholders,
    load_template,
    render_changelog_starter,
    render_license,
    render_readme,
    render_template,
    run_templates_workflow,
    write_rendered_file,
)

FIXTURE_README_TEMPLATE = """<a id="readme-top"></a>

{{SHIELDS_BLOCK}}

# {{PROJECT_NAME}}

<p align="center">
  <a href="{{PROJECT_URL}}">
    <img src="{{SCREENSHOT_PATH}}" alt="{{SCREENSHOT_ALT}}" width="100%" />
  </a>
</p>

{{SHORT_DESCRIPTION}}
{{HIGHLIGHTS}}
{{PLANNED_FEATURES}}
{{BUILT_WITH_BADGES}}
{{PREREQUISITES}}
{{INSTALL_COMMANDS}}
{{CONFIGURATION_SECTION}}
{{USAGE_COMMANDS}}
{{TEST_COMMANDS}}

## Contributing

{{CONTRIBUTING_SECTION}}

## License

{{LICENSE_SECTION}}

## Contact

- [LinkedIn][linkedin-url]

{{SHIELDS_LINKS}}
{{BUILT_WITH_LINKS}}
"""

FIXTURE_CHANGELOG_TEMPLATE = """# Changelog

All notable changes to **{{PROJECT_NAME}}** will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- Initial project structure.
"""

FIXTURE_LICENSE_MIT = """MIT License

Copyright (c) {{YEAR}} {{COPYRIGHT_HOLDER}}

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software").
"""

FIXTURE_LICENSE_PROPRIETARY = """{{PROJECT_NAME}} — Proprietary License

Copyright (c) {{YEAR}} {{COPYRIGHT_HOLDER}}. All rights reserved.

This software and its source code are proprietary.

Third-party components remain subject to their respective licenses.
"""


class TemplatesTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp_templates = tempfile.TemporaryDirectory()
        self.templates_dir = Path(self._tmp_templates.name)
        (self.templates_dir / "README.template.md").write_text(
            FIXTURE_README_TEMPLATE, encoding="utf-8"
        )
        (self.templates_dir / "CHANGELOG.template.md").write_text(
            FIXTURE_CHANGELOG_TEMPLATE, encoding="utf-8"
        )
        (self.templates_dir / "LICENSE-MIT.template").write_text(
            FIXTURE_LICENSE_MIT, encoding="utf-8"
        )
        (self.templates_dir / "LICENSE-PROPRIETARY.template").write_text(
            FIXTURE_LICENSE_PROPRIETARY, encoding="utf-8"
        )

    def tearDown(self) -> None:
        self._tmp_templates.cleanup()

    def test_load_template_validates_key_and_missing_file(self) -> None:
        with self.assertRaises(KeyError):
            load_template("unknown_key", templates_dir=self.templates_dir)
        with tempfile.TemporaryDirectory() as empty_dir:
            with self.assertRaises(FileNotFoundError):
                load_template("readme", templates_dir=empty_dir)

    def test_render_template_replaces_placeholders_and_detects_missing(self) -> None:
        text = "Hello {{NAME}} from {{ORG}}"
        self.assertEqual(
            render_template(text, {"NAME": "Sentinel", "ORG": "nlabrazi"}, strict=True),
            "Hello Sentinel from nlabrazi",
        )
        with self.assertRaises(ValueError):
            render_template(text, {"NAME": "Sentinel"}, strict=True)
        self.assertEqual(find_unresolved_placeholders("{{A}} and {{B}}"), ["A", "B"])

    def test_render_mit_and_proprietary_licenses(self) -> None:
        mit = render_license(
            project_name="Demo",
            license_kind="mit",
            year=2026,
            copyright_holder="Nabil Labrazi",
            templates_dir=self.templates_dir,
        )
        self.assertIn("MIT License", mit)
        self.assertIn("Copyright (c) 2026 Nabil Labrazi", mit)
        self.assertEqual(find_unresolved_placeholders(mit), [])

        prop = render_license(
            project_name="Argan d'ici",
            license_kind="proprietary",
            year=2026,
            copyright_holder="Nabil Labrazi",
            templates_dir=self.templates_dir,
        )
        self.assertIn("Argan d'ici — Proprietary License", prop)
        self.assertIn("Copyright (c) 2026 Nabil Labrazi. All rights reserved.", prop)
        self.assertEqual(find_unresolved_placeholders(prop), [])

    def test_render_changelog_starter_uses_keep_a_changelog(self) -> None:
        content = render_changelog_starter(
            project_name="MCP Hub",
            templates_dir=self.templates_dir,
        )
        self.assertTrue(content.startswith("# Changelog"))
        self.assertIn("**MCP Hub**", content)
        self.assertIn("Keep a Changelog", content)
        self.assertEqual(find_unresolved_placeholders(content), [])

    def test_render_readme_handles_public_mit_and_private_proprietary(self) -> None:
        public_md = render_readme(
            project_name="Sentinel",
            repo_slug="sentinel",
            short_description="Ops control plane.",
            license_kind="mit",
            visibility="public",
            templates_dir=self.templates_dir,
        )
        self.assertIn("contributors-shield", public_md)
        self.assertIn("linkedin-shield", public_md)
        self.assertNotIn("github-shield", public_md)
        self.assertIn("Distributed under the **MIT License**", public_md)
        self.assertIn("Fork the repository", public_md)
        self.assertEqual(find_unresolved_placeholders(public_md), [])

        private_md = render_readme(
            project_name="VPS Infra",
            repo_slug="vps-infra",
            short_description="Private infrastructure repository.",
            license_kind="proprietary",
            visibility="private",
            third_party_note="Third-party templates retain their original licenses.",
            templates_dir=self.templates_dir,
        )
        self.assertIn("private-shield", private_md)
        self.assertIn("linkedin-shield", private_md)
        self.assertNotIn("github-shield", private_md)
        self.assertNotIn("stars-shield", private_md)
        self.assertIn("external contributions", private_md.lower())
        self.assertIn("Third-Party Assets & Components", private_md)
        self.assertEqual(find_unresolved_placeholders(private_md), [])

    def test_detect_license_kind_covers_all_states(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            repo = Path(tmp_dir)
            self.assertEqual(detect_license_kind(repo), "missing")
            (repo / "LICENSE").write_text("", encoding="utf-8")
            self.assertEqual(detect_license_kind(repo), "empty")
            (repo / "LICENSE").write_text("Apache License 2.0", encoding="utf-8")
            self.assertEqual(detect_license_kind(repo), "other")
            (repo / "LICENSE").write_text("All rights reserved.", encoding="utf-8")
            self.assertEqual(detect_license_kind(repo), "proprietary")

    def test_audit_repo_governance_reports_license_mismatch_and_clean_state(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            repo = Path(tmp_dir)
            (repo / "README.md").write_text("# Demo\nSee LICENSE.txt\n", encoding="utf-8")
            (repo / "package.json").write_text(
                json.dumps({"name": "demo", "license": "ISC"}),
                encoding="utf-8",
            )

            dirty = audit_repo_governance(repo)
            self.assertFalse(dirty.is_clean)
            self.assertTrue(any("LICENSE.txt" in issue for issue in dirty.issues))
            self.assertTrue(any("Missing CHANGELOG.md" in issue for issue in dirty.issues))
            self.assertTrue(any("LICENSE is missing" in issue for issue in dirty.issues))

            (repo / "README.md").write_text("# Demo\nSee LICENSE\n", encoding="utf-8")
            (repo / "CHANGELOG.md").write_text(
                render_changelog_starter(project_name="Demo", templates_dir=self.templates_dir),
                encoding="utf-8",
            )
            (repo / "LICENSE").write_text(
                render_license(project_name="Demo", license_kind="mit", templates_dir=self.templates_dir),
                encoding="utf-8",
            )
            (repo / "package.json").write_text(
                json.dumps({"name": "demo", "license": "MIT"}),
                encoding="utf-8",
            )

            clean = audit_repo_governance(repo)
            self.assertTrue(clean.is_clean)
            self.assertEqual(clean.license_kind, "mit")

    def test_write_rendered_file_respects_dry_run_and_idempotency(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            target = Path(tmp_dir) / "LICENSE"
            with patch("core.templates.is_dry_run", return_value=True):
                self.assertEqual(write_rendered_file(target, "MIT\n"), "dry-run")
                self.assertFalse(target.exists())

            with patch("core.templates.is_dry_run", return_value=False):
                self.assertEqual(write_rendered_file(target, "MIT\n"), "written")
                self.assertEqual(write_rendered_file(target, "MIT\n"), "noop")

    def test_run_templates_workflow_audit_and_scaffold_paths(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            repo = Path(tmp_dir) / "sample-repo"
            repo.mkdir()
            with patch("core.templates.resolve_templates_dir", return_value=str(self.templates_dir)), patch(
                "core.templates.iter_git_repositories",
                return_value=[("sample-repo", str(repo))],
            ), patch("core.templates.console.print"):
                with patch("core.templates.Prompt.ask", return_value="1"):
                    run_templates_workflow([tmp_dir])

                with patch(
                    "core.templates.Prompt.ask",
                    side_effect=["2", "1", "Sample Repo", "mit", "public", "Sample description"],
                ), patch(
                    "core.templates.ask_yes_no",
                    side_effect=[True, True, True],
                ), patch("core.templates.is_dry_run", return_value=False):
                    run_templates_workflow([tmp_dir])

            self.assertTrue((repo / "LICENSE").is_file())
            self.assertTrue((repo / "CHANGELOG.md").is_file())
            self.assertTrue((repo / "README.md").is_file())


if __name__ == "__main__":
    unittest.main()
