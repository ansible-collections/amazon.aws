# (c) 2026 Red Hat Inc.
#
# This file is part of Ansible
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

import copy
from unittest.mock import MagicMock
from unittest.mock import patch

import pytest

from ansible_collections.amazon.aws.plugins.modules import ec2_instance

module_path = "ansible_collections.amazon.aws.plugins.modules.ec2_instance"

REDACTED = ec2_instance.DIFF_REDACTED_VALUE
PLACEHOLDER = ec2_instance.DIFF_PLACEHOLDER_INSTANCE_ID


def _instance(instance_id="i-0001", **kwargs):
    instance = {
        "InstanceId": instance_id,
        "ImageId": "ami-123",
        "InstanceType": "t3.micro",
        "KeyName": "my-key",
        "SubnetId": "subnet-1",
        "VpcId": "vpc-1",
        "EbsOptimized": False,
        "SourceDestCheck": True,
        "LaunchTime": f"2026-01-0{instance_id[-1]}",
        "PrivateIpAddress": "10.0.0.5",
        "State": {"Code": 16, "Name": "running"},
        "Placement": {"AvailabilityZone": "us-east-1a", "Tenancy": "default"},
        "MetadataOptions": {"HttpTokens": "optional", "HttpEndpoint": "enabled", "State": "applied"},
        "SecurityGroups": [{"GroupId": "sg-b", "GroupName": "b"}, {"GroupId": "sg-a", "GroupName": "a"}],
        "Tags": [{"Key": "Name", "Value": "web"}, {"Key": "env", "Value": "dev"}],
        "BlockDeviceMappings": [
            {
                "DeviceName": "/dev/sdb",
                "Ebs": {"VolumeId": "vol-2", "DeleteOnTermination": False, "Status": "attached"},
            },
            {
                "DeviceName": "/dev/sda1",
                "Ebs": {"VolumeId": "vol-1", "DeleteOnTermination": True, "Status": "attached"},
            },
        ],
        "NetworkInterfaces": [
            {"NetworkInterfaceId": "eni-1", "Attachment": {"DeviceIndex": 0, "AttachTime": "2026-01-01"}},
        ],
    }
    instance.update(kwargs)
    return instance


@pytest.fixture(name="module")
def fixture_module():
    module = MagicMock()
    module.params = {}
    module.check_mode = False
    return module


class TestRedaction:
    def test_user_data_and_secret_like_keys_are_redacted(self):
        value = {
            "user_data": "c2VjcmV0",
            "nested": [{"db_password": "hunter2", "api_token": "abc", "http_tokens": "required", "name": "x"}],
        }
        assert ec2_instance._redact_secrets_for_diff(value) == {
            "user_data": REDACTED,
            "nested": [{"db_password": REDACTED, "api_token": REDACTED, "http_tokens": "required", "name": "x"}],
        }

    def test_input_is_not_modified(self):
        value = {"user_data": "c2VjcmV0"}
        ec2_instance._redact_secrets_for_diff(value)
        assert value == {"user_data": "c2VjcmV0"}


class TestInstanceDiffView:
    def test_view_is_stable_and_leaves_out_volatile_attributes(self):
        view = ec2_instance._instance_diff_view(_instance())
        assert view["instance_id"] == "i-0001"
        assert view["state"] == "running"
        assert view["security_groups"] == ["sg-a", "sg-b"]
        assert view["tags"] == {"Name": "web", "env": "dev"}
        assert view["metadata_options"] == {"http_tokens": "optional", "http_endpoint": "enabled"}
        assert [m["device_name"] for m in view["block_device_mappings"]] == ["/dev/sda1", "/dev/sdb"]
        assert view["network_interfaces"] == [{"network_interface_id": "eni-1", "device_index": 0}]
        assert "private_ip_address" not in view
        assert "launch_time" not in view

    def test_view_does_not_depend_on_the_order_of_lists(self):
        reordered = _instance()
        reordered["SecurityGroups"].reverse()
        reordered["Tags"].reverse()
        reordered["BlockDeviceMappings"].reverse()
        assert ec2_instance._instance_diff_view(reordered) == ec2_instance._instance_diff_view(_instance())

    def test_view_does_not_modify_the_instance(self):
        instance = _instance()
        original = copy.deepcopy(instance)
        ec2_instance._instance_diff_view(instance)
        assert instance == original

    def test_iam_instance_profile(self):
        view = ec2_instance._instance_diff_view(
            _instance(IamInstanceProfile={"Arn": "arn:aws:iam::1:instance-profile/p"})
        )
        assert view["iam_instance_profile"] == {"arn": "arn:aws:iam::1:instance-profile/p"}


class TestNewInstanceDiffView:
    def test_user_data_is_redacted_and_tags_are_extracted(self):
        spec = {
            "ClientToken": "token",
            "MinCount": 1,
            "MaxCount": 1,
            "ImageId": "ami-123",
            "InstanceType": "t3.micro",
            "UserData": "export DB_PASSWORD=hunter2",
            "TagSpecifications": [
                {"ResourceType": "volume", "Tags": [{"Key": "Name", "Value": "vol"}]},
                {"ResourceType": "instance", "Tags": [{"Key": "Name", "Value": "web"}]},
            ],
            "NetworkInterfaces": [{"DeviceIndex": 0, "SubnetId": "subnet-1", "Groups": ["sg-b", "sg-a"]}],
        }
        view = ec2_instance._new_instance_diff_view(spec, "present", PLACEHOLDER)
        assert view["instance_id"] == PLACEHOLDER
        assert view["state"] == "running"
        assert view["user_data"] == REDACTED
        assert view["tags"] == {"Name": "web"}
        assert view["network_interfaces"][0]["groups"] == ["sg-a", "sg-b"]
        assert "hunter2" not in str(view)
        for key in ("client_token", "min_count", "max_count", "tag_specifications"):
            assert key not in view

    def test_stopped_state(self):
        view = ec2_instance._new_instance_diff_view({"ImageId": "ami-123"}, "stopped", PLACEHOLDER)
        assert view["state"] == "stopped"

    def test_volumes_are_sorted(self):
        spec = {
            "BlockDeviceMappings": [{"DeviceName": "/dev/sdb"}, {"DeviceName": "/dev/sda1"}],
        }
        view = ec2_instance._new_instance_diff_view(spec, "present", PLACEHOLDER)
        assert [m["device_name"] for m in view["block_device_mappings"]] == ["/dev/sda1", "/dev/sdb"]


class TestProjectExistingInstance:
    def test_without_requested_changes_the_view_is_unchanged(self, module):
        module.params = {"state": "present", "purge_tags": True}
        instance = _instance()
        assert ec2_instance._project_existing_instance(
            module, instance, "present", []
        ) == ec2_instance._instance_diff_view(instance)

    def test_attribute_changes(self, module):
        module.params = {"purge_tags": True}
        changes = [
            {"InstanceId": "i-0001", "InstanceType": {"Value": "t3.large"}},
            {"InstanceId": "i-0001", "EbsOptimized": {"Value": True}},
            {"InstanceId": "i-0001", "SourceDestCheck": {"Value": False}},
            {"InstanceId": "i-0001", "Groups": ["sg-z", "sg-c"]},
        ]
        view = ec2_instance._project_existing_instance(module, _instance(), "stopped", changes)
        assert view["instance_type"] == "t3.large"
        assert view["ebs_optimized"] is True
        assert view["source_dest_check"] is False
        assert view["security_groups"] == ["sg-c", "sg-z"]
        assert view["state"] == "stopped"

    @pytest.mark.parametrize(
        "purge_tags,expected",
        [(True, {"Name": "web", "team": "a"}), (False, {"Name": "web", "env": "dev", "team": "a"})],
    )
    def test_tags(self, module, purge_tags, expected):
        module.params = {"tags": {"team": "a", "Name": "web"}, "purge_tags": purge_tags}
        view = ec2_instance._project_existing_instance(module, _instance(), "present", [])
        assert view["tags"] == expected

    def test_name_is_a_tag_and_does_not_purge_tags(self, module):
        module.params = {"name": "renamed", "purge_tags": True}
        view = ec2_instance._project_existing_instance(module, _instance(), "present", [])
        assert view["tags"] == {"Name": "renamed", "env": "dev"}
        assert "tags" not in module.params

    def test_metadata_options(self, module):
        module.params = {"metadata_options": {"http_tokens": "required", "http_endpoint": None}}
        view = ec2_instance._project_existing_instance(module, _instance(), "present", [])
        assert view["metadata_options"] == {"http_tokens": "required", "http_endpoint": "enabled"}

    @patch(module_path + ".determine_iam_arn_from_name")
    def test_iam_instance_profile(self, m_arn, module):
        m_arn.return_value = "arn:aws:iam::1:instance-profile/new"
        module.params = {"iam_instance_profile": "new"}
        view = ec2_instance._project_existing_instance(module, _instance(), "present", [])
        assert view["iam_instance_profile"] == {"arn": "arn:aws:iam::1:instance-profile/new"}

    @patch(module_path + ".determine_iam_arn_from_name")
    def test_iam_instance_profile_already_attached(self, m_arn, module):
        arn = "arn:aws:iam::1:instance-profile/p"
        module.params = {"iam_instance_profile": arn}
        view = ec2_instance._project_existing_instance(
            module, _instance(IamInstanceProfile={"Arn": arn}), "present", []
        )
        assert view["iam_instance_profile"] == {"arn": arn}
        m_arn.assert_not_called()

    def test_network_interface_attachment(self, module):
        module.params = {"network_interfaces_ids": [{"id": "eni-1"}, {"id": "eni-2", "device_index": 1}]}
        view = ec2_instance._project_existing_instance(module, _instance(), "present", [])
        assert view["network_interfaces"] == [
            {"network_interface_id": "eni-1", "device_index": 0},
            {"network_interface_id": "eni-2", "device_index": 1},
        ]

    @pytest.mark.parametrize(
        "state,changes,expected",
        [
            ("running", [], "running"),
            ("started", [], "running"),
            ("restarted", [], "running"),
            ("rebooted", [], "running"),
            ("stopped", [], "stopped"),
            ("present", [], "stopped"),
            ("present", [{"InstanceType": {"Value": "t3.large"}}], "running"),
        ],
    )
    def test_final_state(self, module, state, changes, expected):
        module.params = {}
        view = ec2_instance._project_existing_instance(module, _instance(State={"Name": "stopped"}), state, changes)
        assert view["state"] == expected


class TestBuildInstanceDiff:
    def test_terminated(self, module):
        module.params = {}
        diff = ec2_instance.build_instance_diff(
            MagicMock(), module, "absent", [_instance("i-0002"), _instance("i-0001")]
        )
        assert [i["instance_id"] for i in diff["before"]["instances"]] == ["i-0001", "i-0002"]
        assert diff["after"]["instances"] == []

    @patch(module_path + ".diff_instance_and_params", return_value=[])
    def test_no_change_has_identical_before_and_after(self, m_changes, module):
        module.params = {"purge_tags": True}
        diff = ec2_instance.build_instance_diff(
            MagicMock(), module, "present", [_instance("i-0002"), _instance("i-0001")]
        )
        assert diff["before"] == diff["after"]

    @patch(module_path + ".build_run_instance_spec")
    def test_create(self, m_spec, module):
        module.params = {"count": 2}
        m_spec.return_value = {"MinCount": 2, "MaxCount": 2, "ImageId": "ami-1", "InstanceType": "t3.micro"}
        diff = ec2_instance.build_instance_diff(MagicMock(), module, "present", [])
        assert diff["before"]["instances"] == []
        assert [i["instance_id"] for i in diff["after"]["instances"]] == [PLACEHOLDER, PLACEHOLDER]
        assert all(i["image_id"] == "ami-1" for i in diff["after"]["instances"])

    @patch(module_path + ".build_run_instance_spec")
    @patch(module_path + ".diff_instance_and_params", return_value=[])
    def test_exact_count_scale_up(self, m_changes, m_spec, module):
        module.params = {"exact_count": 3, "purge_tags": True}
        m_spec.return_value = {"MinCount": 2, "MaxCount": 2, "ImageId": "ami-1"}
        diff = ec2_instance.build_instance_diff(MagicMock(), module, "present", [_instance("i-0001")])
        m_spec.assert_called_once_with(m_spec.call_args.args[0], module, 1)
        assert [i["instance_id"] for i in diff["after"]["instances"]] == ["i-0001", PLACEHOLDER, PLACEHOLDER]

    @patch(module_path + ".diff_instance_and_params", return_value=[])
    def test_exact_count_scale_down_terminates_the_oldest(self, m_changes, module):
        module.params = {"exact_count": 1, "purge_tags": True}
        existing = [_instance("i-0003"), _instance("i-0001"), _instance("i-0002")]
        diff = ec2_instance.build_instance_diff(MagicMock(), module, "present", existing)
        assert [i["instance_id"] for i in diff["after"]["instances"]] == ["i-0003"]

    @patch(module_path + ".build_run_instance_spec")
    def test_count_with_existing_instances_leaves_them_untouched(self, m_spec, module):
        module.params = {"count": 1, "tags": {"other": "tag"}, "purge_tags": True}
        m_spec.return_value = {"MinCount": 1, "MaxCount": 1, "ImageId": "ami-1"}
        diff = ec2_instance.build_instance_diff(MagicMock(), module, "present", [_instance("i-0001")])
        assert diff["after"]["instances"][0] == diff["before"]["instances"][0]
        assert len(diff["after"]["instances"]) == 2


class TestSetNewInstanceIds:
    def test_placeholders_are_replaced(self):
        diff = {
            "before": {"instances": [{"instance_id": "i-0001"}]},
            "after": {"instances": [{"instance_id": "i-0001"}, {"instance_id": PLACEHOLDER}]},
        }
        ec2_instance.set_new_instance_ids(diff, ["i-0001", "i-0009"])
        assert [i["instance_id"] for i in diff["after"]["instances"]] == ["i-0001", "i-0009"]

    def test_placeholders_are_kept_when_ids_do_not_match(self):
        diff = {"before": {"instances": []}, "after": {"instances": [{"instance_id": PLACEHOLDER}]}}
        ec2_instance.set_new_instance_ids(diff, [])
        assert diff["after"]["instances"][0]["instance_id"] == PLACEHOLDER


@pytest.fixture(name="main_module")
def fixture_main_module():
    with patch(module_path + ".AnsibleAWSModule") as m_class:
        module = m_class.return_value
        module.params = {"state": "absent", "filters": {"instance-id": "i-0001"}}
        module.check_mode = False
        module._diff = False
        module.exit_json.side_effect = SystemExit(0)
        yield module


@patch(module_path + ".ensure_instance_state")
@patch(module_path + ".find_instances")
class TestMain:
    @pytest.mark.parametrize("check_mode", [False, True])
    def test_diff_is_not_returned_when_diff_mode_is_not_set(self, m_find, m_state, main_module, check_mode):
        main_module.check_mode = check_mode
        m_find.return_value = [_instance()]
        m_state.return_value = {"changed": True, "instances": []}
        with pytest.raises(SystemExit):
            ec2_instance.main()
        assert "diff" not in main_module.exit_json.call_args.kwargs

    @pytest.mark.parametrize("check_mode", [False, True])
    def test_diff_is_returned_when_diff_mode_is_set(self, m_find, m_state, main_module, check_mode):
        main_module._diff = True
        main_module.check_mode = check_mode
        m_find.return_value = [_instance()]
        m_state.return_value = {"changed": True, "instances": []}
        with pytest.raises(SystemExit):
            ec2_instance.main()
        diff = main_module.exit_json.call_args.kwargs["diff"]
        assert [i["instance_id"] for i in diff["before"]["instances"]] == ["i-0001"]
        assert diff["after"] == {"instances": []}

    def test_diff_without_matching_instances(self, m_find, m_state, main_module):
        main_module._diff = True
        m_find.return_value = []
        with pytest.raises(SystemExit):
            ec2_instance.main()
        kwargs = main_module.exit_json.call_args.kwargs
        assert kwargs["changed"] is False
        assert kwargs["diff"] == {"before": {"instances": []}, "after": {"instances": []}}
