#!/usr/bin/python
# -*- coding: utf-8 -*-

# Copyright: Contributors to the Ansible project
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

DOCUMENTATION = r"""
module: ec2_vpc_endpoint_connection_info
short_description: Retrieves details about VPC endpoint connections to a VPC endpoint service
version_added: 13.0.0
description:
  - Describes the VPC endpoint connections to your VPC endpoint services, including any
    endpoints that are pending your acceptance.
  - This is the service provider side of AWS PrivateLink. To describe VPC endpoints that you
    have created as a consumer, use the M(amazon.aws.ec2_vpc_endpoint_info) module instead.
options:
  service_id:
    description:
      - The ID of the VPC endpoint service to list connections for.
      - This is a convenience option equivalent to setting the C(service-id) filter.
      - When both O(service_id) and a C(service-id) entry in O(filters) are set, the value in
        O(filters) takes precedence.
    type: str
  filters:
    description:
      - A dict of filters to apply. Each dict item consists of a filter key and a filter value.
      - See
        U(https://docs.aws.amazon.com/AWSEC2/latest/APIReference/API_DescribeVpcEndpointConnections.html)
        for the complete list of possible filters.
      - Common filters include C(service-id), C(vpc-endpoint-id), and C(vpc-endpoint-state)
        (for example V(pendingAcceptance), V(available), or V(rejected)).
    type: dict
    default: {}
author:
  - Ansible AWS Collection Contributors (@ansible-collections)
seealso:
  - module: amazon.aws.ec2_vpc_endpoint_connection
  - module: amazon.aws.ec2_vpc_endpoint_info
extends_documentation_fragment:
  - amazon.aws.common.modules
  - amazon.aws.region.modules
  - amazon.aws.boto3
"""

EXAMPLES = r"""
- name: List all VPC endpoint connections to a specific endpoint service
  amazon.aws.ec2_vpc_endpoint_connection_info:
    service_id: vpce-svc-0abcd1234efgh5678
  register: connections

- name: List only connections that are pending acceptance
  amazon.aws.ec2_vpc_endpoint_connection_info:
    service_id: vpce-svc-0abcd1234efgh5678
    filters:
      vpc-endpoint-state:
        - pendingAcceptance
  register: pending_connections

- name: List the connection for a specific consumer endpoint
  amazon.aws.ec2_vpc_endpoint_connection_info:
    filters:
      service-id:
        - vpce-svc-0abcd1234efgh5678
      vpc-endpoint-id:
        - vpce-0fedcba9876543210
  register: connection
"""

RETURN = r"""
vpc_endpoint_connections:
  description: A list of matching VPC endpoint connections.
  returned: always
  type: list
  elements: dict
  contains:
    creation_timestamp:
      description: The date and time that the VPC endpoint was created.
      returned: always
      type: str
    dns_entries:
      description: The DNS entries for the VPC endpoint.
      returned: always
      type: list
      elements: dict
      contains:
        dns_name:
          description: The DNS name.
          returned: always
          type: str
        hosted_zone_id:
          description: The ID of the private hosted zone.
          returned: always
          type: str
    gateway_load_balancer_arns:
      description: The Amazon Resource Names (ARNs) of the Gateway Load Balancers for the service.
      returned: when available
      type: list
      elements: str
    ip_address_type:
      description: The IP address type for the endpoint.
      returned: when available
      type: str
    network_load_balancer_arns:
      description: The Amazon Resource Names (ARNs) of the network load balancers for the service.
      returned: when available
      type: list
      elements: str
    service_id:
      description: The ID of the service to which the endpoint is connected.
      returned: always
      type: str
    tags:
      description: The tags assigned to the VPC endpoint connection.
      returned: when available
      type: list
      elements: dict
    vpc_endpoint_connection_id:
      description: The ID of the VPC endpoint connection.
      returned: always
      type: str
    vpc_endpoint_id:
      description: The ID of the VPC endpoint.
      returned: always
      type: str
    vpc_endpoint_owner:
      description: The ID of the AWS account that owns the VPC endpoint.
      returned: always
      type: str
    vpc_endpoint_region:
      description: The Region of the endpoint.
      returned: when available
      type: str
    vpc_endpoint_state:
      description: The state of the VPC endpoint.
      returned: always
      type: str
  sample:
    - creation_timestamp: "2024-01-16T11:06:48+00:00"
      network_load_balancer_arns:
        - "arn:aws:elasticloadbalancing:us-east-1:123456789012:loadbalancer/net/my-nlb/abcd1234"
      service_id: "vpce-svc-0abcd1234efgh5678"
      vpc_endpoint_connection_id: "vpce-conn-0123456789abcdef0"
      vpc_endpoint_id: "vpce-0fedcba9876543210"
      vpc_endpoint_owner: "123456789012"
      vpc_endpoint_state: "pendingAcceptance"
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
from ansible_collections.amazon.aws.plugins.module_utils.ec2 import describe_vpc_endpoint_connections
from ansible_collections.amazon.aws.plugins.module_utils.modules import AnsibleAWSModule
from ansible_collections.amazon.aws.plugins.module_utils.transformation import ansible_dict_to_boto3_filter_list


def get_endpoint_connections(client, module: AnsibleAWSModule) -> Dict[str, List[Dict[str, Any]]]:
    filters = dict(module.params.get("filters"))
    if module.params.get("service_id"):
        filters.setdefault("service-id", module.params.get("service_id"))

    params = dict()
    if filters:
        params["Filters"] = ansible_dict_to_boto3_filter_list(filters)

    try:
        results = describe_vpc_endpoint_connections(client, **params)
    except AnsibleEC2Error as e:
        module.fail_json_aws(e, msg="Failed to describe VPC endpoint connections")

    results = normalize_boto3_result(results)
    return dict(vpc_endpoint_connections=[camel_dict_to_snake_dict(result) for result in results])


def main() -> None:
    argument_spec = dict(
        service_id=dict(type="str"),
        filters=dict(default={}, type="dict"),
    )

    module = AnsibleAWSModule(argument_spec=argument_spec, supports_check_mode=True)

    try:
        connection = module.client("ec2")
    except (botocore.exceptions.ClientError, botocore.exceptions.BotoCoreError) as e:
        module.fail_json_aws(e, msg="Failed to connect to AWS")

    results = get_endpoint_connections(connection, module)

    module.exit_json(**results)


if __name__ == "__main__":
    main()
