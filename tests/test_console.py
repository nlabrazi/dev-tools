import io
import os
import unittest
from unittest.mock import patch

from rich.console import Console

from utils.console import (
    ask_console_command,
    clear_screen,
    print_status,
    reveal_text,
    wait_for_menu,
    resolve_console_command,
    ui_banner,
    ui_command_bar,
    ui_panel,
    ui_step_line,
    ui_table,
)


class ConsoleUiTests(unittest.TestCase):
    def test_ui_panel_renders_shared_title_and_content(self) -> None:
        buffer = io.StringIO()
        console = Console(file=buffer, force_terminal=False, color_system=None, width=80)

        console.print(
            ui_panel(
                "No source file was modified.",
                title="Cancelled",
                tone="warning",
                compact=True,
            )
        )

        output = buffer.getvalue()
        self.assertIn("Cancelled", output)
        self.assertIn("No source file was modified.", output)

    def test_ui_table_renders_title_caption_and_rows(self) -> None:
        buffer = io.StringIO()
        console = Console(file=buffer, force_terminal=False, color_system=None, width=80)
        table = ui_table(
            title="Step 2/2 · Scope",
            caption="Choose one scope.",
        )
        table.add_column("Key")
        table.add_column("Scope")
        table.add_row("1", "Current changes")

        console.print(table)

        output = buffer.getvalue()
        self.assertIn("Step 2/2 · Scope", output)
        self.assertIn("Current changes", output)
        self.assertIn("Choose one scope.", output)

    def test_redirected_streams_and_transcript_mode_do_not_clear_pause_or_animate(self) -> None:
        for output_tty, input_tty, no_clear in [
            (False, True, ""), (True, False, ""), (True, True, "1"),
        ]:
            with self.subTest(output=output_tty, input=input_tty, no_clear=no_clear):
                stream = io.StringIO()
                out = Console(file=stream, force_terminal=True, force_interactive=True, color_system=None)
                with patch.object(stream, "isatty", return_value=output_tty), patch(
                    "sys.stdin.isatty", return_value=input_tty
                ), patch.dict(os.environ, {"TERM": "xterm", "DEVTOOLS_NO_CLEAR": no_clear}), patch(
                    "utils.console.time.sleep"
                ) as sleep, patch("builtins.input") as read:
                    self.assertFalse(clear_screen(out))
                    reveal_text("A [red]literal[/] preview", out)
                    wait_for_menu(out)
                self.assertEqual(stream.getvalue(), "A [red]literal[/] preview\n")
                sleep.assert_not_called()
                read.assert_not_called()

    def test_interactive_result_can_disable_motion_independently_of_navigation(self) -> None:
        for motion_disabled in ("0", "1"):
            with self.subTest(motion_disabled=motion_disabled):
                stream = io.StringIO()
                out = Console(file=stream, force_terminal=True, force_interactive=True, color_system=None)
                message = "écrire [changes] " * 4 + "\n" + ("- abc\n" * 1000)
                with patch.object(stream, "isatty", return_value=True), patch(
                    "sys.stdin.isatty", return_value=True
                ), patch.dict(os.environ, {"TERM": "xterm", "DEVTOOLS_NO_CLEAR": "", "DEVTOOLS_NO_ANIMATION": motion_disabled}), patch(
                    "utils.console.time.sleep"
                ) as sleep, patch("builtins.input") as read, patch.object(out, "clear") as clear:
                    reveal_text(message, out)
                    self.assertEqual(stream.getvalue(), message + "\n")
                    wait_for_menu(out)
                    self.assertTrue(clear_screen(out))
                read.assert_called_once()
                clear.assert_called_once()
                self.assertEqual(sleep.call_count, 4 if motion_disabled == "0" else 0)
                self.assertLessEqual(sum(call.args[0] for call in sleep.call_args_list), 0.1)

    def test_semantic_feedback_keeps_labels_with_or_without_color(self) -> None:
        for colors in ("standard", None):
            buffer = io.StringIO()
            out = Console(file=buffer, force_terminal=True, no_color=False, color_system=colors, width=80)
            for tone, label, ansi in [
                ("success", "OK", "32"), ("warning", "Warning", "33"),
                ("danger", "Error", "31"), ("info", "Info", "36"),
            ]:
                with self.subTest(colors=colors, tone=tone), patch("utils.console.console", out):
                    print_status("[red]literal[/]", tone)
                    output = buffer.getvalue()
                    self.assertIn(label, output)
                    self.assertIn("[red]literal[/]", output)
                    if colors:
                        self.assertIn(f"\x1b[1;{ansi}m{label}", output)
                    else:
                        self.assertNotIn("\x1b", output)

    def test_banner_command_bar_step_line_and_prompt(self) -> None:
        buffer = io.StringIO()
        console = Console(file=buffer, force_terminal=False, color_system=None, width=100)

        console.print(ui_banner("argandici", mode="PROD", status_items=["staging (propre)", "Renovate OK"]))
        console.print(ui_command_bar([("1", "Renovate"), ("2", "Bump"), ("q", "Retour")]))
        console.print(ui_step_line("Biome Check", status="OK", detail="18 files"))
        console.print(ui_step_line("Vitest", status="FAIL", detail="1 failed"))

        output = buffer.getvalue()
        self.assertIn("DEV-TOOLS", output)
        self.assertIn("argandici", output)
        self.assertIn("[1] Renovate", output)
        self.assertIn("[2] Bump", output)
        self.assertIn("Biome Check", output)
        self.assertIn("FAIL", output)

        aliases = {"bump": "2", "quit": "q"}
        self.assertEqual(resolve_console_command("BUMP", valid_choices={"1", "2", "q"}, aliases=aliases), "2")
        self.assertEqual(resolve_console_command("", valid_choices={"1", "2", "q"}, default="q"), "q")
        self.assertIsNone(resolve_console_command("unknown", valid_choices={"1", "2", "q"}, aliases=aliases))

        with patch("builtins.input", side_effect=["nope", "bump"]):
            choice = ask_console_command(
                "argandici",
                valid_choices={"1", "2", "q"},
                aliases=aliases,
                target_console=console,
            )
        self.assertEqual(choice, "2")
        self.assertIn("Commande inconnue", buffer.getvalue())


if __name__ == "__main__":
    unittest.main()
