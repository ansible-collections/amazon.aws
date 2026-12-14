#!/usr/bin/python
# -*- coding: utf-8 -*-

# Copyright: Contributors to the Ansible project
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)


DOCUMENTATION = r"""
module: route53resolver_firewall_rule_group_association
short_description: Manage Route 53 Resolver DNS Firewall rule group associations with a VPC
description:
  - Creates, updates, or deletes the association of a Route 53 Resolver DNS Firewall rule group
    with an Amazon VPC.
  - The association is a distinct API object from the rule group itself. It holds the evaluation
    V(priority) of the rule group within the VPC along with the V(mutation protection) setting of
    the association.
  - The association is identified by the combination of O(firewall_rule_group_id) and O(vpc_id).
    A rule group can only be associated with a given VPC once.
  - Deletion is asynchronous, an association that was removed reports a C(DELETING) status until
    it is completely removed.
  - For more information see the AWS Route 53 Resolver DNS Firewall documentation
    U(https://docs.aws.amazon.com/Route53/latest/DeveloperGuide/resolver-dns-firewall.html) and
    the B(AssociateFirewallRuleGroup) API
    U(https://docs.aws.amazon.com/Route53/latest/APIReference/API_route53resolver_AssociateFirewallRuleGroup.html).
version_added: 13.0.0
options:
  state:
    description:
      - Creates or updates the association when O(state=present).
      - Removes the association when O(state=absent).
    type: str
    choices: [present, absent]
    default: present
  firewall_rule_group_id:
    description:
      - The ID of the DNS Firewall rule group to associate, for example
        C(rslvr-frg-47f93271fexample).
      - The ARN of the rule group is accepted as well.
    type: str
    required: true
    aliases: [rule_group_id]
  vpc_id:
    description:
      - The ID of the VPC to associate the rule group with, this enables DNS filtering for the
        VPC.
    type: str
    required: true
  name:
    description:
      - A name that identifies the association.
      - Must be 64 characters or fewer and can only contain letters, numbers, hyphens,
        underscores and spaces. It cannot consist solely of numbers.
      - Required when O(state=present). When the name of an existing association differs, the
        association is renamed.
    type: str
  priority:
    description:
      - The setting that determines the processing order of the rule group among the rule groups
        that are associated with a single VPC. DNS Firewall filters VPC traffic starting with the
        rule group that has the lowest numeric priority setting.
      - Each rule group that is associated with a VPC must have a unique priority. To make it
        easier to insert rule groups later, leave space between the numbers, for example use
        V(101), V(200), and so on.
      - Must be an integer between V(101) and V(9899), AWS only accepts priorities between 100
        and 9900, excluding 100 and 9900.
      - Required when O(state=present).
    type: int
  mutation_protection:
    description:
      - Enables or disables mutation protection for the association.
      - When mutation protection is enabled, AWS disallows modifying or deleting the association,
        to help prevent accidentally altering the DNS firewall protections.
      - A protected association cannot be deleted with O(state=absent), such a call fails with an
        explanatory message instead of an opaque AWS API error. This also applies to check mode.
      - To delete a protected association, first run this module with O(state=present) and
        O(mutation_protection=false) to disable mutation protection, then run it with
        O(state=absent) to delete the association.
      - The default when an association is created is V(false).
    type: bool
    default: false
author:
  - chynasan (@chynasan)
extends_documentation_fragment:
  - amazon.aws.common.modules
  - amazon.aws.region.modules
  - amazon.aws.tags
  - amazon.aws.boto3
"""

EXAMPLES = r"""
- name: Associate a DNS Firewall rule group with a VPC
  amazon.aws.route53resolver_firewall_rule_group_association:
    firewall_rule_group_id: rslvr-frg-47f93271fexample
    vpc_id: vpc-31e92222
    name: prod-dns-filtering
    priority: 101
    mutation_protection: true
    tags:
      environment: production

- name: Change the evaluation priority of the association
  amazon.aws.route53resolver_firewall_rule_group_association:
    firewall_rule_group_id: rslvr-frg-47f93271fexample
    vpc_id: vpc-31e92222
    name: prod-dns-filtering
    priority: 200
    mutation_protection: true

- name: Disable mutation protection to prepare the association for removal
  amazon.aws.route53resolver_firewall_rule_group_association:
    firewall_rule_group_id: rslvr-frg-47f93271fexample
    vpc_id: vpc-31e92222
    name: prod-dns-filtering
    priority: 200
    mutation_protection: false

- name: Remove the association from the VPC
  amazon.aws.route53resolver_firewall_rule_group_association:
    firewall_rule_group_id: rslvr-frg-47f93271fexample
    vpc_id: vpc-31e92222
    state: absent
"""

RETURN = r"""
association:
  description:
    - The DNS Firewall rule group association.
    - C(null) when O(state=absent) and the association does not exist.
    - An association that is created in check mode does not have an C(id) or C(arn) yet, these
      are returned as empty strings.
  returned: always
  type: dict
  contains:
    arn:
      description: The ARN of the association.
      returned: always
      type: str
      sample: arn:aws:route53resolver:us-west-2:123456789012:firewall-rule-group-association/rslvr-frgassoc-57e8873d7example
    creation_time:
      description: The date and time that the association was created, in UTC ISO 8601 format.
      returned: when the association was reported by the AWS API
      type: str
      sample: "2021-05-25T21:47:48.755768Z"
    creator_request_id:
      description: The unique string that identified the request that created the association.
      returned: when the association was reported by the AWS API
      type: str
      sample: a1b2c3d4-5678-90ab-cdef-EXAMPLE11111
    firewall_rule_group_id:
      description: The ID of the firewall rule group that is associated with the VPC.
      returned: always
      type: str
      sample: rslvr-frg-47f93271fexample
    id:
      description: The ID of the association.
      returned: always
      type: str
      sample: rslvr-frgassoc-57e8873d7example
    managed_owner_name:
      description:
        - The owner of the association when it is managed by another AWS account or service, for
          example AWS Firewall Manager.
      returned: when the association is managed by another AWS account or service
      type: str
      sample: AWS Firewall Manager
    modification_time:
      description:
        - The date and time that the association was last modified, in UTC ISO 8601 format.
      returned: when the association was reported by the AWS API
      type: str
      sample: "2021-05-25T21:50:09.272569Z"
    mutation_protection:
      description: Whether mutation protection is enabled for the association.
      returned: always
      type: str
      sample: DISABLED
    name:
      description: The name of the association.
      returned: always
      type: str
      sample: prod-dns-filtering
    priority:
      description:
        - The setting that determines the processing order of the rule group among the rule groups
          that are associated with the VPC.
      returned: always
      type: int
      sample: 101
    status:
      description:
        - The status of the association.
        - Removal is asynchronous, an association that was removed reports C(DELETING) until it
          is completely removed.
      returned: always
      type: str
      sample: COMPLETE
    status_message:
      description: Additional information about the status of the association, when available.
      returned: when the AWS API reports a status message
      type: str
      sample: Updating the Firewall Rule Group Association Attributes
    vpc_id:
      description: The ID of the VPC that is associated with the rule group.
      returned: always
      type: str
      sample: vpc-31e92222
msg:
  description: A human-readable message explaining why no change was made.
  returned: when O(state=absent) and no association exists, or the association is already being deleted
  type: str
  sample: DNS Firewall rule group rslvr-frg-47f93271fexample is not associated with VPC vpc-31e92222
"""

from typing import Optional

from ansible.module_utils.common.dict_transformations import camel_dict_to_snake_dict
from ansible.module_utils.common.text.converters import to_native

from ansible_collections.amazon.aws.plugins.module_utils.modules import AnsibleAWSModule
from ansible_collections.amazon.aws.plugins.module_utils.retries import AWSRetry
from ansible_collections.amazon.aws.plugins.module_utils.tagging import ansible_dict_to_boto3_tag_list
from ansible_collections.amazon.aws.plugins.module_utils.tagging import boto3_tag_list_to_ansible_dict
from ansible_collections.amazon.aws.plugins.module_utils.tagging import compare_aws_tags

try:
    from botocore.exceptions import BotoCoreError
    from botocore.exceptions import ClientError
except ImportError:
    pass  # AnsibleAWSModule handles the missing botocore dependency

ARGUMENT_SPEC = dict(
    state=dict(type="str", choices=["absent", "present"], default="present"),
    firewall_rule_group_id=dict(type="str", required=True, aliases=["rule_group_id"]),
    vpc_id=dict(type="str", required=True),
    name=dict(type="str"),
    priority=dict(type="int"),
    mutation_protection=dict(type="bool", default=False),
    tags=dict(type="dict", aliases=["resource_tags"]),
    purge_tags=dict(type="bool", default=True),
)

REQUIRED_IF = [("state", "present", ["name", "priority"])]

# AWS accepts association priorities between 100 and 9900, excluding 100 and 9900.
PRIORITY_MIN = 101
PRIORITY_MAX = 9899


def _format_association(association: Optional[dict]) -> Optional[dict]:
    """Converts an association from the API representation to snake_case, dropping unset fields."""
    if association is None:
        return None
    scrubbed = {key: value for key, value in association.items() if value is not None}
    return camel_dict_to_snake_dict(scrubbed)


def _mutation_protection_failure(association: dict) -> str:
    """Builds a clear failure message explaining why a protected association cannot be removed."""
    association_id = association.get("Id", "")
    return (
        f"The DNS Firewall rule group association {association_id} has mutation protection enabled. "
        "AWS disallows removing an association while mutation protection is enabled. To remove the "
        "association, first run this module with state=present and mutation_protection=false to "
        "disable mutation protection, then run it again with state=absent to remove the association."
    )


def normalize_firewall_rule_group_id(module: AnsibleAWSModule, firewall_rule_group_id: str) -> str:
    """
    Returns the DNS Firewall rule group ID, accepting either the ID or the ARN of the rule group.

    module: The AnsibleAWSModule, used to fail cleanly when the value is an ARN that does not
        refer to a DNS Firewall rule group.
    firewall_rule_group_id: The rule group ID or ARN passed to the module.
    """
    if not firewall_rule_group_id.startswith("arn:"):
        return firewall_rule_group_id
    if ":firewall-rule-group/" not in firewall_rule_group_id:
        module.fail_json(
            msg=(
                "The ARN passed as firewall_rule_group_id does not refer to a Route 53 Resolver "
                f"DNS Firewall rule group: {firewall_rule_group_id}. Pass the ID or the ARN of the "
                "DNS Firewall rule group to associate."
            )
        )
    return firewall_rule_group_id.split("/")[-1]


def get_association(module: AnsibleAWSModule, client, firewall_rule_group_id: str, vpc_id: str) -> Optional[dict]:
    """
    Returns the association between the given rule group and VPC, None when it does not exist.

    module: The AnsibleAWSModule.
    client: The route53resolver client.
    firewall_rule_group_id: The ID of the DNS Firewall rule group.
    vpc_id: The ID of the VPC.

    Fails when more than one association of the rule group with the VPC exists, and when the
    matching association is managed by another AWS account or service, for example one managed
    by AWS Firewall Manager.
    """
    # FirewallRuleGroupId and VpcId are server-side filters: AWS only returns associations of
    # the given rule group with the given VPC, so no further client-side filtering is needed.
    params = dict(FirewallRuleGroupId=firewall_rule_group_id, VpcId=vpc_id)
    associations = []
    while True:
        try:
            response = client.list_firewall_rule_group_associations(**params)
        except (BotoCoreError, ClientError) as e:
            module.fail_json_aws(
                e,
                msg=f"Failed to list the DNS Firewall rule group associations for VPC {vpc_id}",
            )
        associations.extend(response.get("FirewallRuleGroupAssociationList") or [])
        if response.get("NextToken"):
            params["NextToken"] = response["NextToken"]
        else:
            break

    if not associations:
        return None
    if len(associations) > 1:
        association_ids = ", ".join(sorted(association.get("Id", "") for association in associations))
        module.fail_json(
            msg=(
                f"Found {len(associations)} associations of DNS Firewall rule group {firewall_rule_group_id} "
                f"with VPC {vpc_id} ({association_ids}). "
                "This module expects a single association per rule group and VPC pair."
            )
        )

    association = associations[0]
    if association.get("ManagedOwnerName"):
        module.fail_json(
            msg=(
                f"The DNS Firewall rule group association {association.get('Id')} is managed by "
                f"{association['ManagedOwnerName']} and cannot be managed by this module."
            )
        )
    return association


def create_association(module: AnsibleAWSModule, client, firewall_rule_group_id: str, vpc_id: str) -> dict:
    """
    Associates the rule group with the VPC and returns the resulting association.

    module: The AnsibleAWSModule.
    client: The route53resolver client.
    firewall_rule_group_id: The ID of the DNS Firewall rule group.
    vpc_id: The ID of the VPC.
    """
    params = dict(
        FirewallRuleGroupId=firewall_rule_group_id,
        VpcId=vpc_id,
        Priority=module.params["priority"],
        Name=module.params["name"],
        MutationProtection="ENABLED" if module.params["mutation_protection"] else "DISABLED",
    )
    if module.params["tags"]:
        params["Tags"] = ansible_dict_to_boto3_tag_list(module.params["tags"])
    try:
        response = client.associate_firewall_rule_group(**params)
    except (BotoCoreError, ClientError) as e:
        module.fail_json_aws(
            e,
            msg=f"Failed to associate DNS Firewall rule group {firewall_rule_group_id} with VPC {vpc_id}",
        )
    return response["FirewallRuleGroupAssociation"]


def update_association(module: AnsibleAWSModule, client, association: dict):
    """
    Reconciles an existing association with the module parameters.

    module: The AnsibleAWSModule.
    client: The route53resolver client.
    association: The existing association, as reported by the AWS API.

    Returns a tuple of a boolean indicating whether a change is needed, and the updated
    association. The updated association is based on the AWS response, or on a projection
    of the desired parameters when running in check mode.
    """
    desired = {
        "Name": module.params["name"],
        "Priority": module.params["priority"],
        "MutationProtection": "ENABLED" if module.params["mutation_protection"] else "DISABLED",
    }
    updates = {key: value for key, value in desired.items() if association.get(key) != value}
    if not updates:
        return False, association

    if module.check_mode:
        updated = dict(association)
        updated.update(updates)
        return True, updated

    association_id = association["Id"]
    try:
        if association.get("MutationProtection") == "ENABLED":
            # AWS rejects updates to a protected association, so protection needs to be lifted
            # first, and restored afterwards when it is still desired.
            response = client.update_firewall_rule_group_association(
                FirewallRuleGroupAssociationId=association_id,
                MutationProtection="DISABLED",
            )
            remaining_updates = {key: value for key, value in updates.items() if key != "MutationProtection"}
            if remaining_updates:
                response = client.update_firewall_rule_group_association(
                    FirewallRuleGroupAssociationId=association_id,
                    MutationProtection=desired["MutationProtection"],
                    **remaining_updates,
                )
        else:
            response = client.update_firewall_rule_group_association(
                FirewallRuleGroupAssociationId=association_id,
                **updates,
            )
    except (BotoCoreError, ClientError) as e:
        module.fail_json_aws(
            e,
            msg=f"Failed to update the DNS Firewall rule group association {association_id}",
        )
    return True, response["FirewallRuleGroupAssociation"]


def delete_association(module: AnsibleAWSModule, client, association: dict) -> dict:
    """
    Removes the association and returns the association as reported by the AWS API.

    module: The AnsibleAWSModule.
    client: The route53resolver client.
    association: The association to remove, as reported by the AWS API.
    """
    association_id = association["Id"]
    try:
        response = client.disassociate_firewall_rule_group(
            FirewallRuleGroupAssociationId=association_id,
        )
    except ClientError as e:
        # A race can enable mutation protection between the check and the deletion attempt.
        if (
            e.response.get("Error", {}).get("Code") == "ValidationException"
            and "mutation protection" in to_native(e).lower()
        ):
            module.fail_json(msg=_mutation_protection_failure(association))
        module.fail_json_aws(
            e,
            msg=f"Failed to remove the DNS Firewall rule group association {association_id}",
        )
    except BotoCoreError as e:
        module.fail_json_aws(
            e,
            msg=f"Failed to remove the DNS Firewall rule group association {association_id}",
        )
    return response["FirewallRuleGroupAssociation"]


def get_association_tags(module: AnsibleAWSModule, client, association_arn: str) -> dict:
    """
    Returns the tags currently set on the association as a dict.

    module: The AnsibleAWSModule.
    client: The route53resolver client.
    association_arn: The ARN of the association to describe.
    """
    params = dict(ResourceArn=association_arn)
    tags = []
    while True:
        try:
            response = client.list_tags_for_resource(**params)
        except (BotoCoreError, ClientError) as e:
            module.fail_json_aws(
                e,
                msg=f"Failed to list the tags of the DNS Firewall rule group association {association_arn}",
            )
        tags.extend(response.get("Tags") or [])
        if response.get("NextToken"):
            params["NextToken"] = response["NextToken"]
        else:
            break
    return boto3_tag_list_to_ansible_dict(tags)


def ensure_tags(module: AnsibleAWSModule, client, association: dict) -> bool:
    """
    Reconciles the tags of an existing association with the tags parameter.

    module: The AnsibleAWSModule.
    client: The route53resolver client.
    association: The association to manage the tags of, as reported by the AWS API.

    Returns True when the tags are, or would be, changed. Returns False when the tags parameter
    is unset, so that tags are only managed when they are passed to the module.
    """
    desired_tags = module.params["tags"]
    if desired_tags is None:
        return False

    association_arn = association["Arn"]
    current_tags = get_association_tags(module, client, association_arn)
    tags_to_set, tags_to_remove = compare_aws_tags(current_tags, desired_tags, purge_tags=module.params["purge_tags"])
    if not tags_to_set and not tags_to_remove:
        return False

    if not module.check_mode:
        if tags_to_remove:
            try:
                client.untag_resource(ResourceArn=association_arn, TagKeys=tags_to_remove)
            except (BotoCoreError, ClientError) as e:
                module.fail_json_aws(
                    e,
                    msg=f"Failed to remove tags from the DNS Firewall rule group association {association_arn}",
                )
        if tags_to_set:
            try:
                client.tag_resource(
                    ResourceArn=association_arn,
                    Tags=ansible_dict_to_boto3_tag_list(tags_to_set),
                )
            except (BotoCoreError, ClientError) as e:
                module.fail_json_aws(
                    e,
                    msg=f"Failed to add tags to the DNS Firewall rule group association {association_arn}",
                )
    return True


def ensure_present(module: AnsibleAWSModule, client, firewall_rule_group_id: str, vpc_id: str) -> dict:
    """
    Ensures that the rule group is associated with the VPC, updating the association as needed.

    module: The AnsibleAWSModule.
    client: The route53resolver client.
    firewall_rule_group_id: The ID of the DNS Firewall rule group.
    vpc_id: The ID of the VPC.

    Returns the result dictionary for module.exit_json, with the desired association under the
    association key and a diff when a change is needed.
    """
    priority = module.params["priority"]
    if priority is None or not PRIORITY_MIN <= priority <= PRIORITY_MAX:
        module.fail_json(
            msg=(
                f"priority must be an integer between {PRIORITY_MIN} and {PRIORITY_MAX}, "
                f"got {priority}. AWS only accepts association priorities between 100 and 9900, "
                "excluding 100 and 9900."
            )
        )

    existing = get_association(module, client, firewall_rule_group_id, vpc_id)

    if existing is None:
        if module.check_mode:
            association = dict(
                Id="",
                Arn="",
                FirewallRuleGroupId=firewall_rule_group_id,
                VpcId=vpc_id,
                Name=module.params["name"],
                Priority=priority,
                MutationProtection="ENABLED" if module.params["mutation_protection"] else "DISABLED",
                Status="COMPLETE",
            )
        else:
            association = create_association(module, client, firewall_rule_group_id, vpc_id)
        result = dict(changed=True, association=_format_association(association))
        if module._diff:
            result["diff"] = dict(before=None, after=_format_association(association))
        return result

    if existing.get("Status") == "DELETING":
        module.fail_json(
            msg=(
                f"The DNS Firewall rule group association {existing.get('Id')} is currently being "
                "deleted. Wait for the deletion to complete before re-associating the rule group "
                f"with VPC {vpc_id}."
            )
        )

    changed, updated_association = update_association(module, client, existing)
    if ensure_tags(module, client, updated_association):
        changed = True

    result = dict(changed=changed, association=_format_association(updated_association))
    if changed and module._diff:
        result["diff"] = dict(
            before=_format_association(existing),
            after=_format_association(updated_association),
        )
    return result


def ensure_absent(module: AnsibleAWSModule, client, firewall_rule_group_id: str, vpc_id: str) -> dict:
    """
    Ensures that the rule group is not associated with the VPC.

    module: The AnsibleAWSModule.
    client: The route53resolver client.
    firewall_rule_group_id: The ID of the DNS Firewall rule group.
    vpc_id: The ID of the VPC.

    Returns the result dictionary for module.exit_json. Removing a protected association fails
    with an explanatory message, in check mode as well, instead of an opaque AWS API error.
    """
    existing = get_association(module, client, firewall_rule_group_id, vpc_id)

    if existing is None:
        return dict(
            changed=False,
            association=None,
            msg=f"DNS Firewall rule group {firewall_rule_group_id} is not associated with VPC {vpc_id}",
        )

    if existing.get("Status") == "DELETING":
        return dict(
            changed=False,
            association=_format_association(existing),
            msg=(f"The DNS Firewall rule group association {existing.get('Id')} is already being deleted"),
        )

    if existing.get("MutationProtection") == "ENABLED":
        module.fail_json(msg=_mutation_protection_failure(existing))

    if module.check_mode:
        result = dict(changed=True, association=_format_association(existing))
        if module._diff:
            result["diff"] = dict(before=_format_association(existing), after=None)
        return result

    deleted = delete_association(module, client, existing)
    result = dict(changed=True, association=_format_association(deleted))
    if module._diff:
        result["diff"] = dict(before=_format_association(existing), after=None)
    return result


def main() -> None:
    module = AnsibleAWSModule(
        argument_spec=ARGUMENT_SPEC,
        required_if=REQUIRED_IF,
        supports_check_mode=True,
    )
    client = module.client("route53resolver", retry_decorator=AWSRetry.jittered_backoff())

    firewall_rule_group_id = normalize_firewall_rule_group_id(module, module.params["firewall_rule_group_id"])
    vpc_id = module.params["vpc_id"]

    if module.params["state"] == "present":
        result = ensure_present(module, client, firewall_rule_group_id, vpc_id)
    else:
        result = ensure_absent(module, client, firewall_rule_group_id, vpc_id)

    module.exit_json(**result)


if __name__ == "__main__":
    main()
