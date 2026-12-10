"""Verify the local ComfyUI registry. --smoke runs a synthetic lighting workflow (no models)."""
import argparse
import json
import tempfile
import time
from pathlib import Path
from urllib.error import URLError
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

EXPECTED = set("""
WBFramePackage WBLoadImagePath WBCutDetect WBGeometry WBPrefabBuild WBBlenderRender
WBDiffMetrics WBLightProbe WBCameraPlanCheck WBFrameIssueRef WBReviewPreflight WBD0Check
WBPrefabSelfcheck WBCameraApply WBSkillTool WBKeyframes WBColmap WBSanitizeKeypoints
WBVecCache WBVecQuery
""".split())
MARKER = "whitebox3d 0.3.1:"


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def check_registry(info):
    found = {k for k, v in info.items() if v.get("python_module", "").split(".")[-1] == "whitebox3d"}
    if found != EXPECTED:
        raise ValueError(f"wrong registry: missing={sorted(EXPECTED-found)}, unexpected={sorted(found-EXPECTED)}")
    if not info["WBSanitizeKeypoints"].get("description", "").startswith(MARKER):
        raise ValueError("another whitebox3d build is loaded; check custom_nodes paths and restart ComfyUI")


def run(port, smoke):
    opener = build_opener(ProxyHandler({}), NoRedirect())

    def api(path, payload=None):
        data = None if payload is None else json.dumps(payload).encode()
        request = Request(f"http://127.0.0.1:{port}{path}", data=data, headers={"Content-Type": "application/json"})
        with opener.open(request, timeout=10) as r:
            return json.load(r)

    check_registry(api("/object_info"))
    print("PASS: whitebox3d 0.3.1 registered all 20 expected classes", flush=True)
    if not smoke:
        return
    # ComfyUI and this client must share the local filesystem. Never queue behind other work.
    queue = api("/queue")
    if any(queue[k] for k in ("queue_pending", "queue_running")):
        raise ValueError("queue busy; retry when idle")
    # Keep the tiny receipt/output directory, also on timeout: the server might still be running.
    d = Path(tempfile.mkdtemp(prefix="whitebox3d-smoke-")).resolve()
    src, out, report = d/"input.pgm", d/"lighting.json", d/"lighting.txt"
    src.write_bytes(b"P5\n16 16\n255\n" + bytes(range(256)))
    graph = {"1": {"class_type": "WBLightProbe", "inputs": {
        "mode": "single", "image": str(src), "render": "", "out_json": str(out), "out_report": str(report)
    }}}
    job = api("/prompt", {"prompt": graph})
    if job.get("node_errors") or not job.get("prompt_id"):
        raise ValueError("ComfyUI did not accept the smoke workflow")
    pid = job["prompt_id"]
    print(f"prompt_id={pid} output={d}", flush=True)
    deadline = time.monotonic() + 90
    while time.monotonic() < deadline:
        record = api("/history/" + pid).get(pid)
        if record:
            status = record.get("status", {})
            if status.get("status_str") != "success" or not status.get("completed"):
                raise ValueError(f"workflow failed; inspect ComfyUI history for {pid}")
            result = json.loads(out.read_text(encoding="utf-8"))
            m = result["measurement"]
            if not (result["mode"] == "single" and Path(m["path"]) == src and (m["width"], m["height"]) == (16,16)
                    and abs(m["global"]["median_p50"] - 127.5) < 0.01 and report.stat().st_size > 0):
                raise ValueError("lighting output does not match the synthetic ramp")
            print("PASS: WBLightProbe ran the bundled tool and measured the expected 16x16 ramp")
            return
        time.sleep(.4)
    raise ValueError(f"timeout; check {pid} (no jobs cancelled)")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--port", type=int, default=8188)
    p.add_argument("--smoke", action="store_true")
    args = p.parse_args()
    if not 1 <= args.port <= 65535:
        p.error("invalid local port")
    try:
        run(args.port, args.smoke)
    except (OSError, URLError, ValueError, KeyError) as e:
        p.exit(1, f"FAIL: {e}\n")
