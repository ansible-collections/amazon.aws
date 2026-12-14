# This file is part of Ansible
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

from unittest.mock import MagicMock
from unittest.mock import patch

import pytest
from botocore.exceptions import ClientError

from ansible.module_utils import basic
from ansible.module_utils.common.dict_transformations import camel_dict_to_snake_dict

from ansible_collections.amazon.aws.plugins.modules import (
    route53resolver_firewall_rule_group_association as association_module,
)
from ansible_collections.amazon.aws.tests.unit.plugins.modules.utils import AnsibleFailJson
from ansible_collections.amazon.aws.tests.unit.plugins.modules.utils import exit_json
from ansible_collections.amazon.aws.tests.unit.plugins.modules.utils import fail_json
from ansible_collections.amazon.aws.tests.unit.plugins.modules.utils import set_module_args

mod_name = "ansible_collections.amazon.aws.plugins.modules.route53resolver_firewall_rule_group_association"

RULE_GROUP_ID = "rslvr-frg-47f93271fexample"
RULE_GROUP_ARN = "arn:aws:route53resolver:us-west-2:123456789012:firewall-rule-group/rslvr-frg-47f93271fexample"
VPC_ID = "vpc-31e92222"
ASSOCIATION_ID = "rslvr-frgassoc-57e8873d7example"
ASSOCIATION_ARN = (
    "arn:aws:route53resolver:us-west-2:123456789012:firewall-rule-group-association/rslvr-frgassoc-57e8873d7example"
)

MODULE_PARAMS = {
    "state": "present",
    "firewall_rule_group_id": RULE_GROUP_ID,
    "vpc_id": VPC_ID,
    "name": "test-association",
    "priority": 101,
    "mutation_protection": False,
    "tags": None,
    "purge_tags": True,
}


def make_module(**overrides):
    """Builds a mocked AnsibleAWSModule with the default parameters of the test suite."""
    module = MagicMock()
    params = dict(MODULE_PARAMS)
    params.update(overrides)
    module.params = params
    module.check_mode = False
    # Most tests exercise diff mode explicitly; test_*_without_diff_mode_omits_diff cover the
    # real-world default of module._diff being False.
    module._diff = True
    return module


def make_association(**overrides):
    """Builds a firewall rule group association as reported by the AWS API."""
    association = {
        "Id": ASSOCIATION_ID,
        "Arn": ASSOCIATION_ARN,
        "FirewallRuleGroupId": RULE_GROUP_ID,
        "VpcId": VPC_ID,
        "Name": "test-association",
        "Priority": 101,
        "MutationProtection": "DISABLED",
        "ManagedOwnerName": None,
        "Status": "COMPLETE",
        "StatusMessage": "",
        "CreatorRequestId": "a1b2c3d4-5678-90ab-cdef-EXAMPLE11111",
        "CreationTime": "2021-05-25T21:47:48.755768Z",
        "ModificationTime": "2021-05-25T21:50:09.272569Z",
    }
    association.update(overrides)
    return association


def expected_association(**overrides):
    """Builds the expected result representation of an association."""
    association = make_association(**overrides)
    # ManagedOwnerName is not reported when unset, None values are dropped.
    for key, value in list(association.items()):
        if value is None:
            del association[key]
    return camel_dict_to_snake_dict(association)


def make_client(associations=None):
    """Builds a mocked route53resolver client that reports the given associations."""
    client = MagicMock()
    client.list_firewall_rule_group_associations.return_value = {
        "FirewallRuleGroupAssociationList": associations or [],
    }
    return client


def make_client_error(code, message):
    error = {
        "Error": {"Code": code, "Message": message},
        "ResponseMetadata": {"RequestId": "01234567-89ab-cdef-0123-456789abcdef"},
    }
    return ClientError(error, "DisassociateFirewallRuleGroup")


class TestNormalizeFirewallRuleGroupId:
    def test_returns_plain_id_unchanged(self):
        module = make_module()
        assert association_module.normalize_firewall_rule_group_id(module, RULE_GROUP_ID) == RULE_GROUP_ID

    def test_extracts_the_id_from_a_rule_group_arn(self):
        module = make_module()
        assert association_module.normalize_firewall_rule_group_id(module, RULE_GROUP_ARN) == RULE_GROUP_ID

    def test_fails_on_an_arn_that_is_not_a_rule_group(self):
        module = make_module()
        module.fail_json.side_effect = SystemExit(1)
        other_arn = "arn:aws:s3:us-west-2:123456789012:my-bucket"

        with pytest.raises(SystemExit):
            association_module.normalize_firewall_rule_group_id(module, other_arn)

        kw = module.fail_json.call_args.kwargs
        assert "firewall_rule_group_id" in kw["msg"]
        assert other_arn in kw["msg"]


class TestGetAssociation:
    def test_returns_none_when_no_association_exists(self):
        module = make_module()
        client = make_client([])

        result = association_module.get_association(module, client, RULE_GROUP_ID, VPC_ID)

        assert result is None
        client.list_firewall_rule_group_associations.assert_called_once_with(
            FirewallRuleGroupId=RULE_GROUP_ID, VpcId=VPC_ID
        )

    def test_ignores_associations_of_other_rule_groups_or_vpcs(self):
        module = make_module()
        client = make_client(
            [
                make_association(VpcId="vpc-0123456789abcdef0"),
                make_association(FirewallRuleGroupId="rslvr-frg-87654321fexample"),
            ]
        )

        assert association_module.get_association(module, client, RULE_GROUP_ID, VPC_ID) is None

    def test_returns_the_matching_association(self):
        module = make_module()
        association = make_association()
        client = make_client([association])

        result = association_module.get_association(module, client, RULE_GROUP_ID, VPC_ID)

        assert result == association

    def test_follows_pagination(self):
        module = make_module()
        client = MagicMock()
        client.list_firewall_rule_group_associations.side_effect = [
            {
                # The first page only holds an association of another VPC.
                "FirewallRuleGroupAssociationList": [make_association(VpcId="vpc-0123456789abcdef0")],
                "NextToken": "next-token",
            },
            {"FirewallRuleGroupAssociationList": [make_association()]},
        ]

        result = association_module.get_association(module, client, RULE_GROUP_ID, VPC_ID)

        assert result == make_association()
        assert client.list_firewall_rule_group_associations.call_count == 2
        second_call = client.list_firewall_rule_group_associations.call_args_list[1].kwargs
        assert second_call["NextToken"] == "next-token"


class TestGetAssociationFailures:
    def test_fails_when_multiple_associations_match(self):
        module = make_module()
        module.fail_json.side_effect = SystemExit(1)
        client = make_client(
            [
                make_association(Id="rslvr-frgassoc-first"),
                make_association(Id="rslvr-frgassoc-second"),
            ]
        )

        with pytest.raises(SystemExit):
            association_module.get_association(module, client, RULE_GROUP_ID, VPC_ID)

        msg = module.fail_json.call_args.kwargs["msg"]
        assert "rslvr-frgassoc-first" in msg
        assert "rslvr-frgassoc-second" in msg

    def test_fails_when_association_is_managed_by_another_service(self):
        module = make_module()
        module.fail_json.side_effect = SystemExit(1)
        client = make_client([make_association(ManagedOwnerName="AWS Firewall Manager")])

        with pytest.raises(SystemExit):
            association_module.get_association(module, client, RULE_GROUP_ID, VPC_ID)

        msg = module.fail_json.call_args.kwargs["msg"]
        assert "AWS Firewall Manager" in msg


class TestEnsurePresent:
    def test_creates_the_association_when_it_does_not_exist(self):
        module = make_module()
        client = make_client([])
        client.associate_firewall_rule_group.return_value = {"FirewallRuleGroupAssociation": make_association()}

        result = association_module.ensure_present(module, client, RULE_GROUP_ID, VPC_ID)

        assert result["changed"] is True
        assert result["association"] == expected_association()
        assert result["diff"] == {"before": None, "after": expected_association()}
        client.associate_firewall_rule_group.assert_called_once_with(
            FirewallRuleGroupId=RULE_GROUP_ID,
            VpcId=VPC_ID,
            Priority=101,
            Name="test-association",
            MutationProtection="DISABLED",
        )

    def test_creates_the_association_with_mut_protection_enabled(self):
        module = make_module(mutation_protection=True)
        client = make_client([])
        client.associate_firewall_rule_group.return_value = {
            "FirewallRuleGroupAssociation": make_association(MutationProtection="ENABLED")
        }

        result = association_module.ensure_present(module, client, RULE_GROUP_ID, VPC_ID)

        assert result["changed"] is True
        kwargs = client.associate_firewall_rule_group.call_args.kwargs
        assert kwargs["MutationProtection"] == "ENABLED"

    def test_creates_the_association_with_tags(self):
        module = make_module(tags={"environment": "production"})
        client = make_client([])
        client.associate_firewall_rule_group.return_value = {"FirewallRuleGroupAssociation": make_association()}

        result = association_module.ensure_present(module, client, RULE_GROUP_ID, VPC_ID)

        assert result["changed"] is True
        kwargs = client.associate_firewall_rule_group.call_args.kwargs
        assert kwargs["Tags"] == [{"Key": "environment", "Value": "production"}]

    def test_create_in_check_mode_does_not_call_aws(self):
        module = make_module()
        module.check_mode = True
        client = make_client([])

        result = association_module.ensure_present(module, client, RULE_GROUP_ID, VPC_ID)

        client.associate_firewall_rule_group.assert_not_called()
        assert result["changed"] is True
        assert result["association"]["id"] == ""
        assert result["association"]["arn"] == ""
        assert result["association"]["priority"] == 101
        assert result["association"]["mutation_protection"] == "DISABLED"

    @pytest.mark.parametrize("priority", [101, 250, 9899])
    def test_accepts_priorities_in_the_valid_range(self, priority):
        module = make_module(priority=priority)
        client = make_client([])
        client.associate_firewall_rule_group.return_value = {
            "FirewallRuleGroupAssociation": make_association(Priority=priority)
        }

        result = association_module.ensure_present(module, client, RULE_GROUP_ID, VPC_ID)

        assert result["changed"] is True
        assert client.associate_firewall_rule_group.call_args.kwargs["Priority"] == priority

    @pytest.mark.parametrize("priority", [None, 0, 100, 9900, 10000])
    def test_fails_on_priorities_outside_the_valid_range(self, priority):
        module = make_module()
        module.fail_json.side_effect = SystemExit(1)
        module.params["priority"] = priority
        client = make_client([])

        with pytest.raises(SystemExit):
            association_module.ensure_present(module, client, RULE_GROUP_ID, VPC_ID)

        msg = module.fail_json.call_args.kwargs["msg"]
        assert "between 101 and 9899" in msg
        client.associate_firewall_rule_group.assert_not_called()

    def test_reports_no_change_when_the_association_matches(self):
        module = make_module(tags={"environment": "production"})
        client = make_client([make_association()])
        client.list_tags_for_resource.return_value = {"Tags": [{"Key": "environment", "Value": "production"}]}

        result = association_module.ensure_present(module, client, RULE_GROUP_ID, VPC_ID)

        # Re-applying the identical configuration is a no-op.
        assert result["changed"] is False
        assert result["association"] == expected_association()
        assert "diff" not in result
        client.associate_firewall_rule_group.assert_not_called()
        client.update_firewall_rule_group_association.assert_not_called()
        client.tag_resource.assert_not_called()
        client.untag_resource.assert_not_called()

    def test_does_not_manage_tags_when_tags_is_not_set(self):
        module = make_module()
        client = make_client([make_association()])

        result = association_module.ensure_present(module, client, RULE_GROUP_ID, VPC_ID)

        assert result["changed"] is False
        client.list_tags_for_resource.assert_not_called()

    def test_updates_the_priority(self):
        module = make_module(priority=200)
        client = make_client([make_association()])
        client.update_firewall_rule_group_association.return_value = {
            "FirewallRuleGroupAssociation": make_association(Priority=200, Status="UPDATING")
        }

        result = association_module.ensure_present(module, client, RULE_GROUP_ID, VPC_ID)

        assert result["changed"] is True
        client.update_firewall_rule_group_association.assert_called_once_with(
            FirewallRuleGroupAssociationId=ASSOCIATION_ID, Priority=200
        )
        assert result["association"] == expected_association(Priority=200, Status="UPDATING")
        assert result["diff"]["before"] == expected_association()
        assert result["diff"]["after"] == expected_association(Priority=200, Status="UPDATING")

    def test_renames_the_association(self):
        module = make_module(name="renamed-association")
        client = make_client([make_association()])
        client.update_firewall_rule_group_association.return_value = {
            "FirewallRuleGroupAssociation": make_association(Name="renamed-association")
        }

        result = association_module.ensure_present(module, client, RULE_GROUP_ID, VPC_ID)

        assert result["changed"] is True
        client.update_firewall_rule_group_association.assert_called_once_with(
            FirewallRuleGroupAssociationId=ASSOCIATION_ID, Name="renamed-association"
        )

    def test_enables_mutation_protection(self):
        module = make_module(mutation_protection=True)
        client = make_client([make_association(MutationProtection="DISABLED")])
        client.update_firewall_rule_group_association.return_value = {
            "FirewallRuleGroupAssociation": make_association(MutationProtection="ENABLED")
        }

        result = association_module.ensure_present(module, client, RULE_GROUP_ID, VPC_ID)

        assert result["changed"] is True
        client.update_firewall_rule_group_association.assert_called_once_with(
            FirewallRuleGroupAssociationId=ASSOCIATION_ID, MutationProtection="ENABLED"
        )

    def test_disables_mutation_protection_on_a_protected_association(self):
        module = make_module()
        client = make_client([make_association(MutationProtection="ENABLED")])
        client.update_firewall_rule_group_association.return_value = {
            "FirewallRuleGroupAssociation": make_association(MutationProtection="DISABLED")
        }

        result = association_module.ensure_present(module, client, RULE_GROUP_ID, VPC_ID)

        assert result["changed"] is True
        client.update_firewall_rule_group_association.assert_called_once_with(
            FirewallRuleGroupAssociationId=ASSOCIATION_ID, MutationProtection="DISABLED"
        )

    def test_updates_a_protected_association_without_lifting_the_protection(self):
        # AWS rejects updates to a protected association, so the module lifts the protection
        # first and restores it together with the change.
        module = make_module(priority=200, mutation_protection=True)
        client = make_client([make_association(MutationProtection="ENABLED")])
        client.update_firewall_rule_group_association.side_effect = [
            {"FirewallRuleGroupAssociation": make_association(MutationProtection="DISABLED")},
            {
                "FirewallRuleGroupAssociation": make_association(
                    Priority=200, MutationProtection="ENABLED", Status="UPDATING"
                )
            },
        ]

        result = association_module.ensure_present(module, client, RULE_GROUP_ID, VPC_ID)

        assert result["changed"] is True
        calls = client.update_firewall_rule_group_association.call_args_list
        assert len(calls) == 2
        assert calls[0].kwargs == {
            "FirewallRuleGroupAssociationId": ASSOCIATION_ID,
            "MutationProtection": "DISABLED",
        }
        assert calls[1].kwargs == {
            "FirewallRuleGroupAssociationId": ASSOCIATION_ID,
            "MutationProtection": "ENABLED",
            "Priority": 200,
        }
        assert result["association"] == expected_association(
            Priority=200, MutationProtection="ENABLED", Status="UPDATING"
        )

    def test_update_in_check_mode_does_not_call_aws(self):
        module = make_module(priority=200)
        module.check_mode = True
        client = make_client([make_association()])

        result = association_module.ensure_present(module, client, RULE_GROUP_ID, VPC_ID)

        client.update_firewall_rule_group_association.assert_not_called()
        assert result["changed"] is True
        assert result["association"] == expected_association(Priority=200)
        assert result["diff"]["before"] == expected_association()
        assert result["diff"]["after"] == expected_association(Priority=200)

    def test_fails_when_the_association_is_being_deleted(self):
        module = make_module()
        module.fail_json.side_effect = SystemExit(1)
        client = make_client([make_association(Status="DELETING")])

        with pytest.raises(SystemExit):
            association_module.ensure_present(module, client, RULE_GROUP_ID, VPC_ID)

        assert "being deleted" in module.fail_json.call_args.kwargs["msg"]

    def test_create_without_diff_mode_omits_diff(self):
        # module._diff reflects the --diff CLI flag, which is False by default.
        module = make_module()
        module._diff = False
        client = make_client([])
        client.associate_firewall_rule_group.return_value = {"FirewallRuleGroupAssociation": make_association()}

        result = association_module.ensure_present(module, client, RULE_GROUP_ID, VPC_ID)

        assert result["changed"] is True
        assert "diff" not in result

    def test_update_without_diff_mode_omits_diff(self):
        module = make_module(priority=200)
        module._diff = False
        client = make_client([make_association()])
        client.update_firewall_rule_group_association.return_value = {
            "FirewallRuleGroupAssociation": make_association(Priority=200, Status="UPDATING")
        }

        result = association_module.ensure_present(module, client, RULE_GROUP_ID, VPC_ID)

        assert result["changed"] is True
        assert "diff" not in result


class TestEnsurePresentTags:
    def test_purges_and_updates_tags(self):
        module = make_module(tags={"environment": "staging", "new-tag": "value"})
        client = make_client([make_association()])
        client.list_tags_for_resource.return_value = {
            "Tags": [
                {"Key": "environment", "Value": "production"},
                {"Key": "stale-tag", "Value": "value"},
            ]
        }

        result = association_module.ensure_present(module, client, RULE_GROUP_ID, VPC_ID)

        assert result["changed"] is True
        client.untag_resource.assert_called_once_with(ResourceArn=ASSOCIATION_ARN, TagKeys=["stale-tag"])
        new_tags = client.tag_resource.call_args.kwargs["Tags"]
        assert sorted(new_tags, key=lambda tag: tag["Key"]) == sorted(
            [
                {"Key": "environment", "Value": "staging"},
                {"Key": "new-tag", "Value": "value"},
            ],
            key=lambda tag: tag["Key"],
        )
        client.update_firewall_rule_group_association.assert_not_called()

    def test_keeps_unlisted_tags_when_purge_tags_is_false(self):
        module = make_module(tags={"new-tag": "value"}, purge_tags=False)
        client = make_client([make_association()])
        client.list_tags_for_resource.return_value = {"Tags": [{"Key": "environment", "Value": "production"}]}

        result = association_module.ensure_present(module, client, RULE_GROUP_ID, VPC_ID)

        assert result["changed"] is True
        client.untag_resource.assert_not_called()
        client.tag_resource.assert_called_once_with(
            ResourceArn=ASSOCIATION_ARN, Tags=[{"Key": "new-tag", "Value": "value"}]
        )

    def test_tags_change_in_check_mode_does_not_call_aws(self):
        module = make_module(tags={"new-tag": "value"})
        module.check_mode = True
        client = make_client([make_association()])
        client.list_tags_for_resource.return_value = {"Tags": []}

        result = association_module.ensure_present(module, client, RULE_GROUP_ID, VPC_ID)

        assert result["changed"] is True
        client.tag_resource.assert_not_called()
        client.untag_resource.assert_not_called()


class TestEnsureAbsent:
    def test_reports_no_change_when_the_association_does_not_exist(self):
        module = make_module(state="absent")
        client = make_client([])

        result = association_module.ensure_absent(module, client, RULE_GROUP_ID, VPC_ID)

        assert result["changed"] is False
        assert result["association"] is None
        client.disassociate_firewall_rule_group.assert_not_called()

    def test_reports_no_change_when_the_association_is_being_deleted(self):
        module = make_module(state="absent")
        client = make_client([make_association(Status="DELETING")])

        result = association_module.ensure_absent(module, client, RULE_GROUP_ID, VPC_ID)

        assert result["changed"] is False
        assert "being deleted" in result["msg"]
        client.disassociate_firewall_rule_group.assert_not_called()

    def test_deletes_an_unprotected_association(self):
        module = make_module(state="absent")
        client = make_client([make_association()])
        client.disassociate_firewall_rule_group.return_value = {
            "FirewallRuleGroupAssociation": make_association(Status="DELETING")
        }

        result = association_module.ensure_absent(module, client, RULE_GROUP_ID, VPC_ID)

        assert result["changed"] is True
        client.disassociate_firewall_rule_group.assert_called_once_with(FirewallRuleGroupAssociationId=ASSOCIATION_ID)
        assert result["association"] == expected_association(Status="DELETING")
        assert result["diff"] == {"before": expected_association(), "after": None}

    def test_delete_without_diff_mode_omits_diff(self):
        # module._diff reflects the --diff CLI flag, which is False by default.
        module = make_module(state="absent")
        module._diff = False
        client = make_client([make_association()])
        client.disassociate_firewall_rule_group.return_value = {
            "FirewallRuleGroupAssociation": make_association(Status="DELETING")
        }

        result = association_module.ensure_absent(module, client, RULE_GROUP_ID, VPC_ID)

        assert result["changed"] is True
        assert "diff" not in result

    def test_delete_in_check_mode_does_not_call_aws(self):
        module = make_module(state="absent")
        module.check_mode = True
        client = make_client([make_association()])

        result = association_module.ensure_absent(module, client, RULE_GROUP_ID, VPC_ID)

        client.disassociate_firewall_rule_group.assert_not_called()
        assert result["changed"] is True
        assert result["association"] == expected_association()
        assert result["diff"] == {"before": expected_association(), "after": None}

    def test_fails_when_the_association_is_protected(self):
        module = make_module(state="absent")
        module.fail_json.side_effect = SystemExit(1)
        client = make_client([make_association(MutationProtection="ENABLED")])

        with pytest.raises(SystemExit):
            association_module.ensure_absent(module, client, RULE_GROUP_ID, VPC_ID)

        msg = module.fail_json.call_args.kwargs["msg"]
        assert "mutation protection" in msg
        assert "state=present and mutation_protection=false" in msg
        # The module fails instead of attempting the deletion.
        client.disassociate_firewall_rule_group.assert_not_called()

    def test_fails_when_the_association_is_protected_in_check_mode(self):
        module = make_module(state="absent")
        module.check_mode = True
        module.fail_json.side_effect = SystemExit(1)
        client = make_client([make_association(MutationProtection="ENABLED")])

        with pytest.raises(SystemExit):
            association_module.ensure_absent(module, client, RULE_GROUP_ID, VPC_ID)

        assert "mutation protection" in module.fail_json.call_args.kwargs["msg"]
        client.disassociate_firewall_rule_group.assert_not_called()

    def test_translates_the_aws_mutation_protection_error(self):
        # Mutation protection can be enabled between the pre-check and the deletion attempt,
        # the module translates the resulting AWS error into a clear message.
        module = make_module(state="absent")
        module.fail_json.side_effect = SystemExit(1)
        client = make_client([make_association(MutationProtection="DISABLED")])
        client.disassociate_firewall_rule_group.side_effect = make_client_error(
            "ValidationException",
            "[RSLVR-02307] The DNS Firewall rule group association is under mutation protection.",
        )

        with pytest.raises(SystemExit):
            association_module.ensure_absent(module, client, RULE_GROUP_ID, VPC_ID)

        assert "mutation protection" in module.fail_json.call_args.kwargs["msg"]

    def test_surfaces_other_aws_errors_on_deletion(self):
        module = make_module(state="absent")
        module.fail_json_aws.side_effect = SystemExit(1)
        client = make_client([make_association(MutationProtection="DISABLED")])
        client.disassociate_firewall_rule_group.side_effect = make_client_error(
            "ResourceNotFoundException", "The specified resource doesn't exist."
        )

        with pytest.raises(SystemExit):
            association_module.ensure_absent(module, client, RULE_GROUP_ID, VPC_ID)

        module.fail_json_aws.assert_called_once()
        module.fail_json.assert_not_called()


class TestMain:
    def test_main_creates_the_association(self):
        with patch(mod_name + ".AnsibleAWSModule") as mock_module_class:
            module = MagicMock()
            module.params = dict(MODULE_PARAMS)
            module.check_mode = False
            module._diff = True
            mock_module_class.return_value = module

            client = make_client([])
            module.client.return_value = client
            client.associate_firewall_rule_group.return_value = {"FirewallRuleGroupAssociation": make_association()}

            association_module.main()

            assert module.client.call_args.args[0] == "route53resolver"
            module.exit_json.assert_called_once_with(
                changed=True,
                association=expected_association(),
                diff={"before": None, "after": expected_association()},
            )

    def test_main_accepts_a_rule_group_arn(self):
        with patch(mod_name + ".AnsibleAWSModule") as mock_module_class:
            module = MagicMock()
            module.params = dict(MODULE_PARAMS, firewall_rule_group_id=RULE_GROUP_ARN)
            module.check_mode = False
            module._diff = True
            mock_module_class.return_value = module

            client = make_client([])
            module.client.return_value = client
            client.associate_firewall_rule_group.return_value = {"FirewallRuleGroupAssociation": make_association()}

            association_module.main()

            assert client.associate_firewall_rule_group.call_args.kwargs["FirewallRuleGroupId"] == RULE_GROUP_ID

    def test_main_fails_on_a_protected_association(self):
        with patch(mod_name + ".AnsibleAWSModule") as mock_module_class:
            module = MagicMock()
            module.params = dict(MODULE_PARAMS, state="absent")
            module.check_mode = False
            module.fail_json.side_effect = SystemExit(1)
            mock_module_class.return_value = module

            client = make_client([make_association(MutationProtection="ENABLED")])
            module.client.return_value = client

            with pytest.raises(SystemExit):
                association_module.main()

            msg = module.fail_json.call_args.kwargs["msg"]
            assert "mutation protection" in msg
            client.disassociate_firewall_rule_group.assert_not_called()

    def test_main_fails_when_required_options_are_missing(self):
        set_module_args(
            {
                "firewall_rule_group_id": RULE_GROUP_ID,
                "vpc_id": VPC_ID,
                # name and priority are missing while state defaults to present.
            }
        )
        # ansible-core 2.22+ requires a serialization profile for the module arguments,
        # older versions do not read the value. The default profile is "legacy".
        basic._ANSIBLE_PROFILE = "legacy"
        with patch.multiple(basic.AnsibleModule, exit_json=exit_json, fail_json=fail_json):
            with pytest.raises(AnsibleFailJson) as exc:
                association_module.main()

        msg = str(exc.value.args[0]["msg"])
        assert "name" in msg
        assert "priority" in msg
