#!/usr/bin/python
# -*- coding: utf-8 -*-

# Copyright: Contributors to the Ansible project
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

DOCUMENTATION = r"""
module: ec2_vpc_endpoint_connection
short_description: Accept or reject VPC endpoint connections to a VPC endpoint service
version_added: 13.0.0
description:
  - Accept or reject one or more interface VPC endpoint connection requests to your VPC endpoint
    service.
  - This is the service provider side of AWS PrivateLink. Consumers create endpoints with the
    M(amazon.aws.ec2_vpc_endpoint) module; the provider then accepts or rejects those connection
    requests with this module.
  - To list the connections to a VPC endpoint service, use the
    M(amazon.aws.ec2_vpc_endpoint_connection_info) module.
  - Accepting an already-accepted connection (V(available) or V(pending)), or rejecting an
    already-rejected connection, is idempotent and returns C(changed=false).
  - V(state=rejected) can reject connections that are V(pendingAcceptance) or already
    V(available).
  - The task fails when a requested VPC endpoint ID is not a connection on the given service, or
    when a connection is in a state that cannot be accepted or rejected.
options:
  service_id:
    description:
      - The ID of the VPC endpoint service that the connections are made to.
    type: str
    required: true
  vpc_endpoint_ids:
    description:
      - The IDs of one or more interface VPC endpoints whose connection requests should be
        accepted or rejected.
    type: list
    elements: str
    required: true
  state:
    description:
      - V(accepted) accepts pending connection requests for the given endpoints.
      - V(rejected) rejects pending or available connection requests for the given endpoints.
    type: str
    choices: ["accepted", "rejected"]
    required: true
author:
  - Ansible AWS Collection Contributors (@ansible-collections)
seealso:
  - module: amazon.aws.ec2_vpc_endpoint_connection_info
  - module: amazon.aws.ec2_vpc_endpoint
extends_documentation_fragment:
  - amazon.aws.common.modules
  - amazon.aws.region.modules
  - amazon.aws.boto3
"""

EXAMPLES = r"""
- name: Accept a pending VPC endpoint connection
  amazon.aws.ec2_vpc_endpoint_connection:
    service_id: vpce-svc-0abcd1234efgh5678
    vpc_endpoint_ids:
      - vpce-0fedcba9876543210
    state: accepted

- name: Accept several pending connections at once
  amazon.aws.ec2_vpc_endpoint_connection:
    service_id: vpce-svc-0abcd1234efgh5678
    vpc_endpoint_ids:
      - vpce-0fedcba9876543210
      - vpce-0123456789abcdef0
    state: accepted

- name: Reject a VPC endpoint connection
  amazon.aws.ec2_vpc_endpoint_connection:
    service_id: vpce-svc-0abcd1234efgh5678
    vpc_endpoint_ids:
      - vpce-0fedcba9876543210
    state: rejected
"""

RETURN = r"""
vpc_endpoint_connections:
  description: The state of the requested VPC endpoint connections after the operation.
  returned: always
  type: list
  elements: dict
  contains:
    creation_timestamp:
      description: The date and time that the VPC endpoint was created.
      returned: always
      type: str
    service_id:
      description: The ID of the service to which the endpoint is connected.
      returned: always
      type: str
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
    vpc_endpoint_state:
      description: The state of the VPC endpoint.
      returned: always
      type: str
  sample:
    - creation_timestamp: "2024-01-16T11:06:48+00:00"
      service_id: "vpce-svc-0abcd1234efgh5678"
      vpc_endpoint_connection_id: "vpce-conn-0123456789abcdef0"
      vpc_endpoint_id: "vpce-0fedcba9876543210"
      vpc_endpoint_owner: "123456789012"
      vpc_endpoint_state: "available"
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
from ansible_collections.amazon.aws.plugins.module_utils.ec2 import accept_vpc_endpoint_connections
from ansible_collections.amazon.aws.plugins.module_utils.ec2 import describe_vpc_endpoint_connections
from ansible_collections.amazon.aws.plugins.module_utils.ec2 import reject_vpc_endpoint_connections
from ansible_collections.amazon.aws.plugins.module_utils.modules import AnsibleAWSModule

# States in which a connection is already in the desired end-state and needs no action.
ALREADY_ACCEPTED_STATES = frozenset(["available", "pending"])
ALREADY_REJECTED_STATES = frozenset(["rejected"])
# States from which the respective action can still be performed.
ACCEPTABLE_STATES = frozenset(["pendingacceptance"])
REJECTABLE_STATES = frozenset(["pendingacceptance", "available"])

_STATE_ACTION = {
    "accepted": "accept",
    "rejected": "reject",
}


def get_connections_by_endpoint(
    client, service_id: str, vpc_endpoint_ids: List[str]
) -> Dict[str, Dict[str, Any]]:
    params = {
        "Filters": [
            {"Name": "service-id", "Values": [service_id]},
            {"Name": "vpc-endpoint-id", "Values": vpc_endpoint_ids},
        ]
    }
    connections = describe_vpc_endpoint_connections(client, **params)
    return {conn["VpcEndpointId"]: conn for conn in connections}


def _normalize_state(connection: Dict[str, Any]) -> str:
    return str(connection.get("VpcEndpointState", "")).lower()


def determine_actionable_endpoints(
    module: AnsibleAWSModule, connections: Dict[str, Dict[str, Any]]
) -> List[str]:
    state = module.params["state"]
    requested = module.params["vpc_endpoint_ids"]
    action = _STATE_ACTION[state]

    if state == "accepted":
        done_states, action_states = ALREADY_ACCEPTED_STATES, ACCEPTABLE_STATES
    else:
        done_states, action_states = ALREADY_REJECTED_STATES, REJECTABLE_STATES

    actionable = []
    missing = []
    invalid = []
    for endpoint_id in requested:
        connection = connections.get(endpoint_id)
        if connection is None:
            missing.append(endpoint_id)
            continue
        current = _normalize_state(connection)
        if current in done_states:
            continue
        if current in action_states:
            actionable.append(endpoint_id)
        else:
            invalid.append((endpoint_id, current))

    if missing:
        module.fail_json(
            msg=(
                f"No connection found for VPC endpoint(s) {', '.join(missing)} "
                "on the given service."
            ),
            changed=False,
            vpc_endpoint_connections=[],
        )
    if invalid:
        details = ", ".join(f"{endpoint_id} ({current})" for endpoint_id, current in invalid)
        module.fail_json(
            msg=(
                f"VPC endpoint connection(s) cannot be {action}ed in their current state: "
                f"{details}."
            ),
            changed=False,
        )
    return actionable


def ensure_connection_state(client, module: AnsibleAWSModule) -> None:
    service_id = module.params["service_id"]
    requested = module.params["vpc_endpoint_ids"]
    state = module.params["state"]
    action = _STATE_ACTION[state]

    try:
        connections = get_connections_by_endpoint(client, service_id, requested)
        actionable = determine_actionable_endpoints(module, connections)
        changed = bool(actionable)

        if actionable and not module.check_mode:
            params = {"ServiceId": service_id, "VpcEndpointIds": actionable}
            if state == "accepted":
                unsuccessful = accept_vpc_endpoint_connections(client, **params)
            else:
                unsuccessful = reject_vpc_endpoint_connections(client, **params)

            if unsuccessful:
                module.fail_json(
                    msg=f"Failed to {action} one or more VPC endpoint connections",
                    unsuccessful=normalize_boto3_result(unsuccessful),
                )
                return

            connections = get_connections_by_endpoint(client, service_id, requested)
    except AnsibleEC2Error as e:
        module.fail_json_aws(e, msg=f"Failed to {action} VPC endpoint connections")
        return

    results = [connections[e] for e in requested if e in connections]
    _exit(module, changed, results)


def _exit(module: AnsibleAWSModule, changed: bool, connections: List[Dict[str, Any]]) -> None:
    normalized = normalize_boto3_result(connections)
    module.exit_json(
        changed=changed,
        vpc_endpoint_connections=[camel_dict_to_snake_dict(conn) for conn in normalized],
    )


def main() -> None:
    argument_spec = dict(
        service_id=dict(type="str", required=True),
        vpc_endpoint_ids=dict(type="list", elements="str", required=True),
        state=dict(type="str", choices=["accepted", "rejected"], required=True),
    )

    module = AnsibleAWSModule(argument_spec=argument_spec, supports_check_mode=True)

    try:
        connection = module.client("ec2")
    except (botocore.exceptions.ClientError, botocore.exceptions.BotoCoreError) as e:
        module.fail_json_aws(e, msg="Failed to connect to AWS")

    ensure_connection_state(connection, module)


if __name__ == "__main__":
    main()
