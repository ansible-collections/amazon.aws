# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

from unittest.mock import MagicMock
from unittest.mock import sentinel

import pytest

from ansible_collections.amazon.aws.plugins.modules import ec2_instance


@pytest.fixture(name="ec2_instance_module")
def fixture_ec2_instance_module(monkeypatch):
    # Stub the AWS calls so only handle_existing() itself runs.
    monkeypatch.setattr(ec2_instance, "ensure_ec2_tags", MagicMock(return_value=False))
    monkeypatch.setattr(ec2_instance, "change_instance_metadata_options", MagicMock(return_value=False))
    monkeypatch.setattr(ec2_instance, "diff_instance_and_params", MagicMock(return_value=[]))
    monkeypatch.setattr(ec2_instance, "modify_ec2_instance_attribute", MagicMock())
    monkeypatch.setattr(ec2_instance, "add_or_update_instance_profile", MagicMock(return_value=False))
    monkeypatch.setattr(ec2_instance, "change_network_attachments", MagicMock(return_value=False))
    monkeypatch.setattr(ec2_instance, "find_instances", MagicMock(return_value=[{"InstanceId": "i-123"}]))
    monkeypatch.setattr(ec2_instance, "pretty_instance", lambda instance: instance)
    monkeypatch.setattr(ec2_instance, "ensure_instance_state", MagicMock(return_value={"changed": False}))
    monkeypatch.setattr(ec2_instance, "build_run_instance_spec", MagicMock(return_value=sentinel.SPEC))
    return ec2_instance


@pytest.fixture(name="ansible_aws_module")
def fixture_ansible_aws_module():
    module = MagicMock()
    module.params = {"tags": None, "purge_tags": True, "name": None, "iam_instance_profile": None}
    return module


def test_handle_existing_returns_spec_in_check_mode(ec2_instance_module, ansible_aws_module):
    ansible_aws_module.check_mode = True
    existing_matches = [{"InstanceId": "i-123"}]

    result = ec2_instance_module.handle_existing(sentinel.CLIENT, ansible_aws_module, existing_matches, "running", None)

    assert result["spec"] is sentinel.SPEC
    ec2_instance_module.build_run_instance_spec.assert_called_once_with(sentinel.CLIENT, ansible_aws_module, 1)


def test_handle_existing_has_no_spec_outside_check_mode(ec2_instance_module, ansible_aws_module):
    ansible_aws_module.check_mode = False
    existing_matches = [{"InstanceId": "i-123"}]

    result = ec2_instance_module.handle_existing(sentinel.CLIENT, ansible_aws_module, existing_matches, "running", None)

    assert "spec" not in result
    ec2_instance_module.build_run_instance_spec.assert_not_called()
