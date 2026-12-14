# (c) 2026 Red Hat Inc.
#
# This file is part of Ansible
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

from unittest.mock import MagicMock
from unittest.mock import patch

from ansible_collections.amazon.aws.plugins.modules.ec2_vpc_endpoint_connection import ensure_connection_state

mod_name = "ansible_collections.amazon.aws.plugins.modules.ec2_vpc_endpoint_connection"

SERVICE_ID = "vpce-svc-0abcd1234efgh5678"
ENDPOINT_ID = "vpce-0fedcba9876543210"
ENDPOINT_ID_2 = "vpce-0123456789abcdef0"


def _module(action, endpoint_ids=None, check_mode=False, wait=False, wait_timeout=320):
    module = MagicMock()
    module.params = {
        "service_id": SERVICE_ID,
        "vpc_endpoint_ids": endpoint_ids or [ENDPOINT_ID],
        "action": action,
        "wait": wait,
        "wait_timeout": wait_timeout,
    }
    module.check_mode = check_mode
    module.fail_json.side_effect = SystemExit(1)
    return module


def _connection(state, endpoint_id=ENDPOINT_ID):
    return {
        "ServiceId": SERVICE_ID,
        "VpcEndpointId": endpoint_id,
        "VpcEndpointOwner": "123456789012",
        "VpcEndpointState": state,
    }


def _assert_describe_filtered(m_describe, endpoint_ids):
    kwargs = m_describe.call_args.kwargs
    assert {"Name": "service-id", "Values": [SERVICE_ID]} in kwargs["Filters"]
    assert {"Name": "vpc-endpoint-id", "Values": endpoint_ids} in kwargs["Filters"]


@patch(mod_name + ".accept_vpc_endpoint_connections")
@patch(mod_name + ".describe_vpc_endpoint_connections")
def test_accept_pending_connection(m_describe, m_accept):
    conn = MagicMock()
    module = _module("accept")
    # First describe: pendingAcceptance, second describe (after accept): available
    m_describe.side_effect = [[_connection("pendingAcceptance")], [_connection("available")]]
    m_accept.return_value = []

    ensure_connection_state(conn, module)

    m_accept.assert_called_once_with(conn, ServiceId=SERVICE_ID, VpcEndpointIds=[ENDPOINT_ID])
    _assert_describe_filtered(m_describe, [ENDPOINT_ID])
    kwargs = module.exit_json.call_args[1]
    assert kwargs["changed"] is True
    assert kwargs["vpc_endpoint_connections"][0]["vpc_endpoint_state"] == "available"


@patch(mod_name + ".accept_vpc_endpoint_connections")
@patch(mod_name + ".describe_vpc_endpoint_connections")
def test_accept_already_accepted_is_noop(m_describe, m_accept):
    conn = MagicMock()
    module = _module("accept")
    m_describe.return_value = [_connection("available")]

    ensure_connection_state(conn, module)

    m_accept.assert_not_called()
    kwargs = module.exit_json.call_args[1]
    assert kwargs["changed"] is False


@patch(mod_name + ".accept_vpc_endpoint_connections")
@patch(mod_name + ".describe_vpc_endpoint_connections")
def test_accept_pending_transitional_is_noop(m_describe, m_accept):
    conn = MagicMock()
    module = _module("accept")
    m_describe.return_value = [_connection("pending")]

    ensure_connection_state(conn, module)

    m_accept.assert_not_called()
    kwargs = module.exit_json.call_args[1]
    assert kwargs["changed"] is False


@patch(mod_name + ".reject_vpc_endpoint_connections")
@patch(mod_name + ".describe_vpc_endpoint_connections")
def test_reject_pending_connection(m_describe, m_reject):
    conn = MagicMock()
    module = _module("reject")
    m_describe.side_effect = [[_connection("pendingAcceptance")], [_connection("rejected")]]
    m_reject.return_value = []

    ensure_connection_state(conn, module)

    m_reject.assert_called_once_with(conn, ServiceId=SERVICE_ID, VpcEndpointIds=[ENDPOINT_ID])
    kwargs = module.exit_json.call_args[1]
    assert kwargs["changed"] is True


@patch(mod_name + ".reject_vpc_endpoint_connections")
@patch(mod_name + ".describe_vpc_endpoint_connections")
def test_reject_available_connection(m_describe, m_reject):
    conn = MagicMock()
    module = _module("reject")
    m_describe.side_effect = [[_connection("available")], [_connection("rejected")]]
    m_reject.return_value = []

    ensure_connection_state(conn, module)

    m_reject.assert_called_once_with(conn, ServiceId=SERVICE_ID, VpcEndpointIds=[ENDPOINT_ID])
    kwargs = module.exit_json.call_args[1]
    assert kwargs["changed"] is True
    assert kwargs["vpc_endpoint_connections"][0]["vpc_endpoint_state"] == "rejected"


@patch(mod_name + ".reject_vpc_endpoint_connections")
@patch(mod_name + ".describe_vpc_endpoint_connections")
def test_reject_already_rejected_is_noop(m_describe, m_reject):
    conn = MagicMock()
    module = _module("reject")
    m_describe.return_value = [_connection("rejected")]

    ensure_connection_state(conn, module)

    m_reject.assert_not_called()
    kwargs = module.exit_json.call_args[1]
    assert kwargs["changed"] is False


@patch(mod_name + ".accept_vpc_endpoint_connections")
@patch(mod_name + ".describe_vpc_endpoint_connections")
def test_accept_check_mode_reports_change_without_api_call(m_describe, m_accept):
    conn = MagicMock()
    module = _module("accept", check_mode=True)
    m_describe.return_value = [_connection("pendingAcceptance")]

    ensure_connection_state(conn, module)

    m_accept.assert_not_called()
    # Only the initial describe should have been made (no re-describe after action).
    assert m_describe.call_count == 1
    kwargs = module.exit_json.call_args[1]
    assert kwargs["changed"] is True


@patch(mod_name + ".accept_vpc_endpoint_connections")
@patch(mod_name + ".describe_vpc_endpoint_connections")
def test_accept_unsuccessful_fails(m_describe, m_accept):
    conn = MagicMock()
    module = _module("accept")
    m_describe.return_value = [_connection("pendingAcceptance")]
    m_accept.return_value = [{"ResourceId": ENDPOINT_ID, "Error": {"Code": "Boom", "Message": "nope"}}]

    try:
        ensure_connection_state(conn, module)
    except SystemExit:
        pass

    module.fail_json.assert_called_once()
    assert "unsuccessful" in module.fail_json.call_args[1]
    # The reported keys are snake_cased for consistency with the rest of the output.
    assert module.fail_json.call_args[1]["unsuccessful"][0]["resource_id"] == ENDPOINT_ID
    module.exit_json.assert_not_called()


@patch(mod_name + ".time.sleep")
@patch(mod_name + ".accept_vpc_endpoint_connections")
@patch(mod_name + ".describe_vpc_endpoint_connections")
def test_accept_wait_retries_transient_failure(m_describe, m_accept, m_sleep):
    conn = MagicMock()
    module = _module("accept", wait=True)
    m_describe.side_effect = [[_connection("pendingAcceptance")], [_connection("available")]]
    # First attempt reports the endpoint as still provisioning, the retry succeeds.
    m_accept.side_effect = [
        [{"ResourceId": ENDPOINT_ID, "Error": {"Code": "Provisioning", "Message": "still provisioning"}}],
        [],
    ]

    ensure_connection_state(conn, module)

    assert m_accept.call_count == 2
    m_accept.assert_called_with(conn, ServiceId=SERVICE_ID, VpcEndpointIds=[ENDPOINT_ID])
    m_sleep.assert_called_once()
    module.fail_json.assert_not_called()
    kwargs = module.exit_json.call_args[1]
    assert kwargs["changed"] is True
    assert kwargs["vpc_endpoint_connections"][0]["vpc_endpoint_state"] == "available"


@patch(mod_name + ".accept_vpc_endpoint_connections")
@patch(mod_name + ".describe_vpc_endpoint_connections")
def test_accept_missing_endpoint_fails(m_describe, m_accept):
    conn = MagicMock()
    module = _module("accept", endpoint_ids=["vpce-doesnotexist"])
    m_describe.return_value = [_connection("pendingAcceptance")]

    try:
        ensure_connection_state(conn, module)
    except SystemExit:
        pass

    m_accept.assert_not_called()
    module.fail_json.assert_called_once()
    assert "No connection found" in module.fail_json.call_args[1]["msg"]
    module.exit_json.assert_not_called()


@patch(mod_name + ".accept_vpc_endpoint_connections")
@patch(mod_name + ".describe_vpc_endpoint_connections")
def test_accept_rejected_connection_fails(m_describe, m_accept):
    conn = MagicMock()
    module = _module("accept")
    m_describe.return_value = [_connection("rejected")]

    try:
        ensure_connection_state(conn, module)
    except SystemExit:
        pass

    m_accept.assert_not_called()
    module.fail_json.assert_called_once()
    assert "cannot be accepted" in module.fail_json.call_args[1]["msg"]
    module.exit_json.assert_not_called()


@patch(mod_name + ".accept_vpc_endpoint_connections")
@patch(mod_name + ".describe_vpc_endpoint_connections")
def test_accept_mixed_batch_accepts_only_pending(m_describe, m_accept):
    conn = MagicMock()
    module = _module("accept", endpoint_ids=[ENDPOINT_ID, ENDPOINT_ID_2])
    m_describe.side_effect = [
        [_connection("pendingAcceptance"), _connection("available", ENDPOINT_ID_2)],
        [_connection("available"), _connection("available", ENDPOINT_ID_2)],
    ]
    m_accept.return_value = []

    ensure_connection_state(conn, module)

    m_accept.assert_called_once_with(conn, ServiceId=SERVICE_ID, VpcEndpointIds=[ENDPOINT_ID])
    _assert_describe_filtered(m_describe, [ENDPOINT_ID, ENDPOINT_ID_2])
    kwargs = module.exit_json.call_args[1]
    assert kwargs["changed"] is True
    assert len(kwargs["vpc_endpoint_connections"]) == 2
