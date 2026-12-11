# -*- coding: utf-8 -*-

# Copyright: Contributors to the Ansible project
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

from ansible_collections.amazon.aws.plugins.module_utils.dsql import normalize_cluster


class TestNormalizeCluster:
    def test_converts_keys_and_keeps_tags(self, make_cluster):
        cluster = make_cluster("a", name="one")
        cluster["tags"]["CamelKey"] = "v"
        cluster["multiRegionProperties"] = {"witnessRegion": "us-west-2", "clusters": [cluster["arn"]]}
        cluster["metricGroups"] = [{"metricGroup": "STATEMENT_STATISTICS"}]
        cluster["ResponseMetadata"] = {"HTTPStatusCode": 200}

        normalized = normalize_cluster(cluster)

        assert normalized["name"] == "one"
        assert normalized["tags"] == {"Name": "one", "CamelKey": "v"}
        assert normalized["deletion_protection_enabled"] is True
        assert normalized["encryption_details"] == {
            "encryption_type": "AWS_OWNED_KMS_KEY",
            "encryption_status": "ENABLED",
        }
        assert normalized["multi_region_properties"] == {"witness_region": "us-west-2", "clusters": [cluster["arn"]]}
        assert normalized["metric_groups"] == [{"metric_group": "STATEMENT_STATISTICS"}]
        assert "response_metadata" not in normalized
        assert "ResponseMetadata" in cluster

    def test_no_name_tag(self, make_cluster):
        normalized = normalize_cluster(make_cluster("a"))
        assert "name" not in normalized
        assert normalized["tags"] == {}

    def test_no_tags_key(self, make_cluster):
        cluster = make_cluster("a")
        del cluster["tags"]
        assert "name" not in normalize_cluster(cluster)
