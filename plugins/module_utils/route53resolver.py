# -*- coding: utf-8 -*-

# This file is part of Ansible
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import annotations

import typing

if typing.TYPE_CHECKING:
    from ansible_collections.amazon.aws.plugins.module_utils.botocore import ClientType

from ansible_collections.amazon.aws.plugins.module_utils.botocore import is_boto3_error_code
from ansible_collections.amazon.aws.plugins.module_utils.errors import AWSErrorHandler
from ansible_collections.amazon.aws.plugins.module_utils.exceptions import AnsibleAWSError
from ansible_collections.amazon.aws.plugins.module_utils.retries import AWSRetry
from ansible_collections.amazon.aws.plugins.module_utils.tagging import ansible_dict_to_boto3_tag_list
from ansible_collections.amazon.aws.plugins.module_utils.tagging import boto3_tag_list_to_ansible_dict


class AnsibleRoute53ResolverError(AnsibleAWSError):
    pass


class Route53ResolverErrorHandler(AWSErrorHandler):
    _CUSTOM_EXCEPTION = AnsibleRoute53ResolverError

    @classmethod
    def _is_missing(cls):
        return is_boto3_error_code("ResourceNotFoundException")


@Route53ResolverErrorHandler.list_error_handler("list Route 53 Resolver DNS Firewall rule groups", [])
@AWSRetry.jittered_backoff()
def list_firewall_rule_groups(client: ClientType) -> list:
    """
    Returns every Route 53 Resolver DNS Firewall rule group visible to the account.
    """
    paginator = client.get_paginator("list_firewall_rule_groups")
    return paginator.paginate().build_full_result()["FirewallRuleGroups"]


@Route53ResolverErrorHandler.list_error_handler("describe DNS Firewall rule group {firewall_rule_group_id}")
@AWSRetry.jittered_backoff()
def get_firewall_rule_group(client: ClientType, firewall_rule_group_id: str) -> dict | None:
    """
    Describes a single Route 53 Resolver DNS Firewall rule group, returning None if it does not exist.
    """
    return client.get_firewall_rule_group(FirewallRuleGroupId=firewall_rule_group_id)["FirewallRuleGroup"]


def find_firewall_rule_groups_by_name(client: ClientType, name: str) -> list:
    """
    Returns the list of rule groups owned by this account whose Name matches exactly.
    """
    return [group for group in list_firewall_rule_groups(client) if group.get("Name") == name]


@Route53ResolverErrorHandler.common_error_handler("list tags for resource {resource_arn}")
@AWSRetry.jittered_backoff()
def get_firewall_rule_group_tags(client: ClientType, resource_arn: str) -> dict:
    """
    Returns a dict of tags associated with the given Route 53 Resolver resource.
    """
    paginator = client.get_paginator("list_tags_for_resource")
    tags = paginator.paginate(ResourceArn=resource_arn).build_full_result()["Tags"]
    return boto3_tag_list_to_ansible_dict(tags)


@Route53ResolverErrorHandler.common_error_handler("create DNS Firewall rule group {name}")
@AWSRetry.jittered_backoff()
def create_firewall_rule_group(
    client: ClientType, name: str, creator_request_id: str, tags: dict | None = None
) -> dict:
    """
    Creates a new Route 53 Resolver DNS Firewall rule group.
    """
    params = {"Name": name, "CreatorRequestId": creator_request_id}
    if tags:
        params["Tags"] = ansible_dict_to_boto3_tag_list(tags)
    return client.create_firewall_rule_group(**params)["FirewallRuleGroup"]


@Route53ResolverErrorHandler.deletion_error_handler("delete DNS Firewall rule group {firewall_rule_group_id}")
@AWSRetry.jittered_backoff()
def delete_firewall_rule_group(client: ClientType, firewall_rule_group_id: str) -> bool:
    """
    Deletes a Route 53 Resolver DNS Firewall rule group.
    """
    client.delete_firewall_rule_group(FirewallRuleGroupId=firewall_rule_group_id)
    return True


@Route53ResolverErrorHandler.common_error_handler("remove tags from resource {resource_arn}")
@AWSRetry.jittered_backoff()
def untag_firewall_resource(client: ClientType, resource_arn: str, tag_keys: list) -> None:
    """
    Removes the given tag keys from a Route 53 Resolver resource.
    """
    client.untag_resource(ResourceArn=resource_arn, TagKeys=tag_keys)


@Route53ResolverErrorHandler.common_error_handler("add tags to resource {resource_arn}")
@AWSRetry.jittered_backoff()
def tag_firewall_resource(client: ClientType, resource_arn: str, tags: dict) -> None:
    """
    Adds the given tags to a Route 53 Resolver resource.
    """
    client.tag_resource(ResourceArn=resource_arn, Tags=ansible_dict_to_boto3_tag_list(tags))
