# (c) 2026 Red Hat Inc.
#
# This file is part of Ansible
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

from unittest.mock import MagicMock
from unittest.mock import patch

import pytest

from ansible_collections.amazon.aws.plugins.modules import ec2_instance

MODULE_PATH = "ansible_collections.amazon.aws.plugins.modules.ec2_instance"


@pytest.fixture(name="ansible_aws_module")
def fixture_ansible_aws_module():
    module = MagicMock()
    module.params = {}
    module.check_mode = False
    module.fail_json.side_effect = SystemExit(1)
    module.fail_json_aws.side_effect = SystemExit(1)
    return module


@patch(MODULE_PATH + ".describe_default_subnet")
def test_build_network_filters_default_subnet_wrapped_in_list(m_describe_default_subnet, ansible_aws_module):
    client = MagicMock()
    m_describe_default_subnet.return_value = "subnet-0123456789abcdef0"

    filters = ec2_instance.build_network_filters(client, ansible_aws_module)

    assert filters == {"subnet-id": ["subnet-0123456789abcdef0"]}
    assert isinstance(filters["subnet-id"], list)
    m_describe_default_subnet.assert_called_once_with(client, ansible_aws_module)


@pytest.mark.parametrize("subnet_id", ["subnet-5ca1ab1e", "subnet-0123456789abcdef0"])
def test_build_network_filters_valid_vpc_subnet_id(ansible_aws_module, subnet_id):
    client = MagicMock()
    ansible_aws_module.params["vpc_subnet_id"] = subnet_id

    filters = ec2_instance.build_network_filters(client, ansible_aws_module)

    assert filters == {"subnet-id": [subnet_id]}


def test_build_network_filters_network_interfaces_ids(ansible_aws_module):
    client = MagicMock()
    ansible_aws_module.params["network_interfaces_ids"] = [{"id": "eni-12345678"}, "eni-87654321"]

    filters = ec2_instance.build_network_filters(client, ansible_aws_module)

    assert filters == {"network-interface.network-interface-id": ["eni-12345678", "eni-87654321"]}


@pytest.mark.parametrize(
    "invalid_subnet_id",
    [
        "{'changed': True, 'subnet': {'id': 'subnet-0123456789abcdef0'}}",
        "vpc-12345678",
        "my-subnet-name",
        "subnet-",
        "subnet-1234",
        "subnet-zzzzzzzz",
        "subnet-0123456789abcdef01",
        "subnet-5ca1ab1e\n",
        "subnet-0123456789abcdef0\n",
        {"id": "subnet-0123456789abcdef0"},
        ["subnet-0123456789abcdef0"],
        12345,
        True,
    ],
)
def test_build_network_filters_invalid_vpc_subnet_id(ansible_aws_module, invalid_subnet_id):
    client = MagicMock()
    ansible_aws_module.params["vpc_subnet_id"] = invalid_subnet_id

    with pytest.raises(SystemExit):
        ec2_instance.build_network_filters(client, ansible_aws_module)

    ansible_aws_module.fail_json.assert_called_once()
    msg = ansible_aws_module.fail_json.call_args.kwargs["msg"]
    assert "Invalid vpc_subnet_id" in msg


@pytest.mark.parametrize("falsy_invalid", [0, False, [], {}])
def test_validate_subnet_ids_rejects_falsy_non_string(ansible_aws_module, falsy_invalid):
    ansible_aws_module.params["vpc_subnet_id"] = falsy_invalid

    with pytest.raises(SystemExit):
        ec2_instance.validate_subnet_ids(ansible_aws_module)

    ansible_aws_module.fail_json.assert_called_once()
    msg = ansible_aws_module.fail_json.call_args.kwargs["msg"]
    assert "Invalid vpc_subnet_id" in msg


@pytest.mark.parametrize("subnet_id", [None, ""])
def test_validate_subnet_ids_empty_or_none(ansible_aws_module, subnet_id):
    ansible_aws_module.params["vpc_subnet_id"] = subnet_id

    ec2_instance.validate_subnet_ids(ansible_aws_module)

    ansible_aws_module.fail_json.assert_not_called()


def test_validate_subnet_ids_network_and_network_interfaces(ansible_aws_module):
    ansible_aws_module.params["network"] = {"subnet_id": "subnet-5ca1ab1e"}
    ansible_aws_module.params["network_interfaces"] = ["not-a-dict", {"subnet_id": "subnet-0123456789abcdef0"}]

    ec2_instance.validate_subnet_ids(ansible_aws_module)
    ansible_aws_module.fail_json.assert_not_called()

    ansible_aws_module.params["network"] = {"subnet_id": "invalid-network-subnet"}
    with pytest.raises(SystemExit):
        ec2_instance.validate_subnet_ids(ansible_aws_module)
    assert "Invalid network.subnet_id" in ansible_aws_module.fail_json.call_args.kwargs["msg"]

    ansible_aws_module.fail_json.reset_mock()
    ansible_aws_module.params["network"] = None
    ansible_aws_module.params["network_interfaces"] = [{"subnet_id": "subnet-5ca1ab1e"}, {"subnet_id": "bad-subnet"}]
    with pytest.raises(SystemExit):
        ec2_instance.validate_subnet_ids(ansible_aws_module)
    assert "Invalid network_interfaces[1].subnet_id" in ansible_aws_module.fail_json.call_args.kwargs["msg"]


def test_validate_subnet_ids_truncation_boundary(ansible_aws_module):
    value_64 = "x" * 64
    ansible_aws_module.params["vpc_subnet_id"] = value_64
    with pytest.raises(SystemExit):
        ec2_instance.validate_subnet_ids(ansible_aws_module)
    msg_64 = ansible_aws_module.fail_json.call_args.kwargs["msg"]
    assert f"'{value_64}'" in msg_64
    assert "..." not in msg_64

    ansible_aws_module.fail_json.reset_mock()
    value_65 = "x" * 65
    ansible_aws_module.params["vpc_subnet_id"] = value_65
    with pytest.raises(SystemExit):
        ec2_instance.validate_subnet_ids(ansible_aws_module)
    msg_65 = ansible_aws_module.fail_json.call_args.kwargs["msg"]
    assert f"'{value_65[:61]}...'" in msg_65


@pytest.mark.parametrize(
    ("params", "expected_fragment"),
    [
        ({"vpc_subnet_id": "invalid-subnet", "state": "absent"}, "Invalid vpc_subnet_id"),
        ({"network": {"subnet_id": "invalid-subnet"}, "state": "absent"}, "Invalid network.subnet_id"),
        (
            {"network_interfaces": [{"subnet_id": "invalid-subnet"}], "state": "absent"},
            "Invalid network_interfaces[0].subnet_id",
        ),
    ],
)
@patch(MODULE_PATH + ".AnsibleAWSModule")
def test_main_fails_fast_on_invalid_subnet_id(m_module_cls, ansible_aws_module, params, expected_fragment):
    ansible_aws_module.params = params
    m_module_cls.return_value = ansible_aws_module

    with pytest.raises(SystemExit):
        ec2_instance.main()

    ansible_aws_module.fail_json.assert_called_once()
    assert expected_fragment in ansible_aws_module.fail_json.call_args.kwargs["msg"]
    ansible_aws_module.client.assert_not_called()


def test_validate_filters_direct_branches(ansible_aws_module):
    ec2_instance.validate_filters(ansible_aws_module, [])
    ec2_instance.validate_filters(ansible_aws_module, [{"Name": "tag:Name", "Values": [123, True, None]}])
    ec2_instance.validate_filters(ansible_aws_module, [{"Name": "tag:Name", "Values": 123}])
    ansible_aws_module.fail_json.assert_not_called()

    with pytest.raises(SystemExit):
        ec2_instance.validate_filters(ansible_aws_module, [{"Name": "tag:Name", "Values": "a" * 256}])
    assert "tag:Name" in ansible_aws_module.fail_json.call_args.kwargs["msg"]

    ansible_aws_module.fail_json.reset_mock()
    with pytest.raises(SystemExit):
        ec2_instance.validate_filters(ansible_aws_module, [{"Name": "tag:Env", "Values": ("ok", "b" * 256)}])
    assert "tag:Env" in ansible_aws_module.fail_json.call_args.kwargs["msg"]


@patch(MODULE_PATH + ".describe_instances")
def test_find_instances_by_ids_and_missing_filters(m_describe_instances, ansible_aws_module):
    client = MagicMock()
    m_describe_instances.return_value = [{"Instances": [{"InstanceId": "i-0123456789abcdef0"}]}]

    instances = ec2_instance.find_instances(client, ansible_aws_module, ids=["i-0123456789abcdef0"])
    assert instances == [{"InstanceId": "i-0123456789abcdef0"}]
    m_describe_instances.assert_called_once_with(client, InstanceIds=["i-0123456789abcdef0"])

    with pytest.raises(SystemExit):
        ec2_instance.find_instances(client, ansible_aws_module, filters=None)
    ansible_aws_module.fail_json.assert_called_once_with(msg="No filters provided when they were required")


@patch(MODULE_PATH + ".describe_instances")
def test_find_instances_filter_value_at_max_length(m_describe_instances, ansible_aws_module):
    client = MagicMock()
    m_describe_instances.return_value = [{"Instances": [{"InstanceId": "i-0123456789abcdef0"}]}]
    max_len_value = "a" * 255

    instances = ec2_instance.find_instances(
        client,
        ansible_aws_module,
        filters={"tag:My_Tag": [max_len_value], "subnet_id": ["subnet-5ca1ab1e"]},
    )

    assert instances == [{"InstanceId": "i-0123456789abcdef0"}]
    ansible_aws_module.fail_json.assert_not_called()
    m_describe_instances.assert_called_once_with(
        client,
        Filters=[
            {"Name": "tag:My_Tag", "Values": [max_len_value]},
            {"Name": "subnet-id", "Values": ["subnet-5ca1ab1e"]},
        ],
    )


@patch(MODULE_PATH + ".describe_instances")
def test_find_instances_filter_value_exceeds_max_length(m_describe_instances, ansible_aws_module):
    client = MagicMock()
    too_long_value = "a" * 256

    with pytest.raises(SystemExit):
        ec2_instance.find_instances(client, ansible_aws_module, filters={"tag:My_Tag": ["short", too_long_value]})

    ansible_aws_module.fail_json.assert_called_once()
    msg = ansible_aws_module.fail_json.call_args.kwargs["msg"]
    assert "tag:My_Tag" in msg
    assert "255" in msg
    m_describe_instances.assert_not_called()


@patch(MODULE_PATH + ".describe_instances")
def test_find_instances_string_filter_value_exceeds_max_length(m_describe_instances, ansible_aws_module):
    client = MagicMock()
    too_long_value = "{'changed': True, 'data': '" + ("x" * 260) + "'}"

    with pytest.raises(SystemExit):
        ec2_instance.find_instances(client, ansible_aws_module, filters={"subnet_id": too_long_value})

    ansible_aws_module.fail_json.assert_called_once()
    msg = ansible_aws_module.fail_json.call_args.kwargs["msg"]
    assert "subnet-id" in msg
    assert "255" in msg
    m_describe_instances.assert_not_called()
