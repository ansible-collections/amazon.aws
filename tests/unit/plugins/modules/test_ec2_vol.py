# This file is part of Ansible
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

from unittest.mock import MagicMock

import pytest

from ansible.module_utils import basic

from ansible_collections.amazon.aws.plugins.modules import ec2_vol

from . import utils


@pytest.mark.parametrize(
    "volume_type, iops, throughput, error",
    [
        ("gp3a", 1000, 125, None),
        ("gp3a", 80000, 2000, None),
        ("gp3a", 0, 125, "between 1000 and 80000"),
        ("gp3a", 999, 125, "between 1000 and 80000"),
        ("gp3a", 80001, 125, "between 1000 and 80000"),
        ("gp3a", 3000, 0, "between 125 and 2000"),
        ("gp3a", 3000, 124, "between 125 and 2000"),
        ("gp3a", 8000, 2001, "between 125 and 2000"),
        ("gp3", 1000, 125, "between 3000 and 80000"),
        ("gp3", 3000, 125, None),
    ],
)
def test_volume_performance(mocker, volume_type, iops, throughput, error):
    params = dict(volume_type=volume_type, volume_size=160, zone="us-east-1a", iops=iops, throughput=throughput)
    mocker.patch.object(basic, "_load_params", return_value=dict(params, _ansible_check_mode=True))
    mocker.patch.object(basic.AnsibleModule, "exit_json", utils.exit_json)
    mocker.patch.object(basic.AnsibleModule, "fail_json", utils.fail_json)
    client = mocker.patch.object(ec2_vol.AnsibleAWSModule, "client")

    with pytest.raises(utils.AnsibleFailJson if error else utils.AnsibleExitJson) as exc:
        ec2_vol.main()

    result = exc.value.args[0]
    if error:
        assert error in result["msg"]
        client.assert_not_called()
    else:
        assert result["changed"]
        client.return_value.create_volume.assert_not_called()


@pytest.mark.parametrize("iops, expected", [(None, 3000), (1000, 1000)])
def test_create_gp3a(mocker, iops, expected):
    module = MagicMock(check_mode=False)
    module.params = dict(volume_type="gp3a", volume_size=10, encrypted=True, iops=iops, throughput=150)
    client = MagicMock()
    client.create_volume.return_value = {"VolumeId": "vol-123"}
    mocker.patch.object(ec2_vol, "get_volume", side_effect=[None, {"volume_id": "vol-123"}])
    mocker.patch.object(ec2_vol, "wait_for_resource_state")

    _, changed = ec2_vol.create_volume(module, client, "us-east-1a")

    assert changed
    client.create_volume.assert_called_once_with(
        AvailabilityZone="us-east-1a", Encrypted=True, VolumeType="gp3a", Size=10, Iops=expected, Throughput=150
    )


def test_convert_gp3_to_gp3a(mocker):
    module = MagicMock(check_mode=False)
    module.params = dict(modify_volume=True, volume_type="gp3a", iops=1500, throughput=150)
    volume = dict(volume_id="vol-123", volume_type="gp3", iops=3000, throughput=125)
    client = MagicMock()
    modify = mocker.patch.object(ec2_vol, "modify_volume")
    modify.return_value = dict(TargetVolumeType="gp3a", TargetIops=1500, TargetThroughput=150)

    updated, changed = ec2_vol.update_volume(module, client, volume)
    assert changed
    modify.assert_called_once_with(client, VolumeId="vol-123", VolumeType="gp3a", Iops=1500, Throughput=150)

    _, changed = ec2_vol.update_volume(module, client, updated)
    assert not changed
    assert modify.call_count == 1
