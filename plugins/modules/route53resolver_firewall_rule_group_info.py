#!/usr/bin/python
# -*- coding: utf-8 -*-

# Copyright: Ansible Project
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)


DOCUMENTATION = r"""
---
module: route53resolver_firewall_rule_group_info
version_added: 12.3.0
short_description: Retrieve information about Route 53 Resolver DNS Firewall rule groups
description:
  - Lists and describes Route 53 Resolver DNS Firewall rule groups.
author:
  - Gomathi Selvi Srinivasan (@GomathiselviS)
options:
  rule_group_id:
    description:
      - The ID of a specific DNS Firewall rule group to describe.
      - Mutually exclusive with O(name).
    type: str
  name:
    description:
      - Filters the returned rule groups to those with a matching name.
      - Mutually exclusive with O(rule_group_id).
    type: str
  tags:
    description:
      - Filters the returned rule groups to those tagged with all of the given key/value pairs.
    type: dict

extends_documentation_fragment:
  - amazon.aws.common.modules
  - amazon.aws.region.modules
  - amazon.aws.boto3
"""

EXAMPLES = r"""
# Note: These examples do not set authentication details, see the AWS Guide for details.

- name: Gather information about all DNS Firewall rule groups
  amazon.aws.route53resolver_firewall_rule_group_info:

- name: Gather information about a DNS Firewall rule group by name
  amazon.aws.route53resolver_firewall_rule_group_info:
    name: my-rule-group

- name: Gather information about a DNS Firewall rule group by ID
  amazon.aws.route53resolver_firewall_rule_group_info:
    rule_group_id: rslvr-frg-0123456789abcdef0

- name: Gather information about DNS Firewall rule groups matching a set of tags
  amazon.aws.route53resolver_firewall_rule_group_info:
    tags:
      environment: prod
"""

RETURN = r"""
rule_groups:
    description: List of DNS Firewall rule group objects.
    returned: always
    type: list
    elements: dict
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
            description:
              - The tags associated with the rule group.
              - Returned as an empty dict if the caller is not authorized to list tags for the resource.
            returned: always
            type: dict
            sample: {"environment": "dev"}
"""

from ansible.module_utils.common.dict_transformations import camel_dict_to_snake_dict

from ansible_collections.amazon.aws.plugins.module_utils.exceptions import is_ansible_aws_error_code
from ansible_collections.amazon.aws.plugins.module_utils.modules import AnsibleAWSModule
from ansible_collections.amazon.aws.plugins.module_utils.route53resolver import AnsibleRoute53ResolverError
from ansible_collections.amazon.aws.plugins.module_utils.route53resolver import get_firewall_rule_group
from ansible_collections.amazon.aws.plugins.module_utils.route53resolver import get_firewall_rule_group_tags
from ansible_collections.amazon.aws.plugins.module_utils.route53resolver import list_firewall_rule_groups


def get_rule_groups(client, rule_group_id, name):
    if rule_group_id:
        rule_group = get_firewall_rule_group(client, rule_group_id)
        return [rule_group] if rule_group else []

    rule_groups = list_firewall_rule_groups(client)
    if name:
        rule_groups = [group for group in rule_groups if group.get("Name") == name]

    # list_firewall_rule_groups() only returns FirewallRuleGroupMetadata (no RuleCount/Status/
    # CreationTime/...), so resolve each match to the full object via get_firewall_rule_group().
    return [
        full
        for group in rule_groups
        if group.get("Id")
        for full in [get_firewall_rule_group(client, group["Id"])]
        if full
    ]


def get_rule_group_tags(module, client, resource_arn):
    try:
        return get_firewall_rule_group_tags(client, resource_arn)
    except is_ansible_aws_error_code("AccessDeniedException"):
        module.warn(f"Permission denied listing tags for resource {resource_arn}")
        return {}


def main():
    argument_spec = dict(
        rule_group_id=dict(type="str"),
        name=dict(type="str"),
        tags=dict(type="dict"),
    )

    module = AnsibleAWSModule(
        argument_spec=argument_spec,
        supports_check_mode=True,
        mutually_exclusive=[["rule_group_id", "name"]],
    )

    client = module.client("route53resolver")
    tags_filter = module.params.get("tags")

    try:
        rule_groups = get_rule_groups(client, module.params.get("rule_group_id"), module.params.get("name"))

        result = []
        for rule_group in rule_groups:
            tags = get_rule_group_tags(module, client, rule_group["Arn"])
            if tags_filter and not all(tags.get(key) == value for key, value in tags_filter.items()):
                continue
            rule_group_snake = camel_dict_to_snake_dict(rule_group)
            rule_group_snake["tags"] = tags
            result.append(rule_group_snake)

        module.exit_json(changed=False, rule_groups=result)
    except AnsibleRoute53ResolverError as e:
        module.fail_json_aws_error(e)


if __name__ == "__main__":
    main()
