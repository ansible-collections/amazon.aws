#!/usr/bin/python
# -*- coding: utf-8 -*-

# Copyright: Contributors to the Ansible project
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

DOCUMENTATION = r"""
module: ec2_vpc_endpoint_service_configuration_info
short_description: Retrieves details about VPC endpoint service configurations
version_added: 13.0.0
description:
  - Describes the VPC endpoint service configurations that you own (the service provider side of
    AWS PrivateLink).
  - To describe services that you can create an endpoint to as a consumer, use the
    M(amazon.aws.ec2_vpc_endpoint_service_info) module instead.
options:
  service_ids:
    description:
      - The IDs of one or more VPC endpoint service configurations to describe.
      - When omitted, all service configurations owned by the account are returned (subject to
        O(filters)).
    type: list
    elements: str
    aliases: ["service_id"]
  filters:
    description:
      - A dict of filters to apply. Each dict item consists of a filter key and a filter value.
      - See
        U(https://docs.aws.amazon.com/AWSEC2/latest/APIReference/API_DescribeVpcEndpointServiceConfigurations.html)
        for the complete list of possible filters.
      - Common filters include C(service-name), C(service-id), C(service-state), and
        C(tag:<key>).
    type: dict
    default: {}
author:
  - Ansible AWS Collection Contributors (@ansible-collections)
seealso:
  - module: amazon.aws.ec2_vpc_endpoint_service_configuration
  - module: amazon.aws.ec2_vpc_endpoint_service_info
extends_documentation_fragment:
  - amazon.aws.common.modules
  - amazon.aws.region.modules
  - amazon.aws.boto3
"""

EXAMPLES = r"""
- name: List all VPC endpoint service configurations owned by the account
  amazon.aws.ec2_vpc_endpoint_service_configuration_info:
  register: services

- name: Describe a specific service configuration
  amazon.aws.ec2_vpc_endpoint_service_configuration_info:
    service_ids:
      - vpce-svc-0abcd1234efgh5678
  register: service

- name: List service configurations in the Available state
  amazon.aws.ec2_vpc_endpoint_service_configuration_info:
    filters:
      service-state:
        - Available
  register: available_services
"""

RETURN = r"""
service_configurations:
  description: A list of matching VPC endpoint service configurations.
  returned: always
  type: list
  elements: dict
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
      description: The state of the service.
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
    - acceptance_required: true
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

try:
    import botocore
except ImportError:
    pass  # Handled by AnsibleAWSModule

from ansible.module_utils.common.dict_transformations import camel_dict_to_snake_dict

from ansible_collections.amazon.aws.plugins.module_utils.botocore import normalize_boto3_result
from ansible_collections.amazon.aws.plugins.module_utils.ec2 import AnsibleEC2Error
from ansible_collections.amazon.aws.plugins.module_utils.ec2 import describe_vpc_endpoint_service_configurations
from ansible_collections.amazon.aws.plugins.module_utils.modules import AnsibleAWSModule
from ansible_collections.amazon.aws.plugins.module_utils.tagging import boto3_tag_list_to_ansible_dict
from ansible_collections.amazon.aws.plugins.module_utils.transformation import ansible_dict_to_boto3_filter_list


def get_service_configurations(client, module: AnsibleAWSModule) -> Dict[str, List[Dict[str, Any]]]:
    params: Dict[str, Any] = {}
    if module.params.get("service_ids"):
        params["ServiceIds"] = module.params["service_ids"]
    filters = module.params.get("filters")
    if filters:
        params["Filters"] = ansible_dict_to_boto3_filter_list(filters)

    results = describe_vpc_endpoint_service_configurations(client, **params)

    configurations = []
    for result in normalize_boto3_result(results):
        tags = boto3_tag_list_to_ansible_dict(result.get("Tags", []))
        normalized = camel_dict_to_snake_dict(result)
        normalized["tags"] = tags
        configurations.append(normalized)

    return dict(service_configurations=configurations)


def main() -> None:
    argument_spec = dict(
        service_ids=dict(type="list", elements="str", aliases=["service_id"]),
        filters=dict(default={}, type="dict"),
    )

    module = AnsibleAWSModule(argument_spec=argument_spec, supports_check_mode=True)

    try:
        connection = module.client("ec2")
    except (botocore.exceptions.ClientError, botocore.exceptions.BotoCoreError) as e:
        module.fail_json_aws(e, msg="Failed to connect to AWS")

    try:
        results = get_service_configurations(connection, module)
    except AnsibleEC2Error as e:
        module.fail_json_aws(e, msg="Failed to describe VPC endpoint service configurations")

    module.exit_json(**results)


if __name__ == "__main__":
    main()
