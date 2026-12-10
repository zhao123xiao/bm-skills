"""Compatibility entry; canonical source ships in the standalone Skill as well."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'skill/bm-skills/tools'))
from frame_write import mcp_stdio as implementation

if __name__ == '__main__':
    implementation.main()
else:
    sys.modules[__name__] = implementation
