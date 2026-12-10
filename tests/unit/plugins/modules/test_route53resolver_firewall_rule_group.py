# (c) 2026 Red Hat Inc.

# This file is part of Ansible
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

from unittest.mock import MagicMock
from unittest.mock import patch

from ansible_collections.amazon.aws.plugins.modules import route53resolver_firewall_rule_group as rule_group_module

module_name = "ansible_collections.amazon.aws.plugins.modules.route53resolver_firewall_rule_group"

RULE_GROUP = {
    "Id": "rslvr-frg-0123456789abcdef0",
    "Arn": "arn:aws:route53resolver:us-east-1:123456789012:firewall-rule-group/rslvr-frg-0123456789abcdef0",
    "Name": "my-rule-group",
    "RuleCount": 0,
    "Status": "COMPLETE",
    "OwnerId": "123456789012",
    "CreatorRequestId": "req-1",
    "ShareStatus": "NOT_SHARED",
}


@patch(f"{module_name}.find_firewall_rule_groups_by_name")
def test_find_rule_group_no_match(m_find):
    m_find.return_value = []
    module = MagicMock()
    client = MagicMock()

    result = rule_group_module.find_rule_group(module, client, "my-rule-group")

    assert result is None
    module.fail_json.assert_not_called()


@patch(f"{module_name}.find_firewall_rule_groups_by_name")
def test_find_rule_group_single_match(m_find):
    m_find.return_value = [RULE_GROUP]
    module = MagicMock()
    client = MagicMock()

    result = rule_group_module.find_rule_group(module, client, "my-rule-group")

    assert result == RULE_GROUP
    module.fail_json.assert_not_called()


@patch(f"{module_name}.find_firewall_rule_groups_by_name")
def test_find_rule_group_ambiguous(m_find):
    m_find.return_value = [RULE_GROUP, dict(RULE_GROUP, Id="rslvr-frg-second")]
    module = MagicMock()
    client = MagicMock()

    rule_group_module.find_rule_group(module, client, "my-rule-group")

    assert module.fail_json.call_count == 1


def test_create_rule_group_without_tags():
    module = MagicMock()
    client = MagicMock()
    client.create_firewall_rule_group.return_value = {"FirewallRuleGroup": RULE_GROUP}

    result = rule_group_module.create_rule_group(module, client, "my-rule-group", "req-1", None)

    assert result == RULE_GROUP
    client.create_firewall_rule_group.assert_called_with(Name="my-rule-group", CreatorRequestId="req-1")


def test_create_rule_group_with_tags():
    module = MagicMock()
    client = MagicMock()
    client.create_firewall_rule_group.return_value = {"FirewallRuleGroup": RULE_GROUP}

    rule_group_module.create_rule_group(module, client, "my-rule-group", "req-1", {"environment": "dev"})

    client.create_firewall_rule_group.assert_called_with(
        Name="my-rule-group",
        CreatorRequestId="req-1",
        Tags=[{"Key": "environment", "Value": "dev"}],
    )


def test_create_rule_group_generates_creator_request_id():
    module = MagicMock()
    client = MagicMock()
    client.create_firewall_rule_group.return_value = {"FirewallRuleGroup": RULE_GROUP}

    rule_group_module.create_rule_group(module, client, "my-rule-group", None, None)

    _, kwargs = client.create_firewall_rule_group.call_args
    assert kwargs["CreatorRequestId"]


def test_delete_rule_group():
    module = MagicMock()
    client = MagicMock()

    rule_group_module.delete_rule_group(module, client, RULE_GROUP["Id"])

    client.delete_firewall_rule_group.assert_called_with(FirewallRuleGroupId=RULE_GROUP["Id"])


def test_tag_rule_group_no_op():
    module = MagicMock()
    module.check_mode = False
    client = MagicMock()

    changed = rule_group_module.tag_rule_group(
        module, client, RULE_GROUP["Arn"], {"environment": "dev"}, {"environment": "dev"}, True
    )

    assert changed is False
    client.tag_resource.assert_not_called()
    client.untag_resource.assert_not_called()


def test_tag_rule_group_add_and_remove_with_purge():
    module = MagicMock()
    module.check_mode = False
    client = MagicMock()

    changed = rule_group_module.tag_rule_group(
        module, client, RULE_GROUP["Arn"], {"environment": "dev"}, {"owner": "ansible"}, True
    )

    assert changed is True
    client.untag_resource.assert_called_with(ResourceArn=RULE_GROUP["Arn"], TagKeys=["environment"])
    client.tag_resource.assert_called_with(ResourceArn=RULE_GROUP["Arn"], Tags=[{"Key": "owner", "Value": "ansible"}])


def test_tag_rule_group_add_without_purge():
    module = MagicMock()
    module.check_mode = False
    client = MagicMock()

    changed = rule_group_module.tag_rule_group(
        module, client, RULE_GROUP["Arn"], {"environment": "dev"}, {"owner": "ansible"}, False
    )

    assert changed is True
    client.untag_resource.assert_not_called()
    client.tag_resource.assert_called_with(ResourceArn=RULE_GROUP["Arn"], Tags=[{"Key": "owner", "Value": "ansible"}])


def test_tag_rule_group_check_mode_does_not_call_api():
    module = MagicMock()
    module.check_mode = True
    client = MagicMock()

    changed = rule_group_module.tag_rule_group(
        module, client, RULE_GROUP["Arn"], {"environment": "dev"}, {"owner": "ansible"}, True
    )

    assert changed is True
    client.tag_resource.assert_not_called()
    client.untag_resource.assert_not_called()
