#!/usr/bin/python
# -*- coding: utf-8 -*-

# Copyright: Ansible Project
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)


DOCUMENTATION = r"""
---
module: route53resolver_firewall_rule_group
version_added: 12.3.0
short_description: Create, update, and delete Route 53 Resolver DNS Firewall rule groups
description:
  - Create, update, and delete Route 53 Resolver DNS Firewall rule groups.
  - A rule group is the container object that firewall rules attach to, and that gets
    associated with VPCs to apply DNS Firewall protections.
author:
  - Gomathi Selvi Srinivasan (@GomathiselviS)
options:
  state:
    description:
      - Whether the rule group should be present or absent.
    type: str
    choices: ['present', 'absent']
    default: present
  name:
    description:
      - The name of the DNS Firewall rule group.
      - Used to look up an existing rule group when O(lookup=name).
      - Required when O(lookup=name) or when creating a new rule group.
    type: str
  rule_group_id:
    description:
      - The ID of the DNS Firewall rule group.
      - Used to look up an existing rule group when O(lookup=id).
      - Required when O(lookup=id).
    type: str
  lookup:
    description:
      - Look up an existing rule group by O(name) or by O(rule_group_id).
      - Rule group names are not guaranteed to be unique. If O(lookup=name) matches more than
        one rule group, the module fails; use O(lookup=id) to unambiguously target one rule group.
      - A new rule group can only be created when O(lookup=name), since the ID is assigned by AWS.
    type: str
    choices: ['name', 'id']
    default: name
  creator_request_id:
    description:
      - A unique string that identifies the create request and allows failed requests to be retried
        without the risk of running the create operation twice.
      - If not provided, a random value is generated.
      - Only used when creating a new rule group, it is ignored for existing rule groups.
    type: str

extends_documentation_fragment:
  - amazon.aws.common.modules
  - amazon.aws.region.modules
  - amazon.aws.boto3
  - amazon.aws.tags
"""

EXAMPLES = r"""
- name: Create a DNS Firewall rule group
  amazon.aws.route53resolver_firewall_rule_group:
    name: my-rule-group
    state: present
    tags:
      environment: dev

- name: Update tags on a DNS Firewall rule group
  amazon.aws.route53resolver_firewall_rule_group:
    name: my-rule-group
    state: present
    tags:
      environment: prod
    purge_tags: true

- name: Delete a DNS Firewall rule group
  amazon.aws.route53resolver_firewall_rule_group:
    name: my-rule-group
    state: absent

- name: Update tags on a DNS Firewall rule group looked up by ID
  amazon.aws.route53resolver_firewall_rule_group:
    lookup: id
    rule_group_id: rslvr-frg-0123456789abcdef0
    state: present
    tags:
      environment: prod
"""

RETURN = r"""
rule_group:
    description: Information about the DNS Firewall rule group.
    returned: when O(state=present)
    type: complex
    contains:
        id:
            description: The ID of the rule group.
            returned: always
            type: str
            sample: rslvr-frg-0123456789abcdef0
        arn:
            description: The ARN of the rule group.
            returned: always
            type: str
            sample: arn:aws:route53resolver:us-east-1:123456789012:firewall-rule-group/rslvr-frg-0123456789abcdef0
        name:
            description: The name of the rule group.
            returned: always
            type: str
            sample: my-rule-group
        rule_count:
            description: The number of rules in the rule group.
            returned: always
            type: int
            sample: 0
        status:
            description: The status of the rule group.
            returned: always
            type: str
            sample: COMPLETE
        status_message:
            description: Additional information about the status of the rule group.
            returned: always
            type: str
        owner_id:
            description: The AWS account ID that created the rule group.
            returned: always
            type: str
            sample: "123456789012"
        creator_request_id:
            description: The unique string used to identify the create request.
            returned: always
            type: str
        share_status:
            description: Whether the rule group is shared with other AWS accounts, or was shared with the current account.
            returned: always
            type: str
            sample: NOT_SHARED
        creation_time:
            description: The date and time, in Unix time format and Coordinated Universal Time (UTC), when the rule group was created.
            returned: always
            type: str
        modification_time:
            description: The date and time, in Unix time format and Coordinated Universal Time (UTC), when the rule group was last modified.
            returned: always
            type: str
        tags:
            description: The tags associated with the rule group.
            returned: always
            type: dict
            sample: {"environment": "dev"}
"""

import uuid

from ansible.module_utils.common.dict_transformations import camel_dict_to_snake_dict

from ansible_collections.amazon.aws.plugins.module_utils.exceptions import is_ansible_aws_error_code
from ansible_collections.amazon.aws.plugins.module_utils.modules import AnsibleAWSModule
from ansible_collections.amazon.aws.plugins.module_utils.route53resolver import AnsibleRoute53ResolverError
from ansible_collections.amazon.aws.plugins.module_utils.route53resolver import create_firewall_rule_group
from ansible_collections.amazon.aws.plugins.module_utils.route53resolver import delete_firewall_rule_group
from ansible_collections.amazon.aws.plugins.module_utils.route53resolver import find_firewall_rule_groups_by_name
from ansible_collections.amazon.aws.plugins.module_utils.route53resolver import get_firewall_rule_group
from ansible_collections.amazon.aws.plugins.module_utils.route53resolver import get_firewall_rule_group_tags
from ansible_collections.amazon.aws.plugins.module_utils.route53resolver import tag_firewall_resource
from ansible_collections.amazon.aws.plugins.module_utils.route53resolver import untag_firewall_resource
from ansible_collections.amazon.aws.plugins.module_utils.tagging import compare_aws_tags


def find_rule_group(client, lookup, name, rule_group_id):
    if lookup == "id":
        return get_firewall_rule_group(client, rule_group_id)

    matches = find_firewall_rule_groups_by_name(client, name)
    if len(matches) > 1:
        raise AnsibleRoute53ResolverError(
            message=(
                f"Found {len(matches)} DNS Firewall rule groups named '{name}'. "
                "Rule group names are not guaranteed to be unique, rename the rule groups or use "
                "lookup=id with rule_group_id so that this module can unambiguously identify the one to manage."
            )
        )
    if not matches:
        return None
    # list_firewall_rule_groups() only returns FirewallRuleGroupMetadata (no RuleCount/Status/
    # CreationTime/...), so resolve the match to the full object via get_firewall_rule_group().
    return get_firewall_rule_group(client, matches[0]["Id"])


def get_rule_group_tags(module, client, resource_arn, ignore_access_denied=False):
    try:
        return get_firewall_rule_group_tags(client, resource_arn)
    except is_ansible_aws_error_code("AccessDeniedException"):
        if not ignore_access_denied:
            raise
        module.warn(f"Permission denied listing tags for resource {resource_arn}")
        return {}


def tag_rule_group(check_mode, client, resource_arn, current_tags, tags, purge_tags):
    """
    Reconciles tags on an existing rule group. Returns True if a change was made (or would be, in check mode).
    """
    tags_to_add, tags_to_remove = compare_aws_tags(current_tags, tags, purge_tags=purge_tags)
    if not tags_to_add and not tags_to_remove:
        return False

    if not check_mode:
        if tags_to_remove:
            untag_firewall_resource(client, resource_arn, tags_to_remove)
        if tags_to_add:
            tag_firewall_resource(client, resource_arn, tags_to_add)

    return True


def main():
    argument_spec = dict(
        state=dict(type="str", default="present", choices=["present", "absent"]),
        name=dict(type="str"),
        rule_group_id=dict(type="str"),
        lookup=dict(type="str", default="name", choices=["name", "id"]),
        creator_request_id=dict(type="str"),
        tags=dict(type="dict", aliases=["resource_tags"]),
        purge_tags=dict(type="bool", default=True),
    )

    module = AnsibleAWSModule(
        argument_spec=argument_spec,
        supports_check_mode=True,
        required_if=[
            ["lookup", "name", ["name"]],
            ["lookup", "id", ["rule_group_id"]],
        ],
    )

    state = module.params["state"]
    name = module.params["name"]
    lookup = module.params["lookup"]
    rule_group_id = module.params["rule_group_id"]
    tags = module.params["tags"]
    purge_tags = module.params["purge_tags"]

    client = module.client("route53resolver")

    try:
        existing = find_rule_group(client, lookup, name, rule_group_id)

        result = {"changed": False}

        if state == "absent":
            if existing:
                result["changed"] = True
                if not module.check_mode:
                    delete_firewall_rule_group(client, existing["Id"])
            module.exit_json(**result)

        # state == present
        if existing is None:
            if lookup == "id":
                raise AnsibleRoute53ResolverError(
                    message=f"No DNS Firewall rule group found with id '{rule_group_id}'. "
                    "Creating a new rule group requires lookup=name."
                )

            result["changed"] = True
            if module.check_mode:
                result["msg"] = "Rule group would be created, check mode does not return full rule group data."
                rule_group = {
                    "Name": name,
                    "CreatorRequestId": module.params["creator_request_id"] or "",
                    "RuleCount": 0,
                }
            else:
                rule_group = create_firewall_rule_group(
                    client, name, module.params["creator_request_id"] or str(uuid.uuid4()), tags
                )
            current_tags = tags or {}
        else:
            rule_group = existing
            current_tags = get_rule_group_tags(module, client, rule_group["Arn"], ignore_access_denied=tags is None)

            if tags is not None:
                if tag_rule_group(module.check_mode, client, rule_group["Arn"], current_tags, tags, purge_tags):
                    result["changed"] = True
                    updated_tags = {} if purge_tags else dict(current_tags)
                    updated_tags.update(tags)
                    current_tags = updated_tags

        rule_group_snake = camel_dict_to_snake_dict(rule_group)
        rule_group_snake["tags"] = current_tags
        result["rule_group"] = rule_group_snake

        module.exit_json(**result)
    except AnsibleRoute53ResolverError as e:
        module.fail_json_aws_error(e)


if __name__ == "__main__":
    main()
