# (c) 2026 Red Hat Inc.

# This file is part of Ansible
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

from unittest.mock import MagicMock
from unittest.mock import patch

from ansible_collections.amazon.aws.plugins.modules import route53resolver_firewall_rule_group_info as info_module

module_name = "ansible_collections.amazon.aws.plugins.modules.route53resolver_firewall_rule_group_info"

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


@patch(f"{module_name}.get_firewall_rule_group")
def test_get_rule_groups_by_id_found(m_get):
    m_get.return_value = RULE_GROUP_1
    module = MagicMock()
    module.params = {"rule_group_id": RULE_GROUP_1["Id"], "name": None}
    client = MagicMock()

    result = info_module.get_rule_groups(module, client)

    assert result == [RULE_GROUP_1]
    m_get.assert_called_with(client, module, RULE_GROUP_1["Id"])


@patch(f"{module_name}.get_firewall_rule_group")
def test_get_rule_groups_by_id_not_found(m_get):
    m_get.return_value = None
    module = MagicMock()
    module.params = {"rule_group_id": "rslvr-frg-missing", "name": None}
    client = MagicMock()

    result = info_module.get_rule_groups(module, client)

    assert result == []


@patch(f"{module_name}.list_firewall_rule_groups")
def test_get_rule_groups_by_name(m_list):
    m_list.return_value = [RULE_GROUP_1, RULE_GROUP_2]
    module = MagicMock()
    module.params = {"rule_group_id": None, "name": "my-rule-group"}
    client = MagicMock()

    result = info_module.get_rule_groups(module, client)

    assert result == [RULE_GROUP_1]


@patch(f"{module_name}.list_firewall_rule_groups")
def test_get_rule_groups_all(m_list):
    m_list.return_value = [RULE_GROUP_1, RULE_GROUP_2]
    module = MagicMock()
    module.params = {"rule_group_id": None, "name": None}
    client = MagicMock()

    result = info_module.get_rule_groups(module, client)

    assert result == [RULE_GROUP_1, RULE_GROUP_2]


@patch(f"{module_name}.get_firewall_rule_group_tags")
@patch(f"{module_name}.get_rule_groups")
@patch(f"{module_name}.AnsibleAWSModule")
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


@patch(f"{module_name}.get_firewall_rule_group_tags")
@patch(f"{module_name}.get_rule_groups")
@patch(f"{module_name}.AnsibleAWSModule")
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
