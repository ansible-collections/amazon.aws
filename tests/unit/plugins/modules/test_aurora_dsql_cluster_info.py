# -*- coding: utf-8 -*-

# Copyright: Contributors to the Ansible project
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

from unittest.mock import MagicMock
from unittest.mock import patch

import pytest

from ansible_collections.amazon.aws.plugins.module_utils.dsql import AnsibleDSQLError
from ansible_collections.amazon.aws.plugins.modules import aurora_dsql_cluster_info

module_name = "ansible_collections.amazon.aws.plugins.modules.aurora_dsql_cluster_info"

IDENTIFIER = "abcdefghijklmnopqrstuvwxyz"
OTHER_IDENTIFIER = "zyxwvutsrqponmlkjihgfedcba"


def _cluster(identifier=IDENTIFIER, name="main", **overrides):
    cluster = {
        "identifier": identifier,
        "arn": f"arn:aws:dsql:us-east-1:123456789012:cluster/{identifier}",
        "status": "ACTIVE",
        "deletionProtectionEnabled": True,
        "encryptionDetails": {"encryptionType": "AWS_OWNED_KMS_KEY", "encryptionStatus": "ENABLED"},
        "multiRegionProperties": {"witnessRegion": "us-west-2"},
        "tags": {"Name": name, "CamelKey": "value"},
    }
    cluster.update(overrides)
    return cluster


@pytest.fixture(name="ansible_module")
def fixture_ansible_module():
    module = MagicMock()
    module.params = dict(identifier=None, name=None)
    module.check_mode = False
    module.exit_json.side_effect = SystemExit(0)
    module.fail_json_aws_error.side_effect = SystemExit(1)
    return module


@pytest.fixture(name="client")
def fixture_client():
    return MagicMock()


@patch(module_name + ".find_clusters")
@patch(module_name + ".get_cluster")
class TestDescribeClusters:
    def test_identifier_found(self, m_get, m_find, client, ansible_module):
        ansible_module.params["identifier"] = IDENTIFIER
        m_get.return_value = _cluster()
        clusters = aurora_dsql_cluster_info._describe_clusters(client, ansible_module)
        m_get.assert_called_once_with(client, IDENTIFIER)
        m_find.assert_not_called()
        assert [c["identifier"] for c in clusters] == [IDENTIFIER]
        assert clusters[0]["name"] == "main"

    def test_identifier_not_found(self, m_get, m_find, client, ansible_module):
        ansible_module.params["identifier"] = IDENTIFIER
        m_get.return_value = None
        assert aurora_dsql_cluster_info._describe_clusters(client, ansible_module) == []
        m_find.assert_not_called()

    @pytest.mark.parametrize("count", [0, 1, 2])
    def test_name(self, m_get, m_find, client, ansible_module, count):
        ansible_module.params["name"] = "main"
        m_find.return_value = [_cluster(IDENTIFIER), _cluster(OTHER_IDENTIFIER)][:count]
        clusters = aurora_dsql_cluster_info._describe_clusters(client, ansible_module)
        m_find.assert_called_once_with(client, "main")
        m_get.assert_not_called()
        assert len(clusters) == count
        assert all(c["name"] == "main" for c in clusters)

    def test_no_filter_returns_full_details(self, m_get, m_find, client, ansible_module):
        m_find.return_value = [_cluster(IDENTIFIER), _cluster(OTHER_IDENTIFIER, name="other")]
        clusters = aurora_dsql_cluster_info._describe_clusters(client, ansible_module)
        m_find.assert_called_once_with(client, None)
        m_get.assert_not_called()
        assert [c["identifier"] for c in clusters] == [IDENTIFIER, OTHER_IDENTIFIER]
        assert clusters[1] == {
            "identifier": OTHER_IDENTIFIER,
            "arn": f"arn:aws:dsql:us-east-1:123456789012:cluster/{OTHER_IDENTIFIER}",
            "status": "ACTIVE",
            "deletion_protection_enabled": True,
            "encryption_details": {"encryption_type": "AWS_OWNED_KMS_KEY", "encryption_status": "ENABLED"},
            "multi_region_properties": {"witness_region": "us-west-2"},
            "tags": {"Name": "other", "CamelKey": "value"},
            "name": "other",
        }

    def test_empty_region(self, m_get, m_find, client, ansible_module):
        m_find.return_value = []
        assert aurora_dsql_cluster_info._describe_clusters(client, ansible_module) == []


@patch(module_name + ".find_clusters")
@patch(module_name + ".AnsibleAWSModule")
class TestMain:
    def test_exits_unchanged_with_clusters(self, m_module_cls, m_find, ansible_module):
        m_module_cls.return_value = ansible_module
        m_find.return_value = [_cluster()]
        with pytest.raises(SystemExit):
            aurora_dsql_cluster_info.main()
        assert m_module_cls.call_args.kwargs["mutually_exclusive"] == [["identifier", "name"]]
        assert m_module_cls.call_args.kwargs["supports_check_mode"] is True
        ansible_module.client.assert_called_once_with("dsql")
        kwargs = ansible_module.exit_json.call_args.kwargs
        assert kwargs["changed"] is False
        assert kwargs["msg"] == "Found 1 cluster(s)."
        assert [c["identifier"] for c in kwargs["clusters"]] == [IDENTIFIER]

    def test_aws_error_fails(self, m_module_cls, m_find, ansible_module):
        m_module_cls.return_value = ansible_module
        error = AnsibleDSQLError(message="boom")
        m_find.side_effect = error
        with pytest.raises(SystemExit):
            aurora_dsql_cluster_info.main()
        ansible_module.fail_json_aws_error.assert_called_once_with(error)
        ansible_module.exit_json.assert_not_called()
