# -*- coding: utf-8 -*-

# Copyright (c) 2026 Red Hat, Inc.
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

from unittest.mock import MagicMock

import pytest

from ansible_collections.amazon.aws.plugins.modules import ec2_vpc_endpoint

EMPTY_STATE = {
    "policy": None,
    "route_table_ids": [],
    "subnet_ids": [],
    "security_group_ids": [],
}

FULL_ACCESS_POLICY = {
    "Statement": [{"Action": "*", "Effect": "Allow", "Principal": "*", "Resource": "*"}],
    "Version": "2008-10-17",
}

RESTRICTED_POLICY = {
    "Statement": [
        {
            "Action": ["s3:GetObject"],
            "Effect": "Allow",
            "Principal": "*",
            "Resource": "arn:aws:s3:::example-bucket/*",
        }
    ],
    "Version": "2012-10-17",
}


class TestNormalizeDiff:
    def test_sorts_association_lists(self):
        result = ec2_vpc_endpoint.normalize_diff(
            {
                "before": {
                    "policy": FULL_ACCESS_POLICY,
                    "route_table_ids": ["rtb-b", "rtb-a"],
                    "subnet_ids": ["subnet-b", "subnet-a"],
                    "security_group_ids": ["sg-b", "sg-a"],
                },
                "after": {
                    "policy": RESTRICTED_POLICY,
                    "route_table_ids": ["rtb-a"],
                    "subnet_ids": [],
                    "security_group_ids": [],
                },
            }
        )

        assert result["before"]["route_table_ids"] == ["rtb-a", "rtb-b"]
        assert result["before"]["subnet_ids"] == ["subnet-a", "subnet-b"]
        assert result["before"]["security_group_ids"] == ["sg-a", "sg-b"]
        assert result["after"]["route_table_ids"] == ["rtb-a"]
        assert result["after"]["policy"] == RESTRICTED_POLICY

    @pytest.mark.parametrize(
        "buffer",
        [
            {},
            {"before": {}, "after": {}},
            {"before": None, "after": None},
        ],
        ids=["empty", "empty-states", "none-states"],
    )
    def test_absent_states_normalize_to_empty(self, buffer):
        assert ec2_vpc_endpoint.normalize_diff(buffer) == {"before": EMPTY_STATE, "after": EMPTY_STATE}


class TestPolicyToDiff:
    def test_parses_json_string_and_sorts_keys(self):
        policy = '{"Version":"2012-10-17","Statement":[{"Effect":"Allow","Action":"*","Principal":"*","Resource":"*"}]}'
        result = ec2_vpc_endpoint.policy_to_diff(policy)
        assert list(result.keys()) == ["Statement", "Version"]
        assert result["Version"] == "2012-10-17"

    def test_accepts_dict(self):
        assert ec2_vpc_endpoint.policy_to_diff(FULL_ACCESS_POLICY) == FULL_ACCESS_POLICY

    def test_none_and_empty(self):
        assert ec2_vpc_endpoint.policy_to_diff(None) is None
        assert ec2_vpc_endpoint.policy_to_diff("") is None


class TestSnapshotAndDesiredState:
    def test_snapshot_endpoint_state(self):
        endpoint = {
            "PolicyDocument": '{"Version":"2008-10-17","Statement":[{"Effect":"Allow","Action":"*","Resource":"*","Principal":"*"}]}',
            "RouteTableIds": ["rtb-bbb", "rtb-aaa"],
            "SubnetIds": [],
            "Groups": [{"GroupId": "sg-abc", "GroupName": "default"}],
        }

        snapshot = ec2_vpc_endpoint.snapshot_endpoint_state(endpoint)
        normalized = ec2_vpc_endpoint.normalize_diff({"before": {}, "after": snapshot})["after"]

        assert normalized["policy"] == FULL_ACCESS_POLICY
        assert normalized["route_table_ids"] == ["rtb-aaa", "rtb-bbb"]
        assert normalized["subnet_ids"] == []
        assert normalized["security_group_ids"] == ["sg-abc"]

    def test_snapshot_accepts_snake_case(self):
        endpoint = {
            "policy_document": FULL_ACCESS_POLICY,
            "route_table_ids": ["rtb-aaa"],
            "subnet_ids": ["subnet-aaa"],
            "groups": [{"group_id": "sg-aaa", "group_name": "web"}],
        }

        assert ec2_vpc_endpoint.snapshot_endpoint_state(endpoint) == {
            "policy": FULL_ACCESS_POLICY,
            "route_table_ids": ["rtb-aaa"],
            "subnet_ids": ["subnet-aaa"],
            "security_group_ids": ["sg-aaa"],
        }

    def test_desired_endpoint_state(self):
        module = MagicMock()
        module.params = {
            "policy": '{"Version":"2012-10-17","Statement":[{"Effect":"Allow","Action":["s3:GetObject"],"Principal":"*","Resource":"arn:aws:s3:::example-bucket/*"}]}',
            "route_table_ids": ["rtb-bbb", "rtb-aaa"],
            "vpc_endpoint_subnets": ["subnet-aaa"],
            "vpc_endpoint_security_groups": ["sg-aaa"],
        }

        desired = ec2_vpc_endpoint.desired_endpoint_state(module)
        normalized = ec2_vpc_endpoint.normalize_diff({"before": {}, "after": desired})["after"]

        assert normalized["policy"] == RESTRICTED_POLICY
        assert normalized["route_table_ids"] == ["rtb-aaa", "rtb-bbb"]
        assert normalized["subnet_ids"] == ["subnet-aaa"]
        assert normalized["security_group_ids"] == ["sg-aaa"]

    def test_desired_state_without_optional_associations(self):
        module = MagicMock()
        module.params = {
            "policy": None,
            "route_table_ids": None,
            "vpc_endpoint_subnets": None,
            "vpc_endpoint_security_groups": None,
        }

        assert ec2_vpc_endpoint.desired_endpoint_state(module) == EMPTY_STATE


class TestMain:
    def test_normalizes_diff_before_exiting(self, mocker):
        module = MagicMock()
        module.params = {"state": "present"}
        module._diff = True
        module.exit_json.side_effect = SystemExit(0)
        mocker.patch(
            "ansible_collections.amazon.aws.plugins.modules.ec2_vpc_endpoint.AnsibleAWSModule",
            return_value=module,
        )
        mocker.patch.object(module, "client", return_value=MagicMock())
        mocker.patch(
            "ansible_collections.amazon.aws.plugins.modules.ec2_vpc_endpoint.setup_creation",
            return_value={
                "changed": True,
                "result": {"vpc_endpoint_id": "vpce-123"},
                "diff": {
                    "before": {},
                    "after": {
                        "policy": FULL_ACCESS_POLICY,
                        "route_table_ids": ["rtb-b", "rtb-a"],
                        "subnet_ids": [],
                        "security_group_ids": [],
                    },
                },
            },
        )

        with pytest.raises(SystemExit):
            ec2_vpc_endpoint.main()

        module.exit_json.assert_called_once_with(
            changed=True,
            result={"vpc_endpoint_id": "vpce-123"},
            diff={
                "before": EMPTY_STATE,
                "after": {
                    "policy": FULL_ACCESS_POLICY,
                    "route_table_ids": ["rtb-a", "rtb-b"],
                    "subnet_ids": [],
                    "security_group_ids": [],
                },
            },
        )

    def test_drops_diff_when_diff_mode_is_off(self, mocker):
        module = MagicMock()
        module.params = {"state": "present"}
        module._diff = False
        module.exit_json.side_effect = SystemExit(0)
        mocker.patch(
            "ansible_collections.amazon.aws.plugins.modules.ec2_vpc_endpoint.AnsibleAWSModule",
            return_value=module,
        )
        mocker.patch.object(module, "client", return_value=MagicMock())
        mocker.patch(
            "ansible_collections.amazon.aws.plugins.modules.ec2_vpc_endpoint.setup_creation",
            return_value={
                "changed": True,
                "result": {"vpc_endpoint_id": "vpce-123"},
                "diff": {"before": {}, "after": {"route_table_ids": ["rtb-a"]}},
            },
        )

        with pytest.raises(SystemExit):
            ec2_vpc_endpoint.main()

        module.exit_json.assert_called_once_with(changed=True, result={"vpc_endpoint_id": "vpce-123"})
