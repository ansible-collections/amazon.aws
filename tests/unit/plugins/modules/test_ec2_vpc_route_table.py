# -*- coding: utf-8 -*-

# Copyright (c) 2026 Red Hat, Inc.
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

from unittest.mock import MagicMock

import pytest

from ansible_collections.amazon.aws.plugins.modules import ec2_vpc_route_table

EMPTY_STATE = {"routes": [], "subnets": [], "gateway_id": None}

IGW_DEFAULT_ROUTE = {
    "destination_cidr_block": "0.0.0.0/0",
    "gateway_id": "igw-abc123",
}
IGW_IPV6_ROUTE = {
    "destination_ipv6_cidr_block": "::/0",
    "gateway_id": "igw-abc123",
}
TGW_ROUTE = {
    "destination_cidr_block": "172.16.0.0/12",
    "transit_gateway_id": "tgw-abc123",
}
NAT_ROUTE = {
    "destination_cidr_block": "0.0.0.0/0",
    "nat_gateway_id": "nat-abc123",
}


class TestNormalizeDiff:
    def test_sorts_routes_and_subnets(self):
        result = ec2_vpc_route_table.normalize_diff(
            {
                "before": {
                    "routes": [TGW_ROUTE, IGW_DEFAULT_ROUTE],
                    "subnets": ["subnet-b", "subnet-a"],
                    "gateway_id": "igw-abc123",
                },
                "after": {
                    "routes": [IGW_DEFAULT_ROUTE],
                    "subnets": ["subnet-a"],
                    "gateway_id": None,
                },
            }
        )

        assert result["before"]["routes"] == [IGW_DEFAULT_ROUTE, TGW_ROUTE]
        assert result["before"]["subnets"] == ["subnet-a", "subnet-b"]
        assert result["after"]["routes"] == [IGW_DEFAULT_ROUTE]
        assert result["after"]["subnets"] == ["subnet-a"]
        assert result["after"]["gateway_id"] is None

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
        assert ec2_vpc_route_table.normalize_diff(buffer) == {"before": EMPTY_STATE, "after": EMPTY_STATE}


class TestRouteToDiffDict:
    def test_ignores_local_route(self):
        route = {
            "DestinationCidrBlock": "10.0.0.0/16",
            "GatewayId": "local",
            "Origin": "CreateRouteTable",
            "State": "active",
        }
        assert ec2_vpc_route_table.route_to_diff_dict(route) is None

    def test_ignores_vgw_propagated_route(self):
        route = {
            "DestinationCidrBlock": "192.168.0.0/16",
            "GatewayId": "vgw-abc123",
            "Origin": "EnableVgwRoutePropagation",
            "State": "active",
        }
        assert ec2_vpc_route_table.route_to_diff_dict(route) is None

    def test_igw_route(self):
        route = {
            "DestinationCidrBlock": "0.0.0.0/0",
            "GatewayId": "igw-abc123",
            "Origin": "CreateRoute",
            "State": "active",
        }
        assert ec2_vpc_route_table.route_to_diff_dict(route) == IGW_DEFAULT_ROUTE

    def test_nat_gateway_route(self):
        route = {
            "DestinationCidrBlock": "0.0.0.0/0",
            "NatGatewayId": "nat-abc123",
            "Origin": "CreateRoute",
            "State": "active",
        }
        assert ec2_vpc_route_table.route_to_diff_dict(route) == NAT_ROUTE

    def test_ipv6_route(self):
        route = {
            "DestinationIpv6CidrBlock": "::/0",
            "GatewayId": "igw-abc123",
            "Origin": "CreateRoute",
            "State": "active",
        }
        assert ec2_vpc_route_table.route_to_diff_dict(route) == IGW_IPV6_ROUTE


class TestSnapshotAndDesiredState:
    def test_snapshot_filters_local_and_propagated_routes(self):
        route_table = {
            "Routes": [
                {
                    "DestinationCidrBlock": "10.0.0.0/16",
                    "GatewayId": "local",
                    "Origin": "CreateRouteTable",
                    "State": "active",
                },
                {
                    "DestinationCidrBlock": "0.0.0.0/0",
                    "GatewayId": "igw-abc123",
                    "Origin": "CreateRoute",
                    "State": "active",
                },
                {
                    "DestinationCidrBlock": "192.168.0.0/16",
                    "GatewayId": "vgw-abc123",
                    "Origin": "EnableVgwRoutePropagation",
                    "State": "active",
                },
            ],
            "Associations": [
                {
                    "Main": False,
                    "SubnetId": "subnet-aaa",
                    "RouteTableAssociationId": "rtbassoc-1",
                    "AssociationState": {"State": "associated"},
                },
                {
                    "Main": False,
                    "GatewayId": "igw-abc123",
                    "RouteTableAssociationId": "rtbassoc-2",
                    "AssociationState": {"State": "associated"},
                },
                {"Main": True, "RouteTableAssociationId": "rtbassoc-main"},
            ],
        }

        assert ec2_vpc_route_table.snapshot_route_table_state(route_table) == {
            "routes": [IGW_DEFAULT_ROUTE],
            "subnets": ["subnet-aaa"],
            "gateway_id": "igw-abc123",
        }

    def test_desired_state_with_purge_routes(self):
        module = MagicMock()
        module.params = {
            "routes": [],
            "purge_routes": True,
            "purge_subnets": True,
            "subnets": ["subnet-aaa", "subnet-bbb"],
            "gateway_id": None,
        }
        route_specs = [
            {"DestinationCidrBlock": "172.16.0.0/12", "TransitGatewayId": "tgw-abc123"},
            {"DestinationCidrBlock": "0.0.0.0/0", "GatewayId": "igw-abc123"},
        ]

        desired = ec2_vpc_route_table.desired_route_table_state(
            module, route_specs, ["subnet-bbb", "subnet-aaa"], before={}
        )
        normalized = ec2_vpc_route_table.normalize_diff({"before": {}, "after": desired})["after"]

        assert normalized["routes"] == [IGW_DEFAULT_ROUTE, TGW_ROUTE]
        assert normalized["subnets"] == ["subnet-aaa", "subnet-bbb"]
        assert normalized["gateway_id"] is None

    def test_desired_state_preserves_subnets_when_omitted(self):
        module = MagicMock()
        module.params = {
            "purge_routes": True,
            "subnets": None,
            "gateway_id": None,
        }
        before = {
            "routes": [IGW_DEFAULT_ROUTE],
            "subnets": ["subnet-aaa"],
            "gateway_id": "igw-abc123",
        }

        desired = ec2_vpc_route_table.desired_route_table_state(module, [], [], before=before)

        assert desired["subnets"] == ["subnet-aaa"]
        assert desired["gateway_id"] == "igw-abc123"
        assert desired["routes"] == []

    def test_desired_state_purge_retains_ipv6_routes(self):
        # ensure_routes only purges DestinationCidrBlock routes; IPv6 stays unless replaced.
        module = MagicMock()
        module.params = {
            "purge_routes": True,
            "subnets": None,
            "gateway_id": None,
        }
        before = {
            "routes": [IGW_DEFAULT_ROUTE, IGW_IPV6_ROUTE, TGW_ROUTE],
            "subnets": [],
            "gateway_id": None,
        }
        route_specs = [{"DestinationCidrBlock": "0.0.0.0/0", "GatewayId": "igw-abc123"}]

        desired = ec2_vpc_route_table.desired_route_table_state(module, route_specs, [], before=before)
        normalized = ec2_vpc_route_table.normalize_diff({"before": {}, "after": desired})["after"]

        # Sorted by dest key: empty IPv4 cidr (IPv6 route) comes before 0.0.0.0/0
        assert normalized["routes"] == [IGW_IPV6_ROUTE, IGW_DEFAULT_ROUTE]

    def test_desired_state_disassociates_gateway(self):
        module = MagicMock()
        module.params = {
            "purge_routes": True,
            "subnets": None,
            "gateway_id": "None",
        }
        before = {"routes": [], "subnets": [], "gateway_id": "igw-abc123"}

        desired = ec2_vpc_route_table.desired_route_table_state(module, [], [], before=before)

        assert desired["gateway_id"] is None

    def test_desired_state_without_purge_merges_routes(self):
        module = MagicMock()
        module.params = {
            "purge_routes": False,
            "subnets": None,
            "gateway_id": None,
        }
        before = {"routes": [IGW_DEFAULT_ROUTE], "subnets": [], "gateway_id": None}
        route_specs = [{"DestinationCidrBlock": "172.16.0.0/12", "TransitGatewayId": "tgw-abc123"}]

        desired = ec2_vpc_route_table.desired_route_table_state(module, route_specs, [], before=before)
        normalized = ec2_vpc_route_table.normalize_diff({"before": {}, "after": desired})["after"]

        assert normalized["routes"] == [IGW_DEFAULT_ROUTE, TGW_ROUTE]


class TestMain:
    def test_normalizes_diff_before_exiting(self, mocker):
        module = MagicMock()
        module.params = {"state": "present"}
        module._diff = True
        module.exit_json.side_effect = SystemExit(0)
        mocker.patch(
            "ansible_collections.amazon.aws.plugins.modules.ec2_vpc_route_table.AnsibleAWSModule",
            return_value=module,
        )
        mocker.patch.object(module, "client", return_value=MagicMock())
        mocker.patch(
            "ansible_collections.amazon.aws.plugins.modules.ec2_vpc_route_table.ensure_route_table_present",
            return_value={
                "changed": True,
                "route_table": {"id": "rtb-123"},
                "diff": {
                    "before": {"routes": [TGW_ROUTE, IGW_DEFAULT_ROUTE], "subnets": [], "gateway_id": None},
                    "after": {"routes": [IGW_DEFAULT_ROUTE], "subnets": [], "gateway_id": None},
                },
            },
        )

        with pytest.raises(SystemExit):
            ec2_vpc_route_table.main()

        module.exit_json.assert_called_once_with(
            changed=True,
            route_table={"id": "rtb-123"},
            diff={
                "before": {"routes": [IGW_DEFAULT_ROUTE, TGW_ROUTE], "subnets": [], "gateway_id": None},
                "after": {"routes": [IGW_DEFAULT_ROUTE], "subnets": [], "gateway_id": None},
            },
        )

    def test_drops_diff_when_diff_mode_is_off(self, mocker):
        module = MagicMock()
        module.params = {"state": "present"}
        module._diff = False
        module.exit_json.side_effect = SystemExit(0)
        mocker.patch(
            "ansible_collections.amazon.aws.plugins.modules.ec2_vpc_route_table.AnsibleAWSModule",
            return_value=module,
        )
        mocker.patch.object(module, "client", return_value=MagicMock())
        mocker.patch(
            "ansible_collections.amazon.aws.plugins.modules.ec2_vpc_route_table.ensure_route_table_present",
            return_value={
                "changed": True,
                "route_table": {"id": "rtb-123"},
                "diff": {"before": {}, "after": {"routes": [IGW_DEFAULT_ROUTE]}},
            },
        )

        with pytest.raises(SystemExit):
            ec2_vpc_route_table.main()

        module.exit_json.assert_called_once_with(changed=True, route_table={"id": "rtb-123"})
