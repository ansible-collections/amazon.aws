# (c) 2026 Red Hat Inc.
#
# This file is part of Ansible
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

from unittest.mock import MagicMock
from unittest.mock import patch

from ansible_collections.amazon.aws.plugins.module_utils.ec2 import AnsibleEC2Error
from ansible_collections.amazon.aws.plugins.modules import ec2_vpc_endpoint_connection_info
from ansible_collections.amazon.aws.plugins.modules.ec2_vpc_endpoint_connection_info import get_endpoint_connections

mod_name = "ansible_collections.amazon.aws.plugins.modules.ec2_vpc_endpoint_connection_info"


@patch(mod_name + ".describe_vpc_endpoint_connections")
def test_get_endpoint_connections_with_service_id(m_describe):
    conn = MagicMock()
    module = MagicMock()
    module.params = {"service_id": "vpce-svc-0abcd1234efgh5678", "filters": {}}
    m_describe.return_value = [
        {
            "ServiceId": "vpce-svc-0abcd1234efgh5678",
            "VpcEndpointId": "vpce-0fedcba9876543210",
            "VpcEndpointOwner": "123456789012",
            "VpcEndpointState": "pendingAcceptance",
        }
    ]

    result = get_endpoint_connections(conn, module)

    assert "vpc_endpoint_connections" in result
    assert len(result["vpc_endpoint_connections"]) == 1
    assert result["vpc_endpoint_connections"][0]["vpc_endpoint_id"] == "vpce-0fedcba9876543210"
    assert result["vpc_endpoint_connections"][0]["vpc_endpoint_state"] == "pendingAcceptance"
    # service_id should have been turned into a service-id filter
    kwargs = m_describe.call_args.kwargs
    assert {"Name": "service-id", "Values": ["vpce-svc-0abcd1234efgh5678"]} in kwargs["Filters"]


@patch(mod_name + ".describe_vpc_endpoint_connections")
def test_get_endpoint_connections_with_filters(m_describe):
    conn = MagicMock()
    module = MagicMock()
    module.params = {
        "service_id": None,
        "filters": {"vpc-endpoint-state": ["pendingAcceptance"]},
    }
    m_describe.return_value = []

    result = get_endpoint_connections(conn, module)

    assert result == {"vpc_endpoint_connections": []}
    kwargs = m_describe.call_args.kwargs
    assert {"Name": "vpc-endpoint-state", "Values": ["pendingAcceptance"]} in kwargs["Filters"]


@patch(mod_name + ".describe_vpc_endpoint_connections")
def test_filters_service_id_takes_precedence_over_option(m_describe):
    conn = MagicMock()
    module = MagicMock()
    module.params = {
        "service_id": "vpce-svc-from-option",
        "filters": {"service-id": ["vpce-svc-from-filters"]},
    }
    m_describe.return_value = []

    get_endpoint_connections(conn, module)

    kwargs = m_describe.call_args.kwargs
    assert {"Name": "service-id", "Values": ["vpce-svc-from-filters"]} in kwargs["Filters"]
    assert {"Name": "service-id", "Values": ["vpce-svc-from-option"]} not in kwargs["Filters"]


@patch(mod_name + ".describe_vpc_endpoint_connections")
def test_get_endpoint_connections_no_filters(m_describe):
    conn = MagicMock()
    module = MagicMock()
    module.params = {"service_id": None, "filters": {}}
    m_describe.return_value = []

    result = get_endpoint_connections(conn, module)

    assert result == {"vpc_endpoint_connections": []}
    # No filters at all -> call without Filters keyword
    kwargs = m_describe.call_args.kwargs
    assert "Filters" not in kwargs


@patch(mod_name + ".describe_vpc_endpoint_connections")
@patch(mod_name + ".AnsibleAWSModule")
def test_main_failure(m_AnsibleAWSModule, m_describe):
    m_module = MagicMock()
    m_AnsibleAWSModule.return_value = m_module
    m_module.params = {"service_id": "vpce-svc-123", "filters": {}}
    m_module.fail_json_aws.side_effect = SystemExit(1)
    e = AnsibleEC2Error(message="boom")
    m_describe.side_effect = e

    try:
        ec2_vpc_endpoint_connection_info.main()
    except SystemExit:
        pass

    m_module.client.assert_called_with("ec2")
    m_module.fail_json_aws.assert_called_with(e, msg="Failed to describe VPC endpoint connections")
