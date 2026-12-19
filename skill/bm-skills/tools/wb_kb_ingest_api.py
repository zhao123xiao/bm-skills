"""Manifest-bound API ingest. One persistent intent per original. No repair-by-delete."""

import json
import math
from pathlib import Path
import re
import time

from frame_write import caption_gate
from frame_write.common import Fault, SHA, ident, require, sha
from frame_write.one_frame import persist
from wb_env import ConfigError, api_env, default_prefix, expand
from weknora_api import Client, file_bytes

PIPELINE = "bm-skills-api-v1"


def read_json(path):
    return json.loads(file_bytes(path, 1024**2))


def frame_meta(video, env):
    pkg = Path(video["frame_pkg"]).resolve(strict=True)
    n = video["total_frames"]
    manifest = pkg / "manifest.jsonl"
    require(manifest.is_file() and manifest.resolve() == manifest, "invalid_manifest")
    frames = []
    with manifest.open(encoding="utf-8-sig") as stream:
        h = json.loads(stream.readline(1 << 20))
        require(
            h.get("record_type") == "package"
            and h.get("decoded_frames") == n
            and SHA.fullmatch(h["source_sha256"]),
            "wrong_package_header",
        )
        for i, line in enumerate(stream):
            require(i < n and len(line) < 1 << 20, "invalid_manifest_length")
            r = json.loads(line)
            fn = f"f{i:06d}.jpg"
            rel = "frames/all-frames/" + fn
            shot = r["shot_id"]
            require(
                r.get("record_type") == "frame"
                and type(r["source_frame_index"]) is int
                and r["source_frame_index"] == i
                and r["frame_path"].replace("\\", "/") == rel
                and type(r["pts"]) is int
                and re.fullmatch(r"[1-9]\d*/[1-9]\d*", r["time_base"])
                and r["time_base"] == h.get("time_base", r["time_base"])
                and re.fullmatch(r"[A-Za-z0-9_.-]{1,60}", shot),
                "invalid_frame_identity",
            )
            if video["cuts"] is not None:
                require(shot == f"S{1 + sum(i >= c for c in video['cuts']):02d}", "manifest_shot_mismatch")
            path = pkg / rel
            require(
                path.resolve() == path
                and 0 < r["file_bytes"] <= env["max_bytes"]
                and SHA.fullmatch(r["frame_sha256"]),
                "invalid_frame_path_or_size",
            )
            label = f"{video['label_prefix']}{i:0{max(2, len(str(n - 1)))}d}"
            require(re.fullmatch(r"[^<>\r\n]{1,180}", label) and label == label.strip(), "invalid_label")
            meta = dict(
                video=video["video_name"],
                frame=str(i),
                total_frames=str(n),
                source_file=fn,
                pts=str(r["pts"]),
                time_base=r["time_base"],
                shot=shot,
                role="all-frame",
                pipeline=PIPELINE,
                sha256=r["frame_sha256"],
                source_sha256=h["source_sha256"],
                ref_label=label,
                label_model=env["stub_name"],
            )
            frames.append((meta, path, r["file_bytes"]))
    require(len(frames) == n, "incomplete_manifest")
    return frames


def jpeg(frame, env):
    meta, path, size = frame
    data = file_bytes(path, env["max_bytes"])
    require(
        len(data) == size
        and data.startswith(b"\xff\xd8\xff")
        and data.endswith(b"\xff\xd9")
        and sha(data) == meta["sha256"],
        "frame_bytes_or_sha_mismatch",
    )
    return data


class VideoAPI:
    def __init__(self, env, video):
        self.env, self.video = env, video
        self.name = video["video_name"]
        self.out = expand(env["out_root"]).resolve() / self.name
        self.client = Client(env)

    def kb(self, create=False, allow_missing=False):
        binding = self.out / "kb.json"
        d = self.client.resolve(
            self.name, create=create and not binding.exists(), allow_missing=allow_missing
        )
        if binding.exists():
            saved = read_json(binding)
            require(
                d
                and d["id"] == saved["kb_id"]
                and d["tenant_id"] == saved["tenant_id"]
                and self.env["weknora_base"] == saved["origin"],
                "local_kb_binding_mismatch",
            )
        if d:
            self.env["embed_model_id"] = d["embedding_model_id"]
        return d

    def inventory(self, kb, frames):
        docs = {}
        for row in self.client.list_knowledge(kb["id"]):
            did = row["id"]
            if not (row.get("metadata") or {}).get("source_sha256"):
                row = self.client.get_knowledge(kb["id"], did)
            meta = row.get("metadata") or {}
            f = meta.get("frame", "")
            require(
                isinstance(f, str) and f.isdigit() and 0 <= int(f) < len(frames),
                "foreign_document_no_write",
                409,
            )
            f = int(f)
            require(
                f not in docs
                and all(meta.get(k) == v for k, v in frames[f][0].items())
                and row.get("parse_status") not in ("failed", "deleting")
                and row.get("channel", self.env["channel"]) == self.env["channel"],
                "existing_frame_conflict",
                409,
            )
            docs[f] = did
        return docs

    def validate_receipt(self, result, kb, did, meta):
        require(
            result.get("ok") is True
            and result.get("kb_id") == kb["id"]
            and result.get("tenant_id") == kb["tenant_id"]
            and result.get("knowledge_id") == did
            and result.get("embedding_model_id") == kb["embedding_model_id"]
            and result.get("dimension") == self.env["embed_dim"]
            and result.get("model") == self.env["embed_model_name"]
            and result.get("image_prompt") == self.env["image_prompt"],
            "receipt_scope_mismatch",
            409,
        )
        att = result["caption_attestation"]
        require(
            result["channel"] == self.env["channel"]
            and result["metadata"] == meta
            and result["original_sha256"] == meta["sha256"]
            and result["chunk_type"] == "image_vector"
            and result["parse_status"] == "completed"
            and ident(result["chunk_id"])
            and SHA.fullmatch(result["embedding_f32le_sha256"])
            and type(result["cosine"]) in (int, float)
            and 0.9999 <= result["cosine"] <= 1.000001
            and att["verified"] is True
            and att["label"] == meta["ref_label"]
            and att["model"] == meta["label_model"]
            and att["trace_attempt"] == 1
            and att["ocr"] is False
            and att["summary"] is False,
            "strict_receipt_failed",
            409,
        )

    def poll(self, kb, did, meta):
        deadline = time.monotonic() + self.env["poll_timeout"]
        while True:
            d = self.client.get_knowledge(kb["id"], did)
            require(d.get("parse_status") not in ("failed", "deleting"), "parse_failed_no_resubmit", 409)
            if d.get("parse_status") == "completed":
                result = self.client.compat(kb, "receipt/" + ident(did))
                require(result["knowledge_id"] == did, "receipt_wrong_document")
                if result.get("ok") is True:
                    self.validate_receipt(result, kb, did, meta)
                    return result
                require(result.get("phase") == "pending", "receipt_failed", 409)
            left = deadline - time.monotonic()
            require(left > 0, "poll_timeout_resume_existing_only", 202)
            time.sleep(min(2, left))

    def process(self, kb, frames, f, docs, read_only):
        meta = frames[f][0]
        state = self.out / "receipts" / f"{kb['id']}-f{f:06d}.json"
        saved = read_json(state) if state.exists() else None
        did = docs.get(f)
        if saved:
            require(
                saved.get("metadata") == meta and did and saved.get("knowledge_id", did) == did,
                "unresolved_intent_or_changed_document_no_resubmit",
                409,
            )
        if not did:
            require(not read_only, "missing_frame_read_only", 409)
            data = jpeg(frames[f], self.env)
            url = self.env["label_url"]
            pc = caption_gate.processing(meta["ref_label"], url, model=meta["label_model"], endpoint=url)
            # Recheck mutable KB policy immediately before the submission.
            current = self.client.get_kb(kb["id"], self.name)
            caption_gate.check_kb(current, kb["id"], self.name, kb["tenant_id"], kb["embedding_model_id"])
            state.parent.mkdir(exist_ok=True, parents=True)
            with state.open("x", encoding="utf-8") as stream:
                json.dump(dict(metadata=meta, status="submit_attempted"), stream)
            try:
                did = self.client.upload_file(
                    kb["id"],
                    data,
                    meta["source_file"],
                    metadata=meta,
                    file_name=meta["shot"] + "/" + meta["source_file"],
                    process_config=pc,
                )
            except Fault as exc:
                if exc.status != 409:
                    raise
                did = self.inventory(kb, frames).get(f)
                require(did, "duplicate_content_not_same_frame", 409)
            persist(state, dict(metadata=meta, knowledge_id=did, status="waiting"))
        receipt = self.poll(kb, did, meta)
        persist(state, receipt)
        return receipt

    def ingest(self, dry_run=False, verify_only=False, first_only=False, *, single=None):
        if not self.env["label_url"]:
            raise ConfigError("missing BM_WEKNORA_LABEL_URL")
        pkg = Path(self.video["frame_pkg"]).resolve()
        require(not self.out.resolve().is_relative_to(pkg), "store_receipts_outside_package")
        frames = frame_meta(self.video, self.env)
        chosen = [single] if single is not None else [0] if first_only else range(len(frames))
        require(all(0 <= i < len(frames) for i in chosen), "frame_out_of_range")
        if single is None:
            require(
                len(list((pkg / "frames/all-frames").glob("*.jp*g"))) == len(frames), "extra_or_missing_frame"
            )
        for i in chosen:
            jpeg(frames[i], self.env)
        kb = self.kb(
            create=not (dry_run or verify_only or single is not None),
            allow_missing=dry_run and single is None,
        )
        if not kb:
            print("DRY-RUN: KB absent. Creation and preflight pending.")
            return
        binding = dict(
            kb_id=kb["id"],
            tenant_id=kb["tenant_id"],
            video=self.name,
            origin=self.env["weknora_base"],
            source_sha256=frames[0][0]["source_sha256"],
            model_id=kb["embedding_model_id"],
            label_model=self.env["stub_name"],
        )
        if (self.out / "kb.json").exists():
            require(read_json(self.out / "kb.json") == binding, "project_binding_changed")
        # Pin even a newly created empty KB before preflight. If the host is offline,
        # the next run can reconcile this exact KB without another create request.
        if not (dry_run or verify_only):
            persist(self.out / "kb.json", binding)
        self.client.preflight(kb)
        docs = self.inventory(kb, frames)
        print("Preflight OK: kb=" + kb["id"] + " existing=" + str(len(docs)), flush=True)
        if dry_run:
            return
        if verify_only:
            persist(self.out / "kb.json", binding)
        index, seen = [], {}
        for f in chosen:
            meta = frames[f][0]
            alias = seen.setdefault(meta["sha256"], f)
            row = dict(
                frame=f, sha256=meta["sha256"], label=meta["ref_label"], shot=meta["shot"], same_as=None
            )
            if alias != f and f not in docs:
                row.update(same_as=alias, knowledge_id=None, vector_ok=True)
            else:
                receipt = self.process(kb, frames, f, docs, verify_only)
                row.update(knowledge_id=receipt["knowledge_id"], vector_ok=True, cosine=receipt["cosine"])
                if f == chosen[0] or (f + 1) % 10 == 0:
                    print(
                        f"FV-08 verified f{f} sha256={meta['sha256']} cosine={receipt['cosine']:.8f}",
                        flush=True,
                    )
            index.append(row)
        partial = first_only or single is not None
        if not partial:
            with (self.out / "frames.jsonl.tmp").open("w", encoding="utf-8") as stream:
                for row in index:
                    stream.write(json.dumps(row, ensure_ascii=False) + "\n")
            (self.out / "frames.jsonl.tmp").replace(self.out / "frames.jsonl")
        report = {
            **binding,
            "scope": "one" if partial else "all",
            "verified_originals": sum(x["same_as"] is None for x in index),
            "frames": len(index),
            "minimum_cosine": min(x["cosine"] for x in index if x["same_as"] is None),
            "pass": True,
        }
        persist(self.out / ("single_report.json" if partial else "report.json"), report)
        print(json.dumps(report, ensure_ascii=False))

    def export(self):
        import numpy as np

        kb = self.kb()
        frames = frame_meta(self.video, self.env)
        info = {}
        matrix = np.empty((len(frames), self.env["embed_dim"]), dtype=np.float32)
        ids, chunks = set(), set()
        for row, raw in self.client.vectors(kb):
            f = row["frame"]
            require(
                f < len(frames) and row["knowledge_id"] not in ids and row["chunk_id"] not in chunks,
                "duplicate_or_extra_vector",
            )
            ids.add(row["knowledge_id"])
            chunks.add(row["chunk_id"])
            meta = frames[f][0]
            require(
                all(
                    row.get(k) == meta[k]
                    for k in (
                        "sha256",
                        "ref_label",
                        "shot",
                        "source_sha256",
                        "pts",
                        "time_base",
                        "label_model",
                    )
                ),
                "vector_frame_binding_mismatch",
            )
            receipt = read_json(self.out / "receipts" / f"{kb['id']}-f{f:06d}.json")
            self.validate_receipt(receipt, kb, row["knowledge_id"], meta)
            require(
                all(receipt.get(k) == row[k] for k in ("knowledge_id", "chunk_id", "embedding_f32le_sha256")),
                "vector_not_bound_to_receipt_run_verify_only",
            )
            v = np.frombuffer(raw, dtype="<f4")
            norm = np.linalg.norm(v)
            require(np.isfinite(norm) and norm > 0, "invalid_vector")
            matrix[f] = v / norm
            info[f] = dict(row, label=row["ref_label"])
        canonical = {}
        aliases = {}
        for i, (meta, _, _) in enumerate(frames):
            source = canonical.setdefault(meta["sha256"], i)
            if i not in info:
                require(source < i and source in info, "missing_image_vector")
                aliases[i] = source
                matrix[i] = matrix[source]
            jpeg(frames[i], self.env)
        self.aliases = aliases
        return kb["id"], matrix, info

    def search(self, args):
        kb = self.kb()
        frames = frame_meta(self.video, self.env)
        docs = self.inventory(kb, frames)
        by_id = {did: i for i, did in docs.items()}
        require(args.top > 0 and args.skip_adjacent >= 0, "invalid_query_options")

        def hits(rows, exclude=None):
            seen = set()
            for row in rows:
                if row.get("chunk_type") != "image_vector":
                    continue
                did = row["knowledge_id"]
                require(did in by_id, "unknown_frame_hit")
                i = by_id[did]
                meta, path, _ = frames[i]
                if (
                    i in seen
                    or (exclude is not None and abs(i - exclude) <= args.skip_adjacent)
                    or (args.shot and meta["shot"] not in args.shot)
                ):
                    continue
                seen.add(i)
                d = self.client.get_knowledge(kb["id"], did)
                key = (d.get("custom_metadata") or {}).get("role") == "keyframe"
                if args.keyframes_only and not key:
                    continue
                require(math.isfinite(row["score"]), "invalid_score")
                yield dict(
                    frame=i,
                    shot=meta["shot"],
                    file=str(path),
                    label=meta["ref_label"],
                    score=row["score"],
                    is_keyframe=key,
                    knowledge_id=did,
                )

        results = []

        def add(query, rows, exclude=None):
            import itertools

            selected = list(itertools.islice(hits(rows, exclude), args.top))
            results.append(dict(query=query, hits=selected, insufficient=len(selected) < args.top))

        if args.frame is not None:
            require(0 <= args.frame < len(frames), "frame_out_of_range")
            add(
                {"frame": args.frame},
                self.client.search_image(kb["id"], jpeg(frames[args.frame], self.env), limit=200),
                args.frame,
            )
        if args.image:
            add({"image": args.image}, self.client.search_image(kb["id"], args.image, limit=200))
        for text in args.text:
            add({"text": text}, self.client.search_text(kb["id"], text, 200))
        print(
            json.dumps(
                dict(
                    video=self.name,
                    kb_id=kb["id"],
                    ranking="server",
                    match_count=200,
                    exhaustive=False,
                    results=results,
                ),
                ensure_ascii=False,
            )
        )


def one_frame(args):
    require(not args.login and not args.credential_file, "api_mode_requires_environment_key")
    e = api_env(args.name)
    require(not e["kb_id"] or e["kb_id"] == args.kb, "wrong_project")
    e.update(kb_id=ident(args.kb), poll_timeout=args.wait)
    api = VideoAPI(
        e,
        dict(
            video_name=args.name,
            frame_pkg=args.package,
            total_frames=args.total,
            cuts=None,
            label_prefix=default_prefix(args.name),
        ),
    )
    api.out = args.out.resolve()
    api.ingest(dry_run=not (args.apply or args.resume), verify_only=args.resume, single=args.frame)
