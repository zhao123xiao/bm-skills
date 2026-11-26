"""Doc-integrity tests for the bm-skills skill package.

These guard the things that actually broke in production review:
stale numbers, unreferenced reference files, and rule tables drifting.
"""

import re
from pathlib import Path

import pytest

SKILL_DIR = Path(__file__).resolve().parents[1] / "skill" / "bm-skills"
SKILL = SKILL_DIR / "SKILL.md"
REFS = sorted((SKILL_DIR / "references").glob("*.md"))

# values that were measured wrong once and must not silently return
STALE = {
    "2.898": {"旧", "作废", "不是", "二次", "包围盒", "更正"},
    "0.743": {"旧", "作废", "不是", "更正"},
    "已知坑 33 条": {"旧", "作废", "更正"},
    "4 份 references": {"旧", "作废", "更正"},
}


def test_skill_and_refs_exist():
    assert SKILL.is_file()
    assert len(REFS) >= 8


def test_every_ref_is_referenced_from_skill():
    text = SKILL.read_text(encoding="utf-8")
    missing = [p.name for p in REFS if p.name not in text]
    assert not missing, f"references not linked from SKILL.md: {missing}"


def test_every_ref_has_h1_and_no_placeholders():
    for path in REFS:
        text = path.read_text(encoding="utf-8")
        assert text.lstrip().startswith("# "), f"{path.name}: missing H1"
        for bad in ("TODO", "TBD", "待补", "PLACEHOLDER"):
            assert bad not in text, f"{path.name}: contains placeholder {bad}"


@pytest.mark.parametrize("token,excuses", STALE.items())
def test_no_stale_numbers_without_context(token, excuses):
    offenders = []
    for path in [SKILL, *REFS]:
        for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if token in line and not any(word in line for word in excuses):
                offenders.append(f"{path.name}:{lineno}: {line.strip()[:80]}")
    assert not offenders, "stale value without correction context:\n" + "\n".join(offenders)


def test_pitfalls_ids_unique_and_contiguous():
    text = (SKILL_DIR / "references" / "pitfalls.md").read_text(encoding="utf-8")
    ids = [int(m.group(1)) for m in re.finditer(r"^\|\s*(\d+)\s*\|", text, re.M)]
    assert ids, "pitfall table not found"
    assert len(ids) == len(set(ids)), "duplicate pitfall ids"
    assert ids == list(range(1, len(ids) + 1)), f"pitfall ids not contiguous: {ids[:5]}...{ids[-5:]}"


def test_skill_declares_version_and_stop_conditions():
    text = SKILL.read_text(encoding="utf-8")
    assert re.search(r"版本 \*\*\d+\.\d+\.\d+\*\*", text), "SKILL.md missing version line"
    assert "awaiting_user_shot_review" in text
    assert "禁止用缩放掩盖空间错误" in text


def test_reference_links_resolve():
    """Every `references/x.md` mentioned anywhere must exist."""
    missing = []
    for path in [SKILL, *REFS]:
        for name in re.findall(r"`?references/([\w\-]+\.md)`?", path.read_text(encoding="utf-8")):
            if not (SKILL_DIR / "references" / name).is_file():
                missing.append(f"{path.name} -> {name}")
    assert not missing, f"broken reference links: {missing}"

def test_comparison_layout_docs_are_whitebox_above_original():
    active_docs = [SKILL, *REFS, SKILL_DIR.parents[1] / "README.md"]
    obsolete = ("上方原片、下方白模", "上原片、下白模", "original on top, whitebox below",
                "original above and the whitebox below")
    for path in active_docs:
        text = path.read_text(encoding="utf-8")
        for phrase in obsolete:
            assert phrase not in text, f"{path.name}: reversed comparison layout: {phrase}"
    for path in (SKILL, SKILL_DIR / "references" / "spec-map.md",
                 SKILL_DIR / "references" / "delivery-checklist.md"):
        text = path.read_text(encoding="utf-8")
        assert "上白模、下原片" in text, f"{path.name}: missing agreed comparison layout"
        assert "2026-11-18" in text, f"{path.name}: missing amendment provenance"
    assert "[whitebox][original]vstack=inputs=2" in SKILL.read_text(encoding="utf-8")


def test_skill_and_tool_versions_stay_in_sync():
    root = SKILL_DIR.parents[1]
    skill_version = re.search(r"版本 \*\*(\d+\.\d+\.\d+)\*\*", SKILL.read_text(encoding="utf-8")).group(1)
    project = (root / "pyproject.toml").read_text(encoding="utf-8")
    server = (root / "mcp" / "whitebox_mcp" / "server.py").read_text(encoding="utf-8")
    readme = (root / "README.md").read_text(encoding="utf-8")
    assert f'version = "{skill_version}"' in project
    assert f'"serverInfo": {{"name": "bm-skills", "version": "{skill_version}"}}' in server
    assert f"skill 当前 **{skill_version}**" in readme


def test_pitfall_count_in_skill_matches_table():
    text = (SKILL_DIR / "references" / "pitfalls.md").read_text(encoding="utf-8")
    ids = [int(m.group(1)) for m in re.finditer(r"^\|\s*(\d+)\s*\|", text, re.M)]
    skill = SKILL.read_text(encoding="utf-8")
    m = re.search(r"已知坑\s*(\d+)\s*条", skill)
    assert m, "SKILL.md missing pitfall count"
    assert int(m.group(1)) == len(ids), f"SKILL says {m.group(1)} pitfalls, table has {len(ids)}"


def test_round4_refs_and_routes_exist():
    for name in ("camera-movement.md", "staging-action.md", "art-direction.md"):
        assert (SKILL_DIR / "references" / name).is_file(), f"missing round-4 ref {name}"
        assert name in SKILL.read_text(encoding="utf-8"), f"{name} not routed from SKILL.md"


def test_retired_claims_stay_retired():
    """Claims the fourth research round disproved must not return as active rules."""
    retired = [
        ("角速度定量标准未取到", None),
        ("每 10–20 帧一个 key", ("无来源", "删除", "不要", "未取到")),
        ("一镜一主运镜", ("→", "改", "旧", "不再", "例外")),
    ]
    for path in [SKILL, *REFS]:
        for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            for phrase, allow in retired:
                if phrase in line:
                    assert allow is None or any(w in line for w in allow), (
                        f"{path.name}:{lineno}: retired claim without correction context: {line.strip()[:90]}"
                    )


def test_round4_numbers_have_provenance():
    """The 7-second pan rule and gait triple must carry a source marker."""
    cam = (SKILL_DIR / "references" / "camera-movement.md").read_text(encoding="utf-8")
    assert "0.143" in cam and "reddigitalcinema" in cam
    stg = (SKILL_DIR / "references" / "staging-action.md").read_text(encoding="utf-8")
    for token in ("1.40", "120", "0.72", "13.7"):
        assert token in stg, f"staging-action.md missing gait token {token}"
    lit = (SKILL_DIR / "references" / "lighting.md").read_text(encoding="utf-8")
    # The retired ratio may be omitted. If cited, it must still be qualified.
    for line in lit.splitlines():
        if "2:1" in line:
            assert "旧" in line and "不是本片必须" in line, line


def test_round5_scene_match_ref_and_route():
    ref = SKILL_DIR / "references" / "scene-match.md"
    assert ref.is_file(), "missing scene-match.md"
    text = ref.read_text(encoding="utf-8")
    assert "scene-match.md" in SKILL.read_text(encoding="utf-8")
    for token in ("HFOV", "世界锁定", "2.00 m", "2.032", "Project from View", "T91398", "SMC-01", "SMC-10"):
        assert token in text, f"scene-match.md missing token {token}"


def test_round5_pitfalls_cover_plate_mismatch():
    text = (SKILL_DIR / "references" / "pitfalls.md").read_text(encoding="utf-8")
    for pid in range(55, 62):
        assert re.search(rf"^\|\s*{pid}\s*\|", text, re.M), f"pitfalls missing #{pid}"
    for phrase in ("billboard", "Project from View", "走廊", "sensor_fit"):
        assert phrase in text, f"pitfalls missing symptom keyword {phrase}"


def test_door_height_anchor_is_not_21m():
    """2.1 m door height caused a systematic 4-5% scale error; it must stay retired."""
    craft = (SKILL_DIR / "references" / "craft.md").read_text(encoding="utf-8")
    assert "门 2.1 m" not in craft
    assert "2.00 m" in craft and "2.032" in craft


def test_camera_sensor_fit_guard_present():
    cam = (SKILL_DIR / "references" / "camera-movement.md").read_text(encoding="utf-8")
    assert "sensor_fit == 'HORIZONTAL'" in cam
    assert "焦距变 ≥20 mm" not in cam
    assert "HFOV 相对变化" in cam


def test_round6_frame_audit_gates_exist():
    ref = SKILL_DIR / "references" / "frame-audit.md"
    assert ref.is_file(), "missing frame-audit.md"
    text = ref.read_text(encoding="utf-8")
    assert "frame-audit.md" in SKILL.read_text(encoding="utf-8")
    for token in ("T1 场景/相机", "T2 动作/走位", "T3 接触/物理", "T4 光影/可见性", "T5 交付/语义",
                  "bound_hit", "must_not_appear", "visual_pass", "83 帧", "15.05", "0.83%", "Q0/Q1"):
        assert token in text, f"frame-audit.md missing {token}"
    cl = (SKILL_DIR / "references" / "delivery-checklist.md").read_text(encoding="utf-8")
    assert "T1 场景/相机" in cl and "T3 接触/物理" in cl and "Q0" in cl and "Q1" in cl


def test_repair_resources_are_reachable_from_skill_index():
    skill = SKILL.read_text(encoding="utf-8").split("## 8.", 1)[1]
    for token in ("references/production-feedback-r1-r2.md", "references/dynamic-light-events.md", "references/staging-action.md",
                  "templates/repair-card.md", "references/review-evidence.md",
                  "tools/review_evidence.py"):
        assert token in skill


def test_skill_package_and_mcp_versions_are_aligned():
    repo = SKILL_DIR.parents[1]
    pyproject = (repo / "pyproject.toml").read_text(encoding="utf-8")
    server = (repo / "mcp" / "whitebox_mcp" / "server.py").read_text(encoding="utf-8")
    readme = (repo / "README.md").read_text(encoding="utf-8")
    version = re.search(r'^version = "([0-9.]+)"$', pyproject, re.M).group(1)
    assert f'"serverInfo": {{"name": "bm-skills", "version": "{version}"}}' in server
    assert f"skill 当前 **{version}**" in readme
    assert f"版本 **{version}**" in SKILL.read_text(encoding="utf-8")


def test_build_order_no_longer_contradicts():
    skill = SKILL.read_text(encoding="utf-8")
    assert "拆镜 → 场景 → 相机 → 镜头验收" not in skill
    assert "粗场景骨架" in skill
    ref = (SKILL_DIR / "references" / "scene-match.md").read_text(encoding="utf-8")
    for token in ("image_alignment", "scale_evidence", "world_plausibility", "SMC-11", "SMC-13"):
        assert token in ref, f"scene-match.md missing {token}"


def test_l3_asset_identity_not_hardcoded():
    ref = (SKILL_DIR / "references" / "character-l3.md").read_text(encoding="utf-8")
    for token in ("asset_sha256", "blender_version", "2.42266", "evaluated mesh"):
        assert token in ref, f"character-l3.md missing {token}"


def test_073_startup_does_not_hardcode_l3_height():
    skill = SKILL.read_text(encoding="utf-8")
    assert "L3 mesh 实测 **2.315 m**" not in skill
    assert "只认本次实测" in skill and "2.42266" in skill
    changelog = (SKILL_DIR / "CHANGELOG.md").read_text(encoding="utf-8")
    assert "`n- " not in changelog.replace("`` `n- ``", "")
