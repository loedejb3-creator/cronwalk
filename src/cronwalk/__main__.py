"""Entry point so `python -m cronwalk` works."""

from __future__ import annotations

from .cli import main

raise SystemExit(main())
