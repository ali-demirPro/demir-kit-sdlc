# Kitlib migrasyonu (D-2)

Delivery scriptleri ortak yardımcıları `delivery/scripts/kitlib/` altında
toplar. Yeni kod buradan import eder; kopya `ROOT` veya inline ```yaml
regex yazılmaz.

## Modüller

| Modül | Rol |
|-------|-----|
| `kitlib.paths` | `KIT_ROOT` — tek `parents[2]` kaynağı |
| `kitlib.root` | `project_root`, `checkout_root`, `git_common_root` |
| `kitlib.yamlish` | Mühür / epic / evidence fenced YAML |
| `kitlib.config` | `kit.config.yaml` okuma |
| `kitlib.gh` | GitHub CLI sarmalayıcıları |

## Script → kitlib eşlemesi

| Script | kitlib |
|--------|--------|
| `adapt.py` | `paths.KIT_ROOT` |
| `adopt.py` | `paths.KIT_ROOT` |
| `approval_sweep.py` | `yamlish` |
| `approvals.py` | `yamlish` |
| `automations.py` | `paths.KIT_ROOT`, `root.project_root` |
| `brief.py` | `paths.KIT_ROOT`, `yamlish` |
| `capabilities.py` | `paths.KIT_ROOT` |
| `closure.py` | `paths.KIT_ROOT`, `yamlish`, `gh` |
| `compat.py` | `paths.KIT_ROOT` |
| `context_metrics.py` | `paths.KIT_ROOT` |
| `cp_close.py` | `paths.KIT_ROOT`, `yamlish` |
| `delivery_block.py` | `paths.KIT_ROOT` |
| `detect.py` | `paths.KIT_ROOT` |
| `doctor.py` | `paths.KIT_ROOT`, `yamlish` |
| `doctor_approval.py` | `yamlish` |
| `doctor_explain.py` | `paths.KIT_ROOT` |
| `epic_worktree.py` | `paths.KIT_ROOT` |
| `eval.py` | `paths.KIT_ROOT` |
| `eval_run.py` | `paths.KIT_ROOT` |
| `evidence.py` | `paths.KIT_ROOT` |
| `gate.py` | `paths.KIT_ROOT` |
| `handoff.py` | `paths.KIT_ROOT` |
| `health_check.py` | `paths.KIT_ROOT` |
| `init.py` | `paths.KIT_ROOT` |
| `learnings.py` | `paths.KIT_ROOT` |
| `model_policy.py` | `paths.KIT_ROOT` |
| `next-leaf.py` | `yamlish`, `gh` |
| `orca_capabilities.py` | `paths.KIT_ROOT` |
| `orca_gate.py` | `paths.KIT_ROOT` |
| `orca_plan.py` | `paths.KIT_ROOT` |
| `orca_wave.py` | `paths.KIT_ROOT` |
| `profiles.py` | `paths.KIT_ROOT` |
| `report.py` | `paths.KIT_ROOT`, `yamlish` |
| `resolver.py` | `paths.KIT_ROOT` |
| `resources.py` | `paths.KIT_ROOT`, `root.project_root` |
| `review_packet.py` | `paths.KIT_ROOT`, `yamlish` |
| `review_record.py` | `paths.KIT_ROOT` |
| `review_wave.py` | `paths.KIT_ROOT` |
| `rigor.py` | `paths.KIT_ROOT` |
| `routing.py` | `yamlish`, `root.project_root` |
| `seal_lint.py` | `yamlish` |
| `skill_scope.py` | `paths.KIT_ROOT` |
| `standards.py` | `paths.KIT_ROOT` |
| `status.py` | `yamlish` |
| `transition.py` | `paths.KIT_ROOT`, `yamlish` |
| `update.py` | `paths.KIT_ROOT` |
| `usage.py` | `paths.KIT_ROOT`, `root.project_root` |
| `variants.py` | `paths.KIT_ROOT` |
| `vendor_sync.py` | `paths.KIT_ROOT` |
| `verify.py` | `paths.KIT_ROOT` |
| `cycle.py` | `root.project_root` (`DEMIR_KIT_CYCLE_ROOT`) |

## Ölçüm

`delivery/tests/test_layout.py`: `parents[2]` ≤ 5, `def project_root` yalnız
`kitlib/root.py` içinde.

`delivery/tests/test_routing.py` (`YamlishTests`): inline fenced parser yok.