# -*- coding: utf-8 -*-

# Copyright: Contributors to the Ansible project
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

from unittest.mock import MagicMock

import pytest

try:
    import botocore
except ImportError:
    pass

from ansible_collections.amazon.aws.plugins.module_utils.botocore import HAS_BOTO3
from ansible_collections.amazon.aws.plugins.module_utils.dsql import AnsibleDSQLError
from ansible_collections.amazon.aws.plugins.module_utils.dsql import create_cluster
from ansible_collections.amazon.aws.plugins.module_utils.dsql import delete_cluster
from ansible_collections.amazon.aws.plugins.module_utils.dsql import find_clusters
from ansible_collections.amazon.aws.plugins.module_utils.dsql import get_cluster
from ansible_collections.amazon.aws.plugins.module_utils.dsql import list_clusters
from ansible_collections.amazon.aws.plugins.module_utils.dsql import tag_resource
from ansible_collections.amazon.aws.plugins.module_utils.dsql import untag_resource
from ansible_collections.amazon.aws.plugins.module_utils.dsql import update_cluster

if not HAS_BOTO3:
    pytestmark = pytest.mark.skip("test_dsql_api.py requires the python modules 'boto3' and 'botocore'")


def _client_error(code):
    return botocore.exceptions.ClientError({"Error": {"Code": code, "Message": code}}, "GetCluster")


def _mock_client(clusters, vanished=()):
    """A client whose list_clusters returns every cluster and get_cluster describes them, except
    the identifiers in vanished, which raise ResourceNotFoundException."""
    by_id = {c["identifier"]: c for c in clusters}
    client = MagicMock()
    client.get_paginator.return_value.paginate.return_value.build_full_result.return_value = {
        "clusters": [{"identifier": c["identifier"], "arn": c["arn"]} for c in clusters]
    }

    def _get_cluster(identifier):
        if identifier in vanished:
            raise _client_error("ResourceNotFoundException")
        return by_id[identifier]

    client.get_cluster.side_effect = _get_cluster
    return client


class TestGetCluster:
    def test_found(self, make_cluster):
        client = _mock_client([make_cluster("a")])
        assert get_cluster(client, "a")["identifier"] == "a"
        client.get_cluster.assert_called_once_with(identifier="a")

    def test_missing_returns_none(self, make_cluster):
        client = _mock_client([make_cluster("a")], vanished=("a",))
        assert get_cluster(client, "a") is None

    def test_other_error_raises(self):
        client = MagicMock()
        client.get_cluster.side_effect = _client_error("AccessDeniedException")
        with pytest.raises(AnsibleDSQLError, match="Failed to get cluster a"):
            get_cluster(client, "a")


class TestListClusters:
    def test_flattens_pages(self, stubbed_client):
        client, stubber = stubbed_client
        stubber.add_response("list_clusters", {"clusters": [{"identifier": "a", "arn": "arn-a"}], "nextToken": "t"})
        stubber.add_response("list_clusters", {"clusters": [{"identifier": "b", "arn": "arn-b"}]}, {"nextToken": "t"})
        assert list_clusters(client) == [{"identifier": "a", "arn": "arn-a"}, {"identifier": "b", "arn": "arn-b"}]

    def test_error_raises(self):
        client = MagicMock()
        client.get_paginator.return_value.paginate.return_value.build_full_result.side_effect = _client_error(
            "AccessDeniedException"
        )
        with pytest.raises(AnsibleDSQLError, match="Failed to list clusters"):
            list_clusters(client)


class TestFindClusters:
    def test_no_name_returns_all(self, make_cluster):
        clusters = [make_cluster("a", name="one"), make_cluster("b"), make_cluster("c", name="two")]
        assert find_clusters(_mock_client(clusters)) == clusters

    def test_name_keeps_exact_matches_only(self, make_cluster):
        clusters = [
            make_cluster("a", name="one"),
            make_cluster("b", name="one-two"),
            make_cluster("c", name="One"),
            make_cluster("d"),
            make_cluster("e", name="one"),
        ]
        found = find_clusters(_mock_client(clusters), "one")
        assert [c["identifier"] for c in found] == ["a", "e"]

    @pytest.mark.parametrize("status", ["CREATING", "DELETING", "PENDING_DELETE", "DELETED", "FAILED"])
    def test_any_status_matches(self, make_cluster, status):
        clusters = [make_cluster("a", status=status, name="one")]
        assert find_clusters(_mock_client(clusters), "one") == clusters

    def test_cluster_vanishing_between_list_and_get_is_skipped(self, make_cluster):
        clusters = [make_cluster("a", name="one"), make_cluster("b", name="one")]
        found = find_clusters(_mock_client(clusters, vanished=("a",)), "one")
        assert [c["identifier"] for c in found] == ["b"]

    @pytest.mark.parametrize("name", [None, "one"])
    def test_no_clusters(self, name):
        client = _mock_client([])
        assert find_clusters(client, name) == []
        client.get_cluster.assert_not_called()


ARN = "arn:aws:dsql:us-east-1:123456789012:cluster/a"


def _summary(make_cluster, status="ACTIVE"):
    cluster = make_cluster("a", status=status)
    return {k: cluster[k] for k in ("identifier", "arn", "status", "creationTime")}


class TestCreateCluster:
    def test_passes_params_through(self, stubbed_client, make_cluster):
        client, stubber = stubbed_client
        params = {
            "deletionProtectionEnabled": False,
            "kmsEncryptionKey": "AWS_OWNED_KMS_KEY",
            "multiRegionProperties": {"witnessRegion": "us-west-2", "clusters": [ARN]},
            "tags": {"Name": "one", "CamelKey": "v"},
            "clientToken": "token",
        }
        response = dict(_summary(make_cluster, status="CREATING"), deletionProtectionEnabled=False)
        stubber.add_response("create_cluster", response, params)
        assert create_cluster(client, **params)["status"] == "CREATING"

    def test_error_raises(self, stubbed_client):
        client, stubber = stubbed_client
        stubber.add_client_error("create_cluster", service_error_code="ServiceQuotaExceededException")
        with pytest.raises(AnsibleDSQLError, match="Failed to create cluster"):
            create_cluster(client, clientToken="token")


class TestUpdateCluster:
    def test_passes_params_through(self, stubbed_client, make_cluster):
        client, stubber = stubbed_client
        params = {"deletionProtectionEnabled": False, "kmsEncryptionKey": "AWS_OWNED_KMS_KEY"}
        stubber.add_response(
            "update_cluster", _summary(make_cluster, status="UPDATING"), dict(identifier="a", **params)
        )
        assert update_cluster(client, "a", **params)["status"] == "UPDATING"

    def test_error_raises(self, stubbed_client):
        client, stubber = stubbed_client
        stubber.add_client_error("update_cluster", service_error_code="ConflictException")
        with pytest.raises(AnsibleDSQLError, match="Failed to update cluster a"):
            update_cluster(client, "a", deletionProtectionEnabled=False)


class TestDeleteCluster:
    def test_returns_response(self, stubbed_client, make_cluster):
        client, stubber = stubbed_client
        stubber.add_response("delete_cluster", _summary(make_cluster, status="DELETING"), {"identifier": "a"})
        assert delete_cluster(client, "a")["status"] == "DELETING"

    def test_missing_is_already_gone(self, stubbed_client):
        client, stubber = stubbed_client
        stubber.add_client_error("delete_cluster", service_error_code="ResourceNotFoundException")
        assert delete_cluster(client, "a") is False

    def test_error_raises(self, stubbed_client):
        client, stubber = stubbed_client
        stubber.add_client_error("delete_cluster", service_error_code="ConflictException")
        with pytest.raises(AnsibleDSQLError, match="Failed to delete cluster a"):
            delete_cluster(client, "a")


class TestTagResource:
    def test_passes_params_through(self, stubbed_client):
        client, stubber = stubbed_client
        stubber.add_response("tag_resource", {}, {"resourceArn": ARN, "tags": {"CamelKey": "v", "snake_key": "w"}})
        assert tag_resource(client, ARN, {"CamelKey": "v", "snake_key": "w"}) is None

    def test_error_raises(self, stubbed_client):
        client, stubber = stubbed_client
        stubber.add_client_error("tag_resource", service_error_code="ServiceQuotaExceededException")
        with pytest.raises(AnsibleDSQLError, match=f"Failed to tag cluster {ARN}"):
            tag_resource(client, ARN, {"k": "v"})


class TestUntagResource:
    def test_passes_params_through(self, stubbed_client):
        client, stubber = stubbed_client
        stubber.add_response("untag_resource", {}, {"resourceArn": ARN, "tagKeys": ["CamelKey", "snake_key"]})
        assert untag_resource(client, ARN, ["CamelKey", "snake_key"]) is None

    def test_error_raises(self, stubbed_client):
        client, stubber = stubbed_client
        stubber.add_client_error("untag_resource", service_error_code="AccessDeniedException")
        with pytest.raises(AnsibleDSQLError, match=f"Failed to untag cluster {ARN}"):
            untag_resource(client, ARN, ["k"])
