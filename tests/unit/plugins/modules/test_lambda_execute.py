# -*- coding: utf-8 -*-

# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

import contextlib
import io
import json
from unittest.mock import MagicMock
from unittest.mock import patch

import pytest

from ansible.module_utils import basic
from ansible.module_utils.common.text.converters import to_bytes

from ansible_collections.amazon.aws.plugins.modules import lambda_execute

try:
    from ansible.module_utils.testing import patch_module_args
except ImportError:  # ansible-core < 2.19

    @contextlib.contextmanager
    def patch_module_args(args):
        with patch.object(basic, "_ANSIBLE_ARGS", to_bytes(json.dumps({"ANSIBLE_MODULE_ARGS": args}))):
            yield


module_name = "ansible_collections.amazon.aws.plugins.modules.lambda_execute"


@pytest.fixture(name="lambda_client")
def fixture_lambda_client():
    client = MagicMock()
    client.invoke.return_value = {
        "StatusCode": 200,
        "Payload": io.BytesIO(b'{"ok": true}'),
    }
    with patch(f"{module_name}.AnsibleAWSModule.client", return_value=client):
        with patch(f"{module_name}.wait_for_lambda"):
            yield client


def run_module(capfd, args):
    with patch_module_args(args):
        with pytest.raises(SystemExit):
            lambda_execute.main()
    out, _err = capfd.readouterr()
    return json.loads(out)


@pytest.mark.parametrize(
    "payload,expected",
    [
        ({"foo": "bar"}, {"foo": "bar"}),
        ([1, 2, {"foo": "bar"}], [1, 2, {"foo": "bar"}]),
        ('{"foo": "bar"}', {"foo": "bar"}),
        ("foo=bar", {"foo": "bar"}),
    ],
)
def test_payload_is_sent(capfd, lambda_client, payload, expected):
    result = run_module(capfd, {"name": "test-function", "payload": payload})

    assert not result.get("failed"), result
    lambda_client.invoke.assert_called_once()
    assert json.loads(lambda_client.invoke.call_args.kwargs["Payload"]) == expected


@pytest.mark.parametrize("args", [{}, {"payload": {}}, {"payload": []}])
def test_empty_payload_is_not_sent(capfd, lambda_client, args):
    result = run_module(capfd, {"name": "test-function", **args})

    assert not result.get("failed"), result
    lambda_client.invoke.assert_called_once()
    assert "Payload" not in lambda_client.invoke.call_args.kwargs


def test_invalid_payload_fails(capfd, lambda_client):
    result = run_module(capfd, {"name": "test-function", "payload": 5})

    assert result.get("failed")
    lambda_client.invoke.assert_not_called()
