import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from core.templates import (
    audit_repo_governance,
    find_unresolved_placeholders,
    render_changelog_starter,
    render_license,
    render_readme,
    render_template,
    write_rendered_file,
)

DEV_PLATFORM_TEMPLATES = Path(__file__).resolve().parent.parent.parent / "dev-platform" / "templates"


class TemplatesTests(unittest.TestCase):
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
            templates_dir=DEV_PLATFORM_TEMPLATES,
        )
        self.assertIn("MIT License", mit)
        self.assertIn("Copyright (c) 2026 Nabil Labrazi", mit)
        self.assertEqual(find_unresolved_placeholders(mit), [])

        prop = render_license(
            project_name="Argan d'ici",
            license_kind="proprietary",
            year=2026,
            copyright_holder="Nabil Labrazi",
            templates_dir=DEV_PLATFORM_TEMPLATES,
        )
        self.assertIn("Argan d'ici — Proprietary License", prop)
        self.assertIn("Copyright (c) 2026 Nabil Labrazi. All rights reserved.", prop)
        self.assertEqual(find_unresolved_placeholders(prop), [])

    def test_render_changelog_starter_uses_keep_a_changelog(self) -> None:
        content = render_changelog_starter(
            project_name="MCP Hub",
            templates_dir=DEV_PLATFORM_TEMPLATES,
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
            templates_dir=DEV_PLATFORM_TEMPLATES,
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
            templates_dir=DEV_PLATFORM_TEMPLATES,
        )
        self.assertIn("private-shield", private_md)
        self.assertIn("linkedin-shield", private_md)
        self.assertNotIn("github-shield", private_md)
        self.assertNotIn("stars-shield", private_md)
        self.assertIn("external contributions", private_md.lower())
        self.assertIn("Third-Party Assets & Components", private_md)
        self.assertEqual(find_unresolved_placeholders(private_md), [])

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
                render_changelog_starter(project_name="Demo", templates_dir=DEV_PLATFORM_TEMPLATES),
                encoding="utf-8",
            )
            (repo / "LICENSE").write_text(
                render_license(project_name="Demo", license_kind="mit", templates_dir=DEV_PLATFORM_TEMPLATES),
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


if __name__ == "__main__":
    unittest.main()
