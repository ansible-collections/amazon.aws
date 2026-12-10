# (c) 2026 Red Hat Inc.

# This file is part of Ansible
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

from unittest.mock import MagicMock
from unittest.mock import patch

from ansible_collections.amazon.aws.plugins.modules import route53resolver_firewall_rule_group as rule_group_module
from ansible_collections.amazon.aws.plugins.modules import route53resolver_firewall_rule_group_info as info_module

rule_group_module_name = "ansible_collections.amazon.aws.plugins.modules.route53resolver_firewall_rule_group"
info_module_name = "ansible_collections.amazon.aws.plugins.modules.route53resolver_firewall_rule_group_info"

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

RULE_GROUP_1 = {
    "Id": "rslvr-frg-0123456789abcdef0",
    "Arn": "arn:aws:route53resolver:us-east-1:123456789012:firewall-rule-group/rslvr-frg-0123456789abcdef0",
    "Name": "my-rule-group",
}
RULE_GROUP_2 = {
    "Id": "rslvr-frg-aaaaaaaaaaaaaaaaa",
    "Arn": "arn:aws:route53resolver:us-east-1:123456789012:firewall-rule-group/rslvr-frg-aaaaaaaaaaaaaaaaa",
    "Name": "other-rule-group",
}


# ---------------------------------------------------------------------------
# route53resolver_firewall_rule_group
# ---------------------------------------------------------------------------


@patch(f"{rule_group_module_name}.find_firewall_rule_groups_by_name")
def test_find_rule_group_no_match(m_find):
    m_find.return_value = []
    module = MagicMock()
    client = MagicMock()

    result = rule_group_module.find_rule_group(module, client, "my-rule-group")

    assert result is None
    module.fail_json.assert_not_called()


@patch(f"{rule_group_module_name}.find_firewall_rule_groups_by_name")
def test_find_rule_group_single_match(m_find):
    m_find.return_value = [RULE_GROUP]
    module = MagicMock()
    client = MagicMock()

    result = rule_group_module.find_rule_group(module, client, "my-rule-group")

    assert result == RULE_GROUP
    module.fail_json.assert_not_called()


@patch(f"{rule_group_module_name}.find_firewall_rule_groups_by_name")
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


# ---------------------------------------------------------------------------
# route53resolver_firewall_rule_group_info
# ---------------------------------------------------------------------------


@patch(f"{info_module_name}.get_firewall_rule_group")
def test_get_rule_groups_by_id_found(m_get):
    m_get.return_value = RULE_GROUP_1
    module = MagicMock()
    module.params = {"rule_group_id": RULE_GROUP_1["Id"], "name": None}
    client = MagicMock()

    result = info_module.get_rule_groups(module, client)

    assert result == [RULE_GROUP_1]
    m_get.assert_called_with(client, module, RULE_GROUP_1["Id"])


@patch(f"{info_module_name}.get_firewall_rule_group")
def test_get_rule_groups_by_id_not_found(m_get):
    m_get.return_value = None
    module = MagicMock()
    module.params = {"rule_group_id": "rslvr-frg-missing", "name": None}
    client = MagicMock()

    result = info_module.get_rule_groups(module, client)

    assert result == []


@patch(f"{info_module_name}.list_firewall_rule_groups")
def test_get_rule_groups_by_name(m_list):
    m_list.return_value = [RULE_GROUP_1, RULE_GROUP_2]
    module = MagicMock()
    module.params = {"rule_group_id": None, "name": "my-rule-group"}
    client = MagicMock()

    result = info_module.get_rule_groups(module, client)

    assert result == [RULE_GROUP_1]


@patch(f"{info_module_name}.list_firewall_rule_groups")
def test_get_rule_groups_all(m_list):
    m_list.return_value = [RULE_GROUP_1, RULE_GROUP_2]
    module = MagicMock()
    module.params = {"rule_group_id": None, "name": None}
    client = MagicMock()

    result = info_module.get_rule_groups(module, client)

    assert result == [RULE_GROUP_1, RULE_GROUP_2]


@patch(f"{info_module_name}.get_firewall_rule_group_tags")
@patch(f"{info_module_name}.get_rule_groups")
@patch(f"{info_module_name}.AnsibleAWSModule")
def test_main_filters_by_tags(m_AnsibleAWSModule, m_get_rule_groups, m_get_tags):
    m_module = MagicMock()
    m_module.check_mode = False
    m_module.params = {"rule_group_id": None, "name": None, "tags": {"environment": "prod"}}
    m_AnsibleAWSModule.return_value = m_module

    m_get_rule_groups.return_value = [RULE_GROUP_1, RULE_GROUP_2]
    m_get_tags.side_effect = [
        {"environment": "prod"},
        {"environment": "dev"},
    ]

    info_module.main()

    exit_args = m_module.exit_json.call_args.kwargs
    assert exit_args["changed"] is False
    assert len(exit_args["rule_groups"]) == 1
    assert exit_args["rule_groups"][0]["name"] == "my-rule-group"
    assert exit_args["rule_groups"][0]["tags"] == {"environment": "prod"}


@patch(f"{info_module_name}.get_firewall_rule_group_tags")
@patch(f"{info_module_name}.get_rule_groups")
@patch(f"{info_module_name}.AnsibleAWSModule")
def test_main_no_filter_returns_all(m_AnsibleAWSModule, m_get_rule_groups, m_get_tags):
    m_module = MagicMock()
    m_module.check_mode = False
    m_module.params = {"rule_group_id": None, "name": None, "tags": None}
    m_AnsibleAWSModule.return_value = m_module

    m_get_rule_groups.return_value = [RULE_GROUP_1, RULE_GROUP_2]
    m_get_tags.return_value = {}

    info_module.main()

    exit_args = m_module.exit_json.call_args.kwargs
    assert len(exit_args["rule_groups"]) == 2


@patch(f"{info_module_name}.get_firewall_rule_group_tags")
@patch(f"{info_module_name}.get_rule_groups")
@patch(f"{info_module_name}.AnsibleAWSModule")
def test_main_ignores_access_denied_on_tags(m_AnsibleAWSModule, m_get_rule_groups, m_get_tags):
    m_module = MagicMock()
    m_module.check_mode = False
    m_module.params = {"rule_group_id": None, "name": None, "tags": None}
    m_AnsibleAWSModule.return_value = m_module

    m_get_rule_groups.return_value = [RULE_GROUP_1]
    m_get_tags.return_value = {}

    info_module.main()

    m_get_tags.assert_called_with(
        m_module.client.return_value, m_module, RULE_GROUP_1["Arn"], ignore_access_denied=True
    )
    exit_args = m_module.exit_json.call_args.kwargs
    assert exit_args["rule_groups"][0]["tags"] == {}
