# -*- coding: utf-8 -*-

# Copyright (c) 2026 Red Hat, Inc.
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

from unittest.mock import MagicMock

import pytest

from ansible_collections.amazon.aws.plugins.modules import ec2_vpc_nacl

EMPTY_STATE = {"ingress": [], "egress": [], "subnets": []}

TCP_22 = {
    "rule_num": 100,
    "protocol": "tcp",
    "rule_action": "allow",
    "cidr": "0.0.0.0/0",
    "icmp_type": None,
    "icmp_code": None,
    "port_from": 22,
    "port_to": 22,
}
TCP_80 = {
    "rule_num": 200,
    "protocol": "tcp",
    "rule_action": "allow",
    "cidr": "0.0.0.0/0",
    "icmp_type": None,
    "icmp_code": None,
    "port_from": 80,
    "port_to": 80,
}
ALL_EGRESS = {
    "rule_num": 100,
    "protocol": "all",
    "rule_action": "allow",
    "cidr": "0.0.0.0/0",
    "icmp_type": None,
    "icmp_code": None,
    "port_from": 0,
    "port_to": 65535,
}
ICMP_RULE = {
    "rule_num": 300,
    "protocol": "icmp",
    "rule_action": "allow",
    "cidr": "0.0.0.0/0",
    "icmp_type": 0,
    "icmp_code": 8,
    "port_from": None,
    "port_to": None,
}
IPV6_TCP_80 = {
    "rule_num": 205,
    "protocol": "tcp",
    "rule_action": "allow",
    "cidr": "::/0",
    "icmp_type": None,
    "icmp_code": None,
    "port_from": 80,
    "port_to": 80,
}


class TestNormalizeDiff:
    def test_sorts_rules_and_subnets(self):
        result = ec2_vpc_nacl.normalize_diff(
            {
                "before": {
                    "ingress": [TCP_80, TCP_22],
                    "egress": [ALL_EGRESS],
                    "subnets": ["subnet-b", "subnet-a"],
                },
                "after": {
                    "ingress": [TCP_22],
                    "egress": [],
                    "subnets": ["subnet-a"],
                },
            }
        )

        assert result["before"]["ingress"] == [TCP_22, TCP_80]
        assert result["before"]["subnets"] == ["subnet-a", "subnet-b"]
        assert result["after"]["ingress"] == [TCP_22]
        assert result["after"]["egress"] == []
        assert result["after"]["subnets"] == ["subnet-a"]

    @pytest.mark.parametrize(
        "buffer",
        [
            {},
            {"before": {}, "after": {}},
            {"before": None, "after": None},
        ],
        ids=["empty", "empty-states", "none-states"],
    )
    def test_absent_states_normalize_to_empty_lists(self, buffer):
        assert ec2_vpc_nacl.normalize_diff(buffer) == {"before": EMPTY_STATE, "after": EMPTY_STATE}


class TestNaclEntryToDict:
    def test_tcp_rule_with_port_range(self):
        entry = {
            "RuleNumber": 100,
            "Protocol": "6",
            "RuleAction": "allow",
            "Egress": False,
            "CidrBlock": "0.0.0.0/0",
            "PortRange": {"From": 22, "To": 22},
        }
        assert ec2_vpc_nacl.nacl_entry_to_dict(entry) == TCP_22

    def test_all_protocol_gets_default_port_range(self):
        entry = {
            "RuleNumber": 100,
            "Protocol": "-1",
            "RuleAction": "allow",
            "Egress": True,
            "CidrBlock": "0.0.0.0/0",
        }
        assert ec2_vpc_nacl.nacl_entry_to_dict(entry) == ALL_EGRESS

    def test_icmp_rule(self):
        entry = {
            "RuleNumber": 300,
            "Protocol": "1",
            "RuleAction": "allow",
            "Egress": False,
            "CidrBlock": "0.0.0.0/0",
            "IcmpTypeCode": {"Type": 0, "Code": 8},
        }
        assert ec2_vpc_nacl.nacl_entry_to_dict(entry) == ICMP_RULE

    def test_ipv6_cidr(self):
        entry = {
            "RuleNumber": 205,
            "Protocol": "6",
            "RuleAction": "allow",
            "Egress": False,
            "Ipv6CidrBlock": "::/0",
            "PortRange": {"From": 80, "To": 80},
        }
        assert ec2_vpc_nacl.nacl_entry_to_dict(entry) == IPV6_TCP_80


class TestSnapshotAndDesiredState:
    def test_snapshot_nacl_state_filters_default_deny_rule(self):
        nacl = {
            "Entries": [
                {
                    "RuleNumber": 100,
                    "Protocol": "6",
                    "RuleAction": "allow",
                    "Egress": False,
                    "CidrBlock": "0.0.0.0/0",
                    "PortRange": {"From": 22, "To": 22},
                },
                {
                    "RuleNumber": 32767,
                    "Protocol": "-1",
                    "RuleAction": "deny",
                    "Egress": False,
                    "CidrBlock": "0.0.0.0/0",
                },
                {
                    "RuleNumber": 100,
                    "Protocol": "-1",
                    "RuleAction": "allow",
                    "Egress": True,
                    "CidrBlock": "0.0.0.0/0",
                },
                {
                    "RuleNumber": 32767,
                    "Protocol": "-1",
                    "RuleAction": "deny",
                    "Egress": True,
                    "CidrBlock": "0.0.0.0/0",
                },
            ],
            "Associations": [
                {"SubnetId": "subnet-aaa", "NetworkAclAssociationId": "aclassoc-1"},
                {"SubnetId": "subnet-bbb", "NetworkAclAssociationId": "aclassoc-2"},
            ],
        }

        assert ec2_vpc_nacl.snapshot_nacl_state(nacl) == {
            "ingress": [TCP_22],
            "egress": [ALL_EGRESS],
            "subnets": ["subnet-aaa", "subnet-bbb"],
        }

    def test_desired_state_matches_describe_shape(self):
        module = MagicMock()
        module.params = {
            "ingress": [
                [200, "tcp", "allow", "0.0.0.0/0", None, None, 80, 80],
                [100, "tcp", "allow", "0.0.0.0/0", None, None, 22, 22],
            ],
            "egress": [[100, "all", "allow", "0.0.0.0/0", None, None, None, None]],
        }

        desired = ec2_vpc_nacl.desired_nacl_state(module, ["subnet-bbb", "subnet-aaa"])
        normalized = ec2_vpc_nacl.normalize_diff({"before": {}, "after": desired})["after"]

        assert normalized["ingress"] == [TCP_22, TCP_80]
        assert normalized["egress"] == [ALL_EGRESS]
        assert normalized["subnets"] == ["subnet-aaa", "subnet-bbb"]

    def test_desired_state_keeps_documented_six_element_icmp_rule(self):
        # Docs use a 6-element ICMP list; check-mode prediction must retain type/code.
        module = MagicMock()
        module.params = {
            "ingress": [[300, "icmp", "allow", "0.0.0.0/0", 0, 8]],
            "egress": [],
        }

        desired = ec2_vpc_nacl.desired_nacl_state(module, [])

        assert desired["ingress"] == [ICMP_RULE]


class TestMain:
    def test_normalizes_diff_before_exiting(self, mocker):
        module = MagicMock()
        module.params = {"state": "present"}
        module._diff = True
        module.exit_json.side_effect = SystemExit(0)
        mocker.patch(
            "ansible_collections.amazon.aws.plugins.modules.ec2_vpc_nacl.AnsibleAWSModule",
            return_value=module,
        )
        mocker.patch.object(module, "client", return_value=MagicMock())
        mocker.patch(
            "ansible_collections.amazon.aws.plugins.modules.ec2_vpc_nacl.ensure_present",
            return_value={
                "changed": True,
                "nacl_id": "acl-123",
                "diff": {
                    "before": {"ingress": [TCP_80, TCP_22], "egress": [], "subnets": []},
                    "after": {"ingress": [TCP_22], "egress": [], "subnets": []},
                },
            },
        )

        with pytest.raises(SystemExit):
            ec2_vpc_nacl.main()

        module.exit_json.assert_called_once_with(
            changed=True,
            nacl_id="acl-123",
            diff={
                "before": {"ingress": [TCP_22, TCP_80], "egress": [], "subnets": []},
                "after": {"ingress": [TCP_22], "egress": [], "subnets": []},
            },
        )

    def test_drops_diff_when_diff_mode_is_off(self, mocker):
        module = MagicMock()
        module.params = {"state": "present"}
        module._diff = False
        module.exit_json.side_effect = SystemExit(0)
        mocker.patch(
            "ansible_collections.amazon.aws.plugins.modules.ec2_vpc_nacl.AnsibleAWSModule",
            return_value=module,
        )
        mocker.patch.object(module, "client", return_value=MagicMock())
        mocker.patch(
            "ansible_collections.amazon.aws.plugins.modules.ec2_vpc_nacl.ensure_present",
            return_value={
                "changed": True,
                "nacl_id": "acl-123",
                "diff": {"before": {}, "after": {"ingress": [TCP_22]}},
            },
        )

        with pytest.raises(SystemExit):
            ec2_vpc_nacl.main()

        module.exit_json.assert_called_once_with(changed=True, nacl_id="acl-123")
