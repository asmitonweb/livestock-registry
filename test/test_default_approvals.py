"""Two native stages per policy, each completed by the named officer or admin; never auto-approval."""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "livestock-extension/tests"))
import seed_rows  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
ADMIN_RULE = {"rule_type": "user", "rule_value": {"user_id": "admin"}, "kind": "approver", "required": False}


def test_all_domain_and_reference_policies_complete_on_the_named_officer_or_admin():
    policies = json.loads((ROOT / "docs/refactor/configuration/default-awe-policies.json").read_text())
    assert len(policies) == 3
    assert len({p["policy_key"] for p in policies}) == 3
    for policy in policies:
        assert policy["policy_key"].endswith(".default")
        assert policy["forbid_self_approval"] is False
        assert policy["forbid_repeat_approvers"] is False
        assert [stage["stage_order"] for stage in policy["stages"]] == [1, 2]
        for stage, reviewer in zip(policy["stages"], ("alex.carter", "nina.patel")):
            assert stage["mode"] == "any-n" and stage["mode_value"] == 1
            assert stage["on_empty"] == "block"
            assert stage["rules"] == [{"rule_type": "user", "rule_value": {"user_id": reviewer}, "kind": "approver", "required": False}, ADMIN_RULE]


def test_seeds_match_the_declared_policies():
    package = next(ROOT.glob("*-extension/src/openg2p_registry_*_extension"))
    seeds = package / "awe_meta_data"
    assert sorted(p.name for p in seeds.iterdir() if p.is_file()) == [
        "10_approval_policy.sql", "20_approval_stage.sql", "30_approver_rule.sql",
        "40_callback_secret.sql.tpl", "70_farmer_from_registry_auto_approve.sql"]
    stage_sql = (seeds / "20_approval_stage.sql").read_text()
    rule_sql = (seeds / "30_approver_rule.sql").read_text()
    assert "Officers" not in stage_sql and stage_sql.count("'First approval'") == stage_sql.count("'Second approval'") == 3
    assert "'all'" not in stage_sql and stage_sql.count("'any-n',1,") == 1
    seeded_stage_ids = re.findall(r"\('([0-9a-f-]{36})','registry\.", stage_sql)
    assert len(seeded_stage_ids) == 6
    assert rule_sql.count("alex.carter") == rule_sql.count("nina.patel") == 3
    assert rule_sql.count('"admin"') == 6
    assert len(set(re.findall(r"\('([0-9a-f-]{36})'", rule_sql))) == 12, "every approver rule needs its own stable id"
    for key, order in re.findall(r"'(registry\.[a-z_]+\.[a-z-]+\.default)',(\d),'(?:First|Second) approval", stage_sql):
        assert re.search(re.escape("'" + key + "'") + rf",{order},'" + re.escape('{"user_id": "admin"}'), rule_sql)
    # The platform's callback_secret template, carried unchanged (the seed image
    # replaces awe_meta_data and would otherwise drop it).
    template = (seeds / "40_callback_secret.sql.tpl").read_text()
    assert "${AWE_CALLBACK_SECRET_ID}" in template and "${AWE_CALLBACK_HMAC_SECRET}" in template
    others = "\n".join(p.read_text() for p in seeds.glob("*.sql"))
    assert "'expression'" not in others
    assert "UPDATE public." not in others and "DELETE FROM" not in others


def test_default_bindings_do_not_request_geographic_candidates_or_install_override():
    package = next(ROOT.glob("*-extension/src/openg2p_registry_*_extension"))
    bindings = seed_rows.rows("g2p_registry_awe_policy_configurations")
    defaults = [r for r in bindings if r["policy_key"].endswith(".default")]
    assert defaults and all(not r.get("context_field_names") for r in defaults)
    text = str(bindings)
    assert "geo_woreda" not in text and "farmer_reference_approver_ids" not in text
    assert "install_geo_approval" not in (package / "app.py").read_text()
