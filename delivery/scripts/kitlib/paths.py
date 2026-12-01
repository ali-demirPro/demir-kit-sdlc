"""Single kit repository root for delivery scripts."""

from __future__ import annotations

from pathlib import Path

# ``delivery/scripts/kitlib`` → repo root (demir-kit-sdlc or vendored ``demir-kit/``).
KIT_ROOT = Path(__file__).resolve().parents[3]