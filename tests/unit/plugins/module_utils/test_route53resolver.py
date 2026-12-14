# (c) 2026 Red Hat Inc.

# This file is part of Ansible
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

from unittest.mock import MagicMock

import pytest
from botocore.exceptions import ClientError

from ansible_collections.amazon.aws.plugins.module_utils import route53resolver
from ansible_collections.amazon.aws.plugins.module_utils.route53resolver import AnsibleRoute53ResolverError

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

    result = route53resolver.list_firewall_rule_groups(connection)

    assert result == [RULE_GROUP]
    connection.get_paginator.assert_called_with("list_firewall_rule_groups")
    paginator.paginate.assert_called_with()


def test_find_firewall_rule_groups_by_name_match():
    connection = _paginator({"FirewallRuleGroups": [RULE_GROUP, {**RULE_GROUP, "Name": "other"}]})[0]

    result = route53resolver.find_firewall_rule_groups_by_name(connection, "my-rule-group")

    assert result == [RULE_GROUP]


def test_find_firewall_rule_groups_by_name_no_match():
    connection = _paginator({"FirewallRuleGroups": [RULE_GROUP]})[0]

    result = route53resolver.find_firewall_rule_groups_by_name(connection, "does-not-exist")

    assert result == []


def test_get_firewall_rule_group_found():
    connection = MagicMock()
    connection.get_firewall_rule_group.return_value = {"FirewallRuleGroup": RULE_GROUP}

    result = route53resolver.get_firewall_rule_group(connection, RULE_GROUP["Id"])

    assert result == RULE_GROUP
    connection.get_firewall_rule_group.assert_called_with(FirewallRuleGroupId=RULE_GROUP["Id"])


def test_get_firewall_rule_group_not_found():
    connection = MagicMock()
    connection.get_firewall_rule_group.side_effect = ClientError(
        {"Error": {"Code": "ResourceNotFoundException", "Message": "not found"}}, "GetFirewallRuleGroup"
    )

    result = route53resolver.get_firewall_rule_group(connection, "rslvr-frg-missing")

    assert result is None


def test_get_firewall_rule_group_tags():
    connection, paginator = _paginator({"Tags": [{"Key": "environment", "Value": "dev"}]})

    result = route53resolver.get_firewall_rule_group_tags(connection, RULE_GROUP["Arn"])

    assert result == {"environment": "dev"}
    connection.get_paginator.assert_called_with("list_tags_for_resource")
    paginator.paginate.assert_called_with(ResourceArn=RULE_GROUP["Arn"])


def test_get_firewall_rule_group_tags_access_denied_raises():
    connection = MagicMock()
    connection.get_paginator.return_value.paginate.side_effect = ClientError(
        {"Error": {"Code": "AccessDeniedException", "Message": "not authorized"}}, "ListTagsForResource"
    )

    with pytest.raises(AnsibleRoute53ResolverError) as e:
        route53resolver.get_firewall_rule_group_tags(connection, RULE_GROUP["Arn"])

    assert "list tags for resource" in str(e.value)


def test_create_firewall_rule_group_without_tags():
    connection = MagicMock()
    connection.create_firewall_rule_group.return_value = {"FirewallRuleGroup": RULE_GROUP}

    result = route53resolver.create_firewall_rule_group(connection, "my-rule-group", "req-1")

    assert result == RULE_GROUP
    connection.create_firewall_rule_group.assert_called_with(Name="my-rule-group", CreatorRequestId="req-1")


def test_create_firewall_rule_group_with_tags():
    connection = MagicMock()
    connection.create_firewall_rule_group.return_value = {"FirewallRuleGroup": RULE_GROUP}

    route53resolver.create_firewall_rule_group(connection, "my-rule-group", "req-1", {"environment": "dev"})

    connection.create_firewall_rule_group.assert_called_with(
        Name="my-rule-group",
        CreatorRequestId="req-1",
        Tags=[{"Key": "environment", "Value": "dev"}],
    )


def test_delete_firewall_rule_group():
    connection = MagicMock()

    result = route53resolver.delete_firewall_rule_group(connection, RULE_GROUP["Id"])

    assert result is True
    connection.delete_firewall_rule_group.assert_called_with(FirewallRuleGroupId=RULE_GROUP["Id"])


def test_tag_firewall_resource():
    connection = MagicMock()

    route53resolver.tag_firewall_resource(connection, RULE_GROUP["Arn"], {"owner": "ansible"})

    connection.tag_resource.assert_called_with(
        ResourceArn=RULE_GROUP["Arn"], Tags=[{"Key": "owner", "Value": "ansible"}]
    )


def test_untag_firewall_resource():
    connection = MagicMock()

    route53resolver.untag_firewall_resource(connection, RULE_GROUP["Arn"], ["environment"])

    connection.untag_resource.assert_called_with(ResourceArn=RULE_GROUP["Arn"], TagKeys=["environment"])
