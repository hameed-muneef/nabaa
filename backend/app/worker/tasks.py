"""مهام العامل: العمل الجغرافي الثقيل يخرج من مسار الطلب إلى طابور.

العامل يستدعي خط الإنتاج نفسه الذي يستدعيه المطوّر يدويًا،
فلا يوجد مساران ينتجان حزمتين مختلفتين.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import datetime, timezone

from ..config import settings


def derive_region(
    region_id: str,
    tile: str,
    west: float,
    south: float,
    east: float,
    north: float,
    name_ar: str,
    width: int = 200,
    height: int = 200,
) -> dict:
    """يشغّل خط الإنتاج في عملية منفصلة، لأن الاشتقاق يستهلك ذاكرة ووقتًا."""
    repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
    cmd = [
        sys.executable, "-m", "nabaa_pipeline.cli", "build",
        "--tile", tile,
        "--out", settings.package_dir,
        "--region-id", region_id,
        "--name-ar", name_ar,
        "--west", str(west), "--south", str(south),
        "--east", str(east), "--north", str(north),
        "--width", str(width), "--height", str(height),
    ]
    env = dict(os.environ, PYTHONPATH=os.path.join(repo_root, "pipeline"))
    started = datetime.now(timezone.utc)
    result = subprocess.run(cmd, capture_output=True, text=True, env=env, cwd=repo_root)
    finished = datetime.now(timezone.utc)
    seconds = (finished - started).total_seconds()
    if result.returncode != 0:
        return {"status": "failed", "regionId": region_id,
                "error": (result.stderr or result.stdout)[-4000:], "seconds": seconds}
    return {"status": "done", "regionId": region_id,
            "stats": json.loads(result.stdout), "seconds": seconds}
