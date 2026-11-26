# Resumable Review Journal

`tools/review_journal.py` stages review progress for a single immutable candidate. It requires `manifest.json` to contain `review_contract.protocol=bm-ai-frame-review/1.2`, a non-empty `candidate_id` and `scene_signature`, and for `Q1_character`, `actor_scope` plus its lowercase SHA-256. Older manifests have no candidate binding and must be prepared again under the new contract.

The journal binds its header and every appended record to the byte hash of the manifest, gate, and reviewer (`model`, `review_date`, `prompt_version`). It verifies each record's source index, one-based frame number, shot, comparison image hash, and current image bytes. Writes are append-only and synced; initialization and export refuse existing destinations. `status` distinguishes trusted staged entries, missing indices, and bad or stale entries. A damaged tail is reported and further append is refused so the existing bytes are not silently repaired or discarded.

The `export` command writes the requested 1.2 envelope with `protocol`, `gate`, `manifest_sha256`, `reviewer`, and `records`. Per-frame visual judgment fields remain the reviewer's responsibility. Progress means only that a record was staged against the named evidence; it does not prove the image was inspected or that its judgment is correct. The journal does not assign a verdict or user `visual_pass`.

The exported 1.2 envelope is intended for `tools/frame_review.py validate`, which checks the reviewer schema, frozen manifest hash, gate, frame coverage, and media evidence. Exporting or seeing complete journal coverage does not itself mean that this validator passed. Register this reference in the bm-skills Skill routing for resumable frame-review progress.

## First-party workflow reference

CVAT documents review progress on its task/job workflow: jobs expose a frame range, stage, state, assignee, duration, and task progress bar; task and job datasets can be exported. This supports a persisted, inspectable progress ledger associated with a review unit, while the present frame journal uses manifest frame indices and keeps final annotation validation separate.

- CVAT, *Tasks* (Jobs and task dataset export): https://docs.cvat.ai/docs/workspace/tasks-page/
