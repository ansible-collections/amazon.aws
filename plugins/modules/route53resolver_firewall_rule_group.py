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
      - Used to look up an existing rule group when O(state=present) or O(state=absent).
    type: str
    required: true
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

from ansible_collections.amazon.aws.plugins.module_utils.modules import AnsibleAWSModule
from ansible_collections.amazon.aws.plugins.module_utils.route53resolver import find_firewall_rule_groups_by_name
from ansible_collections.amazon.aws.plugins.module_utils.route53resolver import get_firewall_rule_group_tags
from ansible_collections.amazon.aws.plugins.module_utils.tagging import ansible_dict_to_boto3_tag_list
from ansible_collections.amazon.aws.plugins.module_utils.tagging import compare_aws_tags

try:
    from botocore.exceptions import BotoCoreError
    from botocore.exceptions import ClientError
except ImportError:
    pass  # Handled by AnsibleAWSModule


def find_rule_group(module, client, name):
    matches = find_firewall_rule_groups_by_name(client, module, name)
    if len(matches) > 1:
        module.fail_json(
            msg=(
                f"Found {len(matches)} DNS Firewall rule groups named '{name}'. "
                "Rule group names are not guaranteed to be unique, rename the rule groups so that "
                "this module can unambiguously identify the one to manage."
            )
        )
    return matches[0] if matches else None


def create_rule_group(module, client, name, creator_request_id, tags):
    params = {
        "Name": name,
        "CreatorRequestId": creator_request_id or str(uuid.uuid4()),
    }
    if tags:
        params["Tags"] = ansible_dict_to_boto3_tag_list(tags)

    try:
        return client.create_firewall_rule_group(**params)["FirewallRuleGroup"]
    except (BotoCoreError, ClientError) as e:
        module.fail_json_aws(e, msg="Failed to create DNS Firewall rule group")


def delete_rule_group(module, client, rule_group_id):
    try:
        client.delete_firewall_rule_group(FirewallRuleGroupId=rule_group_id)
    except (BotoCoreError, ClientError) as e:
        module.fail_json_aws(e, msg="Failed to delete DNS Firewall rule group")


def tag_rule_group(module, client, resource_arn, current_tags, tags, purge_tags):
    """
    Reconciles tags on an existing rule group. Returns True if a change was made (or would be, in check mode).
    """
    tags_to_add, tags_to_remove = compare_aws_tags(current_tags, tags, purge_tags=purge_tags)
    if not tags_to_add and not tags_to_remove:
        return False

    if not module.check_mode:
        if tags_to_remove:
            try:
                client.untag_resource(ResourceArn=resource_arn, TagKeys=tags_to_remove)
            except (BotoCoreError, ClientError) as e:
                module.fail_json_aws(e, msg="Failed to remove tags from DNS Firewall rule group")
        if tags_to_add:
            try:
                client.tag_resource(ResourceArn=resource_arn, Tags=ansible_dict_to_boto3_tag_list(tags_to_add))
            except (BotoCoreError, ClientError) as e:
                module.fail_json_aws(e, msg="Failed to add tags to DNS Firewall rule group")

    return True


def main():
    argument_spec = dict(
        state=dict(type="str", default="present", choices=["present", "absent"]),
        name=dict(type="str", required=True),
        creator_request_id=dict(type="str"),
        tags=dict(type="dict", aliases=["resource_tags"]),
        purge_tags=dict(type="bool", default=True),
    )

    module = AnsibleAWSModule(argument_spec=argument_spec, supports_check_mode=True)

    state = module.params["state"]
    name = module.params["name"]
    tags = module.params["tags"]
    purge_tags = module.params["purge_tags"]

    client = module.client("route53resolver")

    existing = find_rule_group(module, client, name)

    result = dict(changed=False)

    if state == "absent":
        if existing:
            result["changed"] = True
            if not module.check_mode:
                delete_rule_group(module, client, existing["Id"])
        module.exit_json(**result)

    # state == present
    if existing is None:
        result["changed"] = True
        if module.check_mode:
            rule_group = {
                "Id": "",
                "Arn": "",
                "Name": name,
                "RuleCount": 0,
                "Status": "",
                "StatusMessage": "",
                "OwnerId": "",
                "CreatorRequestId": module.params["creator_request_id"] or "",
                "ShareStatus": "",
                "CreationTime": "",
                "ModificationTime": "",
            }
            current_tags = tags or {}
        else:
            rule_group = create_rule_group(module, client, name, module.params["creator_request_id"], tags)
            current_tags = tags or {}
    else:
        rule_group = existing
        current_tags = get_firewall_rule_group_tags(client, module, rule_group["Arn"])

        if tags is not None:
            if tag_rule_group(module, client, rule_group["Arn"], current_tags, tags, purge_tags):
                result["changed"] = True
                updated_tags = {} if purge_tags else dict(current_tags)
                updated_tags.update(tags)
                current_tags = updated_tags

    rule_group_snake = camel_dict_to_snake_dict(rule_group)
    rule_group_snake["tags"] = current_tags
    result["rule_group"] = rule_group_snake

    module.exit_json(**result)


if __name__ == "__main__":
    main()
