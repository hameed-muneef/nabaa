"""مهام العامل: العمل الجغرافي الثقيل يخرج من مسار الطلب إلى طابور.

العامل يستدعي خط الإنتاج نفسه الذي يستدعيه المطوّر يدويًا،
فلا يوجد مساران ينتجان حزمتين مختلفتين.

الخطوتان: `fetch` ينزّل ملف الارتفاع إن لم يكن موجودًا، ثم `build` يبني الحزمة.
الإنزال جزء من المهمة لا خطوة يدوية سابقة، وإلا وصلت مهمة إلى عامل بلا بيانات
فماتت برسالة "ملف الارتفاع غير موجود".
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from typing import Any

from ..config import settings


def _repo_root() -> str:
    return os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))


def _run(args: list[str], timeout: float = 900) -> subprocess.CompletedProcess[str]:
    root = _repo_root()
    env = dict(os.environ, PYTHONPATH=os.path.join(root, "pipeline"))
    return subprocess.run(
        [sys.executable, "-m", "nabaa_pipeline.cli", *args],
        capture_output=True,
        text=True,
        env=env,
        cwd=root,
        timeout=timeout,
    )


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
    fetch_dem: bool = True,
    geology: str | None = None,
    timeout_seconds: int = 900,
) -> dict[str, Any]:
    """يشغّل خط الإنتاج في عملية منفصلة، لأن الاشتقاق يستهلك ذاكرة ووقتًا."""
    started = datetime.now(timezone.utc)
    steps: list[dict[str, Any]] = []
    # المهلة موزّعة على الخطوتين، فلا تنزيل يأكل مهلة البناء كلها.


    if fetch_dem:
        fetched = _run(
            ["fetch", "--tile", tile, "--out", os.path.join(_repo_root(), "data", "dem")],
            timeout=timeout_seconds / 2,
        )
        steps.append({"step": "fetch", "code": fetched.returncode,
                      "out": (fetched.stdout or "").strip()[-400:]})
        if fetched.returncode != 0:
            return {"status": "failed", "regionId": region_id, "steps": steps,
                    "error": (fetched.stderr or fetched.stdout)[-4000:],
                    "seconds": (datetime.now(timezone.utc) - started).total_seconds()}

    build_args = [
        "build",
        "--tile", tile,
        "--out", settings.package_dir,
        "--region-id", region_id,
        "--name-ar", name_ar,
        "--west", str(west), "--south", str(south),
        "--east", str(east), "--north", str(north),
        "--width", str(width), "--height", str(height),
    ]
    if geology:
        # مصدر الليثولوجيا يُسمّى في المهمة صراحةً. لا سقوط صامت إلى مضلع منطقة
        # أخرى: خريطة صخرية من نافذة مجاورة تبدو ناجحة وتكون خاطئة.
        build_args += ["--geology", geology]
    built = _run(build_args, timeout=timeout_seconds / 2)
    steps.append({"step": "build", "code": built.returncode})
    seconds = (datetime.now(timezone.utc) - started).total_seconds()
    if built.returncode != 0:
        return {"status": "failed", "regionId": region_id, "steps": steps,
                "error": (built.stderr or built.stdout)[-4000:], "seconds": seconds}
    try:
        stats = json.loads(built.stdout)
    except json.JSONDecodeError:
        stats = {"raw": built.stdout[-2000:]}
    return {"status": "done", "regionId": region_id, "stats": stats,
            "steps": steps, "seconds": seconds}
