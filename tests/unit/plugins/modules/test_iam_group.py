# -*- coding: utf-8 -*-

# Copyright (c) 2026 Red Hat, Inc.
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

from unittest.mock import MagicMock
from unittest.mock import call

import pytest

from ansible_collections.amazon.aws.plugins.modules import iam_group

module_name = "ansible_collections.amazon.aws.plugins.modules.iam_group"

GROUP_NAME = "test-group"

ARN_ADMIN = "arn:aws:iam::aws:policy/AdministratorAccess"
ARN_READ = "arn:aws:iam::aws:policy/ReadOnlyAccess"

POLICY_ADMIN = {"PolicyName": "AdministratorAccess", "PolicyArn": ARN_ADMIN}
POLICY_READ = {"PolicyName": "ReadOnlyAccess", "PolicyArn": ARN_READ}

SNAKE_ADMIN = {"policy_name": "AdministratorAccess", "policy_arn": ARN_ADMIN}
SNAKE_READ = {"policy_name": "ReadOnlyAccess", "policy_arn": ARN_READ}

EMPTY_STATE = {"Users": [], "Policies": []}


def build_module(diff=True, check_mode=False, **params):
    """An AnsibleAWSModule double whose exit_json terminates, as the real one does."""
    module = MagicMock()
    module._diff = diff
    module.check_mode = check_mode
    module.params = {
        "name": GROUP_NAME,
        "path": None,
        "managed_policies": [],
        "users": [],
        "purge_users": False,
        "purge_policies": False,
        "state": "present",
    }
    module.params.update(params)
    module.exit_json.side_effect = SystemExit(1)
    return module


def exit_kwargs(module):
    """The keyword arguments the module exited with."""
    module.exit_json.assert_called_once()
    return module.exit_json.call_args.kwargs


class TestNormalizeDiff:
    def test_sorts_users_on_both_sides(self):
        result = iam_group.normalize_diff({"before": {"Users": ["zoe", "adam"]}, "after": {"Users": ["carol", "bob"]}})

        assert result["before"]["Users"] == ["adam", "zoe"]
        assert result["after"]["Users"] == ["bob", "carol"]

    def test_sorts_policies_by_name_and_snake_cases_them(self):
        result = iam_group.normalize_diff({"before": {"Policies": [POLICY_READ, POLICY_ADMIN]}, "after": {}})

        assert result["before"]["Policies"] == [SNAKE_ADMIN, SNAKE_READ]

    def test_policy_without_a_name_does_not_raise(self):
        # normalize_diff sorts on `p.get("PolicyName") or ""`; a policy dict built from an
        # ARN alone must not blow up the sort.
        result = iam_group.normalize_diff(
            {"before": {"Policies": [POLICY_READ, {"PolicyArn": ARN_ADMIN, "PolicyName": None}]}, "after": {}}
        )

        assert result["before"]["Policies"] == [
            {"policy_arn": ARN_ADMIN, "policy_name": None},
            SNAKE_READ,
        ]

    def test_policies_carry_no_tags_key(self):
        # Attached managed policies don't support tags, so normalize_diff must pass
        # force_tags=False to stay consistent with normalize_iam_group(), which does the
        # same for the iam_group return value.
        result = iam_group.normalize_diff({"before": {"Policies": [POLICY_READ]}, "after": {}})

        assert "tags" not in result["before"]["Policies"][0]

    @pytest.mark.parametrize(
        "buffer",
        [
            {},
            {"before": {}, "after": {}},
            {"before": None, "after": None},
            {"before": {"Users": [], "Policies": []}, "after": {}},
        ],
        ids=["empty", "empty-states", "none-states", "explicit-empty"],
    )
    def test_absent_states_normalize_to_empty_lists(self, buffer):
        assert iam_group.normalize_diff(buffer) == {"before": EMPTY_STATE, "after": EMPTY_STATE}

    def test_only_users_and_policies_are_reported(self):
        result = iam_group.normalize_diff({"before": {"Users": [], "Policies": [], "Path": "/dev/"}, "after": {}})

        assert set(result["before"]) == {"Users", "Policies"}


class TestExit:
    def test_omits_diff_when_diff_mode_is_off(self):
        module = build_module(diff=False)

        with pytest.raises(SystemExit):
            iam_group._exit(module=module, changed=True, diff={"before": {"Users": ["a"]}, "after": {}}, iam_group={})

        module.exit_json.assert_called_once_with(changed=True, iam_group={})

    def test_includes_normalized_diff_when_diff_mode_is_on(self):
        module = build_module(diff=True)

        with pytest.raises(SystemExit):
            iam_group._exit(module=module, changed=False, diff={"before": {"Users": ["b", "a"]}, "after": {}})

        module.exit_json.assert_called_once_with(
            changed=False,
            diff={"before": {"Users": ["a", "b"], "Policies": []}, "after": EMPTY_STATE},
        )

    def test_passes_through_other_result_keys(self):
        module = build_module(diff=False)

        with pytest.raises(SystemExit):
            iam_group._exit(module=module, changed=True, diff=None, iam_group={"group_name": GROUP_NAME})

        assert exit_kwargs(module) == {"changed": True, "iam_group": {"group_name": GROUP_NAME}}


class TestGetAttachedPolicyList:
    def test_paginates_over_attached_group_policies(self):
        connection = MagicMock()
        connection.get_paginator.return_value.paginate.return_value.build_full_result.return_value = {
            "AttachedPolicies": [POLICY_READ]
        }

        assert iam_group.get_attached_policy_list(connection, GROUP_NAME) == [POLICY_READ]

        connection.get_paginator.assert_called_once_with("list_attached_group_policies")
        connection.get_paginator.return_value.paginate.assert_called_once_with(GroupName=GROUP_NAME)


class TestMembershipAndPolicyHelpers:
    """These lost their unused `module` argument; check they still drive the client correctly."""

    def test_attach_policies(self):
        connection = MagicMock()

        iam_group.attach_policies(connection, GROUP_NAME, [ARN_ADMIN, ARN_READ])

        assert connection.attach_group_policy.call_args_list == [
            call(aws_retry=True, GroupName=GROUP_NAME, PolicyArn=ARN_ADMIN),
            call(aws_retry=True, GroupName=GROUP_NAME, PolicyArn=ARN_READ),
        ]

    def test_detach_policies(self):
        connection = MagicMock()

        iam_group.detach_policies(connection, GROUP_NAME, [ARN_ADMIN])

        connection.detach_group_policy.assert_called_once_with(
            aws_retry=True, GroupName=GROUP_NAME, PolicyArn=ARN_ADMIN
        )

    def test_add_group_members(self):
        connection = MagicMock()

        iam_group.add_group_members(connection, GROUP_NAME, ["alice", "bob"])

        assert connection.add_user_to_group.call_args_list == [
            call(aws_retry=True, GroupName=GROUP_NAME, UserName="alice"),
            call(aws_retry=True, GroupName=GROUP_NAME, UserName="bob"),
        ]

    def test_remove_group_members(self):
        connection = MagicMock()

        iam_group.remove_group_members(connection, GROUP_NAME, ["bob"])

        connection.remove_user_from_group.assert_called_once_with(aws_retry=True, GroupName=GROUP_NAME, UserName="bob")


class TestCreateGroup:
    def test_creates_group_and_seeds_empty_users(self):
        connection = MagicMock()
        connection.create_group.return_value = {"Group": {"GroupName": GROUP_NAME}}

        result = iam_group.create_group(connection, build_module(), GROUP_NAME, None)

        connection.create_group.assert_called_once_with(aws_retry=True, GroupName=GROUP_NAME)
        assert result == {"Group": {"GroupName": GROUP_NAME}, "Users": []}

    def test_passes_path_when_supplied(self):
        connection = MagicMock()
        connection.create_group.return_value = {"Group": {"GroupName": GROUP_NAME}}

        iam_group.create_group(connection, build_module(), GROUP_NAME, "/dev/")

        connection.create_group.assert_called_once_with(aws_retry=True, GroupName=GROUP_NAME, Path="/dev/")

    def test_check_mode_predicts_after_state_without_calling_aws(self, mocker):
        mocker.patch(f"{module_name}.convert_managed_policy_names_to_arns", return_value=[ARN_READ])
        connection = MagicMock()
        module = build_module(check_mode=True, users=["zoe", "adam"], managed_policies=["ReadOnlyAccess"])

        with pytest.raises(SystemExit):
            iam_group.create_group(connection, module, GROUP_NAME, None)

        connection.create_group.assert_not_called()
        assert exit_kwargs(module) == {
            "changed": True,
            "create_params": {"GroupName": GROUP_NAME},
            "diff": {
                "before": EMPTY_STATE,
                "after": {"Users": ["adam", "zoe"], "Policies": [SNAKE_READ]},
            },
        }

    def test_check_mode_without_diff_mode_reports_changed_and_create_params(self, mocker):
        mocker.patch(f"{module_name}.convert_managed_policy_names_to_arns", return_value=[])
        module = build_module(check_mode=True, diff=False)

        with pytest.raises(SystemExit):
            iam_group.create_group(MagicMock(), module, GROUP_NAME, None)

        assert exit_kwargs(module) == {"changed": True, "create_params": {"GroupName": GROUP_NAME}}

    def test_check_mode_create_params_include_path(self, mocker):
        mocker.patch(f"{module_name}.convert_managed_policy_names_to_arns", return_value=[])
        module = build_module(check_mode=True, diff=False, path="/dev/")

        with pytest.raises(SystemExit):
            iam_group.create_group(MagicMock(), module, GROUP_NAME, "/dev/")

        assert exit_kwargs(module)["create_params"] == {"GroupName": GROUP_NAME, "Path": "/dev/"}


@pytest.fixture(name="patch_group_updates")
def fixture_patch_group_updates(mocker):
    """Stub the mutating helpers so the tests exercise only the diff bookkeeping."""
    return {
        "ensure_path": mocker.patch(f"{module_name}.ensure_path", return_value=False),
        "ensure_managed_policies": mocker.patch(f"{module_name}.ensure_managed_policies", return_value=False),
        "ensure_group_members": mocker.patch(f"{module_name}.ensure_group_members", return_value=False),
        "create_group": mocker.patch(f"{module_name}.create_group"),
        "get_iam_group": mocker.patch(f"{module_name}.get_iam_group"),
        "get_attached_policy_list": mocker.patch(f"{module_name}.get_attached_policy_list"),
        "normalize_iam_group": mocker.patch(f"{module_name}.normalize_iam_group", return_value={"normalized": True}),
        "convert_managed_policy_names_to_arns": mocker.patch(
            f"{module_name}.convert_managed_policy_names_to_arns", return_value=[]
        ),
    }


class TestCreateOrUpdateGroup:
    def test_new_group_reports_empty_before_state(self, patch_group_updates):
        patch_group_updates["create_group"].return_value = {"Group": {"GroupName": GROUP_NAME}, "Users": []}
        patch_group_updates["get_iam_group"].return_value = {
            "Group": {"GroupName": GROUP_NAME},
            "Users": [{"UserName": "alice"}],
        }
        patch_group_updates["get_attached_policy_list"].return_value = [POLICY_READ]
        module = build_module()

        with pytest.raises(SystemExit):
            iam_group.create_or_update_group(MagicMock(), module, None)

        result = exit_kwargs(module)
        assert result["changed"] is True
        assert result["diff"] == {
            "before": EMPTY_STATE,
            "after": {"Users": ["alice"], "Policies": [SNAKE_READ]},
        }
        # the before state must not be read back from AWS for a group that did not exist,
        # so only the post-update refresh reads the attached policies
        patch_group_updates["get_attached_policy_list"].assert_called_once()

    def test_existing_group_reports_before_and_after(self, patch_group_updates):
        patch_group_updates["get_attached_policy_list"].side_effect = [[POLICY_ADMIN], [POLICY_READ]]
        patch_group_updates["get_iam_group"].return_value = {
            "Group": {"GroupName": GROUP_NAME},
            "Users": [{"UserName": "alice"}, {"UserName": "bob"}],
        }
        patch_group_updates["ensure_group_members"].return_value = True
        module = build_module()
        group_info = {"Group": {"GroupName": GROUP_NAME}, "Users": [{"UserName": "bob"}]}

        with pytest.raises(SystemExit):
            iam_group.create_or_update_group(MagicMock(), module, group_info)

        result = exit_kwargs(module)
        assert result["changed"] is True
        assert result["diff"] == {
            "before": {"Users": ["bob"], "Policies": [SNAKE_ADMIN]},
            "after": {"Users": ["alice", "bob"], "Policies": [SNAKE_READ]},
        }
        assert result["iam_group"] == {"normalized": True}
        patch_group_updates["create_group"].assert_not_called()

    def test_no_diff_key_when_diff_mode_is_off(self, patch_group_updates):
        patch_group_updates["get_attached_policy_list"].return_value = [POLICY_READ]
        patch_group_updates["get_iam_group"].return_value = {"Group": {}, "Users": []}
        module = build_module(diff=False)

        with pytest.raises(SystemExit):
            iam_group.create_or_update_group(MagicMock(), module, {"Group": {"GroupName": GROUP_NAME}, "Users": []})

        result = exit_kwargs(module)
        assert "diff" not in result
        # the extra read used only to build the before state is skipped
        patch_group_updates["get_attached_policy_list"].assert_called_once()

    def test_check_mode_on_existing_group_reports_no_create_params(self, patch_group_updates):
        # create_params describes a group that would be created; an update must not claim one.
        patch_group_updates["get_attached_policy_list"].return_value = []
        module = build_module(check_mode=True, path="/dev/")

        with pytest.raises(SystemExit):
            iam_group.create_or_update_group(MagicMock(), module, {"Group": {"GroupName": GROUP_NAME}, "Users": []})

        assert "create_params" not in exit_kwargs(module)

    @pytest.mark.parametrize(
        ("purge_users", "expected_users"),
        [(False, ["bob", "carol"]), (True, ["carol"])],
        ids=["keep-existing", "purge-existing"],
    )
    def test_check_mode_predicts_membership(self, patch_group_updates, purge_users, expected_users):
        patch_group_updates["get_attached_policy_list"].return_value = []
        patch_group_updates["ensure_group_members"].return_value = True
        module = build_module(check_mode=True, users=["carol"], purge_users=purge_users)
        group_info = {"Group": {"GroupName": GROUP_NAME}, "Users": [{"UserName": "bob"}]}

        with pytest.raises(SystemExit):
            iam_group.create_or_update_group(MagicMock(), module, group_info)

        result = exit_kwargs(module)
        assert result["changed"] is True
        assert result["diff"]["before"]["Users"] == ["bob"]
        assert result["diff"]["after"]["Users"] == expected_users
        patch_group_updates["get_iam_group"].assert_not_called()

    @pytest.mark.parametrize(
        ("purge_policies", "expected_policies"),
        [(False, [SNAKE_ADMIN, SNAKE_READ]), (True, [SNAKE_READ])],
        ids=["keep-existing", "purge-existing"],
    )
    def test_check_mode_predicts_managed_policies(self, patch_group_updates, purge_policies, expected_policies):
        patch_group_updates["get_attached_policy_list"].return_value = [POLICY_ADMIN]
        patch_group_updates["convert_managed_policy_names_to_arns"].return_value = [ARN_READ]
        patch_group_updates["ensure_managed_policies"].return_value = True
        module = build_module(check_mode=True, managed_policies=["ReadOnlyAccess"], purge_policies=purge_policies)
        group_info = {"Group": {"GroupName": GROUP_NAME}, "Users": []}

        with pytest.raises(SystemExit):
            iam_group.create_or_update_group(MagicMock(), module, group_info)

        result = exit_kwargs(module)
        assert result["diff"]["before"]["Policies"] == [SNAKE_ADMIN]
        assert result["diff"]["after"]["Policies"] == expected_policies

    def test_check_mode_reuses_existing_policy_description(self, patch_group_updates):
        # A policy already attached keeps the description AWS returned rather than one
        # reconstructed from the ARN.
        attached = {"PolicyName": "AdministratorAccess", "PolicyArn": ARN_ADMIN, "Extra": "kept"}
        patch_group_updates["get_attached_policy_list"].return_value = [attached]
        patch_group_updates["convert_managed_policy_names_to_arns"].return_value = [ARN_ADMIN]
        module = build_module(check_mode=True, managed_policies=["AdministratorAccess"], purge_policies=True)
        group_info = {"Group": {"GroupName": GROUP_NAME}, "Users": []}

        with pytest.raises(SystemExit):
            iam_group.create_or_update_group(MagicMock(), module, group_info)

        assert exit_kwargs(module)["diff"]["after"]["Policies"] == [{**SNAKE_ADMIN, "extra": "kept"}]

    def test_unchanged_group_reports_identical_before_and_after(self, patch_group_updates):
        patch_group_updates["get_attached_policy_list"].side_effect = [[POLICY_READ], [POLICY_READ]]
        patch_group_updates["get_iam_group"].return_value = {
            "Group": {"GroupName": GROUP_NAME},
            "Users": [{"UserName": "bob"}],
        }
        module = build_module()
        group_info = {"Group": {"GroupName": GROUP_NAME}, "Users": [{"UserName": "bob"}]}

        with pytest.raises(SystemExit):
            iam_group.create_or_update_group(MagicMock(), module, group_info)

        result = exit_kwargs(module)
        assert result["changed"] is False
        assert result["diff"]["before"] == result["diff"]["after"]


class TestDestroyGroup:
    def test_absent_group_reports_no_change_and_empty_diff(self, mocker):
        get_policies = mocker.patch(f"{module_name}.get_attached_policy_list")
        connection = MagicMock()
        module = build_module(state="absent")

        with pytest.raises(SystemExit):
            iam_group.destroy_group(connection, module, None)

        assert exit_kwargs(module) == {"changed": False, "diff": {"before": EMPTY_STATE, "after": EMPTY_STATE}}
        get_policies.assert_not_called()
        connection.delete_group.assert_not_called()

    def test_check_mode_reports_removal_without_calling_aws(self, mocker):
        mocker.patch(f"{module_name}.get_attached_policy_list", return_value=[POLICY_READ])
        detach = mocker.patch(f"{module_name}.detach_policies")
        remove = mocker.patch(f"{module_name}.remove_group_members")
        connection = MagicMock()
        module = build_module(state="absent", check_mode=True)
        group = {"Group": {"GroupName": GROUP_NAME}, "Users": [{"UserName": "bob"}]}

        with pytest.raises(SystemExit):
            iam_group.destroy_group(connection, module, group)

        assert exit_kwargs(module) == {
            "changed": True,
            "diff": {"before": {"Users": ["bob"], "Policies": [SNAKE_READ]}, "after": EMPTY_STATE},
        }
        detach.assert_not_called()
        remove.assert_not_called()
        connection.delete_group.assert_not_called()

    def test_deletes_group_and_reports_removed_state(self, mocker):
        mocker.patch(f"{module_name}.get_attached_policy_list", return_value=[POLICY_READ, POLICY_ADMIN])
        detach = mocker.patch(f"{module_name}.detach_policies")
        remove = mocker.patch(f"{module_name}.remove_group_members")
        connection = MagicMock()
        module = build_module(state="absent")
        group = {"Group": {"GroupName": GROUP_NAME}, "Users": [{"UserName": "bob"}, {"UserName": "alice"}]}

        with pytest.raises(SystemExit):
            iam_group.destroy_group(connection, module, group)

        detach.assert_called_once_with(connection, GROUP_NAME, [ARN_READ, ARN_ADMIN])
        remove.assert_called_once_with(connection, GROUP_NAME, ["bob", "alice"])
        connection.delete_group.assert_called_once_with(aws_retry=True, GroupName=GROUP_NAME)
        assert exit_kwargs(module) == {
            "changed": True,
            "diff": {
                "before": {"Users": ["alice", "bob"], "Policies": [SNAKE_ADMIN, SNAKE_READ]},
                "after": EMPTY_STATE,
            },
        }

    def test_group_without_users_key(self, mocker):
        mocker.patch(f"{module_name}.get_attached_policy_list", return_value=[])
        mocker.patch(f"{module_name}.detach_policies")
        mocker.patch(f"{module_name}.remove_group_members")
        module = build_module(state="absent")

        with pytest.raises(SystemExit):
            iam_group.destroy_group(MagicMock(), module, {"Group": {"GroupName": GROUP_NAME}})

        assert exit_kwargs(module)["diff"]["before"] == EMPTY_STATE

    def test_no_diff_key_when_diff_mode_is_off(self, mocker):
        mocker.patch(f"{module_name}.get_attached_policy_list", return_value=[POLICY_READ])
        mocker.patch(f"{module_name}.detach_policies")
        mocker.patch(f"{module_name}.remove_group_members")
        module = build_module(state="absent", diff=False)

        with pytest.raises(SystemExit):
            iam_group.destroy_group(MagicMock(), module, {"Group": {"GroupName": GROUP_NAME}, "Users": []})

        assert exit_kwargs(module) == {"changed": True}
