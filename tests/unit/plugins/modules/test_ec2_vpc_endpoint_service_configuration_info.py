# (c) 2026 Red Hat Inc.
#
# This file is part of Ansible
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

from unittest.mock import MagicMock
from unittest.mock import patch

from ansible_collections.amazon.aws.plugins.module_utils.ec2 import AnsibleEC2Error
from ansible_collections.amazon.aws.plugins.modules import ec2_vpc_endpoint_service_configuration_info
from ansible_collections.amazon.aws.plugins.modules.ec2_vpc_endpoint_service_configuration_info import (
    get_service_configurations,
)

mod_name = "ansible_collections.amazon.aws.plugins.modules.ec2_vpc_endpoint_service_configuration_info"

SERVICE_ID = "vpce-svc-0abcd1234efgh5678"


def _config():
    return {
        "ServiceId": SERVICE_ID,
        "ServiceName": "com.amazonaws.vpce.us-east-1." + SERVICE_ID,
        "ServiceState": "Available",
        "AcceptanceRequired": True,
        "Tags": [{"Key": "Name", "Value": "my-service"}],
    }


@patch(mod_name + ".describe_vpc_endpoint_service_configurations")
def test_get_with_service_ids(m_describe):
    conn = MagicMock()
    module = MagicMock()
    module.params = {"service_ids": [SERVICE_ID], "filters": {}}
    m_describe.return_value = [_config()]

    result = get_service_configurations(conn, module)

    kwargs = m_describe.call_args.kwargs
    assert kwargs["ServiceIds"] == [SERVICE_ID]
    assert "Filters" not in kwargs
    assert len(result["service_configurations"]) == 1
    config = result["service_configurations"][0]
    assert config["service_id"] == SERVICE_ID
    # Tags are converted from the boto3 list form to an Ansible dict.
    assert config["tags"] == {"Name": "my-service"}


@patch(mod_name + ".describe_vpc_endpoint_service_configurations")
def test_get_with_filters(m_describe):
    conn = MagicMock()
    module = MagicMock()
    module.params = {"service_ids": None, "filters": {"service-state": ["Available"]}}
    m_describe.return_value = []

    result = get_service_configurations(conn, module)

    assert result == {"service_configurations": []}
    kwargs = m_describe.call_args.kwargs
    assert {"Name": "service-state", "Values": ["Available"]} in kwargs["Filters"]
    assert "ServiceIds" not in kwargs


@patch(mod_name + ".describe_vpc_endpoint_service_configurations")
def test_get_no_params(m_describe):
    conn = MagicMock()
    module = MagicMock()
    module.params = {"service_ids": None, "filters": {}}
    m_describe.return_value = []

    get_service_configurations(conn, module)

    kwargs = m_describe.call_args.kwargs
    assert "Filters" not in kwargs
    assert "ServiceIds" not in kwargs


@patch(mod_name + ".describe_vpc_endpoint_service_configurations")
@patch(mod_name + ".AnsibleAWSModule")
def test_main_failure(m_AnsibleAWSModule, m_describe):
    m_module = MagicMock()
    m_AnsibleAWSModule.return_value = m_module
    m_module.params = {"service_ids": [SERVICE_ID], "filters": {}}
    m_module.fail_json_aws.side_effect = SystemExit(1)
    e = AnsibleEC2Error(message="boom")
    m_describe.side_effect = e

    try:
        ec2_vpc_endpoint_service_configuration_info.main()
    except SystemExit:
        pass

    m_module.client.assert_called_with("ec2")
    m_module.fail_json_aws.assert_called_with(e, msg="Failed to describe VPC endpoint service configurations")
