# (c) 2026 Red Hat Inc.

# This file is part of Ansible
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

from unittest.mock import MagicMock

import pytest
from botocore.exceptions import ClientError

from ansible_collections.amazon.aws.plugins.module_utils import route53resolver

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


def _paginator(result):
    connection = MagicMock()
    paginator = MagicMock()
    connection.get_paginator.return_value = paginator
    paginator.paginate.return_value.build_full_result.return_value = result
    return connection, paginator


def test_list_firewall_rule_groups():
    connection, paginator = _paginator({"FirewallRuleGroups": [RULE_GROUP]})
    module = MagicMock()

    result = route53resolver.list_firewall_rule_groups(connection, module)

    assert result == [RULE_GROUP]
    connection.get_paginator.assert_called_with("list_firewall_rule_groups")
    paginator.paginate.assert_called_with()


def test_find_firewall_rule_groups_by_name_match():
    connection, _ = _paginator({"FirewallRuleGroups": [RULE_GROUP, {**RULE_GROUP, "Name": "other"}]})
    module = MagicMock()

    result = route53resolver.find_firewall_rule_groups_by_name(connection, module, "my-rule-group")

    assert result == [RULE_GROUP]


def test_find_firewall_rule_groups_by_name_no_match():
    connection, _ = _paginator({"FirewallRuleGroups": [RULE_GROUP]})
    module = MagicMock()

    result = route53resolver.find_firewall_rule_groups_by_name(connection, module, "does-not-exist")

    assert result == []


def test_get_firewall_rule_group_found():
    connection = MagicMock()
    connection.get_firewall_rule_group.return_value = {"FirewallRuleGroup": RULE_GROUP}
    module = MagicMock()

    result = route53resolver.get_firewall_rule_group(connection, module, RULE_GROUP["Id"])

    assert result == RULE_GROUP
    connection.get_firewall_rule_group.assert_called_with(FirewallRuleGroupId=RULE_GROUP["Id"])


def test_get_firewall_rule_group_not_found():
    connection = MagicMock()
    connection.get_firewall_rule_group.side_effect = ClientError(
        {"Error": {"Code": "ResourceNotFoundException", "Message": "not found"}}, "GetFirewallRuleGroup"
    )
    module = MagicMock()

    result = route53resolver.get_firewall_rule_group(connection, module, "rslvr-frg-missing")

    assert result is None


def test_get_firewall_rule_group_tags():
    connection, paginator = _paginator({"Tags": [{"Key": "environment", "Value": "dev"}]})
    module = MagicMock()

    result = route53resolver.get_firewall_rule_group_tags(connection, module, RULE_GROUP["Arn"])

    assert result == {"environment": "dev"}
    connection.get_paginator.assert_called_with("list_tags_for_resource")
    paginator.paginate.assert_called_with(ResourceArn=RULE_GROUP["Arn"])


def test_get_firewall_rule_group_tags_access_denied_ignored():
    connection = MagicMock()
    connection.get_paginator.return_value.paginate.side_effect = ClientError(
        {"Error": {"Code": "AccessDeniedException", "Message": "not authorized"}}, "ListTagsForResource"
    )
    module = MagicMock()

    result = route53resolver.get_firewall_rule_group_tags(
        connection, module, RULE_GROUP["Arn"], ignore_access_denied=True
    )

    assert result == {}
    module.fail_json_aws.assert_not_called()


def test_get_firewall_rule_group_tags_access_denied_not_ignored():
    connection = MagicMock()
    connection.get_paginator.return_value.paginate.side_effect = ClientError(
        {"Error": {"Code": "AccessDeniedException", "Message": "not authorized"}}, "ListTagsForResource"
    )
    module = MagicMock()
    module.fail_json_aws.side_effect = SystemExit(1)

    with pytest.raises(SystemExit):
        route53resolver.get_firewall_rule_group_tags(connection, module, RULE_GROUP["Arn"])

    assert module.fail_json_aws.call_count == 1
