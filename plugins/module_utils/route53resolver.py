# -*- coding: utf-8 -*-

# This file is part of Ansible
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

try:
    import botocore
except ImportError:
    pass  # Handled by HAS_BOTO3

from ansible_collections.amazon.aws.plugins.module_utils.botocore import is_boto3_error_code
from ansible_collections.amazon.aws.plugins.module_utils.tagging import boto3_tag_list_to_ansible_dict


def list_firewall_rule_groups(connection, module):
    """
    Returns every Route 53 Resolver DNS Firewall rule group visible to the account.

    connection : boto3 route53resolver client
    module : AnsibleAWSModule object
    """
    try:
        paginator = connection.get_paginator("list_firewall_rule_groups")
        return paginator.paginate().build_full_result()["FirewallRuleGroups"]
    except (botocore.exceptions.BotoCoreError, botocore.exceptions.ClientError) as e:
        module.fail_json_aws(e, msg="Failed to list Route 53 Resolver DNS Firewall rule groups")


def get_firewall_rule_group(connection, module, firewall_rule_group_id):
    """
    Describes a single Route 53 Resolver DNS Firewall rule group, returning None if it does not exist.

    connection : boto3 route53resolver client
    module : AnsibleAWSModule object
    firewall_rule_group_id : The Id of the rule group to describe
    """
    try:
        return connection.get_firewall_rule_group(FirewallRuleGroupId=firewall_rule_group_id)["FirewallRuleGroup"]
    except is_boto3_error_code("ResourceNotFoundException"):
        return None
    except (
        botocore.exceptions.BotoCoreError,
        botocore.exceptions.ClientError,
    ) as e:  # pylint: disable=duplicate-except
        module.fail_json_aws(e, msg=f"Failed to describe DNS Firewall rule group {firewall_rule_group_id}")


def find_firewall_rule_groups_by_name(connection, module, name):
    """
    Returns the list of rule groups owned by this account whose Name matches exactly.

    connection : boto3 route53resolver client
    module : AnsibleAWSModule object
    name : Name of the rule group to search for
    """
    rule_groups = list_firewall_rule_groups(connection, module)
    return [group for group in rule_groups if group.get("Name") == name]


def get_firewall_rule_group_tags(connection, module, resource_arn, ignore_access_denied=False):
    """
    Returns a dict of tags associated with the given Route 53 Resolver resource.

    connection : boto3 route53resolver client
    module : AnsibleAWSModule object
    resource_arn : The ARN of the rule group to fetch tags for
    ignore_access_denied : If True, return an empty dict instead of failing when the caller
                           is not authorized to list tags for the resource. Used by read-only
                           callers that should return partial results rather than fail outright.
    """
    try:
        paginator = connection.get_paginator("list_tags_for_resource")
        tags = paginator.paginate(ResourceArn=resource_arn).build_full_result()["Tags"]
    except (botocore.exceptions.BotoCoreError, botocore.exceptions.ClientError) as e:
        if ignore_access_denied and is_boto3_error_code("AccessDeniedException", e) is botocore.exceptions.ClientError:
            module.warn(f"Permission denied listing tags for resource {resource_arn}")
            return {}
        module.fail_json_aws(e, msg=f"Failed to list tags for the resource {resource_arn}")

    return boto3_tag_list_to_ansible_dict(tags)
