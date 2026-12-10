# -*- coding: utf-8 -*-
"""prefab — 白模场景参数化构件库（纯 Python，无 Blender 依赖）"""
from .core import Mesh, Part, box, cylinder, prism, write_obj, silhouette_hull
from .builders import SCHEMAS, BUILDERS, build, defaults

__all__ = ["Mesh", "Part", "box", "cylinder", "prism", "write_obj", "silhouette_hull",
           "SCHEMAS", "BUILDERS", "build", "defaults"]
__version__ = "0.1.0"
