"""
Import guard for the entry scripts.

Two failure modes this catches, both hit in practice:

1. Script run from the WRONG DIRECTORY (e.g. the parent folder), so `src/` isn't
   where we expect and imports silently fall through to site-packages.
2. A PyPI package SHADOWING one of our module names. `cohort`, `schema`, `stats`,
   and `evaluate` are all real package names on PyPI — if one is installed, a bare
   `import cohort` may resolve to it instead of ours, producing a confusing
   "cannot import name COHORT_SQL from cohort" error.

Call `ensure_src()` at the top of any entry script, before importing our modules.
"""
from __future__ import annotations
import os, sys

# our modules that collide with real PyPI package names
_SHADOW_RISK = ["cohort", "schema", "stats", "evaluate", "sections", "templates"]


def ensure_src(script_file: str) -> str:
    """Put OUR src/ at the front of sys.path, or exit with an actionable message."""
    root = os.path.dirname(os.path.abspath(script_file))
    src = os.path.join(root, "src")

    if not os.path.isdir(src):
        sys.exit(
            f"\nERROR: can't find the 'src' folder next to this script.\n"
            f"  script is at : {root}\n"
            f"  expected     : {src}\n\n"
            f"You are probably running from the wrong directory. This script must sit\n"
            f"INSIDE the treble_respire folder, alongside src/, tests/ and bn/.\n"
            f"Fix:  cd into treble_respire, then re-run.\n"
        )

    # front of the path so our modules beat any installed package of the same name
    sys.path.insert(0, src)

    # drop any already-imported shadowing modules so ours win
    for name in _SHADOW_RISK:
        mod = sys.modules.get(name)
        if mod is not None:
            path = getattr(mod, "__file__", "") or ""
            if os.path.abspath(src) not in os.path.abspath(path):
                del sys.modules[name]
    return src


def verify(module, expected_attr: str, pip_name: str | None = None) -> None:
    """Confirm an imported module is OURS, not a shadowing PyPI package."""
    if not hasattr(module, expected_attr):
        where = getattr(module, "__file__", "unknown")
        name = getattr(module, "__name__", "?")
        pip_name = pip_name or name
        sys.exit(
            f"\nERROR: '{name}' resolved to the wrong module.\n"
            f"  loaded from : {where}\n"
            f"  missing     : {expected_attr}\n\n"
            f"An unrelated PyPI package named '{pip_name}' is shadowing our src/{name}.py.\n"
            f"Fix:  pip uninstall {pip_name} -y\n"
            f"(It is NOT a dependency of this project — requirements.txt lists only\n"
            f" pandas, duckdb, pgmpy and numpy.)\n"
        )
