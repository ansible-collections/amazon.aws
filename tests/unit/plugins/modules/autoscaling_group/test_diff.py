# -*- coding: utf-8 -*-

# Copyright: Contributors to the Ansible project
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

import copy
import json
from unittest.mock import MagicMock
from unittest.mock import patch

import pytest

import ansible_collections.amazon.aws.plugins.modules.autoscaling_group as asg_module
from ansible_collections.amazon.aws.plugins.module_utils.autoscaling import transform_autoscaling_group

REDACTED = asg_module.DIFF_REDACTED_VALUE

LAUNCH_TEMPLATE = {"LaunchTemplateId": "lt-1", "LaunchTemplateName": "my-lt", "LatestVersionNumber": 3}


def _params(**kwargs):
    """Module parameters, with the defaults of the argument_spec"""
    params = {
        "name": "my-asg",
        "state": "present",
        "load_balancers": None,
        "target_group_arns": None,
        "availability_zones": None,
        "launch_config_name": None,
        "launch_template": None,
        "min_size": None,
        "max_size": None,
        "max_instance_lifetime": None,
        "mixed_instances_policy": None,
        "placement_group": None,
        "protected_from_scale_in": None,
        "desired_capacity": None,
        "vpc_zone_identifier": None,
        "tags": [],
        "purge_tags": False,
        "health_check_period": 300,
        "health_check_type": "EC2",
        "default_cooldown": 300,
        "termination_policies": ["Default"],
        "suspend_processes": [],
        "metrics_collection": False,
        "metrics_granularity": "1Minute",
        "metrics_list": ["GroupMinSize", "GroupMaxSize"],
        "wait_for_instances": False,
        "notification_topic": None,
        "replace_instances": [],
        "replace_all_instances": False,
        "detach_instances": [],
    }
    params.update(kwargs)
    return params


def _as_group(**kwargs):
    """An AutoScaling Group, as returned by describe_auto_scaling_groups"""
    group = {
        "AutoScalingGroupName": "my-asg",
        "AutoScalingGroupARN": "arn:aws:autoscaling:us-east-1:123456789012:autoScalingGroup:xxx:autoScalingGroupName/my-asg",
        "LaunchConfigurationName": "my-lc",
        "MinSize": 1,
        "MaxSize": 3,
        "DesiredCapacity": 2,
        "DefaultCooldown": 300,
        "AvailabilityZones": ["us-east-1b", "us-east-1a"],
        "LoadBalancerNames": ["lb-b", "lb-a"],
        "TargetGroupARNs": ["arn:tg-b", "arn:tg-a"],
        "HealthCheckType": "EC2",
        "HealthCheckGracePeriod": 300,
        "Instances": [
            {
                "InstanceId": "i-0002",
                "HealthStatus": "Healthy",
                "LifecycleState": "InService",
                "AvailabilityZone": "us-east-1a",
                "ProtectedFromScaleIn": False,
            },
            {
                "InstanceId": "i-0001",
                "HealthStatus": "Unhealthy",
                "LifecycleState": "Pending",
                "AvailabilityZone": "us-east-1b",
                "ProtectedFromScaleIn": False,
            },
        ],
        "CreatedTime": "2026-01-01T00:00:00+00:00",
        "SuspendedProcesses": [
            {"ProcessName": "Terminate", "SuspensionReason": "User suspended at 2026-01-01"},
            {"ProcessName": "Launch", "SuspensionReason": "User suspended at 2026-01-01"},
        ],
        "VPCZoneIdentifier": "subnet-b,subnet-a",
        "EnabledMetrics": [
            {"Metric": "GroupMaxSize", "Granularity": "1Minute"},
            {"Metric": "GroupMinSize", "Granularity": "1Minute"},
        ],
        "Tags": [
            {
                "ResourceId": "my-asg",
                "ResourceType": "auto-scaling-group",
                "Key": "env",
                "Value": "dev",
                "PropagateAtLaunch": True,
            },
            {
                "ResourceId": "my-asg",
                "ResourceType": "auto-scaling-group",
                "Key": "app",
                "Value": "web",
                "PropagateAtLaunch": False,
            },
        ],
        "TerminationPolicies": ["OldestInstance", "Default"],
        "NewInstancesProtectedFromScaleIn": False,
        "ServiceLinkedRoleARN": "arn:aws:iam::123456789012:role/aws-service-role/autoscaling.amazonaws.com/x",
        "Status": "Delete in progress",
    }
    group.update(kwargs)
    return group


def _view(as_group=None):
    return asg_module.asg_diff_view(transform_autoscaling_group(as_group or _as_group()))


def _tag(key, value, propagate=True):
    return {"key": key, "value": value, "propagate_at_launch": propagate}


@pytest.fixture(name="module")
def fixture_module():
    module = MagicMock()
    module.params = _params()
    module.check_mode = False
    module._diff = True
    module.exit_json.side_effect = SystemExit
    with patch.object(asg_module, "module", module, create=True), patch.object(asg_module, "asg_diff", None):
        yield module


class TestRedaction:
    def test_user_data_and_secret_like_keys_are_redacted(self):
        value = {
            "user_data": "c2VjcmV0",
            "nested": [{"db_password": "hunter2", "api_token": "abc", "key_material": "k", "name": "x"}],
            "client_secret": "s",
            "password": "p",
            "http_tokens": "required",
        }
        assert asg_module._redact_secrets_for_diff(value) == {
            "user_data": REDACTED,
            "nested": [{"db_password": REDACTED, "api_token": REDACTED, "key_material": "k", "name": "x"}],
            "client_secret": REDACTED,
            "password": REDACTED,
            "http_tokens": "required",
        }

    def test_key_material_suffix(self):
        assert asg_module._redact_secrets_for_diff({"ssh_key_material": "k"}) == {"ssh_key_material": REDACTED}

    def test_input_is_not_modified(self):
        value = {"user_data": "c2VjcmV0"}
        asg_module._redact_secrets_for_diff(value)
        assert value == {"user_data": "c2VjcmV0"}

    def test_view_is_redacted(self):
        properties = transform_autoscaling_group(_as_group())
        properties["user_data"] = "SUPER_SECRET_VALUE"
        properties["launch_template"] = {"launch_template_id": "lt-1", "user_data": "SUPER_SECRET_VALUE"}
        view = asg_module.asg_diff_view(properties)
        assert "SUPER_SECRET_VALUE" not in json.dumps(view)
        assert view["launch_template"]["user_data"] == REDACTED


class TestAsgDiffView:
    def test_only_configuration_is_reported(self):
        view = _view()
        assert set(view) == {
            "auto_scaling_group_name",
            "launch_config_name",
            "min_size",
            "max_size",
            "desired_capacity",
            "default_cooldown",
            "health_check_type",
            "health_check_grace_period",
            "new_instances_protected_from_scale_in",
            "availability_zones",
            "load_balancer_names",
            "target_group_arns",
            "termination_policies",
            "vpc_zone_identifier",
            "suspended_processes",
            "metrics_collection",
            "tags",
        }

    @pytest.mark.parametrize(
        "volatile",
        [
            "instances",
            "instance_ids",
            "instance_details",
            "instance_facts",
            "viable_instances",
            "healthy_instances",
            "unhealthy_instances",
            "in_service_instances",
            "pending_instances",
            "terminating_instances",
            "created_time",
            "status",
            "enabled_metrics",
            "auto_scaling_group_arn",
            "service_linked_role_arn",
            "launch_configuration_name",
            "target_group_names",
        ],
    )
    def test_volatile_properties_are_excluded(self, volatile):
        assert volatile not in _view()

    def test_idempotent_with_different_instances(self):
        other = _as_group(Instances=[], CreatedTime="2027-01-01T00:00:00+00:00", Status="other")
        assert _view(other) == _view()

    def test_unordered_collections_are_sorted(self):
        view = _view()
        assert view["availability_zones"] == ["us-east-1a", "us-east-1b"]
        assert view["load_balancer_names"] == ["lb-a", "lb-b"]
        assert view["target_group_arns"] == ["arn:tg-a", "arn:tg-b"]
        assert view["vpc_zone_identifier"] == ["subnet-a", "subnet-b"]
        assert view["suspended_processes"] == ["Launch", "Terminate"]

    def test_same_view_whatever_the_order(self):
        shuffled = _as_group(
            AvailabilityZones=["us-east-1a", "us-east-1b"],
            LoadBalancerNames=["lb-a", "lb-b"],
            TargetGroupARNs=["arn:tg-a", "arn:tg-b"],
            VPCZoneIdentifier="subnet-a,subnet-b",
            SuspendedProcesses=[{"ProcessName": "Launch"}, {"ProcessName": "Terminate"}],
            Tags=list(reversed(_as_group()["Tags"])),
            EnabledMetrics=list(reversed(_as_group()["EnabledMetrics"])),
        )
        assert _view(shuffled) == _view()

    def test_termination_policies_keep_their_order(self):
        assert _view()["termination_policies"] == ["OldestInstance", "Default"]

    def test_tags_are_sorted_by_key_and_keep_propagate_at_launch(self):
        assert _view()["tags"] == [_tag("app", "web", False), _tag("env", "dev", True)]

    def test_metrics_only_have_name_and_granularity(self):
        assert _view()["metrics_collection"] == [
            {"metric": "GroupMaxSize", "granularity": "1Minute"},
            {"metric": "GroupMinSize", "granularity": "1Minute"},
        ]

    def test_launch_template_is_reported_by_reference(self):
        group = _as_group(
            LaunchTemplate={"LaunchTemplateId": "lt-1", "LaunchTemplateName": "my-lt", "Version": "2"},
        )
        del group["LaunchConfigurationName"]
        view = _view(group)
        assert view["launch_template"] == {
            "launch_template_id": "lt-1",
            "launch_template_name": "my-lt",
            "version": "2",
        }
        assert "launch_config_name" not in view

    def test_mixed_instances_policy(self):
        policy = {
            "LaunchTemplate": {
                "LaunchTemplateSpecification": {"LaunchTemplateId": "lt-1", "Version": "1"},
                "Overrides": [{"InstanceType": "t3.micro"}, {"InstanceType": "t2.nano"}],
            },
            "InstancesDistribution": {"OnDemandBaseCapacity": 0},
        }
        group = _as_group(MixedInstancesPolicy=policy)
        del group["LaunchConfigurationName"]
        assert _view(group)["mixed_instances_policy"] == {
            "launch_template": {
                "launch_template_specification": {"launch_template_id": "lt-1", "version": "1"},
                # The order of the overrides is their priority
                "overrides": [{"instance_type": "t3.micro"}, {"instance_type": "t2.nano"}],
            },
            "instances_distribution": {"on_demand_base_capacity": 0},
        }

    def test_view_is_json_serializable(self):
        json.dumps(_view())

    def test_source_is_not_modified(self):
        group = _as_group()
        expected = copy.deepcopy(group)
        _view(group)
        assert group == expected


class TestBuildAsgDiff:
    def test_group_does_not_exist(self, module):
        connection = MagicMock()
        with patch.object(asg_module, "describe_autoscaling_groups", return_value=[]):
            with patch.object(asg_module, "project_asg_view", return_value={"min_size": 1}) as project:
                diff = asg_module.build_asg_diff(connection)
        project.assert_called_once_with(None, None, module.client.return_value)
        assert diff == {"before": {"auto_scaling_group": None}, "after": {"auto_scaling_group": {"min_size": 1}}}

    def test_absent_group_that_does_not_exist(self, module):
        module.params = _params(state="absent")
        with patch.object(asg_module, "describe_autoscaling_groups", return_value=[]):
            diff = asg_module.build_asg_diff(MagicMock())
        assert diff == {"before": {"auto_scaling_group": None}, "after": {"auto_scaling_group": None}}

    def test_absent(self, module):
        module.params = _params(state="absent")
        with patch.object(asg_module, "describe_autoscaling_groups", return_value=[_as_group()]):
            diff = asg_module.build_asg_diff(MagicMock())
        assert diff["before"]["auto_scaling_group"] == _view()
        assert diff["after"]["auto_scaling_group"] is None

    def test_no_change(self, module):
        module.params = _params(
            launch_config_name="my-lc",
            min_size=1,
            max_size=3,
            desired_capacity=2,
            availability_zones=["us-east-1a", "us-east-1b"],
            vpc_zone_identifier=["subnet-a", "subnet-b"],
            load_balancers=["lb-b", "lb-a"],
            target_group_arns=["arn:tg-a", "arn:tg-b"],
            termination_policies=["OldestInstance", "Default"],
            suspend_processes=["Terminate", "Launch"],
            metrics_collection=True,
            tags=[{"env": "dev", "propagate_at_launch": True}, {"app": "web", "propagate_at_launch": False}],
        )
        with patch.object(asg_module, "describe_autoscaling_groups", return_value=[_as_group()]):
            diff = asg_module.build_asg_diff(MagicMock())
        assert diff["before"] == diff["after"]
        assert diff["before"]["auto_scaling_group"] == _view()

    def test_before_is_not_modified_by_the_projection(self, module):
        module.params = _params(min_size=5, tags=[{"new": "tag"}], purge_tags=True)
        with patch.object(asg_module, "describe_autoscaling_groups", return_value=[_as_group()]):
            diff = asg_module.build_asg_diff(MagicMock())
        assert diff["before"]["auto_scaling_group"] == _view()
        assert diff["after"]["auto_scaling_group"]["min_size"] == 5


def _project(module, as_group=None, ec2_connection=None, **params):
    module.params = _params(**params)
    before = _view(as_group) if as_group else None
    return asg_module.project_asg_view(as_group, before, ec2_connection or MagicMock())


class TestProjectCreate:
    def test_create(self, module):
        subnets = [{"AvailabilityZone": "us-east-1a"}, {"AvailabilityZone": "us-east-1b"}]
        with patch.object(asg_module, "describe_subnets", return_value=subnets):
            after = _project(
                module,
                launch_config_name="my-lc",
                min_size=1,
                max_size=3,
                vpc_zone_identifier=["subnet-b", "subnet-a"],
                load_balancers=["lb-b", "lb-a"],
                health_check_type="ELB",
                health_check_period=60,
                default_cooldown=10,
                termination_policies=["OldestInstance"],
                max_instance_lifetime=86400,
                placement_group="pg",
                suspend_processes=["Terminate", "Launch"],
                tags=[{"z": "1", "propagate_at_launch": False}, {"a": "2"}],
                metrics_collection=True,
                metrics_list=["GroupMinSize", "GroupMaxSize"],
            )
        assert after == {
            "auto_scaling_group_name": "my-asg",
            "launch_config_name": "my-lc",
            "min_size": 1,
            "max_size": 3,
            # defaults to min_size
            "desired_capacity": 1,
            "new_instances_protected_from_scale_in": False,
            "health_check_type": "ELB",
            "health_check_grace_period": 60,
            "default_cooldown": 10,
            "termination_policies": ["OldestInstance"],
            "max_instance_lifetime": 86400,
            "placement_group": "pg",
            "availability_zones": ["us-east-1a", "us-east-1b"],
            "vpc_zone_identifier": ["subnet-a", "subnet-b"],
            "load_balancer_names": ["lb-a", "lb-b"],
            "target_group_arns": [],
            "suspended_processes": ["Launch", "Terminate"],
            "tags": [_tag("a", "2", True), _tag("z", "1", False)],
            "metrics_collection": [
                {"metric": "GroupMaxSize", "granularity": "1Minute"},
                {"metric": "GroupMinSize", "granularity": "1Minute"},
            ],
        }

    def test_default_availability_zones(self, module):
        ec2_connection = MagicMock()
        ec2_connection.describe_availability_zones.return_value = {
            "AvailabilityZones": [{"ZoneName": "us-east-1b"}, {"ZoneName": "us-east-1a"}]
        }
        after = _project(module, ec2_connection=ec2_connection, min_size=1, max_size=1, launch_config_name="my-lc")
        assert after["availability_zones"] == ["us-east-1a", "us-east-1b"]

    def test_availability_zones_are_derived_from_the_subnets(self, module):
        ec2_connection = MagicMock()
        subnets = [
            {"SubnetId": "subnet-a", "AvailabilityZone": "us-east-1b"},
            {"SubnetId": "subnet-b", "AvailabilityZone": "us-east-1a"},
            {"SubnetId": "subnet-c", "AvailabilityZone": "us-east-1a"},
        ]
        with patch.object(asg_module, "describe_subnets", return_value=subnets) as describe:
            after = _project(
                module,
                ec2_connection=ec2_connection,
                vpc_zone_identifier=["subnet-b", "subnet-a", "subnet-c"],
                min_size=1,
            )
        describe.assert_called_once_with(ec2_connection, SubnetIds=["subnet-b", "subnet-a", "subnet-c"])
        ec2_connection.describe_availability_zones.assert_not_called()
        # The zones of subnets in the same availability zone are reported once
        assert after["availability_zones"] == ["us-east-1a", "us-east-1b"]

    def test_availability_zones_are_empty_when_the_subnets_do_not_exist(self, module):
        # describe_subnets returns [] when the subnets do not exist
        with patch.object(asg_module, "describe_subnets", return_value=[]):
            after = _project(module, vpc_zone_identifier=["subnet-missing"], min_size=1)
        assert after["availability_zones"] == []

    def test_create_with_launch_template(self, module):
        with patch.object(asg_module, "_describe_launch_templates", return_value=[LAUNCH_TEMPLATE]):
            after = _project(
                module,
                launch_template={"launch_template_id": None, "launch_template_name": "my-lt", "version": None},
                min_size=1,
                max_size=1,
            )
        assert after["launch_template"] == {
            "launch_template_id": "lt-1",
            "launch_template_name": "my-lt",
            "version": "3",
        }
        assert "launch_config_name" not in after

    def test_create_with_launch_template_that_does_not_exist_yet(self, module):
        with patch.object(asg_module, "_describe_launch_templates", return_value=[]):
            after = _project(
                module,
                launch_template={"launch_template_id": None, "launch_template_name": "my-lt", "version": "1"},
                min_size=1,
                max_size=1,
            )
        assert after["launch_template"] == {"launch_template_name": "my-lt", "version": "1"}

    def test_create_with_mixed_instances_policy(self, module):
        with patch.object(asg_module, "_describe_launch_templates", return_value=[LAUNCH_TEMPLATE]):
            after = _project(
                module,
                launch_template={"launch_template_id": "lt-1", "launch_template_name": None, "version": "2"},
                mixed_instances_policy={
                    "instance_types": ["t3.micro", "t2.nano"],
                    "instances_distribution": {"on_demand_base_capacity": 1, "spot_max_price": None},
                },
                min_size=1,
                max_size=1,
            )
        assert "launch_template" not in after
        assert after["mixed_instances_policy"] == {
            "launch_template": {
                "launch_template_specification": {
                    "launch_template_id": "lt-1",
                    "launch_template_name": "my-lt",
                    "version": "2",
                },
                "overrides": [{"instance_type": "t3.micro"}, {"instance_type": "t2.nano"}],
            },
            "instances_distribution": {"on_demand_base_capacity": 1},
        }

    def test_same_projection_whatever_the_order(self, module):
        first = _project(
            module,
            launch_config_name="my-lc",
            min_size=1,
            max_size=3,
            availability_zones=["us-east-1a", "us-east-1b"],
            target_group_arns=["arn:tg-a", "arn:tg-b"],
            suspend_processes=["Launch", "Terminate"],
            tags=[{"a": "1"}, {"b": "2"}],
        )
        second = _project(
            module,
            launch_config_name="my-lc",
            min_size=1,
            max_size=3,
            availability_zones=["us-east-1b", "us-east-1a"],
            target_group_arns=["arn:tg-b", "arn:tg-a"],
            suspend_processes=["Terminate", "Launch"],
            tags=[{"b": "2"}, {"a": "1"}],
        )
        assert first == second


class TestProjectUpdate:
    # The options that always have a value (suspend_processes, termination_policies, metrics_collection...) overwrite
    # the existing configuration, the module is idempotent when they match.
    MATCHING_PARAMS = dict(
        termination_policies=["OldestInstance", "Default"],
        suspend_processes=["Launch", "Terminate"],
        metrics_collection=True,
    )

    def test_unspecified_options_are_left_as_is(self, module):
        assert _project(module, _as_group(), **self.MATCHING_PARAMS) == _view()

    def test_only_the_modified_option_differs(self, module):
        after = _project(module, _as_group(), max_size=10, **self.MATCHING_PARAMS)
        before = _view()
        assert after["max_size"] == 10
        assert {k: v for k, v in after.items() if k != "max_size"} == {
            k: v for k, v in before.items() if k != "max_size"
        }

    def test_options_with_a_default_value_overwrite_the_configuration(self, module):
        after = _project(module, _as_group())
        assert after["termination_policies"] == ["Default"]
        assert after["suspended_processes"] == []
        assert after["metrics_collection"] == []

    def test_sizes(self, module):
        after = _project(module, _as_group(), min_size=0, max_size=0, desired_capacity=0, protected_from_scale_in=True)
        assert (after["min_size"], after["max_size"], after["desired_capacity"]) == (0, 0, 0)
        assert after["new_instances_protected_from_scale_in"] is True

    def test_tags_are_merged(self, module):
        after = _project(module, _as_group(), tags=[{"new": "1", "propagate_at_launch": False}, {"env": "prod"}])
        assert after["tags"] == [_tag("app", "web", False), _tag("env", "prod", True), _tag("new", "1", False)]

    def test_tags_are_purged(self, module):
        after = _project(module, _as_group(), tags=[{"env": "dev"}], purge_tags=True)
        assert after["tags"] == [_tag("env", "dev", True)]

    def test_all_tags_are_purged(self, module):
        after = _project(module, _as_group(), tags=[], purge_tags=True)
        assert after["tags"] == []

    def test_propagate_at_launch_change(self, module):
        after = _project(module, _as_group(), tags=[{"app": "web", "propagate_at_launch": True}])
        assert after["tags"] == [_tag("app", "web", True), _tag("env", "dev", True)]

    def test_load_balancers_and_target_groups_are_replaced(self, module):
        after = _project(module, _as_group(), load_balancers=[], target_group_arns=["arn:tg-c"])
        assert after["load_balancer_names"] == []
        assert after["target_group_arns"] == ["arn:tg-c"]

    def test_availability_zones_follow_the_subnets(self, module):
        # AWS re-derives the availability zones of the group when its subnets are modified
        subnets = [{"SubnetId": "subnet-c", "AvailabilityZone": "us-east-1c"}]
        with patch.object(asg_module, "describe_subnets", return_value=subnets):
            after = _project(module, _as_group(), vpc_zone_identifier=["subnet-c"])
        assert after["vpc_zone_identifier"] == ["subnet-c"]
        assert after["availability_zones"] == ["us-east-1c"]

    def test_subnets_are_not_looked_up_when_not_specified(self, module):
        with patch.object(asg_module, "describe_subnets") as describe:
            after = _project(module, _as_group())
        describe.assert_not_called()
        assert after["availability_zones"] == _view()["availability_zones"]

    def test_placement_group_cannot_be_modified(self, module):
        after = _project(module, _as_group(PlacementGroup="old"), placement_group="new")
        assert after["placement_group"] == "old"

    def test_suspended_processes_are_replaced(self, module):
        after = _project(module, _as_group(), suspend_processes=["AZRebalance"])
        assert after["suspended_processes"] == ["AZRebalance"]

    def test_metrics_enabled(self, module):
        after = _project(
            module,
            _as_group(EnabledMetrics=[]),
            metrics_collection=True,
            metrics_list=["GroupMinSize", "GroupDesiredCapacity"],
        )
        assert after["metrics_collection"] == [
            {"metric": "GroupDesiredCapacity", "granularity": "1Minute"},
            {"metric": "GroupMinSize", "granularity": "1Minute"},
        ]

    def test_metrics_disabled(self, module):
        after = _project(module, _as_group(), metrics_collection=False, metrics_list=["GroupMinSize"])
        assert after["metrics_collection"] == [{"metric": "GroupMaxSize", "granularity": "1Minute"}]

    def test_switch_to_launch_template(self, module):
        with patch.object(asg_module, "_describe_launch_templates", return_value=[LAUNCH_TEMPLATE]):
            after = _project(
                module,
                _as_group(),
                launch_template={"launch_template_id": "lt-1", "launch_template_name": None, "version": "$Latest"},
            )
        assert "launch_config_name" not in after
        assert after["launch_template"] == {
            "launch_template_id": "lt-1",
            "launch_template_name": "my-lt",
            "version": "$Latest",
        }

    def test_mixed_instances_policy_keeps_the_defaults_of_aws(self, module):
        group = _as_group(
            MixedInstancesPolicy={
                "LaunchTemplate": {
                    "LaunchTemplateSpecification": {
                        "LaunchTemplateId": "lt-1",
                        "LaunchTemplateName": "my-lt",
                        "Version": "3",
                    },
                    "Overrides": [{"InstanceType": "t3.micro"}],
                },
                "InstancesDistribution": {
                    "OnDemandAllocationStrategy": "prioritized",
                    "OnDemandBaseCapacity": 0,
                    "SpotAllocationStrategy": "lowest-price",
                },
            }
        )
        del group["LaunchConfigurationName"]
        with patch.object(asg_module, "_describe_launch_templates", return_value=[LAUNCH_TEMPLATE]):
            after = _project(
                module,
                group,
                launch_template={"launch_template_id": "lt-1", "launch_template_name": None, "version": None},
                mixed_instances_policy={
                    "instance_types": ["t3.micro"],
                    "instances_distribution": {"on_demand_base_capacity": 2},
                },
            )
        assert after["mixed_instances_policy"]["instances_distribution"] == {
            "on_demand_allocation_strategy": "prioritized",
            "on_demand_base_capacity": 2,
            "spot_allocation_strategy": "lowest-price",
        }
        assert after["mixed_instances_policy"]["launch_template"]["overrides"] == [{"instance_type": "t3.micro"}]

    def test_mixed_instances_policy_without_changes(self, module):
        group = _as_group(
            MixedInstancesPolicy={
                "LaunchTemplate": {
                    "LaunchTemplateSpecification": {
                        "LaunchTemplateId": "lt-1",
                        "LaunchTemplateName": "my-lt",
                        "Version": "3",
                    },
                    "Overrides": [{"InstanceType": "t3.micro"}],
                },
                "InstancesDistribution": {"OnDemandBaseCapacity": 0},
            }
        )
        del group["LaunchConfigurationName"]
        with patch.object(asg_module, "_describe_launch_templates", return_value=[LAUNCH_TEMPLATE]):
            after = _project(
                module,
                group,
                launch_template={"launch_template_id": "lt-1", "launch_template_name": None, "version": None},
                mixed_instances_policy={"instance_types": ["t3.micro"], "instances_distribution": None},
            )
        assert after["mixed_instances_policy"] == _view(group)["mixed_instances_policy"]


class TestExitJson:
    def test_no_diff_without_diff_mode(self, module):
        module._diff = False
        with patch.object(asg_module, "describe_autoscaling_groups", return_value=[_as_group()]):
            asg_module._record_asg_diff(MagicMock())
            with pytest.raises(SystemExit):
                asg_module._exit_json(changed=False)
        module.exit_json.assert_called_once_with(changed=False)

    def test_diff_with_diff_mode(self, module):
        with patch.object(asg_module, "describe_autoscaling_groups", return_value=[_as_group()]):
            asg_module._record_asg_diff(MagicMock())
            with pytest.raises(SystemExit):
                asg_module._exit_json(changed=False)
        (kwargs,) = [call.kwargs for call in module.exit_json.call_args_list]
        assert set(kwargs["diff"]) == {"before", "after"}
        assert kwargs["diff"]["before"]["auto_scaling_group"] == _view()

    def test_diff_is_not_gated_on_changed(self, module):
        with patch.object(asg_module, "describe_autoscaling_groups", return_value=[_as_group()]):
            asg_module._record_asg_diff(MagicMock())
            with pytest.raises(SystemExit):
                asg_module._exit_json(changed=False)
        assert "diff" in module.exit_json.call_args.kwargs


class TestMain:
    @pytest.fixture(name="main_module")
    def fixture_main_module(self):
        """Run main() with a mocked AnsibleAWSModule"""
        module = MagicMock()
        module.params = _params(launch_config_name="my-lc", min_size=1, max_size=1)
        module.check_mode = False
        module._diff = True
        module.exit_json.side_effect = SystemExit
        with patch.object(asg_module, "AnsibleAWSModule", return_value=module):
            with patch.object(asg_module, "module", module, create=True), patch.object(asg_module, "asg_diff", None):
                yield module

    def _run_main(self, main_module):
        with pytest.raises(SystemExit):
            asg_module.main()
        return main_module.exit_json.call_args.kwargs

    @pytest.mark.parametrize("diff_mode", [True, False])
    def test_create(self, main_module, diff_mode):
        main_module._diff = diff_mode
        with patch.object(asg_module, "asg_exists", return_value=False):
            with patch.object(asg_module, "describe_autoscaling_groups", return_value=[]):
                with patch.object(asg_module, "create_autoscaling_group", return_value=(True, {"min_size": 1})):
                    result = self._run_main(main_module)
        assert result["changed"] is True
        assert result["min_size"] == 1
        if diff_mode:
            assert result["diff"]["before"] == {"auto_scaling_group": None}
            assert result["diff"]["after"]["auto_scaling_group"]["launch_config_name"] == "my-lc"
        else:
            assert "diff" not in result

    @pytest.mark.parametrize("diff_mode", [True, False])
    def test_absent(self, main_module, diff_mode):
        main_module._diff = diff_mode
        main_module.params = _params(state="absent")
        with patch.object(asg_module, "asg_exists", return_value=True):
            with patch.object(asg_module, "describe_autoscaling_groups", return_value=[_as_group()]):
                with patch.object(asg_module, "delete_autoscaling_group", return_value=True):
                    result = self._run_main(main_module)
        assert result["changed"] is True
        if diff_mode:
            assert result["diff"]["before"]["auto_scaling_group"] == _view()
            assert result["diff"]["after"] == {"auto_scaling_group": None}
        else:
            assert "diff" not in result

    def test_absent_already_absent(self, main_module):
        main_module.params = _params(state="absent")
        with patch.object(asg_module, "asg_exists", return_value=False):
            with patch.object(asg_module, "describe_autoscaling_groups", return_value=[]):
                with patch.object(asg_module, "delete_autoscaling_group", return_value=False):
                    result = self._run_main(main_module)
        assert result["changed"] is False
        assert result["diff"] == {"before": {"auto_scaling_group": None}, "after": {"auto_scaling_group": None}}

    def test_update(self, main_module):
        main_module.params = _params(max_size=10, launch_config_name=None)
        with patch.object(asg_module, "asg_exists", return_value=True):
            with patch.object(asg_module, "describe_autoscaling_groups", return_value=[_as_group()]):
                with patch.object(asg_module, "create_autoscaling_group", return_value=(True, {"max_size": 10})):
                    result = self._run_main(main_module)
        assert result["diff"]["before"]["auto_scaling_group"]["max_size"] == 3
        assert result["diff"]["after"]["auto_scaling_group"]["max_size"] == 10

    def test_diff_is_computed_before_any_change(self, main_module):
        """The group is described by the diff before create_autoscaling_group is called"""
        calls = []

        def describe(connection, name):
            calls.append("describe")
            return [_as_group()]

        def create(connection):
            calls.append("create")
            return True, {}

        with patch.object(asg_module, "asg_exists", return_value=True):
            with patch.object(asg_module, "describe_autoscaling_groups", side_effect=describe):
                with patch.object(asg_module, "create_autoscaling_group", side_effect=create):
                    self._run_main(main_module)
        assert calls == ["describe", "create"]

    @pytest.mark.parametrize("diff_mode", [True, False])
    def test_check_mode_create(self, main_module, diff_mode):
        main_module._diff = diff_mode
        main_module.check_mode = True
        main_module.params = _params(launch_config_name="my-lc", min_size=1, max_size=1)
        with patch.object(asg_module, "asg_exists", return_value=False):
            with patch.object(asg_module, "describe_autoscaling_groups", return_value=[]):
                result = self._run_main(main_module)
        assert result["changed"] is True
        assert result["msg"] == "Would have created AutoScalingGroup if not in check_mode."
        assert ("diff" in result) is diff_mode

    @pytest.mark.parametrize("diff_mode", [True, False])
    def test_check_mode_update(self, main_module, diff_mode):
        main_module._diff = diff_mode
        main_module.check_mode = True
        main_module.params = _params(max_size=10)
        with patch.object(asg_module, "asg_exists", return_value=True):
            with patch.object(asg_module, "describe_autoscaling_groups", return_value=[_as_group()]):
                result = self._run_main(main_module)
        assert result["msg"] == "Would have modified AutoScalingGroup if required if not in check_mode."
        assert ("diff" in result) is diff_mode
        if diff_mode:
            assert result["diff"]["after"]["auto_scaling_group"]["max_size"] == 10

    @pytest.mark.parametrize("diff_mode", [True, False])
    def test_check_mode_delete(self, main_module, diff_mode):
        main_module._diff = diff_mode
        main_module.check_mode = True
        main_module.params = _params(state="absent", notification_topic=None)
        with patch.object(asg_module, "asg_exists", return_value=True):
            with patch.object(asg_module, "describe_autoscaling_groups", return_value=[_as_group()]):
                result = self._run_main(main_module)
        assert result["msg"] == "Would have deleted AutoScalingGroup if not in check_mode."
        assert ("diff" in result) is diff_mode
        if diff_mode:
            assert result["diff"]["after"] == {"auto_scaling_group": None}

    def test_check_mode_and_real_mode_have_the_same_after(self, main_module):
        params = dict(max_size=10, tags=[{"a": "1"}, {"b": "2"}], purge_tags=True)
        results = []
        for check_mode in (True, False):
            main_module.check_mode = check_mode
            main_module.params = _params(**params)
            main_module.exit_json.reset_mock()
            with patch.object(asg_module, "asg_exists", return_value=True):
                with patch.object(asg_module, "describe_autoscaling_groups", return_value=[_as_group()]):
                    with patch.object(asg_module, "create_autoscaling_group", return_value=(True, {})):
                        results.append(self._run_main(main_module))
        assert results[0]["diff"] == results[1]["diff"]
        assert results[0]["diff"]["after"]["auto_scaling_group"]["tags"] == [_tag("a", "1"), _tag("b", "2")]

    def test_property_changes_are_not_returned(self, main_module):
        """The properties that changed are only logged, they are not part of the result"""
        main_module.params = _params(
            max_size=10,
            wait_for_instances=False,
            health_check_period=300,
            default_cooldown=300,
            termination_policies=["Default"],
            load_balancers=None,
            target_group_arns=None,
            availability_zones=None,
            vpc_zone_identifier=None,
        )
        main_module.params["launch_config_name"] = "my-lc"
        initial = {"max_size": 3, "instances": []}
        final = {"max_size": 10, "instances": []}
        with patch.object(asg_module, "get_properties", side_effect=[initial, final]):
            with patch.object(asg_module, "suspend_processes", return_value=False):
                with patch.object(asg_module, "apply_asg_tag_changes", return_value=False):
                    with patch.object(asg_module, "update_load_balancers", return_value=False):
                        with patch.object(asg_module, "update_target_groups", return_value=False):
                            with patch.object(asg_module, "update_metrics_collection", return_value=False):
                                with patch.object(asg_module, "update_asg"):
                                    with patch.object(
                                        asg_module, "describe_autoscaling_groups", return_value=[_as_group()]
                                    ):
                                        with patch.object(
                                            asg_module,
                                            "get_launch_object",
                                            return_value={"LaunchConfigurationName": "my-lc"},
                                        ):
                                            changed, properties = asg_module._update_existing_asg(
                                                MagicMock(), "my-asg", MagicMock(), _as_group()
                                            )
        assert changed is True
        assert properties == {"max_size": 10, "instances": []}
        main_module.debug.assert_called()
