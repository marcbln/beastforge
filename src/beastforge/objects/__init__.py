"""Composable object subsystem.

The package separates pure resolution (``resolve``), the filesystem object
registry (``registry``), the catalog projection (``catalog``) and the
deterministic package writer (``package``). ``build`` composes those pieces into
one built object so ``render``, ``objects package`` and ``catalog`` share the
same bytes.
"""

from __future__ import annotations

__all__: list[str] = []
