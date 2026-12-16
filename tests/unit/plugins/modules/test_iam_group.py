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

EMPTY_STATE = {"users": [], "policies": []}


def build_module(diff=True, check_mode=False, **params):
    """An AnsibleAWSModule double. The worker functions return a result dict rather than
    exiting, so unlike main() these need no exit_json behaviour."""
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
    return module


def seen_diff(result):
    """The diff a user would see: main() runs the worker's raw diff through normalize_diff().

    The check-mode predictions are built from sets, so the raw lists have no stable order;
    normalising is what makes them comparable, exactly as it does in production.
    """
    return iam_group.normalize_diff(result["diff"])


class TestNormalizeDiff:
    def test_sorts_users_on_both_sides(self):
        result = iam_group.normalize_diff({"before": {"users": ["zoe", "adam"]}, "after": {"users": ["carol", "bob"]}})

        assert result["before"]["users"] == ["adam", "zoe"]
        assert result["after"]["users"] == ["bob", "carol"]

    def test_sorts_policies_by_name_and_snake_cases_them(self):
        result = iam_group.normalize_diff({"before": {"policies": [POLICY_READ, POLICY_ADMIN]}, "after": {}})

        assert result["before"]["policies"] == [SNAKE_ADMIN, SNAKE_READ]

    def test_policy_without_a_name_does_not_raise(self):
        # normalize_diff sorts on `p.get("PolicyName") or ""`; a policy dict built from an
        # ARN alone must not blow up the sort.
        result = iam_group.normalize_diff(
            {"before": {"policies": [POLICY_READ, {"PolicyArn": ARN_ADMIN, "PolicyName": None}]}, "after": {}}
        )

        assert result["before"]["policies"] == [
            {"policy_arn": ARN_ADMIN, "policy_name": None},
            SNAKE_READ,
        ]

    def test_policies_carry_no_tags_key(self):
        # Attached managed policies don't support tags, so normalize_diff must pass
        # force_tags=False to stay consistent with normalize_iam_group(), which does the
        # same for the iam_group return value.
        result = iam_group.normalize_diff({"before": {"policies": [POLICY_READ]}, "after": {}})

        assert "tags" not in result["before"]["policies"][0]

    @pytest.mark.parametrize(
        "buffer",
        [
            {},
            {"before": {}, "after": {}},
            {"before": None, "after": None},
            {"before": {"users": [], "policies": []}, "after": {}},
        ],
        ids=["empty", "empty-states", "none-states", "explicit-empty"],
    )
    def test_absent_states_normalize_to_empty_lists(self, buffer):
        assert iam_group.normalize_diff(buffer) == {"before": EMPTY_STATE, "after": EMPTY_STATE}

    def test_only_users_and_policies_are_reported(self):
        result = iam_group.normalize_diff({"before": {"users": [], "policies": [], "Path": "/dev/"}, "after": {}})

        assert set(result["before"]) == {"users", "policies"}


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

        result = iam_group.create_group(connection, {"GroupName": GROUP_NAME})

        connection.create_group.assert_called_once_with(aws_retry=True, GroupName=GROUP_NAME)
        assert result == {"Group": {"GroupName": GROUP_NAME}, "Users": []}

    def test_passes_params_through(self):
        connection = MagicMock()
        connection.create_group.return_value = {"Group": {"GroupName": GROUP_NAME}}

        iam_group.create_group(connection, {"GroupName": GROUP_NAME, "Path": "/dev/"})

        connection.create_group.assert_called_once_with(aws_retry=True, GroupName=GROUP_NAME, Path="/dev/")

    def test_does_not_clobber_users_returned_by_aws(self):
        connection = MagicMock()
        connection.create_group.return_value = {"Group": {"GroupName": GROUP_NAME}, "Users": [{"UserName": "bob"}]}

        result = iam_group.create_group(connection, {"GroupName": GROUP_NAME})

        assert result["Users"] == [{"UserName": "bob"}]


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
    def test_returns_an_unnormalized_diff(self, patch_group_updates):
        # normalize_diff() now runs in main(), so the worker must hand back the raw
        # boto3-shaped state.
        patch_group_updates["get_attached_policy_list"].side_effect = [[POLICY_ADMIN], [POLICY_READ]]
        patch_group_updates["get_iam_group"].return_value = {"Group": {}, "Users": [{"UserName": "bob"}]}
        group_info = {"Group": {"GroupName": GROUP_NAME}, "Users": [{"UserName": "bob"}]}

        result = iam_group.create_or_update_group(MagicMock(), build_module(), group_info)

        assert result["diff"] == {
            "before": {"policies": [POLICY_ADMIN], "users": ["bob"]},
            "after": {"policies": [POLICY_READ], "users": ["bob"]},
        }

    def test_new_group_reports_empty_before_state(self, patch_group_updates):
        connection = MagicMock()
        patch_group_updates["create_group"].return_value = {"Group": {"GroupName": GROUP_NAME}, "Users": []}
        patch_group_updates["get_iam_group"].return_value = {"Group": {}, "Users": [{"UserName": "alice"}]}
        patch_group_updates["get_attached_policy_list"].return_value = [POLICY_READ]

        result = iam_group.create_or_update_group(connection, build_module(), None)

        assert result["changed"] is True
        assert seen_diff(result) == {
            "before": EMPTY_STATE,
            "after": {"users": ["alice"], "policies": [SNAKE_READ]},
        }
        patch_group_updates["create_group"].assert_called_once_with(connection, {"GroupName": GROUP_NAME})
        # the before state is not read back from AWS for a group that did not exist, so only
        # the post-update refresh reads the attached policies
        patch_group_updates["get_attached_policy_list"].assert_called_once()

    def test_new_group_passes_path_to_create(self, patch_group_updates):
        connection = MagicMock()
        patch_group_updates["create_group"].return_value = {"Group": {"GroupName": GROUP_NAME}, "Users": []}
        patch_group_updates["get_iam_group"].return_value = {"Group": {}, "Users": []}
        patch_group_updates["get_attached_policy_list"].return_value = []

        iam_group.create_or_update_group(connection, build_module(path="/dev/"), None)

        patch_group_updates["create_group"].assert_called_once_with(
            connection, {"GroupName": GROUP_NAME, "Path": "/dev/"}
        )

    def test_existing_group_reports_before_and_after(self, patch_group_updates):
        patch_group_updates["get_attached_policy_list"].side_effect = [[POLICY_ADMIN], [POLICY_READ]]
        patch_group_updates["get_iam_group"].return_value = {
            "Group": {"GroupName": GROUP_NAME},
            "Users": [{"UserName": "alice"}, {"UserName": "bob"}],
        }
        patch_group_updates["ensure_group_members"].return_value = True
        group_info = {"Group": {"GroupName": GROUP_NAME}, "Users": [{"UserName": "bob"}]}

        result = iam_group.create_or_update_group(MagicMock(), build_module(), group_info)

        assert result["changed"] is True
        assert seen_diff(result) == {
            "before": {"users": ["bob"], "policies": [SNAKE_ADMIN]},
            "after": {"users": ["alice", "bob"], "policies": [SNAKE_READ]},
        }
        assert result["iam_group"] == {"normalized": True}
        patch_group_updates["create_group"].assert_not_called()

    def test_before_state_is_not_collected_when_diff_mode_is_off(self, patch_group_updates):
        patch_group_updates["get_attached_policy_list"].return_value = [POLICY_READ]
        patch_group_updates["get_iam_group"].return_value = {"Group": {}, "Users": []}

        result = iam_group.create_or_update_group(
            MagicMock(), build_module(diff=False), {"Group": {"GroupName": GROUP_NAME}, "Users": []}
        )

        assert result["diff"] == {"before": {}, "after": {}}
        # only the post-update refresh reads policies; the before-state read is skipped
        patch_group_updates["get_attached_policy_list"].assert_called_once()

    def test_unchanged_group_reports_identical_before_and_after(self, patch_group_updates):
        patch_group_updates["get_attached_policy_list"].side_effect = [[POLICY_READ], [POLICY_READ]]
        patch_group_updates["get_iam_group"].return_value = {"Group": {}, "Users": [{"UserName": "bob"}]}
        group_info = {"Group": {"GroupName": GROUP_NAME}, "Users": [{"UserName": "bob"}]}

        result = iam_group.create_or_update_group(MagicMock(), build_module(), group_info)

        assert result["changed"] is False
        assert seen_diff(result)["before"] == seen_diff(result)["after"]


class TestCreateOrUpdateGroupCheckMode:
    def test_new_group_returns_create_params_and_touches_nothing(self, patch_group_updates):
        patch_group_updates["convert_managed_policy_names_to_arns"].return_value = [ARN_READ]
        module = build_module(check_mode=True, users=["zoe", "adam"], managed_policies=["ReadOnlyAccess"])

        result = iam_group.create_or_update_group(MagicMock(), module, None)

        assert result["changed"] is True
        assert result["create_params"] == {"GroupName": GROUP_NAME}
        assert seen_diff(result) == {
            "before": EMPTY_STATE,
            "after": {"users": ["adam", "zoe"], "policies": [SNAKE_READ]},
        }
        patch_group_updates["create_group"].assert_not_called()
        patch_group_updates["get_iam_group"].assert_not_called()

    def test_new_group_create_params_include_path(self, patch_group_updates):
        module = build_module(check_mode=True, path="/dev/")

        result = iam_group.create_or_update_group(MagicMock(), module, None)

        assert result["create_params"] == {"GroupName": GROUP_NAME, "Path": "/dev/"}

    def test_new_group_without_diff_mode_omits_diff(self, patch_group_updates):
        module = build_module(check_mode=True, diff=False)

        result = iam_group.create_or_update_group(MagicMock(), module, None)

        assert result == {"changed": True, "create_params": {"GroupName": GROUP_NAME}}

    def test_existing_group_reports_no_create_params(self, patch_group_updates):
        # create_params describes a group that would be created; an update must not claim one.
        patch_group_updates["get_attached_policy_list"].return_value = []
        module = build_module(check_mode=True, path="/dev/")

        result = iam_group.create_or_update_group(
            MagicMock(), module, {"Group": {"GroupName": GROUP_NAME}, "Users": []}
        )

        assert "create_params" not in result

    def test_existing_group_does_not_read_back_from_aws(self, patch_group_updates):
        patch_group_updates["get_attached_policy_list"].return_value = []
        module = build_module(check_mode=True)

        iam_group.create_or_update_group(MagicMock(), module, {"Group": {"GroupName": GROUP_NAME}, "Users": []})

        patch_group_updates["get_iam_group"].assert_not_called()

    @pytest.mark.parametrize(
        ("purge_users", "expected_users"),
        [(False, ["bob", "carol"]), (True, ["carol"])],
        ids=["keep-existing", "purge-existing"],
    )
    def test_predicts_membership(self, patch_group_updates, purge_users, expected_users):
        patch_group_updates["get_attached_policy_list"].return_value = []
        patch_group_updates["ensure_group_members"].return_value = True
        module = build_module(check_mode=True, users=["carol"], purge_users=purge_users)
        group_info = {"Group": {"GroupName": GROUP_NAME}, "Users": [{"UserName": "bob"}]}

        result = iam_group.create_or_update_group(MagicMock(), module, group_info)

        assert result["changed"] is True
        assert seen_diff(result)["before"]["users"] == ["bob"]
        assert seen_diff(result)["after"]["users"] == expected_users

    @pytest.mark.parametrize(
        ("purge_policies", "expected_policies"),
        [(False, [SNAKE_ADMIN, SNAKE_READ]), (True, [SNAKE_READ])],
        ids=["keep-existing", "purge-existing"],
    )
    def test_predicts_managed_policies(self, patch_group_updates, purge_policies, expected_policies):
        patch_group_updates["get_attached_policy_list"].return_value = [POLICY_ADMIN]
        patch_group_updates["convert_managed_policy_names_to_arns"].return_value = [ARN_READ]
        patch_group_updates["ensure_managed_policies"].return_value = True
        module = build_module(check_mode=True, managed_policies=["ReadOnlyAccess"], purge_policies=purge_policies)
        group_info = {"Group": {"GroupName": GROUP_NAME}, "Users": []}

        result = iam_group.create_or_update_group(MagicMock(), module, group_info)

        assert seen_diff(result)["before"]["policies"] == [SNAKE_ADMIN]
        assert seen_diff(result)["after"]["policies"] == expected_policies

    def test_reuses_existing_policy_description(self, patch_group_updates):
        # A policy already attached keeps the description AWS returned rather than one
        # reconstructed from the ARN.
        attached = {"PolicyName": "AdministratorAccess", "PolicyArn": ARN_ADMIN, "Extra": "kept"}
        patch_group_updates["get_attached_policy_list"].return_value = [attached]
        patch_group_updates["convert_managed_policy_names_to_arns"].return_value = [ARN_ADMIN]
        module = build_module(check_mode=True, managed_policies=["AdministratorAccess"], purge_policies=True)
        group_info = {"Group": {"GroupName": GROUP_NAME}, "Users": []}

        result = iam_group.create_or_update_group(MagicMock(), module, group_info)

        assert seen_diff(result)["after"]["policies"] == [{**SNAKE_ADMIN, "extra": "kept"}]


class TestDestroyGroup:
    def test_absent_group_reports_no_change_and_no_diff(self, mocker):
        get_policies = mocker.patch(f"{module_name}.get_attached_policy_list")
        connection = MagicMock()

        result = iam_group.destroy_group(connection, build_module(state="absent"), None)

        assert result == {"changed": False}
        get_policies.assert_not_called()
        connection.delete_group.assert_not_called()

    def test_check_mode_reports_removal_without_calling_aws(self, mocker):
        mocker.patch(f"{module_name}.get_attached_policy_list", return_value=[POLICY_READ])
        detach = mocker.patch(f"{module_name}.detach_policies")
        remove = mocker.patch(f"{module_name}.remove_group_members")
        connection = MagicMock()
        group = {"Group": {"GroupName": GROUP_NAME}, "Users": [{"UserName": "bob"}]}

        result = iam_group.destroy_group(connection, build_module(state="absent", check_mode=True), group)

        assert result["changed"] is True
        assert seen_diff(result) == {
            "before": {"users": ["bob"], "policies": [SNAKE_READ]},
            "after": EMPTY_STATE,
        }
        detach.assert_not_called()
        remove.assert_not_called()
        connection.delete_group.assert_not_called()

    def test_deletes_group_and_reports_removed_state(self, mocker):
        mocker.patch(f"{module_name}.get_attached_policy_list", return_value=[POLICY_READ, POLICY_ADMIN])
        detach = mocker.patch(f"{module_name}.detach_policies")
        remove = mocker.patch(f"{module_name}.remove_group_members")
        connection = MagicMock()
        group = {"Group": {"GroupName": GROUP_NAME}, "Users": [{"UserName": "bob"}, {"UserName": "alice"}]}

        result = iam_group.destroy_group(connection, build_module(state="absent"), group)

        detach.assert_called_once_with(connection, GROUP_NAME, [ARN_READ, ARN_ADMIN])
        remove.assert_called_once_with(connection, GROUP_NAME, ["bob", "alice"])
        connection.delete_group.assert_called_once_with(aws_retry=True, GroupName=GROUP_NAME)
        assert result["changed"] is True
        assert seen_diff(result) == {
            "before": {"users": ["alice", "bob"], "policies": [SNAKE_ADMIN, SNAKE_READ]},
            "after": EMPTY_STATE,
        }

    def test_group_without_users_key(self, mocker):
        mocker.patch(f"{module_name}.get_attached_policy_list", return_value=[])
        mocker.patch(f"{module_name}.detach_policies")
        mocker.patch(f"{module_name}.remove_group_members")

        result = iam_group.destroy_group(
            MagicMock(), build_module(state="absent"), {"Group": {"GroupName": GROUP_NAME}}
        )

        assert seen_diff(result)["before"] == EMPTY_STATE


@pytest.fixture(name="patch_main")
def fixture_patch_main(mocker):
    """Wire up main() with every collaborator stubbed."""
    module = MagicMock()
    module._diff = True
    module.params = {"name": GROUP_NAME, "path": None, "state": "present"}
    module.exit_json.side_effect = SystemExit(0)
    module.fail_json.side_effect = SystemExit(1)
    mocker.patch(f"{module_name}.AnsibleAWSModule", return_value=module)
    mocker.patch(f"{module_name}.validate_iam_identifiers", return_value=None)
    return {
        "module": module,
        "get_iam_group": mocker.patch(f"{module_name}.get_iam_group", return_value={"Group": {}}),
        "create_or_update_group": mocker.patch(f"{module_name}.create_or_update_group"),
        "destroy_group": mocker.patch(f"{module_name}.destroy_group"),
    }


class TestMain:
    """main() owns the normalize-then-exit step that _exit() used to own."""

    def test_normalizes_the_diff_before_exiting(self, patch_main):
        module = patch_main["module"]
        patch_main["create_or_update_group"].return_value = {
            "changed": True,
            "diff": {"before": {"users": ["zoe", "adam"], "policies": [POLICY_READ]}, "after": {}},
            "iam_group": {"group_name": GROUP_NAME},
        }

        with pytest.raises(SystemExit):
            iam_group.main()

        module.exit_json.assert_called_once_with(
            changed=True,
            iam_group={"group_name": GROUP_NAME},
            diff={"before": {"users": ["adam", "zoe"], "policies": [SNAKE_READ]}, "after": EMPTY_STATE},
        )

    def test_drops_the_diff_when_diff_mode_is_off(self, patch_main):
        module = patch_main["module"]
        module._diff = False
        patch_main["create_or_update_group"].return_value = {
            "changed": True,
            "diff": {"before": {"users": ["bob"]}, "after": {}},
        }

        with pytest.raises(SystemExit):
            iam_group.main()

        module.exit_json.assert_called_once_with(changed=True)

    def test_result_without_a_diff_key_exits_unchanged(self, patch_main):
        module = patch_main["module"]
        module.params["state"] = "absent"
        patch_main["destroy_group"].return_value = {"changed": False}

        with pytest.raises(SystemExit):
            iam_group.main()

        module.exit_json.assert_called_once_with(changed=False)

    def test_state_absent_routes_to_destroy_group(self, patch_main):
        module = patch_main["module"]
        module.params["state"] = "absent"
        patch_main["destroy_group"].return_value = {"changed": True, "diff": {"before": {}, "after": {}}}

        with pytest.raises(SystemExit):
            iam_group.main()

        patch_main["destroy_group"].assert_called_once()
        patch_main["create_or_update_group"].assert_not_called()

    def test_invalid_identifier_fails_before_calling_aws(self, patch_main, mocker):
        mocker.patch(f"{module_name}.validate_iam_identifiers", return_value="bad name")
        module = patch_main["module"]

        with pytest.raises(SystemExit):
            iam_group.main()

        module.fail_json.assert_called_once_with(msg="bad name")
        patch_main["create_or_update_group"].assert_not_called()

    def test_iam_errors_are_reported_through_fail_json_aws_error(self, patch_main):
        module = patch_main["module"]
        module.fail_json_aws_error.side_effect = SystemExit(1)
        error = iam_group.AnsibleIAMError(message="boom")
        patch_main["create_or_update_group"].side_effect = error

        with pytest.raises(SystemExit):
            iam_group.main()

        module.fail_json_aws_error.assert_called_once_with(error)
        module.exit_json.assert_not_called()
