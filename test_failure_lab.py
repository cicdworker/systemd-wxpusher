"""Test the synthetic plan only. No systemd runtime or local unit files."""

from pathlib import Path
import runpy
import unittest


lab = runpy.run_path(str(Path(__file__).with_name("failure_lab.py")))
inspect_plan = lab["inspect_plan"]
LINK, BASE, DROP_IN = (lab[name] for name in ("LINK", "BASE", "DROP_IN"))


class PlanTest(unittest.TestCase):
    def test_nine_scenarios(self):
        expected = [
            ((), "no-failure"),
            ((), "no-link"),
            (("preview",), "preview-only"),
            (("send",), "send-configured"),
            (("preview", "send"), "retained-preview"),
            (("send",), "isolated"),
            (("send",), "no-credential"),
            ((), "no-command"),
            (("send", "send"), "repeated-send"),
        ]
        self.assertEqual(len(lab["CASES"]), len(expected))
        for case, result in zip(lab["CASES"], expected):
            with self.subTest(label=case[0]):
                self.assertEqual(inspect_plan(*case[1:]), result)

    def test_only_complete_drop_in_gives_a_single_configured_send(self):
        self.assertEqual(len(DROP_IN), 4)
        for mask in range(16):
            selected = tuple(line for i, line in enumerate(DROP_IN) if mask & (1 << i))
            verdict = inspect_plan(LINK, BASE + selected)[1]
            with self.subTest(mask=mask):
                self.assertEqual(verdict == "send-configured", mask == 15)

    def test_later_reset_clears_all_earlier_commands(self):
        updated = BASE + DROP_IN + ("ExecStart=", lab["PREVIEW"])
        self.assertEqual(inspect_plan(LINK, updated), (("preview",), "preview-only"))

    def test_unknown_command_is_not_evaluated_or_echoed(self):
        for value in ("ExecStart=unknown-command", "Restart=always"):
            self.assertEqual(inspect_plan(LINK, BASE + (value,)), ((), "unknown"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
