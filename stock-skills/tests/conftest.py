"""Make skills/_shared (lib, core, strategy) and the skill scripts importable in tests."""
import glob
import os
import sys

_ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "skills")
_PATHS = [os.path.join(_ROOT, "_shared")] + sorted(glob.glob(os.path.join(_ROOT, "*/")))
for _p in reversed(_PATHS):
    _p = os.path.abspath(_p)
    if _p not in sys.path:
        sys.path.insert(0, _p)
