"""ComfyUI diagnostic-only paired YOLO/SAM review for an explicit frame queue."""
from __future__ import annotations

import hashlib
import json
import math
import subprocess
import time
from pathlib import Path
from typing import Any

NODE_DIR = Path(__file__).resolve().parent
LABELS_PATH = NODE_DIR / "coco80.json"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def validate_queue(queue: dict[str, Any]) -> list[dict[str, Any]]:
    _require(isinstance(queue, dict), "QUEUE_ROOT_NOT_OBJECT")
    _require(isinstance(queue.get("frame_count"), int) and queue["frame_count"] > 0, "FRAME_COUNT_INVALID")
    _require(isinstance(queue.get("scores_sha256"), str) and len(queue["scores_sha256"]) == 64, "SCORES_SHA256_INVALID")
    _require(all(c in "0123456789abcdef" for c in queue["scores_sha256"]), "SCORES_SHA256_INVALID")
    _require(isinstance(queue.get("segments"), list), "SEGMENTS_INVALID")
    _require(isinstance(queue.get("review_queue"), list) and queue["review_queue"], "REVIEW_QUEUE_EMPTY")
    for run in queue["segments"]:
        _require(isinstance(run, dict), "SEGMENT_INVALID")
        start, end = run.get("start"), run.get("end")
        _require(isinstance(start, int) and isinstance(end, int) and 0 <= start <= end < queue["frame_count"], "SEGMENT_BOUNDS_INVALID")
    rows = queue["review_queue"]
    indices: set[int] = set()
    for row in rows:
        _require(isinstance(row, dict), "QUEUE_ROW_INVALID")
        index = row.get("source_index0")
        _require(isinstance(index, int) and 0 <= index < queue["frame_count"], "QUEUE_FRAME_INDEX_INVALID")
        _require(index not in indices, "DUPLICATE_QUEUE_FRAME")
        indices.add(index)
        if "pts" in row:
            _require(isinstance(row.get("pts"), int), "QUEUE_PTS_INVALID")
        _require(isinstance(row.get("shot_id"), str) and row["shot_id"], "QUEUE_SHOT_ID_INVALID")
        if "time_base" in row:
            _require(isinstance(row.get("time_base"), str) and "/" in row["time_base"], "QUEUE_TIME_BASE_INVALID")
        _require(isinstance(row.get("reasons"), list) and all(isinstance(x, str) for x in row["reasons"]), "QUEUE_REASONS_INVALID")
        for box in row.get("prompt_boxes", []):
            _require(isinstance(box, list) and len(box) == 4 and all(isinstance(v, (int, float)) and math.isfinite(v) for v in box), "PROMPT_BOX_INVALID")
    return rows


def probe_video(path: Path) -> dict[str, Any]:
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
         "stream=width,height,time_base,nb_frames:frame=best_effort_timestamp", "-of", "json", str(path)],
        check=True, capture_output=True, text=True, encoding="utf-8", errors="strict", timeout=180,
    )
    data = json.loads(result.stdout)
    _require(len(data.get("streams", [])) == 1, "VIDEO_STREAM_COUNT_INVALID")
    stream = data["streams"][0]
    frames = data.get("frames", [])
    _require(stream.get("width", 0) > 0 and stream.get("height", 0) > 0, "VIDEO_DIMENSIONS_INVALID")
    _require(len(frames) > 0, "VIDEO_FRAME_TABLE_EMPTY")
    return {
        "width": int(stream["width"]), "height": int(stream["height"]),
        "time_base": stream["time_base"],
        "frame_count": len(frames),
        "pts": [int(frame["best_effort_timestamp"]) for frame in frames],
    }


def decode_selected_rgb(path: Path, frame_indices: list[int], width: int, height: int) -> dict[int, bytes]:
    _require(frame_indices == sorted(set(frame_indices)), "FRAME_SELECTION_NOT_SORTED_UNIQUE")
    expression = "+".join(f"eq(n\\,{index})" for index in frame_indices)
    result = subprocess.run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-noautorotate", "-i", str(path),
         "-vf", f"select={expression}", "-fps_mode", "passthrough", "-frames:v", str(len(frame_indices)),
         "-pix_fmt", "rgb24", "-f", "rawvideo", "pipe:1"],
        check=True, capture_output=True, timeout=600,
    )
    frame_bytes = width * height * 3
    _require(len(result.stdout) == frame_bytes * len(frame_indices), "DECODE_BYTE_COUNT_MISMATCH")
    return {index: result.stdout[pos * frame_bytes:(pos + 1) * frame_bytes] for pos, index in enumerate(frame_indices)}


def _yolo_detections(session: Any, rgb: Any, labels: list[str], np: Any, cv2: Any) -> list[dict[str, Any]]:
    height, width = rgb.shape[:2]
    scale = min(640.0 / width, 640.0 / height)
    resized_width, resized_height = max(1, round(width * scale)), max(1, round(height * scale))
    left, top = (640 - resized_width) // 2, (640 - resized_height) // 2
    canvas = np.full((640, 640, 3), 114, dtype=np.uint8)
    canvas[top:top + resized_height, left:left + resized_width] = cv2.resize(rgb, (resized_width, resized_height), interpolation=cv2.INTER_LINEAR)
    tensor = np.ascontiguousarray(canvas.transpose(2, 0, 1)[None], dtype=np.float32) / np.float32(255.0)
    output = session.run(None, {session.get_inputs()[0].name: tensor})[0]
    _require(output.shape == (1, 300, 6) and np.isfinite(output).all(), "YOLO_OUTPUT_SCHEMA_INVALID")
    found = []
    for x1, y1, x2, y2, score, class_id in output[0]:
        if not 0.25 <= float(score) <= 1.0 or int(class_id) != float(class_id) or not 0 <= int(class_id) < len(labels):
            continue
        box = [
            max(0.0, min(float(width), (float(x1) - left) * width / resized_width)),
            max(0.0, min(float(height), (float(y1) - top) * height / resized_height)),
            max(0.0, min(float(width), (float(x2) - left) * width / resized_width)),
            max(0.0, min(float(height), (float(y2) - top) * height / resized_height)),
        ]
        if box[0] < box[2] and box[1] < box[3]:
            found.append({"class_id": int(class_id), "class_name": labels[int(class_id)], "score": float(score), "box_xyxy": box})
    found.sort(key=lambda item: (-item["score"], item["class_id"], item["box_xyxy"]))
    return found[:4]


class BMScoreDiagnosticBatch:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "review_queue_json": ("STRING", {"default": "", "multiline": False}),
            "source_video": ("STRING", {"default": "", "multiline": False}),
            "candidate_video": ("STRING", {"default": "", "multiline": False}),
            "yolo_weights": ("STRING", {"default": "", "multiline": False}),
            "sam_checkpoint": ("STRING", {"default": "", "multiline": False}),
            "output_dir": ("STRING", {"default": "", "multiline": False}),
            "workflow_sha256": ("STRING", {"default": "", "multiline": False}),
            "sam_device": (["xpu", "cpu"], {"default": "xpu"}),
            "max_sam_prompts_per_image": ("INT", {"default": 6, "min": 1, "max": 12}),
        }}

    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("receipt_path",)
    FUNCTION = "run"
    OUTPUT_NODE = True
    CATEGORY = "bm-skills / score diagnostic"

    @classmethod
    def IS_CHANGED(cls, **kwargs):
        return float("nan")

    def run(self, review_queue_json, source_video, candidate_video, yolo_weights, sam_checkpoint,
            output_dir, workflow_sha256, sam_device="xpu", max_sam_prompts_per_image=6):
        import cv2
        import numpy as np
        import onnxruntime as ort
        import torch
        from PIL import Image
        from segment_anything import SamPredictor, sam_model_registry

        queue_path = Path(review_queue_json).resolve(strict=True)
        source_path = Path(source_video).resolve(strict=True)
        candidate_path = Path(candidate_video).resolve(strict=True)
        yolo_path = Path(yolo_weights).resolve(strict=True)
        sam_path = Path(sam_checkpoint).resolve(strict=True)
        target = Path(output_dir).resolve()
        _require(len(workflow_sha256) == 64 and all(c in "0123456789abcdef" for c in workflow_sha256), "WORKFLOW_SHA256_INVALID")
        queue = json.loads(queue_path.read_text(encoding="utf-8"))
        rows = validate_queue(queue)
        _require(len(rows) <= 256, "QUEUE_EXCEEDS_256_ROWS")
        _require(not target.exists(), "OUTPUT_DIR_ALREADY_EXISTS")
        source_info, candidate_info = probe_video(source_path), probe_video(candidate_path)
        _require(source_info["frame_count"] == queue["frame_count"], "SOURCE_FRAME_COUNT_MISMATCH")
        _require(candidate_info["frame_count"] == queue["frame_count"], "CANDIDATE_FRAME_COUNT_MISMATCH")
        _require((source_info["width"], source_info["height"]) == (candidate_info["width"], candidate_info["height"]), "PAIRED_RASTER_MISMATCH")
        for row in rows:
            idx = row["source_index0"]
            if "pts" in row:
                _require(source_info["pts"][idx] == row["pts"], f"QUEUE_SOURCE_PTS_MISMATCH:{idx}")
            if "time_base" in row:
                _require(source_info["time_base"] == row["time_base"], f"QUEUE_SOURCE_TIME_BASE_MISMATCH:{idx}")
            _require(candidate_info["pts"][idx] == source_info["pts"][idx], f"PAIRED_CANDIDATE_PTS_MISMATCH:{idx}")
            _require(candidate_info["time_base"] == source_info["time_base"], f"PAIRED_CANDIDATE_TIME_BASE_MISMATCH:{idx}")
        for row in rows:
            for box in row.get("prompt_boxes", []):
                x1, y1, x2, y2 = box
                _require(0 <= x1 < x2 <= source_info["width"] and 0 <= y1 < y2 <= source_info["height"], "PROMPT_BOX_OUT_OF_FRAME")
        frame_indices = sorted(row["source_index0"] for row in rows)
        source_frames = decode_selected_rgb(source_path, frame_indices, source_info["width"], source_info["height"])
        candidate_frames = decode_selected_rgb(candidate_path, frame_indices, candidate_info["width"], candidate_info["height"])
        torch.set_num_threads(1)
        _require(sam_device in {"cpu", "xpu"}, "SAM_DEVICE_UNSUPPORTED")
        if sam_device == "xpu":
            _require(hasattr(torch, "xpu") and torch.xpu.is_available(), "SAM_XPU_UNAVAILABLE_NO_FALLBACK")
        device = torch.device(sam_device)
        options = ort.SessionOptions()
        options.intra_op_num_threads = 1
        options.inter_op_num_threads = 1
        options.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
        cv2.setNumThreads(1)
        session = ort.InferenceSession(str(yolo_path), sess_options=options, providers=["CPUExecutionProvider"])
        _require(session.get_providers() == ["CPUExecutionProvider"], "YOLO_PROVIDER_NOT_CPU")
        yolo_input = session.get_inputs()[0]
        yolo_output = session.get_outputs()[0]
        _require(yolo_input.shape == [1, 3, 640, 640] and yolo_output.shape == [1, 300, 6], "YOLO_MODEL_SHAPE_UNSUPPORTED")
        metadata = session.get_modelmeta().custom_metadata_map
        _require(metadata.get("task") == "detect", "YOLO_MODEL_TASK_UNSUPPORTED")
        labels = json.loads(LABELS_PATH.read_text(encoding="utf-8"))
        _require(len(labels) == 80 and metadata.get("names") is not None, "YOLO_LABEL_MAP_MISSING")

        model = sam_model_registry["vit_b"](checkpoint=str(sam_path))
        model.to(device=device).eval()
        actual_sam_device = str(next(model.parameters()).device)
        _require(torch.device(actual_sam_device).type == sam_device, "SAM_DEVICE_MISMATCH_NO_FALLBACK")
        predictor = SamPredictor(model)
        target.mkdir(parents=True, exist_ok=False)
        (target / "masks").mkdir()
        started = time.time()
        records = []
        for row in rows:
            idx = row["source_index0"]
            pair = {}
            for role, video_path, info in (("source", source_path, source_info), ("candidate", candidate_path, candidate_info)):
                raw = source_frames[idx] if role == "source" else candidate_frames[idx]
                rgb = np.frombuffer(raw, dtype=np.uint8).reshape(info["height"], info["width"], 3).copy()
                detections = _yolo_detections(session, rgb, labels, np, cv2)
                predictor.set_image(rgb)
                prompts = [{"kind": "reviewer_supplied_box", "box_xyxy": [float(v) for v in box]} for box in row.get("prompt_boxes", [])]
                prompts.extend({"kind": "yolo_box", "box_xyxy": det["box_xyxy"], "class_id": det["class_id"], "class_name": det["class_name"], "yolo_score": det["score"]} for det in detections)
                prompts = prompts[:max_sam_prompts_per_image]
                if not prompts:
                    prompts = [{"kind": "full_frame_fallback", "box_xyxy": [0.0, 0.0, float(info["width"]), float(info["height"])]}]
                prompt_rows = []
                for prompt_index, prompt in enumerate(prompts):
                    box = np.asarray(prompt["box_xyxy"], dtype=np.float32)
                    masks, scores, _ = predictor.predict(box=box, multimask_output=True)
                    selected = int(np.argmax(scores))
                    mask = masks[selected].astype(np.uint8)
                    ys, xs = np.where(mask)
                    bbox = [int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1] if len(xs) else None
                    mask_bytes = cv2.imencode(".png", mask * np.uint8(255))[1].tobytes()
                    mask_name = f"{role}_f{idx:06d}_p{prompt_index:02d}.png"
                    mask_path = target / "masks" / mask_name
                    mask_path.write_bytes(mask_bytes)
                    prompt_rows.append({**prompt, "sam_score": float(scores[selected]), "mask_area_px": int(mask.sum()), "mask_bbox_xyxy": bbox, "mask_path": f"masks/{mask_name}", "mask_sha256": sha256_bytes(mask_bytes)})
                pair[role] = {
                    "input_role": role,
                    "video_sha256": sha256_file(video_path),
                    "pts": info["pts"][idx], "time_base": info["time_base"],
                    "width": info["width"], "height": info["height"],
                    "native_rgb_sha256": sha256_bytes(raw),
                    "detections": detections, "sam_prompts": prompt_rows,
                }
            roi_boxes = [[float(v) for v in box] for box in row.get("prompt_boxes", [])]
            records.append({
                "source_index0": idx, "shot_id": row["shot_id"], "reasons": row["reasons"],
                "segment": row.get("segment"),
                "queue_pts": row.get("pts", pair["source"]["pts"]),
                "queue_time_base": row.get("time_base", pair["source"]["time_base"]),
                "source": pair["source"], "candidate": pair["candidate"],
                "paired_roi_prompts": [{
                    "xyxy_native_px": box,
                    "source_candidate_same_xyxy": True,
                    "source_candidate_pair_sha256": sha256_bytes(json.dumps(box, separators=(",", ":")).encode("ascii")),
                } for box in roi_boxes],
            })
            print(f"[BMScoreDiagnosticBatch] complete frame={idx} shot={row['shot_id']} paired YOLO CPU + SAM {actual_sam_device.upper()}", flush=True)
        try:
            from comfy_execution.utils import get_executing_context
            context = get_executing_context()
        except Exception:
            context = None
        prompt_id = getattr(context, "prompt_id", None)
        receipt = {
            "schema": "bm-score-diagnostic-comfy/1",
            "mode": "paired_review_diagnostic_only",
            "diagnostic_only": True,
            "prompt_id": prompt_id,
            "comfy_node_id": getattr(context, "node_id", None),
            "queue_path": str(queue_path), "queue_sha256": sha256_file(queue_path),
            "scores_sha256": queue["scores_sha256"], "frame_count": queue["frame_count"],
            "segments": queue["segments"], "review_queue_count": len(rows),
            "score_review_metadata": {key: queue[key] for key in ("mean_trigger", "review_trigger", "low_threshold", "mean_gate") if key in queue},
            "source_video_sha256": sha256_file(source_path), "candidate_video_sha256": sha256_file(candidate_path),
            "yolo_weights": {"path": str(yolo_path), "sha256": sha256_file(yolo_path), "providers": session.get_providers(), "version": ort.__version__},
            "sam_weights": {"path": str(sam_path), "sha256": sha256_file(sam_path), "model_type": "vit_b"},
            "device": {"sam_requested": sam_device, "sam_actual_torch": actual_sam_device, "sam_torch_version": torch.__version__, "yolo_requested": "cpu", "yolo_actual_execution_provider": session.get_providers(), "heterogeneous_execution": sam_device == "xpu"},
            "workflow_sha256": workflow_sha256,
            "node_sha256": sha256_file(Path(__file__)), "labels_sha256": sha256_file(LABELS_PATH),
            "started_unix": started, "elapsed_seconds": time.time() - started,
            "claims": {"q0_pass": False, "q1_pass": False, "visual_pass": False, "automatic_acceptance": False},
            "records": records,
        }
        receipt_path = target / "receipt.json"
        receipt_path.write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        report = json.dumps({"receipt_path": str(receipt_path), "record_count": len(records), "diagnostic_only": True}, ensure_ascii=False)
        return {"ui": {"text": [report]}, "result": (str(receipt_path),)}


NODE_CLASS_MAPPINGS = {"BMScoreDiagnosticBatch": BMScoreDiagnosticBatch}
