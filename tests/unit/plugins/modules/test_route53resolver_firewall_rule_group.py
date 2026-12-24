# (c) 2026 Red Hat Inc.

# This file is part of Ansible
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

from unittest.mock import MagicMock
from unittest.mock import call
from unittest.mock import patch

import pytest
from botocore.exceptions import ClientError

from ansible_collections.amazon.aws.plugins.module_utils.route53resolver import AnsibleRoute53ResolverError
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
    client = MagicMock()

    result = rule_group_module.find_rule_group(client, "name", "my-rule-group", None)

    assert result is None


@patch(f"{rule_group_module_name}.get_firewall_rule_group")
@patch(f"{rule_group_module_name}.find_firewall_rule_groups_by_name")
def test_find_rule_group_single_match(m_find, m_get):
    m_find.return_value = [RULE_GROUP_1]
    m_get.return_value = RULE_GROUP
    client = MagicMock()

    result = rule_group_module.find_rule_group(client, "name", "my-rule-group", None)

    assert result == RULE_GROUP
    m_get.assert_called_once_with(client, RULE_GROUP_1["Id"])


@patch(f"{rule_group_module_name}.find_firewall_rule_groups_by_name")
def test_find_rule_group_ambiguous(m_find):
    m_find.return_value = [RULE_GROUP, dict(RULE_GROUP, Id="rslvr-frg-second")]
    client = MagicMock()

    with pytest.raises(AnsibleRoute53ResolverError):
        rule_group_module.find_rule_group(client, "name", "my-rule-group", None)


@patch(f"{rule_group_module_name}.get_firewall_rule_group")
def test_find_rule_group_by_id(m_get):
    m_get.return_value = RULE_GROUP
    client = MagicMock()

    result = rule_group_module.find_rule_group(client, "id", None, RULE_GROUP["Id"])

    assert result == RULE_GROUP
    m_get.assert_called_with(client, RULE_GROUP["Id"])


# ---------------------------------------------------------------------------
# tag_rule_group
# ---------------------------------------------------------------------------


def test_tag_rule_group_no_op():
    client = MagicMock()

    changed = rule_group_module.tag_rule_group(
        False, client, RULE_GROUP["Arn"], {"environment": "dev"}, {"environment": "dev"}, True
    )

    assert changed is False
    client.tag_resource.assert_not_called()
    client.untag_resource.assert_not_called()


def test_tag_rule_group_add_and_remove_with_purge():
    client = MagicMock()

    changed = rule_group_module.tag_rule_group(
        False, client, RULE_GROUP["Arn"], {"environment": "dev"}, {"owner": "ansible"}, True
    )

    assert changed is True
    client.untag_resource.assert_called_with(ResourceArn=RULE_GROUP["Arn"], TagKeys=["environment"])
    client.tag_resource.assert_called_with(ResourceArn=RULE_GROUP["Arn"], Tags=[{"Key": "owner", "Value": "ansible"}])


def test_tag_rule_group_add_without_purge():
    client = MagicMock()

    changed = rule_group_module.tag_rule_group(
        False, client, RULE_GROUP["Arn"], {"environment": "dev"}, {"owner": "ansible"}, False
    )

    assert changed is True
    client.untag_resource.assert_not_called()
    client.tag_resource.assert_called_with(ResourceArn=RULE_GROUP["Arn"], Tags=[{"Key": "owner", "Value": "ansible"}])


def test_tag_rule_group_check_mode_does_not_call_api():
    client = MagicMock()

    changed = rule_group_module.tag_rule_group(
        True, client, RULE_GROUP["Arn"], {"environment": "dev"}, {"owner": "ansible"}, True
    )

    assert changed is True
    client.tag_resource.assert_not_called()
    client.untag_resource.assert_not_called()


# ---------------------------------------------------------------------------
# get_rule_group_tags (access-denied tolerance)
# ---------------------------------------------------------------------------


@patch(f"{rule_group_module_name}.get_firewall_rule_group_tags")
def test_get_rule_group_tags_access_denied_ignored(m_get_tags):
    m_get_tags.side_effect = AnsibleRoute53ResolverError(
        message="Failed to list tags",
        exception=ClientError(
            {"Error": {"Code": "AccessDeniedException", "Message": "not authorized"}}, "ListTagsForResource"
        ),
    )
    module = MagicMock()
    client = MagicMock()

    result = rule_group_module.get_rule_group_tags(module, client, RULE_GROUP["Arn"], ignore_access_denied=True)

    assert result == {}
    module.warn.assert_called_once()


@patch(f"{rule_group_module_name}.get_firewall_rule_group_tags")
def test_get_rule_group_tags_access_denied_propagates_when_not_ignored(m_get_tags):
    m_get_tags.side_effect = AnsibleRoute53ResolverError(
        message="Failed to list tags",
        exception=ClientError(
            {"Error": {"Code": "AccessDeniedException", "Message": "not authorized"}}, "ListTagsForResource"
        ),
    )
    module = MagicMock()
    client = MagicMock()

    with pytest.raises(AnsibleRoute53ResolverError):
        rule_group_module.get_rule_group_tags(module, client, RULE_GROUP["Arn"])

    module.warn.assert_not_called()


@patch(f"{rule_group_module_name}.get_firewall_rule_group_tags")
def test_get_rule_group_tags_other_error_propagates(m_get_tags):
    m_get_tags.side_effect = AnsibleRoute53ResolverError(
        message="Failed to list tags",
        exception=ClientError({"Error": {"Code": "SomeOtherError", "Message": "boom"}}, "ListTagsForResource"),
    )
    module = MagicMock()
    client = MagicMock()

    with pytest.raises(AnsibleRoute53ResolverError):
        rule_group_module.get_rule_group_tags(module, client, RULE_GROUP["Arn"])

    module.warn.assert_not_called()


# ---------------------------------------------------------------------------
# route53resolver_firewall_rule_group_info
# ---------------------------------------------------------------------------


@patch(f"{info_module_name}.get_firewall_rule_group")
def test_get_rule_groups_by_id_found(m_get):
    m_get.return_value = RULE_GROUP_1
    client = MagicMock()

    result = info_module.get_rule_groups(client, RULE_GROUP_1["Id"], None)

    assert result == [RULE_GROUP_1]
    m_get.assert_called_with(client, RULE_GROUP_1["Id"])


@patch(f"{info_module_name}.get_firewall_rule_group")
def test_get_rule_groups_by_id_not_found(m_get):
    m_get.return_value = None
    client = MagicMock()

    result = info_module.get_rule_groups(client, "rslvr-frg-missing", None)

    assert result == []


@patch(f"{info_module_name}.get_firewall_rule_group")
@patch(f"{info_module_name}.list_firewall_rule_groups")
def test_get_rule_groups_by_name(m_list, m_get):
    m_list.return_value = [RULE_GROUP_1, RULE_GROUP_2]
    m_get.return_value = RULE_GROUP
    client = MagicMock()

    result = info_module.get_rule_groups(client, None, "my-rule-group")

    assert result == [RULE_GROUP]
    m_get.assert_called_once_with(client, RULE_GROUP_1["Id"])


@patch(f"{info_module_name}.get_firewall_rule_group")
@patch(f"{info_module_name}.list_firewall_rule_groups")
def test_get_rule_groups_all(m_list, m_get):
    m_list.return_value = [RULE_GROUP_1, RULE_GROUP_2]
    m_get.side_effect = [RULE_GROUP_1, RULE_GROUP_2]
    client = MagicMock()

    result = info_module.get_rule_groups(client, None, None)

    assert result == [RULE_GROUP_1, RULE_GROUP_2]
    assert m_get.call_args_list == [
        call(client, RULE_GROUP_1["Id"]),
        call(client, RULE_GROUP_2["Id"]),
    ]


@patch(f"{info_module_name}.get_firewall_rule_group")
@patch(f"{info_module_name}.list_firewall_rule_groups")
def test_get_rule_groups_all_skips_deleted_between_calls(m_list, m_get):
    m_list.return_value = [RULE_GROUP_1, RULE_GROUP_2]
    m_get.side_effect = [RULE_GROUP_1, None]
    client = MagicMock()

    result = info_module.get_rule_groups(client, None, None)

    assert result == [RULE_GROUP_1]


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
    m_get_tags.side_effect = AnsibleRoute53ResolverError(
        message="Failed to list tags",
        exception=ClientError(
            {"Error": {"Code": "AccessDeniedException", "Message": "not authorized"}}, "ListTagsForResource"
        ),
    )

    info_module.main()

    m_get_tags.assert_called_with(m_module.client.return_value, RULE_GROUP_1["Arn"])
    m_module.warn.assert_called_once()
    exit_args = m_module.exit_json.call_args.kwargs
    assert exit_args["rule_groups"][0]["tags"] == {}
