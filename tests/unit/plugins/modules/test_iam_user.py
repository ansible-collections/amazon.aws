# -*- coding: utf-8 -*-

# Copyright (c) 2026 Red Hat, Inc.
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

from unittest.mock import MagicMock

import pytest

from ansible_collections.amazon.aws.plugins.modules import iam_user

module_name = "ansible_collections.amazon.aws.plugins.modules.iam_user"

USER_NAME = "test-user"

ARN_ADMIN = "arn:aws:iam::aws:policy/AdministratorAccess"
ARN_READ = "arn:aws:iam::aws:policy/ReadOnlyAccess"

# shape returned by list_attached_user_policies()
POLICY_ADMIN = {"PolicyName": "AdministratorAccess", "PolicyArn": ARN_ADMIN}
POLICY_READ = {"PolicyName": "ReadOnlyAccess", "PolicyArn": ARN_READ}

SNAKE_ADMIN = {"policy_name": "AdministratorAccess", "policy_arn": ARN_ADMIN}
SNAKE_READ = {"policy_name": "ReadOnlyAccess", "policy_arn": ARN_READ}

# shape returned by get_iam_user(), i.e. already snake_cased
USER = {
    "arn": f"arn:aws:iam::123456789012:user/{USER_NAME}",
    "create_date": "2026-12-15T10:00:00+00:00",
    "path": "/",
    "user_id": "AIDAEXAMPLEID",
    "user_name": USER_NAME,
    "tags": {"env": "dev"},
}


def build_module(diff=True, check_mode=False, **params):
    module = MagicMock()
    module._diff = diff
    module.check_mode = check_mode
    # the real exit_json terminates; without this a worker that calls it instead of
    # returning would silently fall through and the tests would pass for the wrong reason
    module.exit_json.side_effect = SystemExit(0)
    module.params = {
        "name": USER_NAME,
        "path": None,
        "boundary": None,
        "managed_policies": None,
        "purge_policies": False,
        "tags": None,
        "purge_tags": True,
        "password": None,
        "update_password": "always",
        "password_reset_required": False,
        "remove_password": None,
        "state": "present",
        "wait": True,
        "wait_timeout": 120,
    }
    module.params.update(params)
    return module


class TestNormalizeDiff:
    def test_snake_cases_attached_policies(self):
        result = iam_user.normalize_diff({"before": {**USER, "attached_policies": [POLICY_READ]}, "after": {}})

        assert result["before"]["attached_policies"] == [SNAKE_READ]

    def test_sorts_attached_policies_by_name(self):
        result = iam_user.normalize_diff({"before": {"attached_policies": [POLICY_READ, POLICY_ADMIN]}, "after": {}})

        assert result["before"]["attached_policies"] == [SNAKE_ADMIN, SNAKE_READ]

    def test_already_snake_cased_policies_are_unchanged(self):
        # the "after" state has been through camel_dict_to_snake_dict(), which does recurse
        # into lists, so normalizing must be idempotent
        result = iam_user.normalize_diff({"before": {}, "after": {"attached_policies": [SNAKE_READ, SNAKE_ADMIN]}})

        assert result["after"]["attached_policies"] == [SNAKE_ADMIN, SNAKE_READ]

    def test_both_sides_end_up_comparable(self):
        # before comes straight from list_attached_user_policies() (CamelCase), after has
        # already been snake_cased; an unchanged policy set must produce no visible diff
        result = iam_user.normalize_diff(
            {
                "before": {**USER, "attached_policies": [POLICY_READ, POLICY_ADMIN]},
                "after": {**USER, "attached_policies": [SNAKE_ADMIN, SNAKE_READ]},
            }
        )

        assert result["before"] == result["after"]

    def test_other_user_keys_are_preserved(self):
        result = iam_user.normalize_diff({"before": {**USER, "attached_policies": []}, "after": {}})

        assert {k: v for k, v in result["before"].items() if k != "attached_policies"} == USER

    def test_policies_carry_no_tags_key(self):
        # attached managed policies don't support tags; normalize_iam_user() leaves the key
        # off the user's own policies for the same reason
        result = iam_user.normalize_diff({"before": {"attached_policies": [POLICY_READ]}, "after": {}})

        assert "tags" not in result["before"]["attached_policies"][0]

    def test_policy_without_a_name_does_not_raise(self):
        result = iam_user.normalize_diff(
            {"before": {"attached_policies": [POLICY_READ, {"PolicyArn": ARN_ADMIN}]}, "after": {}}
        )

        assert result["before"]["attached_policies"] == [{"policy_arn": ARN_ADMIN}, SNAKE_READ]

    @pytest.mark.parametrize(
        "buffer",
        [{}, {"before": {}, "after": {}}, {"before": None, "after": None}],
        ids=["empty", "empty-states", "none-states"],
    )
    def test_empty_states_stay_empty(self, buffer):
        # a created or deleted user must show a genuinely empty side, not an invented
        # attached_policies key
        assert iam_user.normalize_diff(buffer) == {"before": {}, "after": {}}

    def test_state_without_attached_policies_is_passed_through(self):
        result = iam_user.normalize_diff({"before": dict(USER), "after": {}})

        assert result["before"] == USER
        assert "attached_policies" not in result["before"]


class TestPredictAttachedPolicies:
    def test_unset_managed_policies_changes_nothing(self):
        assert iam_user.predict_attached_policies([POLICY_ADMIN], None, purge_policies=True) == [POLICY_ADMIN]

    def test_adds_requested_policies(self):
        result = iam_user.predict_attached_policies([POLICY_ADMIN], [ARN_READ], purge_policies=False)

        assert sorted(p["PolicyArn"] for p in result) == sorted([ARN_ADMIN, ARN_READ])

    def test_purge_detaches_everything_outside_the_request(self):
        result = iam_user.predict_attached_policies([POLICY_ADMIN], [ARN_READ], purge_policies=True)

        assert [p["PolicyArn"] for p in result] == [ARN_READ]

    def test_already_attached_policies_keep_the_aws_description(self):
        attached = {**POLICY_ADMIN, "Extra": "kept"}

        result = iam_user.predict_attached_policies([attached], [ARN_ADMIN], purge_policies=True)

        assert result == [attached]

    def test_new_policies_are_described_from_their_arn(self):
        result = iam_user.predict_attached_policies([], [ARN_READ], purge_policies=True)

        assert result == [{"PolicyArn": ARN_READ, "PolicyName": "ReadOnlyAccess"}]

    def test_empty_request_with_purge_detaches_all(self):
        assert iam_user.predict_attached_policies([POLICY_ADMIN], [], purge_policies=True) == []


class TestPredictUserTags:
    def test_unset_tags_changes_nothing(self):
        assert iam_user.predict_user_tags({"env": "dev"}, None, purge_tags=True) == {"env": "dev"}

    def test_adds_and_updates(self):
        result = iam_user.predict_user_tags({"env": "dev"}, {"env": "prod", "team": "cloud"}, purge_tags=False)

        assert result == {"env": "prod", "team": "cloud"}

    def test_merges_without_purge(self):
        result = iam_user.predict_user_tags({"env": "dev"}, {"team": "cloud"}, purge_tags=False)

        assert result == {"env": "dev", "team": "cloud"}

    def test_purge_removes_unlisted(self):
        result = iam_user.predict_user_tags({"env": "dev", "team": "cloud"}, {"env": "dev"}, purge_tags=True)

        assert result == {"env": "dev"}

    def test_reserved_aws_tags_are_never_purged(self):
        # inherited from compare_aws_tags()
        result = iam_user.predict_user_tags({"aws:created": "x", "env": "dev"}, {}, purge_tags=True)

        assert result == {"aws:created": "x"}


@pytest.fixture(name="patch_user_updates")
def fixture_patch_user_updates(mocker):
    """Stub the mutating helpers so the tests exercise only the diff bookkeeping."""
    for name in (
        "ensure_login_profile",
        "remove_login_profile",
        "ensure_permissions_boundary",
        "ensure_path",
        "ensure_managed_policies",
        "ensure_user_tags",
        "wait_iam_exists",
    ):
        mocker.patch(f"{module_name}.{name}", return_value=False)
    mocker.patch(f"{module_name}.ensure_login_profile", return_value=(False, None))
    return {
        "create_user": mocker.patch(f"{module_name}.create_user", return_value=dict(USER)),
        "get_iam_user": mocker.patch(f"{module_name}.get_iam_user", return_value=dict(USER)),
        "_list_attached_policies": mocker.patch(f"{module_name}._list_attached_policies", return_value=[]),
        "convert_managed_policy_names_to_arns": mocker.patch(
            f"{module_name}.convert_managed_policy_names_to_arns", return_value=[]
        ),
    }


class TestCreateOrUpdateUserDiff:
    def test_existing_user_before_state_includes_attached_policies(self, patch_user_updates):
        patch_user_updates["_list_attached_policies"].side_effect = [[POLICY_ADMIN], [POLICY_READ]]
        patch_user_updates["get_iam_user"].return_value = dict(USER)

        result = iam_user.create_or_update_user(MagicMock(), build_module(), dict(USER))

        assert result["diff"]["before"] == {**USER, "attached_policies": [POLICY_ADMIN]}

    def test_existing_user_after_state_is_the_refreshed_user(self, patch_user_updates):
        patch_user_updates["_list_attached_policies"].side_effect = [[POLICY_ADMIN], [POLICY_READ]]
        refreshed = {**USER, "path": "/updated/"}
        patch_user_updates["get_iam_user"].return_value = dict(refreshed)

        result = iam_user.create_or_update_user(MagicMock(), build_module(), dict(USER))

        assert result["diff"]["after"]["path"] == "/updated/"
        assert result["diff"]["after"]["attached_policies"] == [SNAKE_READ]

    def test_unchanged_user_produces_an_empty_visible_diff(self, patch_user_updates):
        # before is CamelCase, after is snake_cased: only normalize_diff makes them match
        patch_user_updates["_list_attached_policies"].side_effect = [[POLICY_READ], [POLICY_READ]]
        patch_user_updates["get_iam_user"].return_value = dict(USER)

        result = iam_user.create_or_update_user(MagicMock(), build_module(), dict(USER))
        seen = iam_user.normalize_diff(result["diff"])

        assert result["changed"] is False
        assert seen["before"] == seen["after"]

    def test_before_state_is_not_collected_when_diff_mode_is_off(self, patch_user_updates):
        patch_user_updates["_list_attached_policies"].return_value = [POLICY_READ]

        result = iam_user.create_or_update_user(MagicMock(), build_module(diff=False), dict(USER))

        assert result["diff"] == {"before": {}, "after": {}}
        # only the post-update read happens; the before-state read is skipped
        patch_user_updates["_list_attached_policies"].assert_called_once()

    def test_new_user_reports_empty_before_state(self, patch_user_updates):
        patch_user_updates["_list_attached_policies"].return_value = [POLICY_READ]

        result = iam_user.create_or_update_user(MagicMock(), build_module(), None)

        assert result["changed"] is True
        assert result["diff"]["before"] == {}
        patch_user_updates["create_user"].assert_called_once()


class TestCreateOrUpdateUserCheckMode:
    def test_new_user_returns_create_params_and_touches_nothing(self, patch_user_updates):
        patch_user_updates["convert_managed_policy_names_to_arns"].return_value = [ARN_READ]
        module = build_module(check_mode=True, managed_policies=["ReadOnlyAccess"])

        result = iam_user.create_or_update_user(MagicMock(), module, None)

        assert result["changed"] is True
        assert result["create_params"] == {"UserName": USER_NAME}
        assert result["diff"]["before"] == {}
        assert result["diff"]["after"]["user_name"] == USER_NAME
        patch_user_updates["create_user"].assert_not_called()

    def test_new_user_predicted_policies_normalize_like_the_real_ones(self, patch_user_updates):
        patch_user_updates["convert_managed_policy_names_to_arns"].return_value = [ARN_READ, ARN_ADMIN]
        module = build_module(check_mode=True, managed_policies=["ReadOnlyAccess", "AdministratorAccess"])

        result = iam_user.create_or_update_user(MagicMock(), module, None)
        seen = iam_user.normalize_diff(result["diff"])

        assert seen["after"]["attached_policies"] == [SNAKE_ADMIN, SNAKE_READ]

    def test_new_user_without_diff_mode_omits_diff(self, patch_user_updates):
        module = build_module(check_mode=True, diff=False)

        result = iam_user.create_or_update_user(MagicMock(), module, None)

        assert result == {"changed": True, "create_params": {"UserName": USER_NAME}}

    def test_existing_user_returns_a_diff(self, patch_user_updates):
        patch_user_updates["_list_attached_policies"].return_value = [POLICY_ADMIN]
        module = build_module(check_mode=True)

        result = iam_user.create_or_update_user(MagicMock(), module, dict(USER))

        assert result["diff"]["before"] == {**USER, "attached_policies": [POLICY_ADMIN]}
        assert "create_params" not in result

    def test_existing_user_does_not_read_back_from_aws(self, patch_user_updates):
        patch_user_updates["_list_attached_policies"].return_value = []
        module = build_module(check_mode=True)

        iam_user.create_or_update_user(MagicMock(), module, dict(USER))

        patch_user_updates["get_iam_user"].assert_not_called()

    def test_returned_user_is_the_predicted_one_not_the_stale_one(self, patch_user_updates):
        # nothing is applied in check mode, so reporting the user AWS still holds would
        # contradict changed=True
        patch_user_updates["_list_attached_policies"].return_value = [POLICY_ADMIN]
        patch_user_updates["convert_managed_policy_names_to_arns"].return_value = [ARN_READ]
        module = build_module(check_mode=True, managed_policies=["ReadOnlyAccess"], purge_policies=True)

        result = iam_user.create_or_update_user(MagicMock(), module, dict(USER))

        assert result["user"]["attached_policies"] == [SNAKE_READ]
        assert result["user"] == result["diff"]["after"]

    @pytest.mark.parametrize(
        ("purge_policies", "expected"),
        [(False, [SNAKE_ADMIN, SNAKE_READ]), (True, [SNAKE_READ])],
        ids=["keep-existing", "purge-existing"],
    )
    def test_after_state_reflects_managed_policy_changes(self, patch_user_updates, purge_policies, expected):
        patch_user_updates["_list_attached_policies"].return_value = [POLICY_ADMIN]
        patch_user_updates["convert_managed_policy_names_to_arns"].return_value = [ARN_READ]
        module = build_module(check_mode=True, managed_policies=["ReadOnlyAccess"], purge_policies=purge_policies)

        result = iam_user.create_or_update_user(MagicMock(), module, dict(USER))
        seen = iam_user.normalize_diff(result["diff"])

        assert seen["before"]["attached_policies"] == [SNAKE_ADMIN]
        assert seen["after"]["attached_policies"] == expected

    def test_unmanaged_policies_are_left_alone(self, patch_user_updates):
        # managed_policies unset means ensure_managed_policies() is a no-op
        patch_user_updates["_list_attached_policies"].return_value = [POLICY_ADMIN]
        module = build_module(check_mode=True, managed_policies=None, purge_policies=True)

        result = iam_user.create_or_update_user(MagicMock(), module, dict(USER))
        seen = iam_user.normalize_diff(result["diff"])

        assert seen["after"]["attached_policies"] == [SNAKE_ADMIN]
        assert seen["before"] == seen["after"]

    def test_after_state_reflects_path_and_tag_changes(self, patch_user_updates):
        patch_user_updates["_list_attached_policies"].return_value = []
        module = build_module(check_mode=True, path="/updated/", tags={"env": "prod"}, purge_tags=True)

        result = iam_user.create_or_update_user(MagicMock(), module, dict(USER))

        assert result["diff"]["before"]["path"] == "/"
        assert result["diff"]["before"]["tags"] == {"env": "dev"}
        assert result["diff"]["after"]["path"] == "/updated/"
        assert result["diff"]["after"]["tags"] == {"env": "prod"}


@pytest.fixture(name="patch_user_teardown")
def fixture_patch_user_teardown(mocker):
    for name in (
        "delete_access_keys",
        "delete_ssh_public_keys",
        "delete_service_credentials",
        "delete_signing_certificates",
        "delete_login_profile",
        "detach_all_policies",
        "delete_inline_policies",
        "remove_from_all_groups",
        "delete_user",
    ):
        try:
            mocker.patch(f"{module_name}.{name}")
        except AttributeError:
            pass
    return {
        "_list_attached_policies": mocker.patch(f"{module_name}._list_attached_policies", return_value=[POLICY_READ]),
        "delete_user": mocker.patch(f"{module_name}.delete_user"),
    }


class TestDestroyUserDiff:
    def test_absent_user_reports_no_change_and_no_diff(self, patch_user_teardown):
        result = iam_user.destroy_user(MagicMock(), build_module(state="absent"), None)

        assert result == {"changed": False}
        patch_user_teardown["_list_attached_policies"].assert_not_called()

    def test_check_mode_reports_removal_without_deleting(self, patch_user_teardown):
        module = build_module(state="absent", check_mode=True)

        result = iam_user.destroy_user(MagicMock(), module, dict(USER))

        assert result["changed"] is True
        assert result["diff"] == {"before": {**USER, "attached_policies": [POLICY_READ]}, "after": {}}
        patch_user_teardown["delete_user"].assert_not_called()

    def test_deletes_user_and_reports_removed_state(self, patch_user_teardown):
        connection = MagicMock()
        module = build_module(state="absent")

        result = iam_user.destroy_user(connection, module, dict(USER))

        assert result["changed"] is True
        seen = iam_user.normalize_diff(result["diff"])
        assert seen["before"]["attached_policies"] == [SNAKE_READ]
        assert seen["after"] == {}
        patch_user_teardown["delete_user"].assert_called_once_with(connection, USER_NAME)

    def test_no_diff_collected_when_diff_mode_is_off(self, patch_user_teardown):
        module = build_module(state="absent", diff=False)

        result = iam_user.destroy_user(MagicMock(), module, dict(USER))

        assert "diff" not in result
        patch_user_teardown["_list_attached_policies"].assert_not_called()


@pytest.fixture(name="patch_main")
def fixture_patch_main(mocker):
    module = MagicMock()
    module._diff = True
    module.params = {"name": USER_NAME, "state": "present"}
    module.exit_json.side_effect = SystemExit(0)
    module.fail_json_aws_error.side_effect = SystemExit(1)
    mocker.patch(f"{module_name}.AnsibleAWSModule", return_value=module)
    return {
        "module": module,
        "get_iam_user": mocker.patch(f"{module_name}.get_iam_user", return_value=dict(USER)),
        "create_or_update_user": mocker.patch(f"{module_name}.create_or_update_user"),
        "destroy_user": mocker.patch(f"{module_name}.destroy_user"),
    }


class TestMain:
    """main() owns the normalize-then-exit step."""

    def test_normalizes_the_diff_before_exiting(self, patch_main):
        module = patch_main["module"]
        patch_main["create_or_update_user"].return_value = {
            "changed": True,
            "user": dict(USER),
            "diff": {"before": {"attached_policies": [POLICY_READ, POLICY_ADMIN]}, "after": {}},
        }

        with pytest.raises(SystemExit):
            iam_user.main()

        module.exit_json.assert_called_once_with(
            changed=True,
            user=USER,
            diff={"before": {"attached_policies": [SNAKE_ADMIN, SNAKE_READ]}, "after": {}},
        )

    def test_drops_the_diff_when_diff_mode_is_off(self, patch_main):
        module = patch_main["module"]
        module._diff = False
        patch_main["create_or_update_user"].return_value = {
            "changed": True,
            "user": dict(USER),
            "diff": {"before": {"attached_policies": [POLICY_READ]}, "after": {}},
        }

        with pytest.raises(SystemExit):
            iam_user.main()

        module.exit_json.assert_called_once_with(changed=True, user=USER)

    def test_result_without_a_diff_key_exits_unchanged(self, patch_main):
        module = patch_main["module"]
        module.params["state"] = "absent"
        patch_main["destroy_user"].return_value = {"changed": False}

        with pytest.raises(SystemExit):
            iam_user.main()

        module.exit_json.assert_called_once_with(changed=False)

    def test_state_absent_routes_to_destroy_user(self, patch_main):
        module = patch_main["module"]
        module.params["state"] = "absent"
        patch_main["destroy_user"].return_value = {"changed": True, "diff": {"before": {}, "after": {}}}

        with pytest.raises(SystemExit):
            iam_user.main()

        patch_main["destroy_user"].assert_called_once()
        patch_main["create_or_update_user"].assert_not_called()

    def test_iam_errors_are_reported_through_fail_json_aws_error(self, patch_main):
        module = patch_main["module"]
        error = iam_user.AnsibleIAMError(message="boom")
        patch_main["create_or_update_user"].side_effect = error

        with pytest.raises(SystemExit):
            iam_user.main()

        module.fail_json_aws_error.assert_called_once_with(error)
        module.exit_json.assert_not_called()
