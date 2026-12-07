#!/usr/bin/python
# -*- coding: utf-8 -*-

# Copyright: Contributors to the Ansible project
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

DOCUMENTATION = r"""
---
module: iam_service_linked_role
version_added: 12.3.0
short_description: Manage an IAM role linked to a specific AWS service
description:
  - Create or delete an IAM role that is linked to a specific AWS service.
  - Use M(amazon.aws.iam_role) to manage standard IAM roles.
author:
  - "Aubin Bikouo (@abikouo)"
options:
  service_name:
    description:
      - The service principal for the AWS service to which this role is attached.
      - Uses a string similar to a URL without V(http://) in front, for example V(elasticbeanstalk.amazonaws.com).
      - Required when O(state=present).
    type: str
    aliases: ["aws_service_name"]
  description:
    description:
      - The description of the service-linked role to create.
    type: str
  custom_suffix:
    description:
      - A string combined with the service-provided prefix to form the complete role name.
      - Some services do not support the O(custom_suffix) parameter. If you provide an optional suffix and the operation fails,
        retry the operation without the suffix.
      - Ignored when O(state=absent).
    type: str
  role_name:
    description:
      - The name of the service-linked role to delete.
      - Required when O(state=absent).
    type: str
  state:
    description:
      - Create or remove the IAM service-linked role.
    default: present
    choices: [present, absent]
    type: str
  wait_timeout:
    description:
      - How long (in seconds) to wait for creation or deletion to complete.
    default: 120
    type: int
  wait:
    description:
      - When O(wait=true), the module waits up to O(wait_timeout) seconds for the IAM role operation to complete before returning.
    default: true
    type: bool
extends_documentation_fragment:
  - amazon.aws.common.modules
  - amazon.aws.region.modules
  - amazon.aws.tags
  - amazon.aws.boto3
"""

EXAMPLES = r"""
# Note: These examples do not set authentication details, see the AWS Guide for details.

- name: Create a service-linked role without custom suffix
  amazon.aws.iam_service_linked_role:
    service_name: elasticache.amazonaws.com

- name: Create a service-linked role with custom suffix
  amazon.aws.iam_service_linked_role:
    service_name: elasticache.amazonaws.com
    custom_suffix: prod

- name: Delete a service-linked role
  amazon.aws.iam_service_linked_role:
    role_name: AWSServiceRoleForElastiCache_prod
    state: absent
"""

RETURN = r"""
iam_service_linked_role:
  description: Dictionary containing the IAM service-linked role data.
  returned: success
  type: dict
  contains:
    path:
      description: The path to the role.
      type: str
      returned: always
      sample: /aws-service-role/elasticache.amazonaws.com/
    role_name:
      description: The friendly name that identifies the role.
      type: str
      returned: always
      sample: AWSServiceRoleForElastiCache
    role_id:
      description: The stable and unique string identifying the role.
      type: str
      returned: always
      sample: ABCDEFF4EZ4ABCDEFV4ZC
    arn:
      description: The Amazon Resource Name (ARN) specifying the role.
      type: str
      returned: always
      sample: "arn:aws:iam::123456789012:role/aws-service-role/elasticache.amazonaws.com/AWSServiceRoleForElastiCache"
    create_date:
      description: The date and time, in ISO 8601 date-time format, when the role was created.
      type: str
      returned: always
      sample: "2026-08-14T04:36:28+00:00"
    assume_role_policy_document:
      description: The policy that grants an entity permission to assume the role.
      type: dict
      returned: always
      sample: {
        "Statement": [
          {
            "Action": "sts:AssumeRole",
            "Effect": "Allow",
            "Principal": {
              "Service": "elasticache.amazonaws.com"
            }
          }
        ],
        "Version": "2012-10-17"
      }
    description:
      description: A description of the role.
      type: str
      returned: always
      sample: "Service-linked role for ElastiCache"
    max_session_duration:
      description: The maximum duration (in seconds) of a session when assuming the role.
      type: int
      returned: always
      sample: 3600
    role_last_used:
      description: Contains information about the last time that an IAM role was used.
      type: dict
      returned: always
      sample: {
        "last_used_date": "2026-11-22T21:54:29+00:00",
        "region": "us-east-2"
      }
      contains:
        last_used_date:
          description: The date and time, in ISO 8601 date-time format, that the role was last used.
          type: str
          returned: always
        region:
          description: The name of the AWS Region in which the role was last used.
          type: str
          returned: always
    permissions_boundary:
      description: The ARN of the policy used to set the permissions boundary for the role.
      type: dict
      returned: always
      contains:
        permissions_boundary_type:
          description:
            - The permissions boundary usage type that indicates what type of IAM resource
              is used as the permissions boundary for an entity.
          type: str
          returned: always
        permissions_boundary_arn:
          description: The ARN of the policy used to set the permissions boundary for the user or role.
          type: str
          returned: always
    tags:
      description: Tags attached to the role.
      type: dict
      returned: always
      sample: {"Env": "Prod"}
"""

import time
from typing import Any

from ansible_collections.amazon.aws.plugins.module_utils.iam import AnsibleIAMError
from ansible_collections.amazon.aws.plugins.module_utils.iam import create_service_linked_role
from ansible_collections.amazon.aws.plugins.module_utils.iam import delete_service_linked_role
from ansible_collections.amazon.aws.plugins.module_utils.iam import get_iam_role
from ansible_collections.amazon.aws.plugins.module_utils.iam import get_service_linked_role_deletion_status
from ansible_collections.amazon.aws.plugins.module_utils.iam import normalize_iam_role
from ansible_collections.amazon.aws.plugins.module_utils.iam import update_role_tags
from ansible_collections.amazon.aws.plugins.module_utils.iam import wait_iam_exists
from ansible_collections.amazon.aws.plugins.module_utils.modules import AnsibleAWSModule
from ansible_collections.amazon.aws.plugins.module_utils.retries import AWSRetry


def create_or_update_role(module: AnsibleAWSModule, client: Any) -> None:
    if module.check_mode:
        module.exit_json(
            changed=True,
            iam_service_linked_role={},
            msg="Would have created service-linked role if not in check mode.",
        )

    service_name = module.params.get("service_name")
    description = module.params.get("description")
    custom_suffix = module.params.get("custom_suffix")
    changed = False

    try:
        role = create_service_linked_role(
            client, service_name, description=description, custom_suffix=custom_suffix
        )
        changed = True
        role_name = role["RoleName"]
    except AnsibleIAMError as e:
        if "has been taken in this account" not in str(e):
            raise
        # Extract role name from existing service-linked role if creation reported it already exists
        prefix = f"AWSServiceRoleFor{service_name.split('.')[0]}"
        role_name = f"{prefix}_{custom_suffix}" if custom_suffix else prefix

    wait = module.params.get("wait")
    wait_timeout = module.params.get("wait_timeout")
    wait_iam_exists(client, module.check_mode, role_name, wait, wait_timeout)

    role = get_iam_role(client, role_name)
    current_tags = role.get("Tags", {})
    purge_tags = module.params.get("purge_tags")
    tags = module.params.get("tags")
    changed |= update_role_tags(
        client, module.check_mode, role_name, tags, purge_tags, current_tags
    )

    role = get_iam_role(client, role_name)
    camel_role = normalize_iam_role(role)

    module.exit_json(changed=changed, iam_service_linked_role=camel_role)


def delete_role(module: AnsibleAWSModule, client: Any) -> None:
    """Delete IAM service-linked role."""
    role_name = module.params.get("role_name")

    existing_role = get_iam_role(client, role_name)
    if not existing_role:
        module.exit_json(
            changed=False,
            msg=f"Service-linked role {role_name} does not exist.",
        )

    if module.check_mode:
        module.exit_json(
            changed=True,
            msg=f"Would have deleted the service-linked role {role_name}.",
        )

    deletion_task_id = delete_service_linked_role(client, role_name)
    deletion_status = get_service_linked_role_deletion_status(client, deletion_task_id)
    if not deletion_status:
        module.exit_json(changed=True)

    status = deletion_status.get("Status")
    if status == "SUCCEEDED":
        module.exit_json(changed=True)

    if status == "FAILED":
        reason = deletion_status.get("Reason", {}).get("Reason", "Unknown reason")
        module.fail_json(msg=f"Role deletion failed: {reason}")

    if status in ("IN_PROGRESS", "NOT_STARTED"):
        wait = module.params.get("wait")
        if not wait:
            module.exit_json(
                changed=True,
                msg=f"Role deletion triggered (task ID: {deletion_task_id}), not waiting for completion.",
            )

        wait_timeout = module.params.get("wait_timeout")
        time_end = time.time() + wait_timeout
        while time.time() < time_end:
            deletion_status = get_service_linked_role_deletion_status(
                client, deletion_task_id
            )
            status = deletion_status.get("Status")
            if status == "SUCCEEDED":
                module.exit_json(changed=True)
            if status == "FAILED":
                reason = deletion_status.get("Reason", {}).get(
                    "Reason", "Unknown reason"
                )
                module.fail_json(msg=f"Role deletion failed: {reason}")
            time.sleep(1.0)

        reason = deletion_status.get("Reason", {}).get("Reason", "")
        module.fail_json(
            msg=f"Timed out after {wait_timeout}s waiting for role deletion to complete. "
            f"Current status: {status}. {reason}".strip()
        )

    reason = deletion_status.get("Reason", {}).get("Reason", "")
    module.fail_json(msg=f"Unexpected deletion status '{status}': {reason}")


def main():
    argument_spec = dict(
        service_name=dict(type="str", aliases=["aws_service_name"]),
        role_name=dict(type="str"),
        custom_suffix=dict(type="str"),
        state=dict(type="str", choices=["present", "absent"], default="present"),
        description=dict(type="str"),
        tags=dict(type="dict", aliases=["resource_tags"]),
        purge_tags=dict(type="bool", default=True),
        wait=dict(type="bool", default=True),
        wait_timeout=dict(default=120, type="int"),
    )

    module = AnsibleAWSModule(
        argument_spec=argument_spec,
        required_if=[
            ("state", "present", ["service_name"]),
            ("state", "absent", ["role_name"]),
        ],
        supports_check_mode=True,
    )

    client = module.client("iam", retry_decorator=AWSRetry.jittered_backoff())
    state = module.params.get("state")

    try:
        if state == "present":
            create_or_update_role(module, client)
        elif state == "absent":
            delete_role(module, client)
    except AnsibleIAMError as e:
        module.fail_json_aws_error(e)


if __name__ == "__main__":
    main()
