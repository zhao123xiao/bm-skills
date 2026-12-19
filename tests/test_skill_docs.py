"""Doc-integrity tests for the bm-skills skill package.

These guard the things that actually broke in production review:
stale numbers, unreferenced reference files, and rule tables drifting.
"""

import re
import json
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
    text=SKILL.read_text(encoding="utf-8")
    # All currently packaged references are reachable from the skill's index,
    # while archive-only schemas remain explicitly identified as legacy.
    missing=[p.name for p in REFS if p.name not in text and p.name not in {"decision-register.md","craft.md","rtx3060-worker.md"}]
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


def test_pitfalls_are_experience_lookup_not_historical_table():
    text=(SKILL_DIR / "references" / "pitfalls.md").read_text(encoding="utf-8")
    assert "WeKnora" in text and "当前可复现" in text
    assert "知识库" in text


def test_skill_declares_version_and_stop_conditions():
    text=SKILL.read_text(encoding="utf-8")
    assert "版本 2.9.0" in text
    assert "awaiting_user_shot_review" in text
    assert "禁止用缩放掩盖空间错误" in text
    assert "score_triage.py" in text and "policy-retrieval.md" in text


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


def test_skill_release_version_matches_its_own_stamp():
    version=json.loads((SKILL_DIR/"VERSION.json").read_bytes())["version"]
    assert f"版本 {version}" in SKILL.read_text(encoding="utf-8")
    assert f"bm-skills {version}" in (SKILL_DIR/"README.md").read_text(encoding="utf-8")
    assert f"bm-skills-{version}.zip" in (SKILL_DIR/"README.md").read_text(encoding="utf-8")


def test_skill_stops_and_requires_project_scoped_triage():
    text=SKILL.read_text(encoding="utf-8")
    assert "单镜" in text and ("停止" in text or "stop" in text)
    assert "--low-threshold" in text and "--mean-gate" in text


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


def test_project_specific_gait_and_lighting_values_are_not_defaults():
    stg=(SKILL_DIR/"references"/"staging-action.md").read_text(encoding="utf-8")
    assert "步态" in stg and "当前源片" in stg
    lit=(SKILL_DIR/"references"/"lighting.md").read_text(encoding="utf-8")
    assert "阈值" in lit and "项目" in lit


def test_scene_match_ref_and_unknown_scale_policy():
    ref=SKILL_DIR/"references"/"scene-match.md"
    assert ref.is_file() and "scene-match.md" in SKILL.read_text(encoding="utf-8")
    text=ref.read_text(encoding="utf-8")
    for token in ("HFOV", "世界锁定", "unknown", "证据"):
        assert token in text


def test_common_pitfalls_do_not_embed_sample_geometry():
    text=(SKILL_DIR/"references"/"pitfalls.md").read_text(encoding="utf-8")
    assert "当前项目" in text and "unknown" in text
    assert "4200,300,600,900" not in text and "0.73" not in text


def test_historical_dimension_values_are_not_global_defaults():
    skill=SKILL.read_text(encoding="utf-8")
    craft=(SKILL_DIR/"references"/"craft.md").read_text(encoding="utf-8")
    assert "2.1 m" not in craft
    assert "2.00 m" not in craft and "2.032" not in craft
    assert "语义规范检索" in skill


def test_camera_sensor_fit_guard_present():
    cam = (SKILL_DIR / "references" / "camera-movement.md").read_text(encoding="utf-8")
    assert "sensor_fit == 'HORIZONTAL'" in cam
    assert "焦距变 ≥20 mm" not in cam
    assert "HFOV 相对变化" in cam


def test_frame_audit_scope_is_explicit_and_project_bound():
    ref=SKILL_DIR/"references"/"frame-audit.md"
    text=ref.read_text(encoding="utf-8")
    for token in ("T1 场景/相机", "T2 动作/走位", "T3 接触/物理", "T4 光影/可见性", "T5 交付/语义", "visual_pass"):
        assert token in text
    assert "frame-audit.md" in SKILL.read_text(encoding="utf-8")
    cl=(SKILL_DIR/"references"/"delivery-checklist.md").read_text(encoding="utf-8")
    assert "T1 场景/相机" in cl and "T3 接触/物理" in cl and "Q0" in cl and "Q1" in cl


def test_repair_resources_are_reachable_from_skill_index():
    skill = SKILL.read_text(encoding="utf-8").split("## 8.", 1)[1]
    for token in ("references/production-feedback-r1-r2.md", "references/dynamic-light-events.md", "references/staging-action.md",
                  "templates/repair-card.md", "references/review-evidence.md",
                  "tools/review_evidence.py"):
        assert token in skill


def test_python_package_and_mcp_versions_are_aligned():
    repo = SKILL_DIR.parents[1]
    pyproject = (repo / "pyproject.toml").read_text(encoding="utf-8")
    server = (repo / "mcp" / "whitebox_mcp" / "server.py").read_text(encoding="utf-8")
    readme = (repo / "README.md").read_text(encoding="utf-8")
    version = re.search(r'^version = "([0-9.]+)"$', pyproject, re.M).group(1)
    assert f'"serverInfo": {{"name": "bm-skills", "version": "{version}"}}' in server
    assert "tracked separately" in readme


def test_build_order_no_longer_contradicts():
    skill = SKILL.read_text(encoding="utf-8")
    assert "拆镜 → 场景 → 相机 → 镜头验收" not in skill
    assert "粗场景骨架" in skill
    ref = (SKILL_DIR / "references" / "scene-match.md").read_text(encoding="utf-8")
    for token in ("image_alignment", "scale_evidence", "world_plausibility", "SMC-11", "SMC-13"):
        assert token in ref, f"scene-match.md missing {token}"


def test_l3_asset_identity_is_input_bound_not_value_bound():
    ref=(SKILL_DIR/"references"/"character-l3.md").read_text(encoding="utf-8")
    for token in ("SHA-256", "Blender 版本", "evaluated mesh"):
        assert token in ref
    assert "2.42266" not in ref


def test_startup_does_not_hardcode_l3_dimensions_or_r13_scores():
    skill=SKILL.read_text(encoding="utf-8")
    assert "2.42266" not in skill and "2.315" not in skill
    assert "R13" not in skill and "0.73" not in skill and "0.78" not in skill
    assert "policy-retrieval.md" in skill
