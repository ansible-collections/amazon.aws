#!/usr/bin/python
# -*- coding: utf-8 -*-

# Copyright: Contributors to the Ansible project
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

DOCUMENTATION = r"""
---
module: iam_group
version_added: 1.0.0
version_added_collection: community.aws
short_description: Manage AWS IAM groups
description:
  - Manage AWS IAM groups.
author:
  - Nick Aslanidis (@naslanidis)
  - Maksym Postument (@infectsoldier)
options:
  name:
    description:
      - The name of the group.
      - >-
        Note: Group names are unique within an account.  Paths (O(path)) do B(not) affect
        the uniqueness requirements of O(name).  For example it is not permitted to have both
        C(/Path1/MyGroup) and C(/Path2/MyGroup) in the same account.
      - The alias O(group_name) was added in release 7.2.0.
    required: true
    aliases: ['group_name']
    type: str
  path:
    description:
      - The group path.
      - For more information about IAM paths, see the AWS IAM identifiers documentation
        U(https://docs.aws.amazon.com/IAM/latest/UserGuide/reference_identifiers.html).
    aliases: ['prefix', 'path_prefix']
    version_added: 7.1.0
    type: str
  managed_policies:
    description:
      - A list of managed policy ARNs or friendly names to attach to the role.
      - If known, it is recommended to use ARNs rather than friendly names to avoid additional
        lookups.
      - To embed an inline policy, use M(amazon.aws.iam_policy).
    required: false
    type: list
    elements: str
    default: []
    aliases: ['managed_policy']
  users:
    description:
      - A list of existing users to add as members of the group.
    required: false
    type: list
    elements: str
    default: []
  state:
    description:
      - Create or remove the IAM group.
    required: true
    choices: [ 'present', 'absent' ]
    type: str
  purge_policies:
    description:
      - When O(purge_policies=true) any managed policies not listed in O(managed_policies) will be detatched.
    required: false
    default: false
    type: bool
    aliases: ['purge_policy', 'purge_managed_policies']
  purge_users:
    description:
      - When O(purge_users=true) users which are not included in I(users) will be detached.
    required: false
    default: false
    type: bool
extends_documentation_fragment:
  - amazon.aws.common.modules
  - amazon.aws.region.modules
  - amazon.aws.boto3
"""

EXAMPLES = r"""
# Note: These examples do not set authentication details, see the AWS Guide for details.

- name: Create a group
  amazon.aws.iam_group:
    name: testgroup1
    state: present

- name: Create a group and attach a managed policy using its ARN
  amazon.aws.iam_group:
    name: testgroup1
    managed_policies:
      - arn:aws:iam::aws:policy/AmazonSNSFullAccess
    state: present

- name: Create a group with users as members and attach a managed policy using its ARN
  amazon.aws.iam_group:
    name: testgroup1
    managed_policies:
      - arn:aws:iam::aws:policy/AmazonSNSFullAccess
    users:
      - test_user1
      - test_user2
    state: present

- name: Remove all managed policies from an existing group with an empty list
  amazon.aws.iam_group:
    name: testgroup1
    state: present
    purge_policies: true

- name: Remove all group members from an existing group
  amazon.aws.iam_group:
    name: testgroup1
    managed_policies:
      - arn:aws:iam::aws:policy/AmazonSNSFullAccess
    purge_users: true
    state: present

- name: Delete the group
  amazon.aws.iam_group:
    name: testgroup1
    state: absent
"""

RETURN = r"""
iam_group:
    description: Dictionary containing all the group information including group membership.
    returned: success
    type: complex
    contains:
        group:
            description: Dictionary containing all the group information.
            returned: success
            type: complex
            contains:
                arn:
                    description: The Amazon Resource Name (ARN) specifying the group.
                    type: str
                    sample: "arn:aws:iam::1234567890:group/testgroup1"
                create_date:
                    description: The date and time, in ISO 8601 date-time format, when the group was created.
                    type: str
                    sample: "2017-02-08T04:36:28+00:00"
                group_id:
                    description: The stable and unique string identifying the group.
                    type: str
                    sample: AGPA12345EXAMPLE54321
                group_name:
                    description: The friendly name that identifies the group.
                    type: str
                    sample: testgroup1
                path:
                    description: The path to the group.
                    type: str
                    sample: /
        users:
            description: List containing all the group members.
            returned: success
            type: complex
            contains:
                arn:
                    description: The Amazon Resource Name (ARN) specifying the user.
                    type: str
                    sample: "arn:aws:iam::1234567890:user/test_user1"
                create_date:
                    description: The date and time, in ISO 8601 date-time format, when the user was created.
                    type: str
                    sample: "2017-02-08T04:36:28+00:00"
                user_id:
                    description: The stable and unique string identifying the user.
                    type: str
                    sample: AIDA12345EXAMPLE54321
                user_name:
                    description: The friendly name that identifies the user.
                    type: str
                    sample: testgroup1
                path:
                    description: The path to the user.
                    type: str
                    sample: /
        attached_policies:
            version_added: 7.1.0
            description:
                - List containing basic information about managed policies attached to the group.
            returned: success
            type: complex
            contains:
                policy_arn:
                    description: The Amazon Resource Name (ARN) specifying the managed policy.
                    type: str
                    sample: "arn:aws:iam::123456789012:policy/test_policy"
                policy_name:
                    description: The friendly name that identifies the policy.
                    type: str
                    sample: test_policy
"""

from typing import Any
from typing import Optional

from ansible_collections.amazon.aws.plugins.module_utils.iam import AnsibleIAMError
from ansible_collections.amazon.aws.plugins.module_utils.iam import IAMErrorHandler
from ansible_collections.amazon.aws.plugins.module_utils.iam import convert_managed_policy_names_to_arns
from ansible_collections.amazon.aws.plugins.module_utils.iam import get_iam_group
from ansible_collections.amazon.aws.plugins.module_utils.iam import normalize_iam_group
from ansible_collections.amazon.aws.plugins.module_utils.iam import validate_iam_identifiers
from ansible_collections.amazon.aws.plugins.module_utils.modules import AnsibleAWSModule
from ansible_collections.amazon.aws.plugins.module_utils.retries import AWSRetry
from ansible_collections.amazon.aws.plugins.module_utils.transformation import boto3_resource_to_ansible_dict


@IAMErrorHandler.common_error_handler("update group path")
def ensure_path(connection, module, group_info, path):
    if path is None:
        return False

    if group_info["Group"].get("Path") == path:
        return False

    if module.check_mode:
        return True

    connection.update_group(
        aws_retry=True,
        GroupName=group_info["Group"]["GroupName"],
        NewPath=path,
    )
    return True


def detach_policies(connection, group_name, policies):
    for policy_arn in policies:
        IAMErrorHandler.deletion_error_handler(f"detach policy {policy_arn} from group")(
            connection.detach_group_policy
        )(aws_retry=True, GroupName=group_name, PolicyArn=policy_arn)


def attach_policies(connection, group_name, policies):
    for policy_arn in policies:
        IAMErrorHandler.common_error_handler(f"attach policy {policy_arn} to group")(connection.attach_group_policy)(
            aws_retry=True, GroupName=group_name, PolicyArn=policy_arn
        )


def ensure_managed_policies(connection, module, group_info, managed_policies, purge_policies):
    if managed_policies is None:
        return False

    if managed_policies:
        managed_policies = convert_managed_policy_names_to_arns(connection, managed_policies)

    group_name = group_info["Group"]["GroupName"]

    current_attached_policies_desc = get_attached_policy_list(connection, group_name)
    current_attached_policies = [policy["PolicyArn"] for policy in current_attached_policies_desc]

    policies_to_add = list(set(managed_policies) - set(current_attached_policies))
    policies_to_remove = []
    if purge_policies:
        policies_to_remove = list(set(current_attached_policies) - set(managed_policies))

    if not policies_to_add and not policies_to_remove:
        return False

    if module.check_mode:
        return True

    detach_policies(connection, group_name, policies_to_remove)
    attach_policies(connection, group_name, policies_to_add)

    return True


def add_group_members(connection, group_name, members):
    for user in members:
        IAMErrorHandler.common_error_handler(f"add user {user} to group")(connection.add_user_to_group)(
            aws_retry=True, GroupName=group_name, UserName=user
        )


def remove_group_members(connection, group_name, members):
    for user in members:
        IAMErrorHandler.deletion_error_handler(f"remove user {user} from group")(connection.remove_user_from_group)(
            aws_retry=True, GroupName=group_name, UserName=user
        )


def ensure_group_members(connection, module, group_info, users, purge_users):
    if users is None:
        return False

    group_name = group_info["Group"]["GroupName"]
    current_group_members = [member["UserName"] for member in group_info["Users"]]

    members_to_add = list(set(users) - set(current_group_members))
    members_to_remove = []
    if purge_users:
        members_to_remove = list(set(current_group_members) - set(users))

    if not members_to_add and not members_to_remove:
        return False

    if module.check_mode:
        return True

    add_group_members(connection, group_name, members_to_add)
    remove_group_members(connection, group_name, members_to_remove)

    return True


def normalize_diff(buffer: dict) -> dict:
    """Sort diff elements and snake_case dictionary values."""

    def _normalize_state(state: dict) -> dict:
        return {
            "users": sorted(state.get("users", [])),
            "policies": [
                # Attached managed policies don't carry Tags, and normalize_iam_group()
                # omits the key for the same reason, so keep the diff consistent with it.
                boto3_resource_to_ansible_dict(policy, force_tags=False)
                for policy in sorted(
                    state.get("policies", []),
                    key=lambda p: p.get("PolicyName") or "",
                )
            ],
        }

    return {
        "before": _normalize_state(buffer.get("before") or {}),
        "after": _normalize_state(buffer.get("after") or {}),
    }


@IAMErrorHandler.common_error_handler("create group")
def create_group(connection, params: dict) -> dict:
    group = connection.create_group(aws_retry=True, **params)
    if "Users" not in group:
        group["Users"] = []

    return group


def create_or_update_group(connection: Any, module: AnsibleAWSModule, group_info: Optional[dict]) -> dict:
    group_name = module.params["name"]
    path = module.params["path"]
    changed = False
    diff = {"before": {}, "after": {}}

    if not group_info:
        # Create new group
        params = {"GroupName": group_name}
        if path is not None:
            params["Path"] = path
        if module.check_mode:
            result = {"create_params": params, "changed": True}
            if module._diff:
                # Build predicted after-state for --check --diff
                after_users = sorted(module.params.get("users") or [])
                managed_policies = module.params.get("managed_policies") or []
                after_policies = [
                    {"PolicyArn": arn, "PolicyName": arn.rsplit("/", 1)[-1]}
                    for arn in convert_managed_policy_names_to_arns(connection, managed_policies)
                ]
                result["diff"] = {
                    "before": {},
                    "after": {"users": after_users, "policies": after_policies},
                }
            return result
        group_info = create_group(connection, params)
        changed = True
    elif module._diff:
        diff["before"]["policies"] = get_attached_policy_list(connection, group_name)
        diff["before"]["users"] = [user["UserName"] for user in group_info.get("Users", [])]

    # Update the path if necessary
    changed |= ensure_path(
        connection,
        module,
        group_info,
        path,
    )

    # Manage managed policies
    changed |= ensure_managed_policies(
        connection,
        module,
        group_info,
        module.params["managed_policies"],
        module.params["purge_policies"],
    )

    # Manage group memberships
    changed |= ensure_group_members(
        connection,
        module,
        group_info,
        module.params["users"],
        module.params["purge_users"],
    )

    if module.check_mode:
        if module._diff:
            # Compute predicted diff in check mode without mutating AWS
            target_users = set(module.params["users"] or [])
            before_users = set(diff["before"].get("users", []))
            after_users = target_users if module.params["purge_users"] else (before_users | target_users)

            target_arns = set(convert_managed_policy_names_to_arns(connection, module.params["managed_policies"] or []))
            before_policies = {p["PolicyArn"]: p for p in diff["before"].get("policies", [])}
            if module.params["purge_policies"]:
                kept_arns = target_arns
            else:
                kept_arns = set(before_policies.keys()) | target_arns

            after_policies = [
                before_policies.get(arn, {"PolicyArn": arn, "PolicyName": arn.rsplit("/", 1)[-1]}) for arn in kept_arns
            ]
            diff["after"] = {"users": list(after_users), "policies": after_policies}

        return {"changed": changed, "diff": diff}

    # Refresh group state from AWS after updates
    group_info = get_iam_group(connection, module.params["name"])
    policies = get_attached_policy_list(connection, module.params["name"])
    group_info["AttachedPolicies"] = policies

    if module._diff:
        diff["after"]["policies"] = policies
        diff["after"]["users"] = [user["UserName"] for user in group_info.get("Users", [])]

    return {"changed": changed, "diff": diff, "iam_group": normalize_iam_group(group_info)}


@IAMErrorHandler.deletion_error_handler("delete group")
def destroy_group(connection: Any, module: AnsibleAWSModule, group: Optional[dict]) -> dict:
    if not group:
        return {"changed": False}

    group_name = module.params.get("name")
    current_policies_desc = get_attached_policy_list(connection, group_name)
    current_group_members = [user["UserName"] for user in group.get("Users", [])]

    diff = {"before": {}, "after": {}}
    diff["before"] = {
        "users": current_group_members,
        "policies": current_policies_desc,
    }

    if not module.check_mode:
        # Remove any attached policies otherwise deletion fails
        current_policies = [policy["PolicyArn"] for policy in current_policies_desc]
        detach_policies(connection, group_name, current_policies)

        # Remove any users in the group otherwise deletion fails
        remove_group_members(connection, group_name, current_group_members)
        connection.delete_group(aws_retry=True, GroupName=group_name)

    return {"changed": True, "diff": diff}


@IAMErrorHandler.list_error_handler("list policies attached to group")
@AWSRetry.jittered_backoff()
def get_attached_policy_list(connection, name):
    paginator = connection.get_paginator("list_attached_group_policies")
    return paginator.paginate(GroupName=name).build_full_result()["AttachedPolicies"]


def main():
    argument_spec = dict(
        name=dict(aliases=["group_name"], required=True),
        path=dict(aliases=["prefix", "path_prefix"]),
        managed_policies=dict(default=[], type="list", aliases=["managed_policy"], elements="str"),
        users=dict(default=[], type="list", elements="str"),
        state=dict(choices=["present", "absent"], required=True),
        purge_users=dict(default=False, type="bool"),
        purge_policies=dict(default=False, type="bool", aliases=["purge_policy", "purge_managed_policies"]),
    )

    module = AnsibleAWSModule(
        argument_spec=argument_spec,
        supports_check_mode=True,
    )

    identifier_problem = validate_iam_identifiers(
        "group", name=module.params.get("name"), path=module.params.get("path")
    )
    if identifier_problem:
        module.fail_json(msg=identifier_problem)

    connection = module.client("iam", retry_decorator=AWSRetry.jittered_backoff())

    state = module.params.get("state")

    try:
        group_name = module.params.get("name")
        existing = get_iam_group(connection, group_name)
        if state == "present":
            result = create_or_update_group(connection, module, existing)
        else:
            result = destroy_group(connection, module, existing)
        diff = result.pop("diff", None)
        if diff and module._diff:
            result["diff"] = normalize_diff(diff)
        module.exit_json(**result)
    except AnsibleIAMError as e:
        module.fail_json_aws_error(e)


if __name__ == "__main__":
    main()
