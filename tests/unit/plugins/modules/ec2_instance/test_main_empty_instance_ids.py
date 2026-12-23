# (c) 2026 Red Hat Inc.
#
# This file is part of Ansible
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

from unittest.mock import MagicMock
from unittest.mock import patch

import pytest

from ansible_collections.amazon.aws.plugins.modules import ec2_instance

module_path = "ansible_collections.amazon.aws.plugins.modules.ec2_instance"


def _module_params(**kwargs):
    params = {
        "state": "absent",
        "filters": None,
        "instance_ids": None,
        "launch_template": None,
        "name": None,
        "tags": None,
        "image_id": None,
        "image": None,
        "network": None,
        "network_interfaces_ids": None,
        "vpc_subnet_id": None,
        "exact_count": None,
        "count": None,
    }
    params.update(kwargs)
    return params


@pytest.mark.parametrize("state", ["absent", "terminated"])
@patch(module_path + ".ensure_instance_state")
@patch(module_path + ".describe_instances")
@patch(module_path + ".describe_default_subnet")
@patch(module_path + ".AnsibleAWSModule")
def test_main_empty_instance_ids_does_not_terminate(
    m_module_cls, m_describe_default_subnet, m_describe_instances, m_ensure_instance_state, state
):
    module = MagicMock()
    module.params = _module_params(state=state, instance_ids=[])
    module.exit_json.side_effect = SystemExit(0)
    m_module_cls.return_value = module
    m_describe_default_subnet.return_value = ["subnet-default"]
    # An unrelated, untagged instance living in the default subnet
    m_describe_instances.return_value = [{"Instances": [{"InstanceId": "i-unrelated", "Tags": []}]}]

    with pytest.raises(SystemExit):
        ec2_instance.main()

    m_ensure_instance_state.assert_not_called()
    m_describe_default_subnet.assert_not_called()
    module.exit_json.assert_called_once_with(msg="No matching instances found", changed=False)


@patch(module_path + ".ensure_instance_state")
@patch(module_path + ".describe_instances")
@patch(module_path + ".describe_default_subnet")
@patch(module_path + ".AnsibleAWSModule")
def test_main_omitted_instance_ids_uses_name_filter(
    m_module_cls, m_describe_default_subnet, m_describe_instances, m_ensure_instance_state
):
    module = MagicMock()
    module.params = _module_params(name="my-instance")
    module.exit_json.side_effect = SystemExit(0)
    m_module_cls.return_value = module
    m_describe_default_subnet.return_value = ["subnet-default"]
    m_describe_instances.return_value = [{"Instances": [{"InstanceId": "i-named"}]}]
    m_ensure_instance_state.return_value = {"changed": True}

    with pytest.raises(SystemExit):
        ec2_instance.main()

    expected_filters = {
        "subnet-id": ["subnet-default"],
        "tag:Name": ["my-instance"],
        "instance-state-name": ["pending", "running", "stopping", "stopped"],
    }
    m_ensure_instance_state.assert_called_once_with(module.client.return_value, module, "absent", expected_filters)
