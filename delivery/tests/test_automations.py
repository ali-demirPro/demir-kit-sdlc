"""Tests for Orca automation templates."""

from __future__ import annotations

import importlib.util
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "delivery" / "scripts"
sys.path.insert(0, str(SCRIPTS))

spec = importlib.util.spec_from_file_location("automations", SCRIPTS / "automations.py")
automations = importlib.util.module_from_spec(spec)
assert spec.loader is not None
spec.loader.exec_module(automations)


class AutomationTests(unittest.TestCase):
    def test_templates_exist(self) -> None:
        names = {path.stem for path in automations.TEMPLATES.glob("*.y*ml")}
        expected = {
            "stale-lease",
            "weekly-doctor",
            "pr-queue",
            "weekly-report",
            "weekly-audit",
            "head-of-product",
            "architect-watch",
            "design-watch",
            "marketing-watch",
            "approval-sweep",
            "worktree-hygiene",
            "fleet-learnings",
        }
        self.assertTrue(expected.issubset(names))

    def test_templates_have_category_and_owner_role(self) -> None:
        for path in automations.TEMPLATES.glob("*.y*ml"):
            template = automations.load_template(path.stem)
            self.assertTrue(template.get("category"), f"{path.name} missing category")
            self.assertTrue(template.get("owner_role"), f"{path.name} missing owner_role")
            self.assertTrue(template.get("goal"), f"{path.name} missing goal")
            command = automations.create_command(template, enable=False)
            self.assertIn("--disabled", command)

    def test_create_is_disabled_by_default(self) -> None:
        command = automations.create_command(
            {
                "name": "t",
                "trigger": "daily",
                "prompt": "p",
                "provider": "opencode2",
            },
            enable=False,
        )
        self.assertIn("--disabled", command)
        self.assertNotIn("--enabled", command)

    def test_enable_removes_disabled(self) -> None:
        command = automations.create_command(
            {
                "name": "t",
                "trigger": "daily",
                "prompt": "p",
                "provider": "opencode2",
            },
            enable=True,
        )
        self.assertNotIn("--disabled", command)

    def test_missing_field_rejected(self) -> None:
        with self.assertRaises(RuntimeError):
            automations.create_command({"name": "t"}, enable=False)

    def test_template_loads_and_is_disabled(self) -> None:
        template = automations.load_template("stale-lease")
        self.assertEqual(template["provider"], "opencode2")
        command = automations.create_command(template, enable=False)
        self.assertIn("--precheck", command)

    def test_bot_template_passes_bot_model_and_effort(self) -> None:
        template = automations.load_template("head-of-product")
        command = automations.create_command(template, enable=False)
        self.assertIn("--bot", command)
        self.assertIn("Pilot", command)
        self.assertIn("--model", command)
        self.assertIn("grok-4.7", command)
        self.assertIn("--effort", command)
        self.assertIn("medium", command)


if __name__ == "__main__":
    unittest.main()
