# (c) 2026 Red Hat Inc.
#
# This file is part of Ansible
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

from unittest.mock import MagicMock
from unittest.mock import patch

from ansible_collections.amazon.aws.plugins.modules.ec2_vpc_endpoint_service_configuration import build_modify_params
from ansible_collections.amazon.aws.plugins.modules.ec2_vpc_endpoint_service_configuration import ensure_absent
from ansible_collections.amazon.aws.plugins.modules.ec2_vpc_endpoint_service_configuration import ensure_present
from ansible_collections.amazon.aws.plugins.modules.ec2_vpc_endpoint_service_configuration import list_changes

mod_name = "ansible_collections.amazon.aws.plugins.modules.ec2_vpc_endpoint_service_configuration"

SERVICE_ID = "vpce-svc-0abcd1234efgh5678"
NLB_1 = "arn:aws:elasticloadbalancing:us-east-1:123456789012:loadbalancer/net/nlb1/aaaa"
NLB_2 = "arn:aws:elasticloadbalancing:us-east-1:123456789012:loadbalancer/net/nlb2/bbbb"


def _module(params=None, check_mode=False):
    module = MagicMock()
    base = {
        "state": "present",
        "service_id": None,
        "acceptance_required": None,
        "network_load_balancer_arns": None,
        "gateway_load_balancer_arns": None,
        "supported_ip_address_types": None,
        "private_dns_name": None,
        "tags": None,
        "purge_tags": True,
    }
    if params:
        base.update(params)
    module.params = base
    module.check_mode = check_mode
    module.fail_json.side_effect = SystemExit(1)
    module.exit_json.side_effect = SystemExit(0)
    return module


def _config(**overrides):
    config = {
        "ServiceId": SERVICE_ID,
        "ServiceName": "com.amazonaws.vpce.us-east-1." + SERVICE_ID,
        "ServiceState": "Available",
        "AcceptanceRequired": True,
        "ManagesVpcEndpoints": False,
        "NetworkLoadBalancerArns": [NLB_1],
        "Tags": [],
    }
    config.update(overrides)
    return config


# ---------------------------------------------------------------------------
# list_changes / build_modify_params
# ---------------------------------------------------------------------------
def test_list_changes_unmanaged_when_none():
    assert list_changes(None, [NLB_1]) == {"add": [], "remove": []}


def test_list_changes_add_and_remove():
    result = list_changes([NLB_2], [NLB_1])
    assert result == {"add": [NLB_2], "remove": [NLB_1]}


def test_build_modify_params_no_changes():
    module = _module({"service_id": SERVICE_ID, "acceptance_required": True, "network_load_balancer_arns": [NLB_1]})
    assert build_modify_params(module, _config()) == {}


def test_build_modify_params_add_nlb():
    module = _module({"service_id": SERVICE_ID, "network_load_balancer_arns": [NLB_1, NLB_2]})
    params = build_modify_params(module, _config())
    assert params == {"AddNetworkLoadBalancerArns": [NLB_2]}


def test_build_modify_params_remove_nlb():
    module = _module({"service_id": SERVICE_ID, "network_load_balancer_arns": [NLB_2]})
    params = build_modify_params(module, _config())
    assert params["AddNetworkLoadBalancerArns"] == [NLB_2]
    assert params["RemoveNetworkLoadBalancerArns"] == [NLB_1]


def test_build_modify_params_toggle_acceptance():
    module = _module({"service_id": SERVICE_ID, "acceptance_required": False})
    assert build_modify_params(module, _config()) == {"AcceptanceRequired": False}


def test_build_modify_params_remove_private_dns():
    module = _module({"service_id": SERVICE_ID, "private_dns_name": ""})
    params = build_modify_params(module, _config(PrivateDnsName="example.com"))
    assert params == {"RemovePrivateDnsName": True}


# ---------------------------------------------------------------------------
# create (state=present, no service_id)
# ---------------------------------------------------------------------------
@patch(mod_name + ".create_vpc_endpoint_service_configuration")
def test_create_service(m_create):
    conn = MagicMock()
    module = _module({"network_load_balancer_arns": [NLB_1], "acceptance_required": True})
    m_create.return_value = _config()

    try:
        ensure_present(conn, module)
    except SystemExit:
        pass

    m_create.assert_called_once()
    kwargs = m_create.call_args.kwargs
    assert kwargs["NetworkLoadBalancerArns"] == [NLB_1]
    assert kwargs["AcceptanceRequired"] is True
    result = module.exit_json.call_args[1]
    assert result["changed"] is True
    assert result["service_configuration"]["service_id"] == SERVICE_ID


@patch(mod_name + ".create_vpc_endpoint_service_configuration")
def test_create_without_lb_fails(m_create):
    conn = MagicMock()
    module = _module({})

    try:
        ensure_present(conn, module)
    except SystemExit:
        pass

    m_create.assert_not_called()
    module.fail_json.assert_called_once()
    assert "At least one of" in module.fail_json.call_args[1]["msg"]


@patch(mod_name + ".create_vpc_endpoint_service_configuration")
def test_create_check_mode(m_create):
    conn = MagicMock()
    module = _module({"network_load_balancer_arns": [NLB_1]}, check_mode=True)

    try:
        ensure_present(conn, module)
    except SystemExit:
        pass

    m_create.assert_not_called()
    assert module.exit_json.call_args[1]["changed"] is True


# ---------------------------------------------------------------------------
# modify (state=present, service_id)
# ---------------------------------------------------------------------------
@patch(mod_name + ".modify_vpc_endpoint_service_configuration")
@patch(mod_name + ".describe_vpc_endpoint_service_configurations")
def test_modify_adds_lb(m_describe, m_modify):
    conn = MagicMock()
    module = _module({"service_id": SERVICE_ID, "network_load_balancer_arns": [NLB_1, NLB_2]})
    m_describe.side_effect = [[_config()], [_config(NetworkLoadBalancerArns=[NLB_1, NLB_2])]]

    try:
        ensure_present(conn, module)
    except SystemExit:
        pass

    m_modify.assert_called_once_with(conn, ServiceId=SERVICE_ID, AddNetworkLoadBalancerArns=[NLB_2])
    assert module.exit_json.call_args[1]["changed"] is True


@patch(mod_name + ".ensure_ec2_tags")
@patch(mod_name + ".modify_vpc_endpoint_service_configuration")
@patch(mod_name + ".describe_vpc_endpoint_service_configurations")
def test_modify_noop(m_describe, m_modify, m_tags):
    conn = MagicMock()
    module = _module({"service_id": SERVICE_ID, "acceptance_required": True, "network_load_balancer_arns": [NLB_1]})
    m_describe.return_value = [_config()]

    try:
        ensure_present(conn, module)
    except SystemExit:
        pass

    m_modify.assert_not_called()
    m_tags.assert_not_called()
    assert module.exit_json.call_args[1]["changed"] is False


@patch(mod_name + ".modify_vpc_endpoint_service_configuration")
@patch(mod_name + ".describe_vpc_endpoint_service_configurations")
def test_modify_check_mode_no_api_call(m_describe, m_modify):
    conn = MagicMock()
    module = _module({"service_id": SERVICE_ID, "acceptance_required": False}, check_mode=True)
    m_describe.return_value = [_config()]

    try:
        ensure_present(conn, module)
    except SystemExit:
        pass

    m_modify.assert_not_called()
    assert module.exit_json.call_args[1]["changed"] is True


@patch(mod_name + ".describe_vpc_endpoint_service_configurations")
def test_modify_missing_service_fails(m_describe):
    conn = MagicMock()
    module = _module({"service_id": SERVICE_ID, "acceptance_required": False})
    m_describe.return_value = []

    try:
        ensure_present(conn, module)
    except SystemExit:
        pass

    module.fail_json.assert_called_once()
    assert "not found" in module.fail_json.call_args[1]["msg"]


# ---------------------------------------------------------------------------
# delete (state=absent)
# ---------------------------------------------------------------------------
@patch(mod_name + ".delete_vpc_endpoint_service_configurations")
@patch(mod_name + ".describe_vpc_endpoint_service_configurations")
def test_delete_existing(m_describe, m_delete):
    conn = MagicMock()
    module = _module({"state": "absent", "service_id": SERVICE_ID})
    m_describe.return_value = [_config()]
    m_delete.return_value = []

    try:
        ensure_absent(conn, module)
    except SystemExit:
        pass

    m_delete.assert_called_once_with(conn, service_ids=[SERVICE_ID])
    assert module.exit_json.call_args[1]["changed"] is True


@patch(mod_name + ".delete_vpc_endpoint_service_configurations")
@patch(mod_name + ".describe_vpc_endpoint_service_configurations")
def test_delete_missing_is_noop(m_describe, m_delete):
    conn = MagicMock()
    module = _module({"state": "absent", "service_id": SERVICE_ID})
    m_describe.return_value = []

    try:
        ensure_absent(conn, module)
    except SystemExit:
        pass

    m_delete.assert_not_called()
    assert module.exit_json.call_args[1]["changed"] is False


@patch(mod_name + ".delete_vpc_endpoint_service_configurations")
@patch(mod_name + ".describe_vpc_endpoint_service_configurations")
def test_delete_check_mode(m_describe, m_delete):
    conn = MagicMock()
    module = _module({"state": "absent", "service_id": SERVICE_ID}, check_mode=True)
    m_describe.return_value = [_config()]

    try:
        ensure_absent(conn, module)
    except SystemExit:
        pass

    m_delete.assert_not_called()
    assert module.exit_json.call_args[1]["changed"] is True


@patch(mod_name + ".delete_vpc_endpoint_service_configurations")
@patch(mod_name + ".describe_vpc_endpoint_service_configurations")
def test_delete_unsuccessful_fails(m_describe, m_delete):
    conn = MagicMock()
    module = _module({"state": "absent", "service_id": SERVICE_ID})
    m_describe.return_value = [_config()]
    m_delete.return_value = [{"ResourceId": SERVICE_ID, "Error": {"Code": "Boom", "Message": "nope"}}]

    try:
        ensure_absent(conn, module)
    except SystemExit:
        pass

    module.fail_json.assert_called_once()
    assert module.fail_json.call_args[1]["unsuccessful"][0]["resource_id"] == SERVICE_ID
