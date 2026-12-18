# (c) 2026 Red Hat Inc.
#
# This file is part of Ansible
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

import copy
from unittest.mock import MagicMock
from unittest.mock import patch

import pytest

from ansible_collections.amazon.aws.plugins.modules import ec2_launch_template

module_path = "ansible_collections.amazon.aws.plugins.modules.ec2_launch_template"

REDACTED = ec2_launch_template.DIFF_REDACTED_VALUE


def _version(number, data=None, description="", default=False):
    return {
        "LaunchTemplateId": "lt-1",
        "VersionNumber": number,
        "VersionDescription": description,
        "DefaultVersion": default,
        "LaunchTemplateData": data if data is not None else {"ImageId": "ami-1", "InstanceType": "t3.micro"},
    }


def _template(default=1, latest=1, tags=None):
    return {
        "LaunchTemplateId": "lt-1",
        "LaunchTemplateName": "my-template",
        "DefaultVersionNumber": default,
        "LatestVersionNumber": latest,
        "Tags": [{"Key": k, "Value": v} for k, v in (tags or {}).items()],
    }


@pytest.fixture(name="module")
def fixture_module():
    module = MagicMock()
    module.check_mode = False
    module._diff = True
    module.params = {
        "template_name": "my-template",
        "version_description": "",
        "default_version": "latest",
        "source_version": "latest",
        "tags": None,
        "purge_tags": True,
        "versions_to_delete": None,
    }
    module.exit_json.side_effect = SystemExit(0)
    return module


class TestNormalizeTemplateData:
    def test_snake_case_and_sorting(self):
        data = {
            "SecurityGroupIds": ["sg-b", "sg-a"],
            "BlockDeviceMappings": [{"DeviceName": "/dev/sdb"}, {"DeviceName": "/dev/sda1"}],
            "NetworkInterfaces": [
                {"DeviceIndex": 1, "Groups": ["sg-d", "sg-c"]},
                {"DeviceIndex": 0},
            ],
            "TagSpecifications": [
                {"ResourceType": "volume", "Tags": [{"Key": "b", "Value": "1"}, {"Key": "a", "Value": "2"}]},
                {"ResourceType": "instance", "Tags": [{"Key": "z", "Value": "1"}]},
            ],
        }
        result = ec2_launch_template._normalize_template_data_for_diff(data)
        assert result["security_group_ids"] == ["sg-a", "sg-b"]
        assert [m["device_name"] for m in result["block_device_mappings"]] == ["/dev/sda1", "/dev/sdb"]
        assert [n["device_index"] for n in result["network_interfaces"]] == [0, 1]
        assert result["network_interfaces"][1]["groups"] == ["sg-c", "sg-d"]
        assert [t["resource_type"] for t in result["tag_specifications"]] == ["instance", "volume"]
        assert [t["key"] for t in result["tag_specifications"][1]["tags"]] == ["a", "b"]

    def test_order_of_lists_does_not_matter(self):
        data = {"SecurityGroupIds": ["sg-b", "sg-a"], "BlockDeviceMappings": [{"DeviceName": "b"}, {"DeviceName": "a"}]}
        reordered = {
            "SecurityGroupIds": ["sg-a", "sg-b"],
            "BlockDeviceMappings": [{"DeviceName": "a"}, {"DeviceName": "b"}],
        }
        assert ec2_launch_template._normalize_template_data_for_diff(
            data
        ) == ec2_launch_template._normalize_template_data_for_diff(reordered)

    def test_secrets_are_redacted_and_input_is_not_modified(self):
        data = {"UserData": "c2VjcmV0", "ImageId": "ami-1", "Nested": [{"DbPassword": "hunter2"}]}
        original = copy.deepcopy(data)
        result = ec2_launch_template._normalize_template_data_for_diff(data)
        assert result["user_data"] == REDACTED
        assert result["nested"][0]["db_password"] == REDACTED
        assert result["image_id"] == "ami-1"
        assert "hunter2" not in str(result)
        assert data == original

    def test_empty(self):
        assert ec2_launch_template._normalize_template_data_for_diff(None) == {}


class TestBuildPresentDiff:
    def test_create(self, module):
        module.params["tags"] = {"env": "dev"}
        module.params["version_description"] = "first"
        diff = ec2_launch_template.build_present_diff(module, None, [], {"ImageId": "ami-1", "UserData": "c2VjcmV0"})
        assert diff["before"] == {"launch_template": None}
        after = diff["after"]["launch_template"]
        assert after["launch_template_name"] == "my-template"
        assert after["default_version"] == 1
        assert after["latest_version"] == 1
        assert after["version_description"] == "first"
        assert after["tags"] == {"env": "dev"}
        assert after["launch_template_data"] == {"image_id": "ami-1", "user_data": REDACTED}

    def test_tag_values_are_text(self, module):
        module.params["tags"] = {"tier": 1}
        diff = ec2_launch_template.build_present_diff(module, None, [], {"ImageId": "ami-1"})
        assert diff["after"]["launch_template"]["tags"] == {"tier": "1"}

    def test_no_change_has_identical_before_and_after(self, module):
        existing = _template(tags={"env": "dev"})
        versions = [_version(1, default=True)]
        data = copy.deepcopy(versions[0]["LaunchTemplateData"])
        diff = ec2_launch_template.build_present_diff(module, existing, versions, data)
        assert diff["before"] == diff["after"]

    def test_new_version_is_applied_on_top_of_the_source_version(self, module):
        existing = _template(default=1, latest=2)
        versions = [
            _version(1, {"ImageId": "ami-0"}, default=True),
            _version(2, {"ImageId": "ami-1", "InstanceType": "t3.micro", "KeyName": "key"}),
        ]
        diff = ec2_launch_template.build_present_diff(module, existing, versions, {"InstanceType": "t3.large"})
        before = diff["before"]["launch_template"]
        after = diff["after"]["launch_template"]
        assert before["launch_template_data"] == {"image_id": "ami-1", "instance_type": "t3.micro", "key_name": "key"}
        assert after["launch_template_data"] == {"image_id": "ami-1", "instance_type": "t3.large", "key_name": "key"}
        assert before["latest_version"] == 2
        assert after["latest_version"] == 3
        # default_version is 'latest'
        assert before["default_version"] == 1
        assert after["default_version"] == 3

    def test_source_version_can_be_a_specific_version(self, module):
        module.params["source_version"] = "1"
        existing = _template(default=2, latest=2)
        versions = [
            _version(1, {"ImageId": "ami-0", "KeyName": "key"}),
            _version(2, {"ImageId": "ami-1"}, default=True),
        ]
        diff = ec2_launch_template.build_present_diff(module, existing, versions, {"InstanceType": "t3.large"})
        assert diff["after"]["launch_template"]["launch_template_data"] == {
            "image_id": "ami-0",
            "key_name": "key",
            "instance_type": "t3.large",
        }

    def test_without_source_version_the_data_is_not_merged(self, module):
        module.params["source_version"] = ""
        existing = _template()
        versions = [_version(1, {"ImageId": "ami-0", "KeyName": "key"}, default=True)]
        diff = ec2_launch_template.build_present_diff(module, existing, versions, {"ImageId": "ami-1"})
        assert diff["after"]["launch_template"]["launch_template_data"] == {"image_id": "ami-1"}

    def test_description_change_creates_a_version(self, module):
        module.params["version_description"] = "new"
        existing = _template()
        versions = [_version(1, default=True)]
        data = copy.deepcopy(versions[0]["LaunchTemplateData"])
        diff = ec2_launch_template.build_present_diff(module, existing, versions, data)
        assert (
            diff["before"]["launch_template"]["launch_template_data"]
            == diff["after"]["launch_template"]["launch_template_data"]
        )
        assert diff["after"]["launch_template"]["version_description"] == "new"
        assert diff["after"]["launch_template"]["latest_version"] == 2

    @pytest.mark.parametrize(
        "default_version,expected",
        [("latest", 3), ("1", 1), ("", 2), (None, 2), ("invalid", 2)],
    )
    def test_default_version(self, module, default_version, expected):
        module.params["default_version"] = default_version
        existing = _template(default=2, latest=2)
        versions = [_version(1), _version(2, default=True)]
        diff = ec2_launch_template.build_present_diff(module, existing, versions, {"ImageId": "ami-new"})
        assert diff["after"]["launch_template"]["default_version"] == expected

    @pytest.mark.parametrize(
        "purge_tags,expected",
        [(True, {"env": "prod", "team": "a"}), (False, {"env": "prod", "team": "a", "old": "tag"})],
    )
    def test_tags(self, module, purge_tags, expected):
        module.params["tags"] = {"env": "prod", "team": "a"}
        module.params["purge_tags"] = purge_tags
        existing = _template(tags={"env": "dev", "old": "tag"})
        versions = [_version(1, default=True)]
        data = copy.deepcopy(versions[0]["LaunchTemplateData"])
        diff = ec2_launch_template.build_present_diff(module, existing, versions, data)
        assert diff["before"]["launch_template"]["tags"] == {"env": "dev", "old": "tag"}
        assert diff["after"]["launch_template"]["tags"] == expected

    def test_tags_are_not_modified_when_not_set(self, module):
        existing = _template(tags={"env": "dev"})
        versions = [_version(1, default=True)]
        data = copy.deepcopy(versions[0]["LaunchTemplateData"])
        diff = ec2_launch_template.build_present_diff(module, existing, versions, data)
        assert diff["after"]["launch_template"]["tags"] == {"env": "dev"}


class TestBuildAbsentDiff:
    def test_template_does_not_exist(self, module):
        diff = ec2_launch_template.build_absent_diff(module, None, [])
        assert diff == {"before": {"launch_template": None}, "after": {"launch_template": None}}

    def test_template_is_deleted(self, module):
        existing = _template(default=1, latest=2)
        versions = [_version(1, default=True), _version(2)]
        diff = ec2_launch_template.build_absent_diff(module, existing, versions)
        assert diff["before"]["launch_template"]["latest_version"] == 2
        assert diff["after"] == {"launch_template": None}

    def test_versions_are_deleted(self, module):
        module.params["versions_to_delete"] = [3]
        existing = _template(default=1, latest=3)
        versions = [_version(1, {"ImageId": "ami-1"}, default=True), _version(2, {"ImageId": "ami-2"}), _version(3)]
        diff = ec2_launch_template.build_absent_diff(module, existing, versions)
        assert diff["before"]["launch_template"]["latest_version"] == 3
        after = diff["after"]["launch_template"]
        assert after["latest_version"] == 2
        assert after["default_version"] == 2
        assert after["launch_template_data"] == {"image_id": "ami-2"}


class TestDiffModeIsNotSet:
    def test_no_diff_is_built(self, module):
        module._diff = False
        existing = _template()
        versions = [_version(1, default=True)]
        assert ec2_launch_template.build_present_diff(module, existing, versions, {}) is None
        assert ec2_launch_template.build_absent_diff(module, existing, versions) is None

    def test_diff_result(self):
        assert ec2_launch_template.diff_result(None) == {}
        assert ec2_launch_template.diff_result({"before": {}, "after": {}}) == {"diff": {"before": {}, "after": {}}}


@patch(module_path + ".format_module_output", return_value={"template": {}})
@patch(module_path + ".ensure_ec2_tags", return_value=False)
@patch(module_path + ".ensure_default_version", return_value=False)
@patch(module_path + ".create_launch_template")
class TestEnsurePresent:
    template_options = {"image_id": None, "instance_type": None}

    def _run(self, module, existing=None, versions=None):
        module.params.update({"image_id": "ami-1", "instance_type": "t3.micro", "tag_specifications": None})
        module.params["iam_instance_profile"] = None
        ec2_launch_template.ensure_present(MagicMock(), module, self.template_options, existing, versions or [])

    @pytest.mark.parametrize("check_mode", [False, True])
    def test_create_without_diff_mode(self, m_create, m_default, m_tags, m_output, module, check_mode):
        module._diff = False
        module.check_mode = check_mode
        with pytest.raises(SystemExit):
            self._run(module)
        assert "diff" not in module.exit_json.call_args.kwargs

    @pytest.mark.parametrize("check_mode", [False, True])
    def test_create_with_diff_mode(self, m_create, m_default, m_tags, m_output, module, check_mode):
        module.check_mode = check_mode
        with pytest.raises(SystemExit):
            self._run(module)
        diff = module.exit_json.call_args.kwargs["diff"]
        assert diff["before"] == {"launch_template": None}
        assert diff["after"]["launch_template"]["launch_template_data"] == {
            "image_id": "ami-1",
            "instance_type": "t3.micro",
        }
        assert m_create.called is (not check_mode)

    def test_the_diff_is_the_same_in_check_mode_and_when_applied(self, m_create, m_default, m_tags, m_output, module):
        diffs = []
        for check_mode in (True, False):
            module.check_mode = check_mode
            with pytest.raises(SystemExit):
                self._run(module)
            diffs.append(module.exit_json.call_args.kwargs["diff"])
        assert diffs[0] == diffs[1]

    @patch(module_path + ".create_launch_template_version", return_value={"VersionNumber": 2})
    @pytest.mark.parametrize("check_mode", [False, True])
    def test_update(self, m_version, m_create, m_default, m_tags, m_output, module, check_mode):
        module.check_mode = check_mode
        existing = _template()
        versions = [_version(1, {"ImageId": "ami-0"}, default=True)]
        with pytest.raises(SystemExit):
            self._run(module, existing, versions)
        diff = module.exit_json.call_args.kwargs["diff"]
        assert diff["before"]["launch_template"]["latest_version"] == 1
        assert diff["after"]["launch_template"]["latest_version"] == 2
        assert diff["after"]["launch_template"]["launch_template_data"]["instance_type"] == "t3.micro"
        assert diff["after"]["launch_template"]["launch_template_data"]["image_id"] == "ami-1"


@patch(module_path + ".delete_launch_template", return_value={"LaunchTemplate": {}})
@patch(module_path + ".delete_launch_template_versions")
@patch(module_path + ".modify_launch_template")
class TestEnsureAbsent:
    @pytest.mark.parametrize("check_mode", [False, True])
    @pytest.mark.parametrize("diff_mode", [False, True])
    def test_delete(self, m_modify, m_delete_versions, m_delete, module, check_mode, diff_mode):
        module._diff = diff_mode
        module.check_mode = check_mode
        existing = _template()
        versions = [_version(1, default=True)]
        with pytest.raises(SystemExit):
            ec2_launch_template.ensure_absent(MagicMock(), module, existing, versions)
        kwargs = module.exit_json.call_args.kwargs
        assert kwargs["changed"] is True
        if diff_mode:
            assert kwargs["diff"]["before"]["launch_template"]["launch_template_name"] == "my-template"
            assert kwargs["diff"]["after"] == {"launch_template": None}
        else:
            assert "diff" not in kwargs

    def test_nothing_to_delete(self, m_modify, m_delete_versions, m_delete, module):
        with pytest.raises(SystemExit):
            ec2_launch_template.ensure_absent(MagicMock(), module, None, [])
        kwargs = module.exit_json.call_args.kwargs
        assert kwargs["changed"] is False
        assert kwargs["diff"] == {"before": {"launch_template": None}, "after": {"launch_template": None}}


class TestAddLaunchTemplateVersion:
    @pytest.mark.parametrize("diff", [None, {"before": {}, "after": {}}])
    def test_check_mode(self, module, diff):
        module.check_mode = True
        with pytest.raises(SystemExit):
            ec2_launch_template.add_launch_template_version(MagicMock(), module, "lt-1", {}, [], "1", diff)
        kwargs = module.exit_json.call_args.kwargs
        assert kwargs["changed"] is True
        assert ("diff" in kwargs) is (diff is not None)
