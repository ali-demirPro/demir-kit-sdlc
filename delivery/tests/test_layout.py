"""D-2 layout guard: ROOT copies and a single project_root definition."""

from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "delivery" / "scripts"

KIT_ROOT_INLINE = re.compile(
    r"(?:ROOT|KIT_ROOT)\s*=\s*Path\(__file__\)\.resolve\(\)\.parents\[2\]"
)
PROJECT_ROOT_DEF = re.compile(r"^\s*def\s+project_root\s*\(", re.M)


class LayoutTests(unittest.TestCase):
    def test_root_parents2_copies_within_budget(self) -> None:
        count = 0
        for path in sorted(SCRIPTS.rglob("*.py")):
            text = path.read_text(encoding="utf-8")
            count += len(KIT_ROOT_INLINE.findall(text))
        self.assertLessEqual(count, 5, f"parents[2] kopyası {count} > 5")

    def test_single_project_root_definition(self) -> None:
        definitions: list[str] = []
        for path in sorted(SCRIPTS.rglob("*.py")):
            if PROJECT_ROOT_DEF.search(path.read_text(encoding="utf-8")):
                definitions.append(str(path.relative_to(ROOT)))
        self.assertEqual(
            definitions,
            ["delivery/scripts/kitlib/root.py"],
            definitions,
        )


if __name__ == "__main__":
    unittest.main()