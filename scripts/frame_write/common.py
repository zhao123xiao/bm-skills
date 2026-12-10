"""Compatibility entry; canonical source ships in the standalone Skill as well."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'skill/bm-skills/tools'))
from frame_write import common as implementation

sys.modules[__name__] = implementation
