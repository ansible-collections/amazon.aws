#!/usr/bin/python
# -*- coding: utf-8 -*-

# Copyright: Contributors to the Ansible project
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

DOCUMENTATION = r"""
module: ec2_vpc_endpoint_service_configuration
short_description: Create, modify or delete a VPC endpoint service configuration
version_added: 13.0.0
description:
  - Create, modify or delete a VPC endpoint service configuration.
  - This is the service provider side of AWS PrivateLink. A service configuration exposes a
    service, backed by one or more Network or Gateway Load Balancers, that consumers can connect
    to by creating interface or Gateway Load Balancer endpoints with the
    M(amazon.aws.ec2_vpc_endpoint) module.
  - To accept or reject the resulting connection requests, use the
    M(amazon.aws.ec2_vpc_endpoint_connection) module.
  - To list existing service configurations, use the
    M(amazon.aws.ec2_vpc_endpoint_service_configuration_info) module.
  - AWS allocates the service ID and service name; there is no user-chosen unique name. As a
    result, O(state=present) without O(service_id) always creates a new service configuration.
    Supply O(service_id) to update (idempotently) or delete an existing configuration.
options:
  state:
    description:
      - V(present) creates a new service configuration (when O(service_id) is not set) or updates
        an existing one (when O(service_id) is set).
      - V(absent) deletes the service configuration identified by O(service_id).
    type: str
    choices: ["present", "absent"]
    default: present
  service_id:
    description:
      - The ID of the VPC endpoint service configuration to modify or delete.
      - Required when O(state=absent).
      - When omitted and O(state=present), a new service configuration is created.
    type: str
  acceptance_required:
    description:
      - Whether requests to create an endpoint to the service must be accepted by the service
        provider (see M(amazon.aws.ec2_vpc_endpoint_connection)).
      - Defaults to V(true) on the AWS side when a service configuration is created.
    type: bool
  network_load_balancer_arns:
    description:
      - The Amazon Resource Names (ARNs) of the Network Load Balancers that back the service.
      - When O(service_id) is set, the service is updated to match this exact list (ARNs that are
        present on the service but not in this list are removed, and vice versa).
    type: list
    elements: str
  gateway_load_balancer_arns:
    description:
      - The Amazon Resource Names (ARNs) of the Gateway Load Balancers that back the service.
      - When O(service_id) is set, the service is updated to match this exact list.
    type: list
    elements: str
  supported_ip_address_types:
    description:
      - The supported IP address types for the service.
      - When O(service_id) is set, the service is updated to match this exact list.
    type: list
    elements: str
    choices: ["ipv4", "ipv6"]
  private_dns_name:
    description:
      - The private DNS name to assign to the service.
      - Set to an empty string (V("")) with O(service_id) to remove an existing private DNS name.
    type: str
  tags:
    description:
      - A dictionary of tags to apply to the service configuration.
      - Tags are only applied to an existing service configuration when O(service_id) is set.
    type: dict
    aliases: ["resource_tags"]
  purge_tags:
    description:
      - If O(purge_tags=true) and O(tags) is set, existing tags not present in O(tags) are
        removed from the service configuration.
      - Only applies when O(service_id) is set.
    type: bool
    default: true
author:
  - Ansible AWS Collection Contributors (@ansible-collections)
seealso:
  - module: amazon.aws.ec2_vpc_endpoint_service_configuration_info
  - module: amazon.aws.ec2_vpc_endpoint_connection
  - module: amazon.aws.ec2_vpc_endpoint
extends_documentation_fragment:
  - amazon.aws.common.modules
  - amazon.aws.region.modules
  - amazon.aws.boto3
"""

EXAMPLES = r"""
- name: Create a VPC endpoint service configuration backed by a Network Load Balancer
  amazon.aws.ec2_vpc_endpoint_service_configuration:
    state: present
    acceptance_required: true
    network_load_balancer_arns:
      - "arn:aws:elasticloadbalancing:us-east-1:123456789012:loadbalancer/net/my-nlb/abcd1234"
    tags:
      Name: my-privatelink-service
  register: service

- name: Add a second Network Load Balancer to an existing service
  amazon.aws.ec2_vpc_endpoint_service_configuration:
    state: present
    service_id: "{{ service.service_configuration.service_id }}"
    network_load_balancer_arns:
      - "arn:aws:elasticloadbalancing:us-east-1:123456789012:loadbalancer/net/my-nlb/abcd1234"
      - "arn:aws:elasticloadbalancing:us-east-1:123456789012:loadbalancer/net/my-nlb-2/ef567890"

- name: Disable acceptance requirement on an existing service
  amazon.aws.ec2_vpc_endpoint_service_configuration:
    state: present
    service_id: vpce-svc-0abcd1234efgh5678
    acceptance_required: false

- name: Delete a VPC endpoint service configuration
  amazon.aws.ec2_vpc_endpoint_service_configuration:
    state: absent
    service_id: vpce-svc-0abcd1234efgh5678
"""

RETURN = r"""
service_configuration:
  description: Details of the VPC endpoint service configuration.
  returned: when O(state=present)
  type: dict
  contains:
    service_id:
      description: The ID of the service.
      returned: always
      type: str
    service_name:
      description: The name of the service.
      returned: always
      type: str
    service_state:
      description: The state of the service (for example V(Available) or V(Pending)).
      returned: always
      type: str
    service_type:
      description: The type of service.
      returned: always
      type: list
      elements: dict
    acceptance_required:
      description: Whether requests to create an endpoint to the service must be accepted.
      returned: always
      type: bool
    manages_vpc_endpoints:
      description: Whether the service manages its VPC endpoints.
      returned: always
      type: bool
    network_load_balancer_arns:
      description: The ARNs of the Network Load Balancers for the service.
      returned: when available
      type: list
      elements: str
    gateway_load_balancer_arns:
      description: The ARNs of the Gateway Load Balancers for the service.
      returned: when available
      type: list
      elements: str
    supported_ip_address_types:
      description: The supported IP address types for the service.
      returned: when available
      type: list
      elements: str
    availability_zones:
      description: The Availability Zones in which the service is available.
      returned: when available
      type: list
      elements: str
    base_endpoint_dns_names:
      description: The DNS names for the service.
      returned: when available
      type: list
      elements: str
    private_dns_name:
      description: The private DNS name for the service.
      returned: when available
      type: str
    tags:
      description: The tags assigned to the service configuration.
      returned: always
      type: dict
  sample:
    acceptance_required: true
    availability_zones:
      - "us-east-1a"
      - "us-east-1b"
    base_endpoint_dns_names:
      - "vpce-svc-0abcd1234efgh5678.us-east-1.vpce.amazonaws.com"
    manages_vpc_endpoints: false
    network_load_balancer_arns:
      - "arn:aws:elasticloadbalancing:us-east-1:123456789012:loadbalancer/net/my-nlb/abcd1234"
    service_id: "vpce-svc-0abcd1234efgh5678"
    service_name: "com.amazonaws.vpce.us-east-1.vpce-svc-0abcd1234efgh5678"
    service_state: "Available"
    service_type:
      - service_type: "Interface"
    tags:
      Name: "my-privatelink-service"
"""

from typing import Any
from typing import Dict
from typing import List
from typing import Optional

try:
    import botocore
except ImportError:
    pass  # Handled by AnsibleAWSModule

from ansible.module_utils.common.dict_transformations import camel_dict_to_snake_dict

from ansible_collections.amazon.aws.plugins.module_utils.botocore import normalize_boto3_result
from ansible_collections.amazon.aws.plugins.module_utils.ec2 import AnsibleEC2Error
from ansible_collections.amazon.aws.plugins.module_utils.ec2 import create_vpc_endpoint_service_configuration
from ansible_collections.amazon.aws.plugins.module_utils.ec2 import delete_vpc_endpoint_service_configurations
from ansible_collections.amazon.aws.plugins.module_utils.ec2 import describe_vpc_endpoint_service_configurations
from ansible_collections.amazon.aws.plugins.module_utils.ec2 import ensure_ec2_tags
from ansible_collections.amazon.aws.plugins.module_utils.ec2 import modify_vpc_endpoint_service_configuration
from ansible_collections.amazon.aws.plugins.module_utils.modules import AnsibleAWSModule
from ansible_collections.amazon.aws.plugins.module_utils.tagging import boto3_tag_list_to_ansible_dict
from ansible_collections.amazon.aws.plugins.module_utils.tagging import boto3_tag_specifications


def get_service_configuration(client, service_id: str) -> Optional[Dict[str, Any]]:
    configs = describe_vpc_endpoint_service_configurations(client, ServiceIds=[service_id])
    return configs[0] if configs else None


def format_service_configuration(config: Dict[str, Any]) -> Dict[str, Any]:
    tags = boto3_tag_list_to_ansible_dict(config.get("Tags", []))
    normalized = camel_dict_to_snake_dict(normalize_boto3_result(config))
    normalized["tags"] = tags
    return normalized


def list_changes(desired: Optional[List[str]], current: List[str]) -> Dict[str, List[str]]:
    """Return the entries to add and remove so that C(current) matches C(desired).

    When C(desired) is None the attribute is not managed and no changes are returned.
    """
    if desired is None:
        return {"add": [], "remove": []}
    desired_set = set(desired)
    current_set = set(current)
    return {
        "add": sorted(desired_set - current_set),
        "remove": sorted(current_set - desired_set),
    }


def build_modify_params(module: AnsibleAWSModule, current: Dict[str, Any]) -> Dict[str, Any]:
    params: Dict[str, Any] = {}

    acceptance_required = module.params.get("acceptance_required")
    if acceptance_required is not None and acceptance_required != current.get("AcceptanceRequired"):
        params["AcceptanceRequired"] = acceptance_required

    nlb = list_changes(module.params.get("network_load_balancer_arns"), current.get("NetworkLoadBalancerArns", []))
    if nlb["add"]:
        params["AddNetworkLoadBalancerArns"] = nlb["add"]
    if nlb["remove"]:
        params["RemoveNetworkLoadBalancerArns"] = nlb["remove"]

    gwlb = list_changes(module.params.get("gateway_load_balancer_arns"), current.get("GatewayLoadBalancerArns", []))
    if gwlb["add"]:
        params["AddGatewayLoadBalancerArns"] = gwlb["add"]
    if gwlb["remove"]:
        params["RemoveGatewayLoadBalancerArns"] = gwlb["remove"]

    ip_types = list_changes(
        module.params.get("supported_ip_address_types"), current.get("SupportedIpAddressTypes", [])
    )
    if ip_types["add"]:
        params["AddSupportedIpAddressTypes"] = ip_types["add"]
    if ip_types["remove"]:
        params["RemoveSupportedIpAddressTypes"] = ip_types["remove"]

    private_dns_name = module.params.get("private_dns_name")
    if private_dns_name is not None:
        current_dns = current.get("PrivateDnsName", "")
        if private_dns_name == "" and current_dns:
            params["RemovePrivateDnsName"] = True
        elif private_dns_name and private_dns_name != current_dns:
            params["PrivateDnsName"] = private_dns_name

    return params


def create_service(client, module: AnsibleAWSModule) -> None:
    nlb_arns = module.params.get("network_load_balancer_arns")
    gwlb_arns = module.params.get("gateway_load_balancer_arns")

    if not nlb_arns and not gwlb_arns:
        module.fail_json(
            msg=(
                "At least one of network_load_balancer_arns or gateway_load_balancer_arns is "
                "required to create a VPC endpoint service configuration."
            ),
            changed=False,
        )

    if module.check_mode:
        module.exit_json(changed=True, service_configuration={}, msg="Would have created a service configuration.")

    params: Dict[str, Any] = {}
    if module.params.get("acceptance_required") is not None:
        params["AcceptanceRequired"] = module.params["acceptance_required"]
    if nlb_arns:
        params["NetworkLoadBalancerArns"] = nlb_arns
    if gwlb_arns:
        params["GatewayLoadBalancerArns"] = gwlb_arns
    if module.params.get("supported_ip_address_types"):
        params["SupportedIpAddressTypes"] = module.params["supported_ip_address_types"]
    if module.params.get("private_dns_name"):
        params["PrivateDnsName"] = module.params["private_dns_name"]
    if module.params.get("tags"):
        params["TagSpecifications"] = boto3_tag_specifications(module.params["tags"], ["vpc-endpoint-service"])

    config = create_vpc_endpoint_service_configuration(client, **params)
    module.exit_json(changed=True, service_configuration=format_service_configuration(config))


def ensure_present(client, module: AnsibleAWSModule) -> None:
    service_id = module.params.get("service_id")

    if not service_id:
        create_service(client, module)
        return

    current = get_service_configuration(client, service_id)
    if current is None:
        module.fail_json(
            msg=f"VPC endpoint service configuration {service_id} not found.",
            changed=False,
        )

    changed = False
    modify_params = build_modify_params(module, current)
    if modify_params:
        changed = True
        if not module.check_mode:
            modify_vpc_endpoint_service_configuration(client, ServiceId=service_id, **modify_params)

    if module.params.get("tags") is not None:
        changed |= ensure_ec2_tags(
            client,
            module,
            service_id,
            resource_type="vpc-endpoint-service",
            tags=module.params.get("tags"),
            purge_tags=module.params.get("purge_tags"),
        )

    current = get_service_configuration(client, service_id)
    module.exit_json(changed=changed, service_configuration=format_service_configuration(current))


def ensure_absent(client, module: AnsibleAWSModule) -> None:
    service_id = module.params["service_id"]

    current = get_service_configuration(client, service_id)
    if current is None:
        module.exit_json(changed=False)

    if module.check_mode:
        module.exit_json(changed=True)

    unsuccessful = delete_vpc_endpoint_service_configurations(client, service_ids=[service_id])
    if unsuccessful:
        module.fail_json(
            msg=f"Failed to delete VPC endpoint service configuration {service_id}",
            unsuccessful=[camel_dict_to_snake_dict(u) for u in normalize_boto3_result(unsuccessful)],
        )

    module.exit_json(changed=True)


def main() -> None:
    argument_spec = dict(
        state=dict(type="str", choices=["present", "absent"], default="present"),
        service_id=dict(type="str"),
        acceptance_required=dict(type="bool"),
        network_load_balancer_arns=dict(type="list", elements="str"),
        gateway_load_balancer_arns=dict(type="list", elements="str"),
        supported_ip_address_types=dict(type="list", elements="str", choices=["ipv4", "ipv6"]),
        private_dns_name=dict(type="str"),
        tags=dict(type="dict", aliases=["resource_tags"]),
        purge_tags=dict(type="bool", default=True),
    )

    module = AnsibleAWSModule(
        argument_spec=argument_spec,
        supports_check_mode=True,
        required_if=[["state", "absent", ["service_id"]]],
    )

    try:
        connection = module.client("ec2")
    except (botocore.exceptions.ClientError, botocore.exceptions.BotoCoreError) as e:
        module.fail_json_aws(e, msg="Failed to connect to AWS")

    try:
        if module.params["state"] == "present":
            ensure_present(connection, module)
        else:
            ensure_absent(connection, module)
    except AnsibleEC2Error as e:
        module.fail_json_aws(e, msg="Failed to manage VPC endpoint service configuration")


if __name__ == "__main__":
    main()
