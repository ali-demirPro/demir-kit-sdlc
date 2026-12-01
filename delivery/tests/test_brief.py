"""Tests for the compact per-checkpoint brief."""

from __future__ import annotations

import contextlib
import hashlib
import importlib.util
import io
import json
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import yaml

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "delivery" / "scripts"
sys.path.insert(0, str(SCRIPTS))

import context_metrics  # noqa: E402
import cp_close  # noqa: E402
import doctor  # noqa: E402
import review_record  # noqa: E402

spec = importlib.util.spec_from_file_location("brief", SCRIPTS / "brief.py")
brief = importlib.util.module_from_spec(spec)
assert spec.loader is not None
spec.loader.exec_module(brief)

SEAL = {
    "epic": 141,
    "intent": "Bağlam bütçesi ve CP brief.",
    "surfaces": ["kit.docs"],
    "reference": {"paths": ["delivery/scripts/brief.py"]},
    "acceptance_criteria": [
        {"id": "AC-1", "text": "Politika eklenir."},
        {"id": "AC-2", "text": "Spec kısalır."},
        {"id": "AC-3", "text": "Yalnız ikinci CP."},
    ],
    "risk": {"level": "medium"},
    "tests_plan": [
        {
            "checkpoint_id": "CP-1",
            "cases": [
                {"id": "T-1", "ac": "AC-1", "text": "Dosya var.", "check": "doc"},
                {"id": "T-2", "ac": "AC-2", "text": "Spec kısa.", "check": "unit"},
            ],
        },
        {
            "checkpoint_id": "CP-2",
            "cases": [
                {"id": "T-3", "ac": "AC-3", "text": "İkinci CP.", "check": "unit"},
            ],
        },
    ],
    "checkpoints": [
        {"id": "CP-1", "title": "Politika", "gates": {"behavior": True}},
        {
            "id": "CP-2",
            "title": "Spec",
            "depends_on": ["CP-1"],
            "gates": {"behavior": True, "ui": True},
        },
        {"id": "CP-3", "title": "Case yok", "gates": {"behavior": True}},
    ],
}


CONFIG_SEAL = {
    "demir_kit_version": "2",
    "epic": 288,
    "entry": {"kind": "feature"},
    "factory": {"profile": "kit-internal"},
    "intent": "config banner",
    "surfaces": ["kit.docs"],
    "reference": {"paths": ["delivery/scripts/brief.py"]},
    "acceptance_criteria": [{"id": "AC-1", "text": "config"}],
    "risk": {"level": "medium"},
    "tests_plan": [
        {
            "checkpoint_id": "CP-1",
            "cases": [
                {"id": "T-1", "ac": "AC-1", "text": "config", "check": "unit"}
            ],
        }
    ],
    "checkpoints": [
        {"id": "CP-1", "title": "config", "gates": {"behavior": True}}
    ],
}


def config_body(seal: dict | None = None) -> str:
    payload = CONFIG_SEAL if seal is None else seal
    return (
        "```yaml demir-kit\n"
        + yaml.safe_dump(payload, sort_keys=False)
        + "```"
    )


class ConfigTests(unittest.TestCase):
    """Effective configuration banner (issue 313)."""

    def run_brief(
        self,
        argv,
        index_path=None,
        title="config",
        seal=None,
        patch_repo=True,
        context_root=None,
        set_context_root=True,
    ):
        issue = json.dumps(
            {
                "title": title,
                "body": config_body(seal),
                "labels": [],
            }
        )
        out = io.StringIO()
        err = io.StringIO()
        with contextlib.ExitStack() as stack:
            runtime = stack.enter_context(tempfile.TemporaryDirectory())
            stack.enter_context(patch.dict(os.environ, {}))
            if set_context_root:
                os.environ["DEMIR_KIT_CONTEXT_ROOT"] = str(
                    context_root if context_root is not None else runtime
                )
            else:
                os.environ.pop("DEMIR_KIT_CONTEXT_ROOT", None)
            if patch_repo:
                stack.enter_context(
                    patch.object(brief, "repo_name", return_value="x/y")
                )
            stack.enter_context(patch.object(brief, "gh", return_value=issue))
            if index_path is not None:
                stack.enter_context(
                    patch.object(brief, "index_file", return_value=index_path)
                )
            stack.enter_context(patch.object(sys, "argv", ["brief.py", *argv]))
            stack.enter_context(contextlib.redirect_stdout(out))
            stack.enter_context(contextlib.redirect_stderr(err))
            code = brief.main()
        return code, out.getvalue(), err.getvalue()

    def write_index(self, directory, entries, version=1) -> Path:
        path = Path(directory) / "index.yaml"
        path.write_text(
            yaml.safe_dump(
                {"version": version, "entries": entries}, sort_keys=False
            ),
            encoding="utf-8",
        )
        return path

    def parse_config(self, text: str) -> dict:
        lines = text.splitlines()
        self.assertEqual(lines[0], "config:")
        result: dict[str, str] = {}
        for line in lines[1:]:
            if not line.startswith("  "):
                break
            key, _, value = line.strip().partition(": ")
            result[key] = value
        return result

    def default_seal(self) -> dict:
        return {
            **CONFIG_SEAL,
            "entry": {},
            "surfaces": ["other"],
        }

    def test_config_block_matches_json(self) -> None:
        code, plain, err = self.run_brief(["313"])
        self.assertEqual(code, 0, err)
        config = self.parse_config(plain)
        digest = hashlib.sha256(
            (ROOT / "delivery" / "registry.yaml").read_bytes()
        ).hexdigest()
        self.assertEqual(config["registry_sha256"], digest)
        self.assertEqual(config["path"], "pure_technical")
        self.assertEqual(config["path_source"], "signal")
        self.assertEqual(config["index_version"], "1")
        self.assertIn("delivery/policies/context-budget.md", config["policies"])
        self.assertIn("delivery/policies/quality-gates.md", config["policies"])

        json_code, json_out, _ = self.run_brief(["313", "--json"])
        self.assertEqual(json_code, 0)
        payload = json.loads(json_out)
        self.assertEqual(payload["config"]["registry_sha256"], digest)
        self.assertEqual(payload["config"]["path"], "pure_technical")
        self.assertEqual(payload["config"]["path_source"], "signal")
        self.assertEqual(payload["config"]["index_version"], "1")
        self.assertEqual(payload["config"]["policies"], config["policies"].split(", "))

    def test_armed_indexing_and_unarmed(self) -> None:
        entries = [
            {
                "surface": "kit.docs",
                "path": "delivery/scripts/brief.py",
                "tags": ["brief"],
                "weight": 2,
            }
        ]
        with tempfile.TemporaryDirectory() as tmp:
            index = self.write_index(tmp, entries)
            code, out, _ = self.run_brief(["313", "--route"], index)
        self.assertEqual(code, 0)
        self.assertRegex(out, r"armed: path pure_technical, route \d+")
        self.assertIn("indexing: v1", out)
        self.assertNotIn("unarmed:", out)

        code, out, _ = self.run_brief(["313"])
        self.assertEqual(code, 0)
        self.assertIn("armed: path pure_technical", out)
        self.assertNotIn("indexing:", out)
        self.assertIn("unarmed: route tuketilmedi", out)

        missing = ROOT / "delivery" / "context" / "yok-boyle-index.yaml"
        code, out, _ = self.run_brief(["313", "--route"], missing)
        self.assertEqual(code, 0)
        self.assertNotIn("indexing:", out)
        self.assertIn("unarmed: index yok", out)
        self.assertIn("fallback: index yok", out)

        code, out, _ = self.run_brief(
            ["313"], title="unrelated title", seal=self.default_seal()
        )
        self.assertEqual(code, 0)
        self.assertIn("fallback: path default", out)
        self.assertIn("unarmed: path default; route tuketilmedi", out)
        self.assertFalse(
            any(line.startswith("armed:") for line in out.splitlines())
        )

    def test_silent_fallbacks_become_warnings(self) -> None:
        code, out, _ = self.run_brief(
            ["313"], title="unrelated title", seal=self.default_seal()
        )
        self.assertEqual(code, 0)
        self.assertIn("fallback: path default", out)

        with patch.object(
            brief.profiles,
            "compose",
            side_effect=ValueError("profil bulunamadı: yok"),
        ):
            data = brief.build_brief(
                brief.routing.load_registry(ROOT),
                313,
                "config",
                config_body(),
                {"agent-approved"},
            )
        text = brief.render(data)
        self.assertIn(
            "fallback: profiles compose (profil bulunamadı: yok)", text
        )

        brief.resolver.reset_fallbacks()
        with tempfile.TemporaryDirectory() as tmp:
            empty = Path(tmp) / "empty.yaml"
            empty.write_text("", encoding="utf-8")
            self.assertEqual(brief.resolver.load_yaml(empty), {})
            self.assertTrue(
                any("yaml" in item for item in brief.resolver.fallbacks())
            )
            with patch.object(
                brief.resolver,
                "load_capabilities",
                side_effect=lambda: brief.resolver.load_yaml(empty),
            ):
                data = brief.build_brief(
                    brief.routing.load_registry(ROOT),
                    313,
                    "config",
                    config_body(),
                    {"agent-approved"},
                )
        self.assertIn(f"fallback: yaml {empty}", brief.render(data))

        with patch.object(brief, "project_ecosystem", return_value={}), patch.object(
            brief, "project_priorities", return_value={}
        ):
            code, out, _ = self.run_brief(["313"])
        self.assertEqual(code, 0)
        self.assertIn("fallback: ecosystem yok", out)
        self.assertIn("fallback: priorities yok", out)

    def test_invalid_index_version_matches_route(self) -> None:
        entries = [
            {
                "surface": "kit.docs",
                "path": "delivery/scripts/brief.py",
                "tags": ["brief"],
                "weight": 2,
            }
        ]
        with tempfile.TemporaryDirectory() as tmp:
            index = self.write_index(tmp, entries, version=9)
            code, out, _ = self.run_brief(["313"], index)
            self.assertEqual(code, 0)
            config = self.parse_config(out)
            self.assertEqual(config["index_version"], "yok")
            self.assertIn("fallback: index surumu gecersiz", out)
            self.assertNotIn("indexing:", out)

            json_code, json_out, _ = self.run_brief(["313", "--json"], index)
            self.assertEqual(json_code, 0)
            payload = json.loads(json_out)
            self.assertEqual(payload["config"]["index_version"], "yok")
            self.assertIn("index surumu gecersiz", payload["fallbacks"])

            route_code, _, err = self.run_brief(["313", "--route"], index)
            self.assertEqual(route_code, 2)
            self.assertIn("version 1", err)

    def test_entry_kind_is_armed_source(self) -> None:
        seal = {
            **CONFIG_SEAL,
            "entry": {"kind": "feature"},
            "surfaces": ["other"],
            "intent": "zzz",
        }
        code, out, _ = self.run_brief(["313"], title="zzz", seal=seal)
        self.assertEqual(code, 0)
        config = self.parse_config(out)
        self.assertEqual(config["path"], "ui_feature")
        self.assertEqual(config["path_source"], "entry")
        self.assertIn("armed: path ui_feature", out)
        self.assertNotIn("unarmed: path default", out)
        self.assertNotIn("fallback: path default", out)

    def test_missing_ecosystem_still_prints_banner(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, patch.object(
            brief.routing, "project_root", return_value=Path(tmp)
        ), patch.object(brief, "project_ecosystem", return_value={}), patch.object(
            brief, "project_priorities", return_value={}
        ):
            code, out, _ = self.run_brief(["313"], patch_repo=False)
        self.assertEqual(code, 0)
        self.assertTrue(out.startswith("config:\n"))
        self.assertIn("fallback: ecosystem yok", out)
        self.assertIn("fallback: priorities yok", out)

    def test_meta_path_uses_the_storage_root(self) -> None:
        """Brief metadata follows the one storage-root resolver (issue 321)."""
        with tempfile.TemporaryDirectory() as main_dir, tempfile.TemporaryDirectory() as worktree_dir:
            main = Path(main_dir).resolve()
            worktree = Path(worktree_dir).resolve()
            with patch.object(
                brief.context_metrics, "storage_root", return_value=main
            ), patch.object(brief.routing, "project_root", return_value=worktree):
                index = Path(main_dir) / "index.yaml"
                index.write_text(
                    yaml.safe_dump(
                        {
                            "version": 1,
                            "entries": [
                                {
                                    "surface": "kit.docs",
                                    "path": "delivery/policies/context-budget.md",
                                    "tags": ["context"],
                                    "weight": 6,
                                }
                            ],
                        },
                        sort_keys=False,
                    ),
                    encoding="utf-8",
                )
                code, out, err = self.run_brief(
                    ["321", "--cp", "CP-1"], index_path=index, set_context_root=False
                )
            self.assertEqual(code, 0, err)
            self.assertIn("CP brief — CP-1", out)
            meta = main / ".kit" / "brief-321-CP-1.json"
            self.assertTrue(meta.is_file())
            payload = json.loads(meta.read_text(encoding="utf-8"))
            self.assertEqual((payload["issue"], payload["cp"]), (321, "CP-1"))
            self.assertFalse((worktree / ".kit").exists())


class LocalDensityTests(unittest.TestCase):
    """T-1/T-3: `.kit/local.yaml` docs.density brief'e yansır (issue 328)."""

    SEAL = {**CONFIG_SEAL, "risk": {"level": "high"}}

    def write_local(self, root: Path) -> None:
        (root / ".kit").mkdir(parents=True)
        (root / ".kit" / "local.yaml").write_text(
            "docs:\n  density: terse\n"
            "process:\n  rigor: minimal\n"
            "risk:\n  level: low\n"
            "routing:\n  evidence_reviewers: 0\n",
            encoding="utf-8",
        )

    def run_main(self, argv: list[str], body: str):
        issue = json.dumps({"title": "config", "body": body, "labels": []})
        out = io.StringIO()
        with patch.object(brief, "repo_name", return_value="x/y"), patch.object(
            brief, "gh", return_value=issue
        ), patch.object(
            sys, "argv", ["brief.py", *argv]
        ), contextlib.redirect_stdout(
            out
        ):
            code = brief.main()
        return code, out.getvalue()

    def test_density_reaches_json_and_markdown(self) -> None:
        body = config_body(self.SEAL)
        baseline = brief.build_brief(
            brief.routing.load_registry(ROOT), 328, "config", body, set()
        )
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.write_local(root)
            with patch.object(brief.routing, "project_root", return_value=root):
                json_code, json_out = self.run_main(["328", "--json"], body)
                plain_code, plain_out = self.run_main(["328"], body)
        self.assertEqual((json_code, plain_code), (0, 0))
        payload = json.loads(json_out)
        self.assertEqual(payload["docs_density"]["value"], "terse")
        self.assertEqual(payload["docs_density"]["source"], ".kit/local.yaml")
        self.assertIn("docs density: terse (source: .kit/local.yaml)", plain_out)
        # Kilitli process.rigor/risk.level kişisel dosyadan risk ve reviewer
        # çıktısını değiştiremez.
        self.assertEqual(payload["risk"], baseline["risk"])
        self.assertEqual(payload["human_gates"], baseline["human_gates"])
        self.assertEqual(payload["risk_floor"], baseline["risk_floor"])
        self.assertEqual(
            brief.routing.evidence_reviewers({"behavior": True}, payload["risk"]),
            brief.routing.evidence_reviewers({"behavior": True}, baseline["risk"]),
        )

    def test_invalid_rigor_warning_reaches_json_and_markdown(self) -> None:
        """T-2: fallback docs.density uyarısı brief JSON ve markdown'da görünür."""
        body = config_body(self.SEAL)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "kit.config.yaml").write_text(
                "process:\n  rigor: turbo\n", encoding="utf-8"
            )
            with patch.object(brief.routing, "project_root", return_value=root):
                json_code, json_out = self.run_main(["328", "--json"], body)
                plain_code, plain_out = self.run_main(["328"], body)
        self.assertEqual((json_code, plain_code), (0, 0))
        density = json.loads(json_out)["docs_density"]
        self.assertEqual(density["source"], "fallback")
        self.assertTrue(density.get("warning"), density)
        self.assertIn("turbo", density["warning"])
        self.assertIn("docs density: balanced (source: fallback)", plain_out)
        self.assertIn("uyarı:", plain_out)
        self.assertIn("turbo", plain_out)


class CpBriefTests(unittest.TestCase):
    def test_brief_is_compact_and_scoped(self) -> None:
        text = brief.render_cp_brief(
            {"issue": 142, "risk": "medium"}, SEAL, "CP-1"
        )
        self.assertLess(len(text), 6000)
        self.assertIn("CP brief — CP-1", text)
        self.assertIn("AC-1", text)
        self.assertNotIn("AC-3: Yalnız ikinci CP", text)
        self.assertIn("T-1 (AC-1, doc)", text)
        self.assertNotIn("T-3", text)
        self.assertIn("delivery/scripts/brief.py", text)
        self.assertIn("gate.sh --issue 142 --checkpoint CP-1", text)
        self.assertIn("demir-kit-evidence", text)
        self.assertIn("okuma sınırı", text)
        self.assertIn("path#section", text)

    def test_prefix_uses_vendored_gate(self) -> None:
        text = brief.render_cp_brief(
            {"issue": 35, "risk": "medium"}, SEAL, "CP-1", "demir-kit/"
        )
        self.assertIn(
            "./demir-kit/delivery/scripts/gate.sh --issue 35 --checkpoint CP-1",
            text,
        )

    def test_designer_role_for_ui_gate(self) -> None:
        text = brief.render_cp_brief(
            {"issue": 142, "risk": "medium"}, SEAL, "CP-2"
        )
        self.assertIn("Rol: designer", text)
        self.assertIn("ui_visual", text)

    def test_high_risk_skeleton_follows_reviewers(self) -> None:
        text = brief.render_cp_brief(
            {"issue": 142, "risk": "high"},
            SEAL,
            "CP-1",
            gates={"behavior": True, "architect": True, "commercial": True},
            risk="high",
        )
        self.assertIn("reviewer_a: approved, reviewer_b: approved", text)
        self.assertIn("architect: approved", text)
        self.assertIn("commercial: approved", text)
        self.assertIn("human: approved", text)
        self.assertIn("Gate: behavior, architect, commercial", text)

    def test_critical_cp_platform_gate_adds_human_second(self) -> None:
        text = brief.render_cp_brief(
            {"issue": 142, "risk": "critical"},
            SEAL,
            "CP-1",
            gates={"behavior": True, "platform": True},
            risk="critical",
        )
        self.assertIn("platform: pass", text)
        self.assertIn("human_second: approved", text)
        self.assertIn("platform", text.split("Kanıt")[0])

    def test_profile_platform_gate_at_medium(self) -> None:
        text = brief.render_cp_brief(
            {"issue": 142, "risk": "medium"},
            SEAL,
            "CP-1",
            gates={"behavior": True},
            risk="medium",
            profile_gates={"platform": True},
        )
        self.assertIn("platform: pass", text)
        self.assertNotIn("platform: approved", text)

    def test_profile_gates_follow_project_packs(self) -> None:
        with patch.object(
            brief.profiles, "compose", return_value={"platform_packs": ["apple"]}
        ):
            gates = brief.profiles.gates_for(Path("/tmp"), "kit-internal")
        self.assertTrue(gates.get("platform"))

    def test_profile_gates_from_seal_packs_and_extra_gates(self) -> None:
        with patch.object(
            brief.profiles,
            "load_profile",
            return_value={"platform_packs": ["apple"], "extra_gates": ["architect"]},
        ), patch.object(brief.profiles, "compose", return_value={}):
            gates = brief.profiles.gates_for(Path("/tmp"), "ios-app")
        self.assertTrue(gates.get("platform"))
        self.assertTrue(gates.get("architect"))

    def test_profile_gates_from_project_extra_gates(self) -> None:
        with patch.object(
            brief.profiles,
            "compose",
            return_value={"platform_packs": [], "extra_gates": ["human"]},
        ):
            gates = brief.profiles.gates_for(Path("/tmp"))
        self.assertTrue(gates.get("human"))
        self.assertTrue(gates.get("platform"))

    def test_brief_without_evidence_for_review(self) -> None:
        text = brief.render_cp_brief(
            {"issue": 142, "risk": "medium"},
            SEAL,
            "CP-1",
            include_evidence=False,
        )
        self.assertNotIn("demir-kit-evidence", text)
        self.assertIn("AC (bu CP)", text)

    def test_case_less_cp_does_not_invent_tests(self) -> None:
        text = brief.render_cp_brief(
            {"issue": 142, "risk": "medium"}, SEAL, "CP-3"
        )
        self.assertNotIn("AC-1:", text)
        self.assertNotIn("T-1", text)
        self.assertNotIn("demir-kit-evidence", text)
        self.assertIn("seal'i düzelt", text)

    def test_medium_human_gate_adds_human(self) -> None:
        text = brief.render_cp_brief(
            {"issue": 142, "risk": "medium"},
            SEAL,
            "CP-1",
            gates={"behavior": True, "human": True},
            risk="medium",
        )
        self.assertIn("human: approved", text)

    def test_ui_gate_adds_ui_pass(self) -> None:
        text = brief.render_cp_brief(
            {"issue": 142, "risk": "medium"}, SEAL, "CP-2"
        )
        self.assertIn("ui: pass", text)

    def test_skeleton_matches_routing_reviewers(self) -> None:
        gates = {"behavior": True, "ui": True}
        text = brief.render_cp_brief(
            {"issue": 142, "risk": "medium"},
            SEAL,
            "CP-2",
            gates=gates,
            risk="medium",
        )
        for role in brief.routing.evidence_reviewers(gates, "medium"):
            self.assertIn(role, text)

    def test_unknown_checkpoint_fails(self) -> None:
        with self.assertRaises(ValueError):
            brief.render_cp_brief({"issue": 142}, SEAL, "CP-9")


class BriefMetaTests(unittest.TestCase):
    """Machine metadata for context metrics (issue 321)."""

    def test_meta_path_writes_deterministic_metadata(self) -> None:
        control = {
            "armed": ["path pure_technical", "cp CP-1"],
            "unarmed": ["route tuketilmedi"],
            "fallbacks": ["ecosystem yok", "index yok"],
        }
        route = [
            {"class": "unknown", "path": "delivery/tests"},
            {"class": "retrieved", "path": "delivery/scripts/gate.py"},
        ]
        with tempfile.TemporaryDirectory() as tmp:
            meta = Path(tmp) / ".kit" / "brief-321-CP-1.json"
            brief.render_cp_brief(
                {"issue": 321, "risk": "medium"},
                SEAL,
                "CP-1",
                control=control,
                route=route,
                meta_path=meta,
            )
            self.assertTrue(meta.is_file())
            first = meta.read_text(encoding="utf-8")
            payload = json.loads(first)
            brief.render_cp_brief(
                {"issue": 321, "risk": "medium"},
                SEAL,
                "CP-1",
                control=control,
                route=route,
                meta_path=meta,
            )
            second = meta.read_text(encoding="utf-8")
            self.assertFalse((meta.parent / (meta.name + ".tmp")).exists())
        self.assertEqual(first, second)
        self.assertEqual(payload["issue"], 321)
        self.assertEqual(payload["cp"], "CP-1")
        self.assertEqual(payload["armed"], control["armed"])
        self.assertEqual(payload["unarmed"], control["unarmed"])
        self.assertEqual(payload["fallbacks"], control["fallbacks"])
        self.assertNotIn("brief_docs", payload)
        self.assertTrue(payload["selected_docs"])
        self.assertEqual(
            payload["selected_docs"], sorted(set(payload["selected_docs"]))
        )
        self.assertIn("delivery/scripts/brief.py", payload["selected_docs"])
        self.assertIn("delivery/scripts/gate.py", payload["selected_docs"])
        self.assertNotIn("delivery/tests", payload["selected_docs"])

    def test_non_list_control_values_are_omitted(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            meta = context_metrics.brief_meta_path(321, "CP-1", root)
            brief.render_cp_brief(
                {"issue": 321, "risk": "medium"},
                SEAL,
                "CP-1",
                control={
                    "armed": "no",
                    "unarmed": "route tuketilmedi",
                    "fallbacks": "index yok",
                },
                meta_path=meta,
            )
            payload = json.loads(meta.read_text(encoding="utf-8"))
            read = context_metrics.read_brief_meta(321, "CP-1", root)
            row = context_metrics.build_row(
                321, "CP-1", tokens=100, brief_meta=read, root=root
            )
        self.assertNotIn("armed", payload)
        self.assertNotIn("unarmed", payload)
        self.assertNotIn("fallbacks", payload)
        self.assertIsInstance(payload["selected_docs"], list)
        self.assertTrue(
            all(isinstance(item, str) for item in payload["selected_docs"])
        )
        self.assertEqual(row["armed"], "unknown")
        self.assertEqual(row["fallback_count"], "unknown")

    def test_unwritable_meta_path_still_returns_the_brief(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            blocker = Path(tmp) / "blocked"
            blocker.write_text("x", encoding="utf-8")
            meta = blocker / "brief-321-CP-1.json"
            stderr = io.StringIO()
            with contextlib.redirect_stderr(stderr):
                text = brief.render_cp_brief(
                    {"issue": 321, "risk": "medium"},
                    SEAL,
                    "CP-1",
                    meta_path=meta,
                )
        self.assertIn("CP brief — CP-1", text)
        self.assertIn("brief: metadata yazilamadi", stderr.getvalue())


class ReadClassTests(unittest.TestCase):
    """sink/window/retrieved/unknown labels in the CP brief (issue 311)."""

    def test_cp_brief_labels_three_classes(self) -> None:
        route = [
            {
                "class": "sink",
                "path": "delivery/scripts/brief.py",
                "source": "seal",
                "reason": "seal",
            },
            {
                "class": "retrieved",
                "path": "delivery/scripts/gate.py",
                "source": "index",
                "reason": "weight",
            },
        ]
        text = brief.render_cp_brief(
            {"issue": 311, "risk": "medium"},
            SEAL,
            "CP-1",
            docs=["delivery/agents/developer/ROLE.md"],
            route=route,
        )
        for tag in ("[sink]", "[window]", "[retrieved]"):
            self.assertIn(tag, text)
        self.assertIn("[window] delivery/agents/developer/ROLE.md", text)
        self.assertIn("[retrieved] delivery/scripts/gate.py", text)

    def test_unknown_is_visible_and_not_retrieved(self) -> None:
        route = [
            {"class": "sink", "path": "delivery/scripts/brief.py"},
            {"class": "mystery", "path": "delivery/plans/P2.yaml"},
        ]
        text = brief.render_cp_brief(
            {"issue": 311, "risk": "medium"}, SEAL, "CP-1", route=route
        )
        self.assertIn("[unknown] delivery/plans/P2.yaml", text)
        self.assertNotIn("[retrieved] delivery/plans/P2.yaml", text)

    def test_sink_limit_keeps_overflow_visible_as_unknown(self) -> None:
        seal = {
            **SEAL,
            "reference": {
                "paths": [f"delivery/scripts/module_{index}.py" for index in range(7)]
            },
        }
        text = brief.render_cp_brief(
            {"issue": 311, "risk": "medium"}, seal, "CP-1"
        )
        lines = text.splitlines()
        sink_lines = [
            line for line in lines if line.startswith("- [sink] ")
        ]
        unknown_lines = [
            line
            for line in lines
            if line.startswith("- [unknown] (sink limiti) ")
        ]
        self.assertEqual(len(sink_lines), 4)
        self.assertEqual(len(unknown_lines), 3)
        for index in range(4):
            self.assertIn(f"[sink] delivery/scripts/module_{index}.py", text)
        for index in range(4, 7):
            self.assertIn(
                f"[unknown] (sink limiti) delivery/scripts/module_{index}.py",
                text,
            )

    def test_candidate_is_not_promoted_to_retrieved(self) -> None:
        route = [
            {"class": "candidate", "path": "delivery/plans/P2.yaml"},
        ]
        text = brief.render_cp_brief(
            {"issue": 311, "risk": "medium"}, SEAL, "CP-1", route=route
        )
        self.assertNotIn("[retrieved] delivery/plans/P2.yaml", text)


class RouteTests(unittest.TestCase):
    """sink/window/retrieved selection + index contract (issue 312)."""

    ROUTE_SEAL = {
        "demir_kit_version": "2",
        "epic": 288,
        "entry": {"kind": "feature"},
        "factory": {"profile": "kit-internal"},
        "intent": "route testi",
        "surfaces": ["kit.scripts", "kit.docs"],
        "reference": {"paths": ["delivery/scripts/brief.py"]},
        "acceptance_criteria": [{"id": "AC-1", "text": "route"}],
        "risk": {"level": "medium"},
        "tests_plan": [
            {
                "checkpoint_id": "CP-1",
                "cases": [
                    {
                        "id": "T-1",
                        "ac": "AC-1",
                        "text": "route",
                        "check": "unit",
                    }
                ],
            }
        ],
        "checkpoints": [
            {"id": "CP-1", "title": "route", "gates": {"behavior": True}}
        ],
    }

    def write_index(self, directory, entries, version=1) -> Path:
        path = Path(directory) / "index.yaml"
        path.write_text(
            yaml.safe_dump(
                {"version": version, "entries": entries}, sort_keys=False
            ),
            encoding="utf-8",
        )
        return path

    def issue_body(self) -> str:
        return (
            "```yaml demir-kit\n"
            + yaml.safe_dump(self.ROUTE_SEAL, sort_keys=False)
            + "```"
        )

    def route_lines(self, text: str) -> list[str]:
        return [
            line
            for line in text.splitlines()
            if re.match(r"^(sink|window|retrieved|candidate) ", line)
        ]

    def run_route(self, argv, index_path):
        issue = json.dumps(
            {"title": "route", "body": self.issue_body(), "labels": []}
        )
        out = io.StringIO()
        err = io.StringIO()
        with tempfile.TemporaryDirectory() as runtime, patch.dict(
            os.environ, {"DEMIR_KIT_CONTEXT_ROOT": runtime}
        ), patch.object(brief, "repo_name", return_value="x/y"), patch.object(
            brief, "gh", return_value=issue
        ), patch.object(brief, "index_file", return_value=index_path), patch.object(
            sys, "argv", ["brief.py", *argv]
        ), contextlib.redirect_stdout(
            out
        ), contextlib.redirect_stderr(
            err
        ):
            code = brief.main()
        return code, out.getvalue(), err.getvalue()

    def test_route_is_deterministic_and_labelled(self) -> None:
        seal = {
            "surfaces": ["kit.scripts", "kit.docs"],
            "reference": {"paths": ["delivery/scripts/brief.py"]},
        }
        docs = [
            "delivery/agents/developer/ROLE.md",
            "delivery/agents/developer/how.md",
        ]
        entries = [
            {
                "surface": "kit.docs",
                "path": "delivery/context/index.yaml",
                "tags": ["context"],
                "weight": 2,
            },
            {
                "surface": "kit.scripts",
                "path": "delivery/scripts/resolver.py",
                "tags": ["code"],
                "weight": 5,
            },
            {
                "surface": "kit.docs",
                "path": "delivery/plans/P2.yaml",
                "tags": ["plan"],
                "weight": 6,
            },
            {
                "surface": "web.app",
                "path": "delivery/scripts/routing.py",
                "tags": ["code"],
                "weight": 9,
            },
            {
                "surface": "kit.docs",
                "path": "delivery/policies/human-communication.md",
                "tags": ["docs"],
                "weight": 1,
            },
        ]
        with tempfile.TemporaryDirectory() as tmp:
            index_path = self.write_index(tmp, entries)
            index = brief.routing.load_route_index(index_path, ROOT)
            self.assertIsNotNone(index)
            first, fallback = brief.routing.build_route(seal, docs, index)
            second, _ = brief.routing.build_route(seal, docs, index)
            self.assertEqual(first, second)
            self.assertIsNone(fallback)
            retrieved = [
                item["path"] for item in first if item["class"] == "retrieved"
            ]
            self.assertEqual(
                retrieved,
                [
                    "delivery/plans/P2.yaml",
                    "delivery/scripts/resolver.py",
                    "delivery/context/index.yaml",
                ],
            )
            self.assertNotIn("delivery/scripts/routing.py", retrieved)
            self.assertEqual(
                {item["class"] for item in first},
                {"sink", "window", "retrieved", "candidate"},
            )
            candidates = {
                item["path"]: item
                for item in first
                if item["class"] == "candidate"
            }
            self.assertIn("delivery/scripts/routing.py", candidates)
            self.assertIn(
                "surface eşleşmiyor",
                candidates["delivery/scripts/routing.py"]["reason"],
            )
            self.assertIn(
                "delivery/policies/human-communication.md", candidates
            )
            self.assertIn(
                "düşük weight",
                candidates["delivery/policies/human-communication.md"]["reason"],
            )
            paths = [item["path"] for item in first]
            self.assertEqual(len(paths), len(set(paths)))
            for item in first:
                self.assertIn(item["source"], brief.routing.ROUTE_SOURCES)
                self.assertTrue(item["reason"])
                line = brief.routing.render_route([item]).strip()
                self.assertRegex(
                    line,
                    rf"^{item['class']} {re.escape(item['path'])} "
                    rf"\(source: {item['source']}, reason: .+\)$",
                )

            code, plain, _ = self.run_route(["312", "--route"], index_path)
            cp_code, cp_plain, _ = self.run_route(
                ["312", "--route", "--cp", "CP-1"], index_path
            )
            self.assertEqual((code, cp_code), (0, 0))
            self.assertTrue(plain.startswith("config:\n"))
            self.assertIn("indexing: v1", plain)
            self.assertIn("armed: path pure_technical", plain)
            self.assertRegex(cp_plain, r"armed: .*cp CP-1")
            plain_route = self.route_lines(plain)
            cp_route = self.route_lines(cp_plain)
            self.assertEqual(plain_route, cp_route)
            self.assertNotIn("unarmed:", plain)
            self.assertIn("retrieved delivery/plans/P2.yaml", plain)
            self.assertIn("retrieved delivery/scripts/resolver.py", plain)
            self.assertTrue(
                all(
                    re.match(
                        r"^(sink|window|retrieved|candidate) \S+ "
                        r"\(source: (seal|resolver|index|static|frequency), reason: .+\)$",
                        line,
                    )
                    for line in plain_route
                )
            )

    def test_cp_brief_prints_read_class_tags(self) -> None:
        entries = [
            {
                "surface": "kit.docs",
                "path": "delivery/policies/context-budget.md",
                "tags": ["context"],
                "weight": 6,
            },
            {
                "surface": "kit.scripts",
                "path": "delivery/scripts/gate.py",
                "tags": ["gate"],
                "weight": 3,
            },
        ]
        with tempfile.TemporaryDirectory() as tmp:
            index_path = self.write_index(tmp, entries)
            code, out, err = self.run_route(["311", "--cp", "CP-1"], index_path)
        self.assertEqual(code, 0, err)
        for tag in ("[sink]", "[window]", "[retrieved]"):
            self.assertIn(tag, out)
        self.assertIn("[retrieved] delivery/scripts/gate.py", out)

    def test_invalid_index_exits_two(self) -> None:
        valid = {
            "surface": "kit.docs",
            "path": "delivery/scripts/brief.py",
            "tags": [],
            "weight": 1,
        }
        cases = {
            "unknown_key": {"version": 1, "entries": [], "bogus": True},
            "missing_key": {
                "version": 1,
                "entries": [
                    {
                        "surface": "kit.docs",
                        "path": "delivery/scripts/brief.py",
                        "tags": [],
                    }
                ],
            },
            "unresolved_path": {
                "version": 1,
                "entries": [{**valid, "path": "delivery/yok/boyle-dosya.md"}],
            },
            "invalid_weight": {
                "version": 1,
                "entries": [{**valid, "weight": "ağır"}],
            },
        }
        with tempfile.TemporaryDirectory() as tmp:
            for name, payload in cases.items():
                with self.subTest(name=name):
                    path = Path(tmp) / f"{name}.yaml"
                    path.write_text(
                        yaml.safe_dump(payload, sort_keys=False), encoding="utf-8"
                    )
                    code, _, err = self.run_route(["312", "--route"], path)
                    self.assertEqual(code, 2)
                    self.assertTrue(err.strip())

    def test_index_path_escape_exits_two(self) -> None:
        valid = {
            "surface": "kit.docs",
            "path": "delivery/scripts/brief.py",
            "tags": [],
            "weight": 1,
        }
        link = ROOT / "delivery" / "tests" / "_route_escape_link"
        if link.is_symlink() or link.exists():
            link.unlink()
        link.symlink_to("/etc/hosts")
        try:
            with tempfile.TemporaryDirectory() as tmp:
                cases = {
                    "absolute": "/etc/hosts",
                    "parent": "../../../etc/hosts",
                    "symlink": "delivery/tests/_route_escape_link",
                }
                for name, bad_path in cases.items():
                    with self.subTest(name=name):
                        path = Path(tmp) / f"{name}.yaml"
                        path.write_text(
                            yaml.safe_dump(
                                {
                                    "version": 1,
                                    "entries": [{**valid, "path": bad_path}],
                                },
                                sort_keys=False,
                            ),
                            encoding="utf-8",
                        )
                        code, _, err = self.run_route(["312", "--route"], path)
                        self.assertEqual(code, 2)
                        self.assertIn("kök dışında", err)
        finally:
            if link.is_symlink() or link.exists():
                link.unlink()

    def test_missing_index_reports_fallback(self) -> None:
        missing = ROOT / "delivery" / "context" / "yok-boyle-index.yaml"
        self.assertFalse(missing.exists())
        code, out, _ = self.run_route(["312", "--route"], missing)
        self.assertEqual(code, 0)
        lines = out.strip().splitlines()
        self.assertEqual(lines[0], "config:")
        self.assertIn("  index_version: yok", lines)
        self.assertIn("fallback: index yok", lines)
        self.assertIn("unarmed: index yok", lines)
        self.assertNotIn("indexing:", out)
        route = self.route_lines(out)
        self.assertTrue(route)
        self.assertTrue(
            any(
                line.startswith("window ") and "(source: resolver," in line
                for line in route
            )
        )
        # Fallback docs are already window lines: the static list must not add
        # a second line for the same path (window wins over retrieved).
        self.assertFalse(
            any(line.startswith("retrieved ") for line in route)
        )
        paths = [line.split()[1] for line in route]
        self.assertEqual(len(paths), len(set(paths)))
        for line in route:
            self.assertRegex(
                line,
                r"^(sink|window|retrieved|candidate) \S+ "
                r"\(source: (seal|resolver|index|static), reason: .+\)$",
            )

        json_code, json_out, _ = self.run_route(
            ["312", "--route", "--json"], missing
        )
        self.assertEqual(json_code, 0)
        payload = json.loads(json_out)
        self.assertEqual(payload["issue"], 312)
        self.assertEqual(payload["fallback"], "index yok")
        self.assertTrue(payload["route"])
        self.assertEqual(payload["config"]["index_version"], "yok")
        self.assertIsNone(payload["indexing"])
        self.assertIn("index yok", payload["unarmed"])


class FrequencyTests(unittest.TestCase):
    """Learned frequency table and frequency-first router (issue 315)."""

    def write_index(self, directory, entries, version=1) -> Path:
        path = Path(directory) / "index.yaml"
        path.write_text(
            yaml.safe_dump(
                {"version": version, "entries": entries}, sort_keys=False
            ),
            encoding="utf-8",
        )
        return path

    def write_metrics(self, path: Path, rows: list[dict]) -> Path:
        text = "\n".join(json.dumps(row) for row in rows)
        path.write_text(text + ("\n" if rows else ""), encoding="utf-8")
        return path

    def write_frequency(self, directory, rows) -> Path:
        path = Path(directory) / "frequency.yaml"
        path.write_text(
            yaml.safe_dump(
                {
                    "version": 1,
                    "source": ".kit/context-metrics.jsonl",
                    "rows": rows,
                },
                sort_keys=False,
            ),
            encoding="utf-8",
        )
        return path

    def route_lines(self, text: str) -> list[str]:
        return [
            line
            for line in text.splitlines()
            if line.startswith("retrieved ")
        ]

    def run_route(self, argv, index_path, frequency_path):
        issue = json.dumps(
            {
                "title": "frequency",
                "body": (
                    "```yaml demir-kit\n"
                    + yaml.safe_dump(RouteTests.ROUTE_SEAL, sort_keys=False)
                    + "```"
                ),
                "labels": [],
            }
        )
        out = io.StringIO()
        err = io.StringIO()
        with tempfile.TemporaryDirectory() as runtime, patch.dict(
            os.environ, {"DEMIR_KIT_CONTEXT_ROOT": runtime}
        ), patch.object(brief, "repo_name", return_value="x/y"), patch.object(
            brief, "gh", return_value=issue
        ), patch.object(
            brief, "index_file", return_value=index_path
        ), patch.object(
            brief, "frequency_file", return_value=frequency_path
        ), patch.object(
            sys, "argv", ["brief.py", *argv]
        ), contextlib.redirect_stdout(
            out
        ), contextlib.redirect_stderr(
            err
        ):
            code = brief.main()
        return code, out.getvalue(), err.getvalue()

    def test_table_rows_have_counts_and_ratio(self) -> None:
        entries = [
            {
                "surface": "kit.scripts",
                "path": "delivery/scripts/brief.py",
                "tags": ["brief"],
                "weight": 6,
            },
            {
                "surface": "kit.docs",
                "path": "delivery/policies/context-budget.md",
                "tags": ["context"],
                "weight": 6,
            },
        ]
        metrics = [
            {
                "brief_docs": ["delivery/scripts/brief.py"],
                "unused_brief_docs": ["delivery/policies/context-budget.md"],
            },
            {
                "brief_docs": ["delivery/scripts/brief.py"],
                "unused_brief_docs": [],
            },
        ]
        with tempfile.TemporaryDirectory() as tmp:
            index_path = self.write_index(tmp, entries)
            metrics_path = self.write_metrics(Path(tmp) / "metrics.jsonl", metrics)
            document, target = context_metrics.learn(
                metrics_path, index_path, Path(tmp) / "frequency.yaml"
            )
            self.assertIsNotNone(target)
            written = yaml.safe_load(target.read_text(encoding="utf-8"))

        self.assertEqual(document, written)
        self.assertEqual(document["version"], 1)
        self.assertEqual(document["source"], metrics_path.resolve().as_posix())
        rows = {row["doc"]: row for row in document["rows"]}
        self.assertEqual(set(rows), {
            "delivery/scripts/brief.py",
            "delivery/policies/context-budget.md",
        })
        code_row = rows["delivery/scripts/brief.py"]
        self.assertEqual(code_row["surface"], "kit.scripts")
        self.assertEqual((code_row["selected"], code_row["used"]), (2, 2))
        self.assertEqual(code_row["ratio"], 1.0)
        doc_row = rows["delivery/policies/context-budget.md"]
        self.assertEqual(doc_row["surface"], "kit.docs")
        self.assertEqual((doc_row["selected"], doc_row["used"]), (1, 0))
        self.assertEqual(doc_row["ratio"], 0.0)
        for row in document["rows"]:
            self.assertEqual(
                set(row), {"doc", "surface", "selected", "used", "ratio"}
            )

    def test_router_prefers_frequency_and_reports_source(self) -> None:
        entries = [
            {
                "surface": "kit.scripts",
                "path": "delivery/scripts/gate.py",
                "tags": ["gate"],
                "weight": 6,
            },
            {
                "surface": "kit.scripts",
                "path": "delivery/scripts/routing.py",
                "tags": ["route"],
                "weight": 5,
            },
        ]
        entries += [
            {
                "surface": "kit.scripts",
                "path": f"delivery/scripts/{name}",
                "tags": ["gate"],
                "weight": 6,
            }
            for name in (
                "doctor.py",
                "guard.sh",
                "transition.sh",
            )
        ]
        frequency_rows = [
            {
                "doc": "delivery/scripts/gate.py",
                "surface": "kit.scripts",
                "selected": 10,
                "used": 1,
                "ratio": 0.1,
            },
            {
                "doc": "delivery/scripts/routing.py",
                "surface": "kit.scripts",
                "selected": 10,
                "used": 9,
                "ratio": 0.9,
            },
        ]
        with tempfile.TemporaryDirectory() as tmp:
            index_path = self.write_index(tmp, entries)
            frequency_path = self.write_frequency(tmp, frequency_rows)
            code, out, err = self.run_route(
                ["315", "--route"], index_path, frequency_path
            )
            self.assertEqual(code, 0, err)
            learned = self.route_lines(out)
            self.assertTrue(learned)
            # Frequency rows come first even though a weight 6 index candidate
            # would otherwise outrank ratio 0.9; raw values stay in the reason.
            self.assertEqual(
                learned[0],
                "retrieved delivery/scripts/routing.py "
                "(source: frequency, reason: frequency 9/10 ratio 0.90)",
            )
            self.assertIn(
                "retrieved delivery/scripts/gate.py "
                "(source: frequency, reason: frequency 1/10 ratio 0.10)",
                learned,
            )
            gate_line = next(
                line for line in learned if line.startswith("retrieved delivery/scripts/gate.py ")
            )
            weight_line = next(
                line for line in learned if "reason: index weight 6" in line
            )
            self.assertLess(learned.index(gate_line), learned.index(weight_line))

            cp_code, cp_out, cp_err = self.run_route(
                ["315", "--cp", "CP-1"], index_path, frequency_path
            )
            self.assertEqual(cp_code, 0, cp_err)
            self.assertIn(
                "[retrieved] delivery/scripts/routing.py", cp_out
            )
            cp_retrieved = [
                line
                for line in cp_out.splitlines()
                if line.startswith("- [retrieved] ")
            ]
            self.assertEqual(len(cp_retrieved), 5)
            self.assertEqual(
                cp_retrieved[0], "- [retrieved] delivery/scripts/routing.py"
            )

            missing = Path(tmp) / "yok-boyle-frequency.yaml"
            code, out, err = self.run_route(
                ["315", "--route"], index_path, missing
            )
        self.assertEqual(code, 0, err)
        static = [
            line
            for line in self.route_lines(out)
            if line.startswith("retrieved ")
        ]
        self.assertTrue(static)
        self.assertTrue(static[-1].startswith("retrieved delivery/scripts/routing.py "))
        self.assertIn("(source: index, reason: surface kit.scripts eşleşti", static[-1])

    def test_cp_brief_rejects_broken_frequency(self) -> None:
        entries = [
            {
                "surface": "kit.scripts",
                "path": "delivery/scripts/gate.py",
                "tags": ["gate"],
                "weight": 3,
            }
        ]
        with tempfile.TemporaryDirectory() as tmp:
            index_path = self.write_index(tmp, entries)
            frequency_path = Path(tmp) / "frequency.yaml"
            frequency_path.write_text(
                yaml.safe_dump({"version": 2, "rows": []}, sort_keys=False),
                encoding="utf-8",
            )
            code, out, err = self.run_route(
                ["315", "--cp", "CP-1"], index_path, frequency_path
            )
        self.assertEqual(code, 2)
        self.assertIn("brief: ", err)
        self.assertIn("version 1", err)

    def test_same_trace_same_table(self) -> None:
        entries = [
            {
                "surface": "kit.scripts",
                "path": "delivery/scripts/brief.py",
                "tags": ["brief"],
                "weight": 6,
            }
        ]
        metrics = [
            {
                "brief_docs": ["delivery/scripts/brief.py"],
                "unused_brief_docs": [],
            },
            {
                "brief_docs": [],
                "unused_brief_docs": ["delivery/scripts/brief.py"],
            },
        ]
        with tempfile.TemporaryDirectory() as tmp:
            index_path = self.write_index(tmp, entries)
            metrics_path = self.write_metrics(Path(tmp) / "metrics.jsonl", metrics)
            first_doc, first_path = context_metrics.learn(
                metrics_path, index_path, Path(tmp) / "first.yaml"
            )
            second_doc, second_path = context_metrics.learn(
                metrics_path, index_path, Path(tmp) / "second.yaml"
            )
            third_doc, third_path = context_metrics.learn(
                metrics_path, index_path, Path(tmp) / "third.yaml"
            )
            first = first_path.read_bytes()
            self.assertEqual(first, second_path.read_bytes())
            self.assertEqual(first, third_path.read_bytes())

        self.assertEqual(first_doc, second_doc)
        self.assertEqual(first_doc, third_doc)
        self.assertEqual(first_doc["version"], 1)
        self.assertEqual(first_doc["rows"][0]["selected"], 2)
        self.assertEqual(first_doc["rows"][0]["used"], 1)
        text = first.decode("utf-8")
        for forbidden in ("prompt", "agent", "session", "issue", "message"):
            self.assertNotIn(forbidden, text)

    def test_invalid_frequency_shape_is_reported(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "frequency.yaml"
            path.write_text(
                yaml.safe_dump(
                    {
                        "version": 2,
                        "extra": True,
                        "rows": [
                            {
                                "doc": "delivery/scripts/brief.py",
                                "surface": "kit.scripts",
                                "selected": 2,
                                "used": 3,
                                "ratio": 1.5,
                            }
                        ],
                    },
                    sort_keys=False,
                ),
                encoding="utf-8",
            )
            errors = context_metrics.frequency_errors(path)
            with self.assertRaises(context_metrics.FrequencyError):
                context_metrics.load_frequency(path)
        text = "\n".join(errors)
        self.assertIn("version 1", text)
        self.assertIn("bilinmeyen anahtar: extra", text)
        self.assertIn("ratio 0..1", text)
        self.assertIn("used selected'dan büyük olamaz", text)


class PreviousRejectionTests(unittest.TestCase):
    """CP-1 (issue 335): son ret kaydı sonraki CP brief'ine taşınır."""

    STAMP = "2026-11-09T10:00:00Z"
    SOURCE = "https://github.com/x/y/issues/335#issuecomment-1"
    REASON = "AR-1: Ret gerekçesi brief'e taşınmıyor"

    def _budget_fixture_index(self, directory: str) -> Path:
        """Fixture route index with a single retrieved entry (5 dosya bütçesi)."""
        path = Path(directory) / "index.yaml"
        path.write_text(
            yaml.safe_dump(
                {
                    "version": 1,
                    "entries": [
                        {
                            "surface": "kit.docs",
                            "path": "delivery/policies/context-budget.md",
                            "tags": ["context"],
                            "weight": 6,
                        }
                    ],
                },
                sort_keys=False,
            ),
            encoding="utf-8",
        )
        return path

    def rejection_comment(
        self,
        status: str = "fail",
        comment_id: int = 1,
        body: str | None = None,
    ) -> dict:
        if body is None:
            body = (
                "## CP-1 kanıtı\n\n```yaml demir-kit-evidence\n"
                + yaml.safe_dump(
                    {
                        "demir_kit_version": "2",
                        "cp_id": "CP-1",
                        "issue": 335,
                        "agent": "developer",
                        "behavior": {"command": "x", "exit_code": 1},
                        "reviews": {
                            "adversarial": {"reviewer_a": "revise_required"},
                            "risk": "low",
                        },
                        "tests": [{"case": "T-1", "result": "fail"}],
                        "findings": [
                            {
                                "id": "AR-1",
                                "status": "open",
                                "note": "Ret gerekçesi brief'e taşınmıyor",
                            }
                        ],
                        "status": status,
                    },
                    sort_keys=False,
                )
                + "```\n"
            )
        return {
            "id": comment_id,
            "html_url": (
                "https://github.com/x/y/issues/335"
                f"#issuecomment-{comment_id}"
            ),
            "created_at": self.STAMP,
            "body": body,
        }

    def accept_comment(
        self, decision: str, comment_id: int = 9, binding_base: str = "41b5007"
    ) -> dict:
        return {
            "id": comment_id,
            "html_url": (
                "https://github.com/x/y/issues/335"
                f"#issuecomment-{comment_id}"
            ),
            "created_at": self.STAMP,
            "body": (
                "```yaml demir-kit-accept\n"
                + yaml.safe_dump(
                    {
                        "issue": 335,
                        "by": "ali-demirPro",
                        "decision": decision,
                        "binding_base": binding_base,
                        "note": "Ret: kapsam dışına çıktı",
                    },
                    sort_keys=False,
                )
                + "```\n"
            ),
        }

    def review_comment(
        self,
        verdict: str = "revise_required",
        findings: list[dict] | None = None,
        cp: str = "CP-1",
        comment_id: int = 11,
        commit: str = "41b5007",
        reviewer: str = "adversarial-a",
    ) -> dict:
        record = review_record.build_record(
            335, cp, verdict, commit, reviewer, findings or []
        )
        return {
            "id": comment_id,
            "html_url": (
                "https://github.com/x/y/issues/335"
                f"#issuecomment-{comment_id}"
            ),
            "created_at": self.STAMP,
            "body": review_record.comment_body(record),
        }

    def run_brief(
        self,
        argv: list[str],
        comments: list[dict],
        comments_error: Exception | None = None,
    ):
        issue = json.dumps(
            {"title": "config", "body": config_body(), "labels": []}
        )
        comments_payload = json.dumps(comments)

        def fake_gh(args):
            if any("/comments" in str(part) for part in args):
                if comments_error is not None:
                    raise comments_error
                return comments_payload
            return issue

        out = io.StringIO()
        err = io.StringIO()
        with tempfile.TemporaryDirectory() as runtime, patch.dict(
            os.environ, {"DEMIR_KIT_CONTEXT_ROOT": runtime}
        ), patch.object(brief, "repo_name", return_value="x/y"), patch.object(
            brief, "gh", side_effect=fake_gh
        ), patch.object(
            brief, "index_file",
            return_value=self._budget_fixture_index(runtime),
        ), patch.object(
            sys, "argv", ["brief.py", *argv]
        ), contextlib.redirect_stdout(
            out
        ), contextlib.redirect_stderr(
            err
        ):
            code = brief.main()
        return code, out.getvalue(), err.getvalue()

    def test_last_rejection_reaches_cp_brief(self) -> None:
        """T-1: karar, zaman, gerekçe ve kaynak satırları yazılır."""
        code, out, err = self.run_brief(
            ["335", "--cp", "CP-1"], [self.rejection_comment()]
        )
        self.assertEqual(code, 0, err)
        self.assertIn("Önceki ret:", out)
        self.assertIn("- Karar: fail", out)
        self.assertIn(f"- Zaman: {self.STAMP}", out)
        self.assertIn(f"- Gerekçe: {self.REASON}", out)
        self.assertIn(f"- Kaynak: {self.SOURCE}", out)
        # Bölüm kapsamdan hemen sonra, AC listesinden önce gelir.
        self.assertLess(out.index("Önceki ret:"), out.index("AC (bu CP)"))

    def test_latest_rejection_wins(self) -> None:
        """T-1: en son kayıt seçilir; reddedilen kabul de ret sayılır."""
        comments = [
            self.rejection_comment(comment_id=1),
            self.accept_comment("rejected", comment_id=9),
        ]
        code, out, err = self.run_brief(["335", "--cp", "CP-1"], comments)
        self.assertEqual(code, 0, err)
        self.assertIn("- Karar: rejected", out)
        self.assertIn("- Gerekçe: Ret: kapsam dışına çıktı", out)
        self.assertIn("issuecomment-9", out)
        self.assertNotIn(self.REASON, out)

    def test_no_rejection_keeps_output_unchanged(self) -> None:
        """T-2: ret yokken bölüm çıkmaz; temiz issue'yla aynı çıktı.

        Baseline aynı issue'nun ret kaydından değil, hiç yorumu olmayan ayrı
        bir issue'dan gelir; böylece test kendi ürettiği kaydı baz almaz.
        """
        history = [
            self.accept_comment("accepted", comment_id=2),
            {
                "id": 3,
                "html_url": "https://github.com/x/y/issues/335#issuecomment-3",
                "created_at": self.STAMP,
                "body": "run transition: `run-1`\nfrom: intake\nto: agent-approved",
            },
        ]
        code, out, err = self.run_brief(["335", "--cp", "CP-1"], history)
        self.assertEqual(code, 0, err)
        self.assertNotIn("Önceki ret", out)

        clean_code, clean_out, clean_err = self.run_brief(
            ["335", "--cp", "CP-1"], []
        )
        self.assertEqual(clean_code, 0, clean_err)
        self.assertEqual(out, clean_out)

        other_code, other_out, other_err = self.run_brief(
            ["340", "--cp", "CP-1"], []
        )
        self.assertEqual(other_code, 0, other_err)
        self.assertEqual(
            out.replace("335", "ISSUE"),
            other_out.replace("340", "ISSUE"),
        )

        json_code, json_out, json_err = self.run_brief(
            ["335", "--cp", "CP-1", "--json"], history
        )
        self.assertEqual(json_code, 0, json_err)
        self.assertNotIn("previous_rejection", json.loads(json_out))

        plain_code, plain_out, plain_err = self.run_brief(["335"], history)
        self.assertEqual(plain_code, 0, plain_err)
        self.assertNotIn("Önceki ret", plain_out)

    def test_review_record_reaches_brief(self) -> None:
        """AC-1/AC-3: gerçek `demir-kit-review` yorumu ret kaynağıdır.

        Kayıt review_record.py ile üretilir; yalnız `open` bulgular gerekçeye
        girer ve blocking olan önce gelir.
        """
        findings = [
            {
                "id": "AR-1",
                "severity": "blocking",
                "status": "open",
                "note": "Kit'te hiçbir yazıcı ret kaydı üretmiyor",
            },
            {
                "id": "AR-2",
                "severity": "nit",
                "status": "fixed",
                "note": "Düzeltilen bulgu gerekçeye girmemeli",
            },
            {
                "id": "NIT-1",
                "severity": "nit",
                "status": "open",
                "note": "T-2 kendi kaydını baz alıyor",
            },
        ]
        comment = self.review_comment(findings=findings)
        code, out, err = self.run_brief(["335", "--cp", "CP-1"], [comment])
        self.assertEqual(code, 0, err)
        self.assertIn("Önceki ret:", out)
        self.assertIn("- Karar: revise_required", out)
        self.assertIn("- Gerekçe: AR-1:", out)
        self.assertNotIn("AR-2", out)
        self.assertLess(out.index("AR-1:"), out.index("NIT-1:"))

        json_code, json_out, json_err = self.run_brief(
            ["335", "--cp", "CP-1", "--json"], [comment]
        )
        self.assertEqual(json_code, 0, json_err)
        record = json.loads(json_out)["previous_rejection"]
        self.assertEqual(record["decision"], "revise_required")
        self.assertEqual(record["cp_id"], "CP-1")
        self.assertEqual(
            record["reason"],
            "AR-1: Kit'te hiçbir yazıcı ret kaydı üretmiyor; "
            "NIT-1: T-2 kendi kaydını baz alıyor",
        )

    def test_approved_review_resolves_old_rejection(self) -> None:
        """NIT: sonraki approved review eski redi çözer."""
        comments = [
            self.review_comment(comment_id=11),
            self.review_comment(verdict="approved", comment_id=12),
        ]
        code, out, err = self.run_brief(["335", "--cp", "CP-1"], comments)
        self.assertEqual(code, 0, err)
        self.assertNotIn("Önceki ret", out)

    def test_other_reviewer_approval_does_not_resolve(self) -> None:
        """Blocking A: B'nin onayı A'nın redini silmez; A'nın onayı çözer.

        Yorum sırası belirler: A `aaaaaaa`'yı reddeder (id 11), B daha yeni
        `bbbbbbb`'yi onaylar (id 12): ret açık kalır. Sonra A daha yeni
        `ccccccc`'yi onaylar (id 13): ret kapanır. Sahte sha'lar bilinçli;
        çözüm commit ancestry'sine bakmamalı.
        """
        finding = {
            "id": "AR-1",
            "severity": "blocking",
            "status": "open",
            "note": "Ret kaydı ayrıştırılmıyor",
        }
        comments = [
            self.review_comment(
                comment_id=11,
                commit="aaaaaaa",
                reviewer="adversarial-a",
                findings=[finding],
            ),
            self.review_comment(
                verdict="approved",
                comment_id=12,
                commit="bbbbbbb",
                reviewer="adversarial-b",
            ),
        ]
        code, out, err = self.run_brief(["335", "--cp", "CP-1"], comments)
        self.assertEqual(code, 0, err)
        self.assertIn("Önceki ret:", out)
        self.assertIn("- Karar: revise_required", out)
        self.assertIn("AR-1: Ret kaydı ayrıştırılmıyor", out)

        comments.append(
            self.review_comment(
                verdict="approved",
                comment_id=13,
                commit="ccccccc",
                reviewer="adversarial-a",
            )
        )
        code, out, err = self.run_brief(["335", "--cp", "CP-1"], comments)
        self.assertEqual(code, 0, err)
        self.assertNotIn("Önceki ret", out)

    def test_resolution_follows_comment_id_not_list_order(self) -> None:
        """Ret çözümü comment id sırasına bağlı; liste sırasına değil."""
        comments = [
            self.review_comment(
                verdict="approved",
                comment_id=13,
                commit="ccccccc",
                reviewer="adversarial-a",
            ),
            self.review_comment(
                comment_id=11,
                commit="aaaaaaa",
                reviewer="adversarial-a",
            ),
        ]
        code, out, err = self.run_brief(["335", "--cp", "CP-1"], comments)
        self.assertEqual(code, 0, err)
        self.assertNotIn("Önceki ret", out)

    def test_older_approval_does_not_resolve_newer_rejection(self) -> None:
        """Daha eski comment id'li onay sonraki redi çözmez."""
        comments = [
            self.review_comment(
                verdict="approved",
                comment_id=11,
                commit="aaaaaaa",
                reviewer="adversarial-a",
            ),
            self.review_comment(
                comment_id=12,
                commit="bbbbbbb",
                reviewer="adversarial-a",
            ),
        ]
        code, out, err = self.run_brief(["335", "--cp", "CP-1"], comments)
        self.assertEqual(code, 0, err)
        self.assertIn("Önceki ret:", out)
        self.assertIn("- Karar: revise_required", out)

    def test_one_reviewer_approval_leaves_co_reviewer_rejection_open(self) -> None:
        """Tur içi çoğunluk yok: A onaylasa da B'nin reddi açık kalır."""
        comments = [
            self.review_comment(
                comment_id=11, commit="5c8143e", reviewer="adversarial-a"
            ),
            self.review_comment(
                comment_id=12, commit="5c8143e", reviewer="adversarial-b"
            ),
            self.review_comment(
                verdict="approved",
                comment_id=13,
                commit="41b5007",
                reviewer="adversarial-a",
            ),
        ]
        code, out, err = self.run_brief(["335", "--cp", "CP-1"], comments)
        self.assertEqual(code, 0, err)
        self.assertIn("Önceki ret:", out)
        self.assertIn("- Karar: revise_required", out)

    def test_accepted_accept_resolves_old_rejection(self) -> None:
        """NIT: sonraki accepted kabul kaydı eski redi çözer."""
        comments = [
            self.review_comment(comment_id=11),
            self.accept_comment("accepted", comment_id=12),
        ]
        code, out, err = self.run_brief(["335", "--cp", "CP-1"], comments)
        self.assertEqual(code, 0, err)
        self.assertNotIn("Önceki ret", out)

    def test_other_cp_approval_does_not_resolve(self) -> None:
        """NIT: başka CP'nin onayı bu CP'nin redini çözmez."""
        comments = [
            self.review_comment(comment_id=11, cp="CP-1"),
            self.review_comment(verdict="approved", comment_id=12, cp="CP-2"),
        ]
        code, out, err = self.run_brief(["335", "--cp", "CP-1"], comments)
        self.assertEqual(code, 0, err)
        self.assertIn("Önceki ret:", out)
        self.assertIn("- Karar: revise_required", out)

    def test_json_carries_the_same_rejection(self) -> None:
        """T-3: `--json` aynı ret alanını taşır."""
        comments = [self.rejection_comment()]
        _, plain, _ = self.run_brief(["335", "--cp", "CP-1"], comments)
        code, out, err = self.run_brief(["335", "--cp", "CP-1", "--json"], comments)
        self.assertEqual(code, 0, err)
        payload = json.loads(out)
        record = payload["previous_rejection"]
        self.assertEqual(record["decision"], "fail")
        self.assertEqual(record["at"], self.STAMP)
        self.assertEqual(record["reason"], self.REASON)
        self.assertEqual(record["source"], self.SOURCE)
        self.assertEqual(record["cp_id"], "CP-1")
        self.assertIn("Önceki ret:", payload["brief"])
        for line in (
            f"- Karar: {record['decision']}",
            f"- Zaman: {record['at']}",
            f"- Gerekçe: {record['reason']}",
            f"- Kaynak: {record['source']}",
        ):
            self.assertIn(line, plain)

        plain_json_code, plain_json_out, plain_json_err = self.run_brief(
            ["335", "--json"], comments
        )
        self.assertEqual(plain_json_code, 0, plain_json_err)
        self.assertEqual(
            json.loads(plain_json_out)["previous_rejection"], record
        )

    def evidence_record(self, body: str) -> dict:
        from kitlib import yamlish

        record = yamlish.parse_block(body, "demir-kit-evidence")
        self.assertTrue(record)
        return record

    def schema_errors(self, record: dict) -> list[str]:
        schema = json.loads(
            (ROOT / "delivery" / "schemas" / "evidence.schema.json").read_text(
                encoding="utf-8"
            )
        )
        return doctor.validate_schema(record, schema)

    def test_rejection_fixture_is_schema_valid(self) -> None:
        """T-1 fixture'ı şemanın kabul ettiği `status: fail` kaydıdır.

        Şema `status` için yalnız `pass|fail` tanır; `revise_required` kaydı
        gerçek bir yorum gövdesinde şema dışı kalıyordu (review blocking).
        """
        record = self.evidence_record(self.rejection_comment()["body"])
        self.assertEqual(record["status"], "fail")
        self.assertEqual(record["findings"][0]["status"], "open")
        self.assertEqual(self.schema_errors(record), [])

    def fail_record(self) -> dict:
        """Şema-geçerli ret kaydı: kapı düştü, açık bulgular var."""
        return {
            "demir_kit_version": "2",
            "cp_id": "CP-1",
            "issue": 335,
            "agent": "developer",
            "commit": "5c8143e",
            "behavior": {
                "command": (
                    "./delivery/scripts/gate.sh --issue 335 --checkpoint CP-1"
                ),
                "exit_code": 1,
                "checkpoint": "CP-1",
            },
            "reviews": {
                "adversarial": {"reviewer_a": "revise_required"},
                "risk": "low",
            },
            "tests": [{"case": "T-1", "result": "fail"}],
            "findings": [
                {
                    "id": "AR-2",
                    "status": "fixed",
                    "note": "Düzeltilen bulgu gerekçeye girmemeli",
                },
                {
                    "id": "NIT-1",
                    "status": "open",
                    "note": "gh yokken brief çöküyor",
                },
                {
                    "id": "AR-1",
                    "status": "open",
                    "note": "Blocking — parser şema-geçerli ret kaydını görmüyor",
                },
            ],
            "status": "fail",
        }

    def test_real_fail_comment_reaches_brief(self) -> None:
        """AC-1/AC-3: gerçek yorum gövdesi (`status: fail`) brief'e girer.

        Gövde `cp_close.comment_body` ile üretilir: issue'ya yazılan biçimin
        aynısı. Karar, zaman, gerekçe ve kaynak brief'te; `--json` aynı kaydı
        taşır. Yalnız `open` bulgular gerekçe olur, blocking önce gelir.
        """
        record = self.fail_record()
        self.assertEqual(self.schema_errors(record), [])
        comment = {
            "id": 5,
            "html_url": "https://github.com/x/y/issues/335#issuecomment-5",
            "created_at": self.STAMP,
            "body": cp_close.comment_body(record),
        }

        code, out, err = self.run_brief(["335", "--cp", "CP-1"], [comment])
        self.assertEqual(code, 0, err)
        self.assertIn("Önceki ret:", out)
        self.assertIn("- Karar: fail", out)
        self.assertIn(f"- Zaman: {self.STAMP}", out)
        self.assertIn("- Kaynak: https://github.com/x/y/issues/335#issuecomment-5", out)
        self.assertIn(
            "AR-1: Blocking — parser şema-geçerli ret kaydını görmüyor", out
        )
        self.assertNotIn("AR-2", out)
        self.assertLess(out.index("AR-1:"), out.index("NIT-1:"))

        json_code, json_out, json_err = self.run_brief(
            ["335", "--cp", "CP-1", "--json"], [comment]
        )
        self.assertEqual(json_code, 0, json_err)
        payload = json.loads(json_out)
        self.assertEqual(payload["previous_rejection"]["decision"], "fail")
        self.assertEqual(payload["previous_rejection"]["cp_id"], "CP-1")
        self.assertEqual(
            payload["previous_rejection"]["reason"],
            "AR-1: Blocking — parser şema-geçerli ret kaydını görmüyor; "
            "NIT-1: gh yokken brief çöküyor",
        )
        self.assertIn("Önceki ret:", payload["brief"])

    def test_multiline_notes_are_flattened_and_capped(self) -> None:
        """NIT-2: çok satırlı `notes` tek satıra iner ve ~500 karakterde kesilir."""
        record = self.fail_record()
        record["notes"] = "İlk satır\r\nİkinci satır\n\n" + ("gerekçe " * 120)
        comment = {
            "id": 6,
            "html_url": "https://github.com/x/y/issues/335#issuecomment-6",
            "created_at": self.STAMP,
            "body": cp_close.comment_body(record),
        }
        parsed = brief.comment_rejection(comment)
        self.assertIsNotNone(parsed)
        reason = parsed["reason"]
        self.assertNotIn("\n", reason)
        self.assertNotIn("\r", reason)
        self.assertIn("İlk satır İkinci satır", reason)
        self.assertLessEqual(len(reason), brief.REASON_LIMIT)
        self.assertTrue(reason.endswith("…"))

        code, out, err = self.run_brief(["335", "--cp", "CP-1"], [comment])
        self.assertEqual(code, 0, err)
        reason_line = next(
            line for line in out.splitlines() if line.startswith("- Gerekçe: ")
        )
        self.assertLessEqual(
            len(reason_line) - len("- Gerekçe: "), brief.REASON_LIMIT
        )

    def test_fixed_findings_are_not_a_reason(self) -> None:
        """NIT-3: fallback gerekçeye yalnız `open` bulgular girer."""
        record = self.fail_record()
        record["findings"] = [
            {"id": "AR-2", "status": "fixed", "note": "kapandı"},
            {"id": "AR-3", "status": "waived", "note": "vazgeçildi"},
        ]
        comment = {
            "id": 7,
            "html_url": "https://github.com/x/y/issues/335#issuecomment-7",
            "created_at": self.STAMP,
            "body": cp_close.comment_body(record),
        }
        parsed = brief.comment_rejection(comment)
        self.assertIsNotNone(parsed)
        self.assertNotIn("AR-2", parsed["reason"])
        self.assertNotIn("AR-3", parsed["reason"])
        # Açık bulgu yoksa ret kaydı yine görünür; gerekçe verdict'ten gelir.
        self.assertIn("adversarial.reviewer_a", parsed["reason"])

    def test_missing_gh_keeps_brief_without_rejection(self) -> None:
        """NIT-1: gh yoksa/patlarsa brief ret bölümü olmadan çalışır."""
        for error in (FileNotFoundError("gh"), OSError("boom"), SystemExit(1)):
            with self.subTest(error=type(error).__name__):
                code, out, err = self.run_brief(
                    ["335", "--cp", "CP-1"], [], comments_error=error
                )
                self.assertEqual(code, 0, err)
                self.assertIn("## CP brief — CP-1", out)
                self.assertNotIn("Önceki ret", out)

        def missing_gh(args):
            raise FileNotFoundError("gh")

        self.assertEqual(brief.issue_comments("x/y", 335, fetch=missing_gh), [])
        self.assertIsNone(brief.previous_rejection([]))


class RouteBudgetTests(unittest.TestCase):
    """Route 5 dosya sert bütçesi + bölüm hedefleri (issue 369, CP-1)."""

    SIX_RETRIEVED = [
        ("delivery/policies/context-budget.md", 6),
        ("delivery/CONTRACT.md", 2),
        ("delivery/policies/quality-gates.md", 2),
        ("delivery/protocol/seal.md", 4),
        ("skills/work-package/SKILL.md", 4),
        ("delivery/plans/P2.yaml", 2),
    ]

    BUDGET_SEAL = {
        "demir_kit_version": "2",
        "epic": 362,
        "entry": {"kind": "refactor"},
        "factory": {"profile": "kit-internal"},
        "intent": "okuma bütçesi",
        "surfaces": ["kit.docs"],
        "reference": {"paths": []},
        "acceptance_criteria": [{"id": "AC-2", "text": "bütçe"}],
        "risk": {"level": "medium"},
        "tests_plan": [
            {
                "checkpoint_id": "CP-1",
                "cases": [
                    {
                        "id": "T-2",
                        "ac": "AC-2",
                        "text": "bütçe",
                        "check": "unit",
                    }
                ],
            }
        ],
        "checkpoints": [
            {"id": "CP-1", "title": "bütçe", "gates": {"behavior": True}}
        ],
    }

    def write_index(self, directory, entries) -> Path:
        path = Path(directory) / "index.yaml"
        path.write_text(
            yaml.safe_dump(
                {"version": 1, "entries": entries}, sort_keys=False
            ),
            encoding="utf-8",
        )
        return path

    def six_or_five_entries(self, count: int):
        return [
            {
                "surface": "kit.docs",
                "path": path,
                "tags": ["docs"],
                "weight": weight,
            }
            for path, weight in self.SIX_RETRIEVED[:count]
        ]

    def run_cp(self, argv, index_path):
        issue = json.dumps(
            {
                "title": "bütçe",
                "body": "```yaml demir-kit\n"
                + yaml.safe_dump(self.BUDGET_SEAL, sort_keys=False)
                + "\n```",
                "labels": [],
            }
        )

        def fake_gh(args, *rest, **kwargs):
            return issue

        out = io.StringIO()
        err = io.StringIO()
        with tempfile.TemporaryDirectory() as runtime, patch.dict(
            os.environ, {"DEMIR_KIT_CONTEXT_ROOT": runtime}
        ), patch.object(brief, "repo_name", return_value="x/y"), patch.object(
            brief, "gh", fake_gh
        ), patch.object(
            brief, "index_file", return_value=index_path
        ), patch.object(
            sys, "argv", ["brief.py", *argv]
        ), contextlib.redirect_stdout(
            out
        ), contextlib.redirect_stderr(
            err
        ):
            try:
                code = brief.main()
            except SystemExit as exc:
                if isinstance(exc.code, int):
                    code = exc.code
                else:
                    # sys.exit("msg") prints the message to stderr at shutdown.
                    err.write(str(exc.code or ""))
                    code = 1
        return code, out.getvalue(), err.getvalue()

    # T-1 (AC-1): CONTRACT/quality-gates bölüm hedefiyle gelir; ağırlık 2.
    def test_contract_and_quality_gates_use_section_targets_and_weight_two(self) -> None:
        index_path = ROOT / "delivery" / "context" / "index.yaml"
        index = brief.routing.load_route_index(index_path, ROOT)
        self.assertIsNotNone(index)
        entries = {entry["path"]: entry for entry in index["entries"]}
        for path in (
            "delivery/CONTRACT.md",
            "delivery/policies/quality-gates.md",
        ):
            self.assertEqual(entries[path]["weight"], 2)
            self.assertTrue(entries[path].get("section"))
        # R-3: section değerleri rg -n ile eşleşen verbatim başlıklardır.
        self.assertEqual(entries["delivery/CONTRACT.md"]["section"], "Risk modeli")
        self.assertEqual(
            entries["delivery/policies/quality-gates.md"]["section"],
            "Gate tanımları",
        )

        seal = {
            "surfaces": ["kit.docs"],
            "reference": {"paths": []},
        }
        route, fallback = brief.routing.build_route(seal, [], index)
        self.assertIsNone(fallback)
        by_path = {item["path"]: item for item in route}
        for path in (
            "delivery/CONTRACT.md",
            "delivery/policies/quality-gates.md",
        ):
            item = by_path[path]
            self.assertEqual(item["class"], "retrieved")
            self.assertIn("weight 2", item["reason"])
            self.assertEqual(item["section"], entries[path]["section"])
            rendered = brief.routing.render_route([item]).strip()
            self.assertRegex(
                rendered,
                rf"^retrieved {re.escape(path)}#.+ "
                rf"\(source: index, reason: .+\(weight 2\)\)$",
            )

        # Brief lists the section targets, not the full documents.
        targets = [
            item
            for item in route
            if item["class"] == "retrieved"
            and item.get("section")
        ]
        self.assertEqual(len(targets), 2)
        text = brief.render_cp_brief(
            {"issue": 369, "risk": "medium"},
            SEAL,
            "CP-1",
            docs=[],
            route=targets,
        )
        self.assertIn("[retrieved] delivery/CONTRACT.md#Risk modeli", text)
        self.assertIn(
            "[retrieved] delivery/policies/quality-gates.md#Gate tanımları",
            text,
        )
        self.assertNotIn("[retrieved] delivery/CONTRACT.md\n", text)

    # T-2 (AC-2): 6 adaylı fixture'da brief hata verir; 5'te geçer.
    def test_sixth_reading_candidate_fails_and_five_passes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            six_path = self.write_index(tmp, self.six_or_five_entries(6))
            code, out, err = self.run_cp(["369", "--cp", "CP-1"], six_path)
            self.assertEqual(code, 2)
            self.assertIn("okuma bütçesi", err)

            five_path = self.write_index(tmp, self.six_or_five_entries(5))
            code, out, err = self.run_cp(["369", "--cp", "CP-1"], five_path)
            self.assertEqual(code, 0, err)
            self.assertIn("## CP brief — CP-1", out)

    def test_render_raises_read_budget_error_on_sixth_retrieved(self) -> None:
        route = [
            {
                "class": "retrieved",
                "path": f"delivery/plans/fake_{index}.yaml",
                "source": "index",
                "reason": "fixture",
            }
            for index in range(6)
        ]
        with self.assertRaises(brief.ReadBudgetError):
            brief.render_cp_brief(
                {"issue": 369, "risk": "medium"},
                SEAL,
                "CP-1",
                route=route,
            )
        five = brief.render_cp_brief(
            {"issue": 369, "risk": "medium"},
            SEAL,
            "CP-1",
            route=route[:5],
        )
        self.assertIn("## CP brief — CP-1", five)

    # T-3 (AC-3): son talimat ile selected_docs aynı bütçe sabitinden üretilir.
    def test_reading_note_and_selected_docs_share_budget_constant(self) -> None:
        route = [
            {
                "class": "retrieved",
                "path": "delivery/scripts/gate.py",
                "source": "index",
                "reason": "fixture",
            }
        ]
        with tempfile.TemporaryDirectory() as tmp:
            meta = Path(tmp) / ".kit" / "brief-369-CP-1.json"
            text = brief.render_cp_brief(
                {"issue": 369, "risk": "medium"},
                SEAL,
                "CP-1",
                docs=["delivery/agents/developer/ROLE.md"],
                route=route,
                meta_path=meta,
            )
            payload = json.loads(meta.read_text(encoding="utf-8"))
        note = next(
            line for line in text.splitlines() if line.startswith("Okuma:")
        )
        # Tek kaynak: sabit ve seçim sayısı iki tarafta da aynı.
        self.assertIn(str(brief.READ_BUDGET), note)
        match = re.search(r"bu brief (\d+) dosya seçti", note)
        self.assertIsNotNone(match)
        self.assertEqual(int(match.group(1)), len(payload["selected_docs"]))
        self.assertEqual(payload["selected_docs"], sorted(set(payload["selected_docs"])))
        # sink yolu hâlâ metrikte; unknown sınıf yok.
        self.assertIn("delivery/scripts/brief.py", payload["selected_docs"])
        # Talimat bütçeyi aşmayı exit ≠ 0 ile bağlar.
        self.assertIn(f"{brief.READ_BUDGET + 1}. dosya", note)
        self.assertIn("exit ≠ 0", note)
        # Sınır yalnız route (retrieved) seçimine aittir; sink/window sınıra dahil değil.
        self.assertIn("yalnız route (retrieved)", note)
        self.assertIn("sink ve window sınıra dahil değildir", note)


if __name__ == "__main__":
    unittest.main()
