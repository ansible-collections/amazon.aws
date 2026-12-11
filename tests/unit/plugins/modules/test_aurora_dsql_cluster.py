# -*- coding: utf-8 -*-

# Copyright: Contributors to the Ansible project
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

from unittest.mock import MagicMock
from unittest.mock import call
from unittest.mock import patch

import pytest

from ansible_collections.amazon.aws.plugins.modules import aurora_dsql_cluster

module_name = "ansible_collections.amazon.aws.plugins.modules.aurora_dsql_cluster"

IDENTIFIER = "abcdefghijklmnopqrstuvwxyz"
OWN_ARN = f"arn:aws:dsql:us-east-1:123456789012:cluster/{IDENTIFIER}"
PEER_ARN = "arn:aws:dsql:us-east-2:123456789012:cluster/zyxwvutsrqponmlkjihgfedcba"
OTHER_PEER_ARN = "arn:aws:dsql:us-west-1:123456789012:cluster/aaaaaaaaaaaaaaaaaaaaaaaaaa"
KMS_ARN = "arn:aws:kms:us-east-1:123456789012:key/1234abcd-12ab-34cd-56ef-1234567890ab"


def _params(**overrides):
    params = dict(
        state="present",
        name=None,
        identifier=None,
        deletion_protection_enabled=None,
        kms_encryption_key=None,
        multi_region_properties=None,
        metric_groups=None,
        tags=None,
        purge_tags=True,
        wait=True,
        wait_timeout=600,
    )
    params.update(overrides)
    return params


def _cluster(status="ACTIVE", **overrides):
    cluster = {
        "identifier": IDENTIFIER,
        "arn": OWN_ARN,
        "status": status,
        "deletionProtectionEnabled": True,
        "encryptionDetails": {"encryptionType": "AWS_OWNED_KMS_KEY", "encryptionStatus": "ENABLED"},
        "tags": {"Name": "main", "env": "test"},
    }
    cluster.update(overrides)
    return cluster


@pytest.fixture(name="ansible_module")
def fixture_ansible_module():
    module = MagicMock()
    module.params = _params()
    module.check_mode = False
    module.exit_json.side_effect = SystemExit(0)
    module.fail_json.side_effect = SystemExit(1)
    return module


@pytest.fixture(name="client")
def fixture_client():
    return MagicMock()


class TestValidateParams:
    @pytest.mark.parametrize(
        "extra",
        [dict(), dict(name="main"), dict(identifier=IDENTIFIER)],
    )
    def test_name_in_tags_fails(self, ansible_module, extra):
        ansible_module.params = _params(tags={"Name": "x"}, **extra)
        with pytest.raises(SystemExit):
            aurora_dsql_cluster._validate_params(ansible_module)
        ansible_module.fail_json.assert_called_once_with(msg="Use the name option to set the Name tag, not tags.")

    @pytest.mark.parametrize("kms_key", [KMS_ARN, "AWS_OWNED_KMS_KEY", None])
    def test_valid_kms_key(self, ansible_module, kms_key):
        ansible_module.params = _params(name="main", tags={"env": "test"}, kms_encryption_key=kms_key)
        aurora_dsql_cluster._validate_params(ansible_module)
        ansible_module.fail_json.assert_not_called()

    @pytest.mark.parametrize("kms_key", ["alias/my-key", "1234abcd-12ab-34cd-56ef-1234567890ab"])
    def test_invalid_kms_key(self, ansible_module, kms_key):
        ansible_module.params = _params(name="main", kms_encryption_key=kms_key)
        with pytest.raises(SystemExit):
            aurora_dsql_cluster._validate_params(ansible_module)
        assert "AWS_OWNED_KMS_KEY" in ansible_module.fail_json.call_args.kwargs["msg"]


@patch(module_name + ".find_clusters")
@patch(module_name + ".get_cluster")
class TestFindCluster:
    def test_identifier_found(self, m_get_cluster, m_find_clusters, client, ansible_module):
        ansible_module.params = _params(identifier=IDENTIFIER, name="other")
        m_get_cluster.return_value = _cluster()
        assert aurora_dsql_cluster._find_cluster(client, ansible_module) == _cluster()
        m_get_cluster.assert_called_once_with(client, IDENTIFIER)
        m_find_clusters.assert_not_called()

    def test_identifier_not_found_present_fails(self, m_get_cluster, m_find_clusters, client, ansible_module):
        ansible_module.params = _params(identifier=IDENTIFIER)
        m_get_cluster.return_value = None
        with pytest.raises(SystemExit):
            aurora_dsql_cluster._find_cluster(client, ansible_module)
        ansible_module.fail_json.assert_called_once_with(msg=f"Cluster {IDENTIFIER} not found.")

    def test_identifier_not_found_absent(self, m_get_cluster, m_find_clusters, client, ansible_module):
        ansible_module.params = _params(identifier=IDENTIFIER, state="absent")
        m_get_cluster.return_value = None
        assert aurora_dsql_cluster._find_cluster(client, ansible_module) is None

    @pytest.mark.parametrize("matches,expected", [([], None), ([_cluster()], _cluster())])
    def test_name_zero_or_one_match(self, m_get_cluster, m_find_clusters, client, ansible_module, matches, expected):
        ansible_module.params = _params(name="main")
        m_find_clusters.return_value = matches
        assert aurora_dsql_cluster._find_cluster(client, ansible_module) == expected
        m_find_clusters.assert_called_once_with(client, "main")
        m_get_cluster.assert_not_called()

    @pytest.mark.parametrize("state", ["present", "absent"])
    def test_name_two_matches_fails(self, m_get_cluster, m_find_clusters, client, ansible_module, state):
        ansible_module.params = _params(name="main", state=state)
        m_find_clusters.return_value = [_cluster(identifier="a" * 26), _cluster(identifier="b" * 26)]
        with pytest.raises(SystemExit):
            aurora_dsql_cluster._find_cluster(client, ansible_module)
        ansible_module.fail_json.assert_called_once_with(
            msg=f"Found 2 clusters named main ({'a' * 26}, {'b' * 26}). Set identifier to choose one."
        )


@patch(module_name + ".get_cluster")
@patch(module_name + ".wait_for_cluster_status")
class TestClusterStatusCheck:
    @pytest.mark.parametrize("state", ["present", "absent"])
    @pytest.mark.parametrize("status", ["CREATING", "UPDATING"])
    def test_transitional_waits(self, m_wait, m_get_cluster, client, ansible_module, state, status):
        ansible_module.params = _params(name="main", state=state, wait=False)
        m_get_cluster.return_value = _cluster("ACTIVE")
        result = aurora_dsql_cluster._cluster_status_check(client, ansible_module, _cluster(status))
        assert result == _cluster("ACTIVE")
        m_wait.assert_called_once_with(client, IDENTIFIER, "cluster_available", 600)

    @pytest.mark.parametrize("state", ["present", "absent"])
    @pytest.mark.parametrize("status", ["PENDING_SETUP", "ACTIVE", "IDLE", "INACTIVE"])
    def test_continue(self, m_wait, m_get_cluster, client, ansible_module, state, status):
        ansible_module.params = _params(name="main", state=state)
        cluster = _cluster(status)
        assert aurora_dsql_cluster._cluster_status_check(client, ansible_module, cluster) is cluster
        m_wait.assert_not_called()

    @pytest.mark.parametrize("status", ["DELETING", "PENDING_DELETE", "DELETED"])
    def test_deleting_present_fails(self, m_wait, m_get_cluster, client, ansible_module, status):
        ansible_module.params = _params(name="main")
        cluster = _cluster(status)
        with pytest.raises(SystemExit):
            aurora_dsql_cluster._cluster_status_check(client, ansible_module, cluster)
        assert "being deleted" in ansible_module.fail_json.call_args.kwargs["msg"]

    @pytest.mark.parametrize("status", ["DELETING", "PENDING_DELETE", "DELETED"])
    def test_deleting_absent_noop(self, m_wait, m_get_cluster, client, ansible_module, status):
        ansible_module.params = _params(name="main", state="absent")
        cluster = _cluster(status)
        with pytest.raises(SystemExit):
            aurora_dsql_cluster._cluster_status_check(client, ansible_module, cluster)
        assert ansible_module.exit_json.call_args.kwargs["changed"] is False
        assert ansible_module.exit_json.call_args.kwargs["cluster"]["status"] == status

    def test_failed_present_fails(self, m_wait, m_get_cluster, client, ansible_module):
        ansible_module.params = _params(name="main")
        cluster = _cluster("FAILED")
        with pytest.raises(SystemExit):
            aurora_dsql_cluster._cluster_status_check(client, ansible_module, cluster)
        assert "creation failed" in ansible_module.fail_json.call_args.kwargs["msg"]

    def test_failed_absent_continues(self, m_wait, m_get_cluster, client, ansible_module):
        ansible_module.params = _params(name="main", state="absent")
        cluster = _cluster("FAILED")
        assert aurora_dsql_cluster._cluster_status_check(client, ansible_module, cluster) is cluster


class TestClusterPropertiesToUpdate:
    def test_no_diff(self, ansible_module):
        ansible_module.params = _params(
            name="main",
            deletion_protection_enabled=True,
            kms_encryption_key="AWS_OWNED_KMS_KEY",
            metric_groups=["STATEMENT_STATISTICS"],
        )
        cluster = _cluster(metricGroups=[{"metricGroup": "STATEMENT_STATISTICS"}])
        assert aurora_dsql_cluster._cluster_properties_to_update(ansible_module, cluster) == {}

    def test_unset_options_ignored(self, ansible_module):
        ansible_module.params = _params(name="main")
        cluster = _cluster(multiRegionProperties={"witnessRegion": "us-west-2", "clusters": [OWN_ARN, PEER_ARN]})
        assert aurora_dsql_cluster._cluster_properties_to_update(ansible_module, cluster) == {}

    @pytest.mark.parametrize(
        "params,cluster,expected",
        [
            (dict(deletion_protection_enabled=False), _cluster(), {"deletionProtectionEnabled": False}),
            (dict(kms_encryption_key=KMS_ARN), _cluster(), {"kmsEncryptionKey": KMS_ARN}),
            (
                dict(kms_encryption_key="AWS_OWNED_KMS_KEY"),
                _cluster(
                    encryptionDetails={
                        "encryptionType": "CUSTOMER_MANAGED_KMS_KEY",
                        "kmsKeyArn": KMS_ARN,
                        "encryptionStatus": "ENABLED",
                    }
                ),
                {"kmsEncryptionKey": "AWS_OWNED_KMS_KEY"},
            ),
            (
                dict(kms_encryption_key=KMS_ARN),
                _cluster(
                    encryptionDetails={
                        "encryptionType": "CUSTOMER_MANAGED_KMS_KEY",
                        "kmsKeyArn": KMS_ARN.replace("1234abcd", "9999abcd"),
                        "encryptionStatus": "ENABLED",
                    }
                ),
                {"kmsEncryptionKey": KMS_ARN},
            ),
            (
                dict(metric_groups=[]),
                _cluster(metricGroups=[{"metricGroup": "STATEMENT_STATISTICS"}]),
                {"metricGroups": []},
            ),
            (
                dict(metric_groups=["STATEMENT_STATISTICS"]),
                _cluster(),
                {"metricGroups": [{"metricGroup": "STATEMENT_STATISTICS"}]},
            ),
        ],
    )
    def test_field_differs(self, ansible_module, params, cluster, expected):
        ansible_module.params = _params(name="main", **params)
        assert aurora_dsql_cluster._cluster_properties_to_update(ansible_module, cluster) == expected

    def test_cmk_matches(self, ansible_module):
        ansible_module.params = _params(name="main", kms_encryption_key=KMS_ARN)
        cluster = _cluster(
            encryptionDetails={
                "encryptionType": "CUSTOMER_MANAGED_KMS_KEY",
                "kmsKeyArn": KMS_ARN,
                "encryptionStatus": "ENABLED",
            }
        )
        assert aurora_dsql_cluster._cluster_properties_to_update(ansible_module, cluster) == {}

    def test_metric_groups_missing_on_cluster(self, ansible_module):
        ansible_module.params = _params(name="main", metric_groups=[])
        assert aurora_dsql_cluster._cluster_properties_to_update(ansible_module, _cluster()) == {}

    def test_own_arn_stripped(self, ansible_module):
        ansible_module.params = _params(
            name="main", multi_region_properties=dict(witness_region="us-west-2", clusters=[OWN_ARN, PEER_ARN])
        )
        cluster = _cluster(multiRegionProperties={"witnessRegion": "us-west-2", "clusters": [PEER_ARN, OWN_ARN]})
        assert aurora_dsql_cluster._cluster_properties_to_update(ansible_module, cluster) == {}
        assert aurora_dsql_cluster._peer_clusters(cluster) == [PEER_ARN]

    def test_peers_differ_in_pending_setup(self, ansible_module):
        ansible_module.params = _params(
            name="main", multi_region_properties=dict(witness_region=None, clusters=[PEER_ARN])
        )
        cluster = _cluster("PENDING_SETUP", multiRegionProperties={"witnessRegion": "us-west-2"})
        assert aurora_dsql_cluster._cluster_properties_to_update(ansible_module, cluster) == {
            "multiRegionProperties": {"witnessRegion": "us-west-2", "clusters": [PEER_ARN]}
        }

    def test_witness_differs_sent_with_clusters(self, ansible_module):
        ansible_module.params = _params(
            name="main", multi_region_properties=dict(witness_region="eu-west-1", clusters=None)
        )
        cluster = _cluster(
            "PENDING_SETUP", multiRegionProperties={"witnessRegion": "us-west-2", "clusters": [OWN_ARN, PEER_ARN]}
        )
        assert aurora_dsql_cluster._cluster_properties_to_update(ansible_module, cluster) == {
            "multiRegionProperties": {"witnessRegion": "eu-west-1", "clusters": [PEER_ARN]}
        }

    @pytest.mark.parametrize("status", ["ACTIVE", "IDLE"])
    def test_multi_region_diff_refused_outside_pending_setup(self, ansible_module, status):
        ansible_module.params = _params(
            name="main", multi_region_properties=dict(witness_region="us-west-2", clusters=[OTHER_PEER_ARN])
        )
        cluster = _cluster(
            status, multiRegionProperties={"witnessRegion": "us-west-2", "clusters": [OWN_ARN, PEER_ARN]}
        )
        with pytest.raises(SystemExit):
            aurora_dsql_cluster._cluster_properties_to_update(ansible_module, cluster)
        assert "PENDING_SETUP" in ansible_module.fail_json.call_args.kwargs["msg"]


@patch(module_name + ".tag_resource")
@patch(module_name + ".untag_resource")
class TestTags:
    @pytest.mark.parametrize(
        "params,expected",
        [
            (dict(name="renamed"), {"Name": "renamed", "env": "test"}),
            (dict(identifier=IDENTIFIER, tags={"team": "a"}), {"Name": "main", "team": "a"}),
            (dict(name="main", tags={}), {"Name": "main"}),
            (dict(identifier=IDENTIFIER), None),
        ],
    )
    def test_desired_tags(self, m_untag, m_tag, ansible_module, params, expected):
        ansible_module.params = _params(**params)
        assert aurora_dsql_cluster._desired_tags(ansible_module, _cluster()) == expected

    def test_rename(self, m_untag, m_tag, client, ansible_module):
        ansible_module.params = _params(identifier=IDENTIFIER, name="renamed")
        assert aurora_dsql_cluster._ensure_tags(client, ansible_module, _cluster()) is True
        m_tag.assert_called_once_with(client, OWN_ARN, {"Name": "renamed"})
        m_untag.assert_not_called()

    def test_purge_never_removes_name(self, m_untag, m_tag, client, ansible_module):
        ansible_module.params = _params(identifier=IDENTIFIER, tags={"team": "a"}, purge_tags=True)
        assert aurora_dsql_cluster._ensure_tags(client, ansible_module, _cluster()) is True
        m_untag.assert_called_once_with(client, OWN_ARN, ["env"])
        m_tag.assert_called_once_with(client, OWN_ARN, {"team": "a"})

    def test_empty_tags_leaves_only_name(self, m_untag, m_tag, client, ansible_module):
        ansible_module.params = _params(name="main", tags={})
        assert aurora_dsql_cluster._ensure_tags(client, ansible_module, _cluster()) is True
        m_untag.assert_called_once_with(client, OWN_ARN, ["env"])
        m_tag.assert_not_called()

    def test_no_purge_keeps_existing(self, m_untag, m_tag, client, ansible_module):
        ansible_module.params = _params(name="main", tags={"team": "a"}, purge_tags=False)
        assert aurora_dsql_cluster._ensure_tags(client, ansible_module, _cluster()) is True
        m_untag.assert_not_called()
        m_tag.assert_called_once_with(client, OWN_ARN, {"team": "a"})

    @pytest.mark.parametrize(
        "params", [dict(identifier=IDENTIFIER), dict(name="main"), dict(name="main", tags={"env": "test"})]
    )
    def test_no_tag_calls(self, m_untag, m_tag, client, ansible_module, params):
        ansible_module.params = _params(**params)
        assert aurora_dsql_cluster._ensure_tags(client, ansible_module, _cluster()) is False
        m_untag.assert_not_called()
        m_tag.assert_not_called()

    def test_check_mode_makes_no_calls(self, m_untag, m_tag, client, ansible_module):
        ansible_module.params = _params(name="renamed")
        ansible_module.check_mode = True
        assert aurora_dsql_cluster._ensure_tags(client, ansible_module, _cluster()) is True
        m_untag.assert_not_called()
        m_tag.assert_not_called()


class TestBuildCreateParams:
    def test_full(self, ansible_module):
        ansible_module.params = _params(
            name="main",
            deletion_protection_enabled=False,
            kms_encryption_key=KMS_ARN,
            multi_region_properties=dict(witness_region="us-west-2", clusters=[PEER_ARN]),
            metric_groups=["STATEMENT_STATISTICS"],
            tags={"my_key": "v", "CamelKey": "w"},
        )
        params = aurora_dsql_cluster._build_create_params(ansible_module)
        client_token = params.pop("clientToken")
        assert client_token
        assert params == {
            "deletionProtectionEnabled": False,
            "kmsEncryptionKey": KMS_ARN,
            "multiRegionProperties": {"witnessRegion": "us-west-2", "clusters": [PEER_ARN]},
            "metricGroups": [{"metricGroup": "STATEMENT_STATISTICS"}],
            "tags": {"my_key": "v", "CamelKey": "w", "Name": "main"},
        }

    def test_minimal(self, ansible_module):
        ansible_module.params = _params(name="main", multi_region_properties=dict(witness_region=None, clusters=None))
        params = aurora_dsql_cluster._build_create_params(ansible_module)
        assert set(params) == {"tags", "clientToken"}
        assert params["tags"] == {"Name": "main"}


@patch(module_name + ".wait_for_cluster_status")
@patch(module_name + ".delete_cluster")
@patch(module_name + ".update_cluster")
@patch(module_name + ".get_cluster")
class TestEnsureClusterAbsent:
    def test_not_found(self, m_get, m_update, m_delete, m_wait, client, ansible_module):
        ansible_module.params = _params(name="main", state="absent")
        with pytest.raises(SystemExit):
            aurora_dsql_cluster.ensure_cluster_absent(client, ansible_module, None)
        ansible_module.exit_json.assert_called_once_with(
            changed=False, msg="Cluster not found, nothing to delete.", cluster={}
        )
        m_delete.assert_not_called()

    @pytest.mark.parametrize("dpe", [None, True])
    def test_protected_not_disabled_fails(self, m_get, m_update, m_delete, m_wait, client, ansible_module, dpe):
        ansible_module.params = _params(name="main", state="absent", deletion_protection_enabled=dpe)
        cluster = _cluster()
        with pytest.raises(SystemExit):
            aurora_dsql_cluster.ensure_cluster_absent(client, ansible_module, cluster)
        assert "deletion_protection_enabled: false" in ansible_module.fail_json.call_args.kwargs["msg"]
        m_update.assert_not_called()
        m_delete.assert_not_called()

    def test_check_mode(self, m_get, m_update, m_delete, m_wait, client, ansible_module):
        ansible_module.params = _params(name="main", state="absent", deletion_protection_enabled=False)
        ansible_module.check_mode = True
        cluster = _cluster()
        with pytest.raises(SystemExit):
            aurora_dsql_cluster.ensure_cluster_absent(client, ansible_module, cluster)
        assert (
            ansible_module.exit_json.call_args.kwargs["msg"] == f"Check mode: would have deleted cluster {IDENTIFIER}."
        )
        m_update.assert_not_called()
        m_delete.assert_not_called()

    def test_protected_disabled_then_deleted(self, m_get, m_update, m_delete, m_wait, client, ansible_module):
        ansible_module.params = _params(name="main", state="absent", deletion_protection_enabled=False)
        m_delete.return_value = {"identifier": IDENTIFIER, "status": "DELETING"}
        m_get.return_value = None
        cluster = _cluster()
        with pytest.raises(SystemExit):
            aurora_dsql_cluster.ensure_cluster_absent(client, ansible_module, cluster)
        m_update.assert_called_once_with(client, IDENTIFIER, deletionProtectionEnabled=False)
        m_delete.assert_called_once_with(client, IDENTIFIER)
        assert m_wait.call_args_list == [
            call(client, IDENTIFIER, "cluster_available", 600),
            call(client, IDENTIFIER, "cluster_not_exists", 600),
        ]
        ansible_module.exit_json.assert_called_once_with(changed=True, msg=f"Deleted cluster {IDENTIFIER}.", cluster={})

    def test_protection_wait_ignores_wait_option(self, m_get, m_update, m_delete, m_wait, client, ansible_module):
        ansible_module.params = _params(name="main", state="absent", deletion_protection_enabled=False, wait=False)
        m_delete.return_value = {"identifier": IDENTIFIER, "status": "DELETING"}
        m_get.return_value = _cluster("DELETING", deletionProtectionEnabled=False)
        cluster = _cluster()
        with pytest.raises(SystemExit):
            aurora_dsql_cluster.ensure_cluster_absent(client, ansible_module, cluster)
        m_wait.assert_called_once_with(client, IDENTIFIER, "cluster_available", 600)

    def test_unprotected_no_wait(self, m_get, m_update, m_delete, m_wait, client, ansible_module):
        ansible_module.params = _params(name="main", state="absent", wait=False)
        m_delete.return_value = {"identifier": IDENTIFIER, "status": "DELETING"}
        m_get.return_value = _cluster("DELETING", deletionProtectionEnabled=False)
        cluster = _cluster(deletionProtectionEnabled=False)
        with pytest.raises(SystemExit):
            aurora_dsql_cluster.ensure_cluster_absent(client, ansible_module, cluster)
        m_update.assert_not_called()
        m_wait.assert_not_called()
        assert ansible_module.exit_json.call_args.kwargs["cluster"]["status"] == "DELETING"

    def test_pending_delete_no_wait(self, m_get, m_update, m_delete, m_wait, client, ansible_module):
        ansible_module.params = _params(name="main", state="absent")
        m_delete.return_value = {"identifier": IDENTIFIER, "status": "PENDING_DELETE"}
        m_get.return_value = _cluster("PENDING_DELETE", deletionProtectionEnabled=False)
        cluster = _cluster(deletionProtectionEnabled=False)
        with pytest.raises(SystemExit):
            aurora_dsql_cluster.ensure_cluster_absent(client, ansible_module, cluster)
        m_wait.assert_not_called()
        assert ansible_module.exit_json.call_args.kwargs["changed"] is True
        assert "peer" in ansible_module.exit_json.call_args.kwargs["msg"]

    def test_already_gone(self, m_get, m_update, m_delete, m_wait, client, ansible_module):
        ansible_module.params = _params(name="main", state="absent")
        m_delete.return_value = False
        m_get.return_value = None
        cluster = _cluster(deletionProtectionEnabled=False)
        with pytest.raises(SystemExit):
            aurora_dsql_cluster.ensure_cluster_absent(client, ansible_module, cluster)
        ansible_module.exit_json.assert_called_once_with(
            changed=False, msg=f"Cluster {IDENTIFIER} was already deleted.", cluster={}
        )


@patch(module_name + ".tag_resource")
@patch(module_name + ".untag_resource")
@patch(module_name + ".wait_for_cluster_status")
@patch(module_name + ".create_cluster")
@patch(module_name + ".update_cluster")
@patch(module_name + ".get_cluster")
class TestEnsureClusterPresent:
    def test_create_check_mode(self, m_get, m_update, m_create, m_wait, m_untag, m_tag, client, ansible_module):
        ansible_module.params = _params(name="main")
        ansible_module.check_mode = True
        with pytest.raises(SystemExit):
            aurora_dsql_cluster.ensure_cluster_present(client, ansible_module, None)
        ansible_module.exit_json.assert_called_once_with(
            changed=True, msg="Check mode: would have created a cluster.", cluster={}
        )
        m_create.assert_not_called()

    @pytest.mark.parametrize("wait", [True, False])
    def test_create(self, m_get, m_update, m_create, m_wait, m_untag, m_tag, client, ansible_module, wait):
        ansible_module.params = _params(name="main", wait=wait)
        m_create.return_value = {"identifier": IDENTIFIER, "status": "CREATING"}
        m_get.return_value = _cluster()
        with pytest.raises(SystemExit):
            aurora_dsql_cluster.ensure_cluster_present(client, ansible_module, None)
        assert m_create.call_args.kwargs["tags"] == {"Name": "main"}
        if wait:
            m_wait.assert_called_once_with(client, IDENTIFIER, "cluster_available", 600)
        else:
            m_wait.assert_not_called()
        kwargs = ansible_module.exit_json.call_args.kwargs
        assert kwargs["changed"] is True
        assert kwargs["msg"] == f"Created cluster {IDENTIFIER}."
        assert kwargs["cluster"]["name"] == "main"

    def test_update_check_mode(self, m_get, m_update, m_create, m_wait, m_untag, m_tag, client, ansible_module):
        ansible_module.params = _params(name="main", deletion_protection_enabled=False, tags={"team": "a"})
        ansible_module.check_mode = True
        cluster = _cluster()
        with pytest.raises(SystemExit):
            aurora_dsql_cluster.ensure_cluster_present(client, ansible_module, cluster)
        assert (
            ansible_module.exit_json.call_args.kwargs["msg"] == f"Check mode: would have updated cluster {IDENTIFIER}."
        )
        m_update.assert_not_called()
        m_tag.assert_not_called()
        m_untag.assert_not_called()

    def test_update(self, m_get, m_update, m_create, m_wait, m_untag, m_tag, client, ansible_module):
        ansible_module.params = _params(name="main", deletion_protection_enabled=False)
        m_get.return_value = _cluster(deletionProtectionEnabled=False)
        cluster = _cluster()
        with pytest.raises(SystemExit):
            aurora_dsql_cluster.ensure_cluster_present(client, ansible_module, cluster)
        m_update.assert_called_once_with(client, IDENTIFIER, deletionProtectionEnabled=False)
        m_wait.assert_called_once_with(client, IDENTIFIER, "cluster_available", 600)
        assert ansible_module.exit_json.call_args.kwargs["changed"] is True
        assert ansible_module.exit_json.call_args.kwargs["msg"] == f"Updated cluster {IDENTIFIER}."

    def test_tags_only_update(self, m_get, m_update, m_create, m_wait, m_untag, m_tag, client, ansible_module):
        ansible_module.params = _params(name="renamed")
        m_get.return_value = _cluster()
        cluster = _cluster()
        with pytest.raises(SystemExit):
            aurora_dsql_cluster.ensure_cluster_present(client, ansible_module, cluster)
        m_update.assert_not_called()
        m_tag.assert_called_once_with(client, OWN_ARN, {"Name": "renamed"})
        assert ansible_module.exit_json.call_args.kwargs["changed"] is True

    def test_kms_change_waits_for_encryption(
        self, m_get, m_update, m_create, m_wait, m_untag, m_tag, client, ansible_module
    ):
        ansible_module.params = _params(name="main", kms_encryption_key=KMS_ARN)
        m_get.return_value = _cluster()
        cluster = _cluster()
        with pytest.raises(SystemExit):
            aurora_dsql_cluster.ensure_cluster_present(client, ansible_module, cluster)
        assert m_wait.call_args_list == [
            call(client, IDENTIFIER, "cluster_available", 600),
            call(client, IDENTIFIER, "cluster_encryption_enabled", 600),
        ]

    def test_no_changes(self, m_get, m_update, m_create, m_wait, m_untag, m_tag, client, ansible_module):
        ansible_module.params = _params(name="main", deletion_protection_enabled=True, tags={"env": "test"})
        m_get.return_value = _cluster()
        cluster = _cluster()
        with pytest.raises(SystemExit):
            aurora_dsql_cluster.ensure_cluster_present(client, ansible_module, cluster)
        m_update.assert_not_called()
        m_tag.assert_not_called()
        m_untag.assert_not_called()
        kwargs = ansible_module.exit_json.call_args.kwargs
        assert kwargs["changed"] is False
        assert kwargs["msg"] == f"No changes needed for cluster {IDENTIFIER}."
        assert kwargs["cluster"]["identifier"] == IDENTIFIER

    def test_pending_setup_peering(self, m_get, m_update, m_create, m_wait, m_untag, m_tag, client, ansible_module):
        ansible_module.params = _params(
            name="main", multi_region_properties=dict(witness_region="us-west-2", clusters=[PEER_ARN])
        )
        m_get.return_value = _cluster("PENDING_SETUP")
        cluster = _cluster("PENDING_SETUP", multiRegionProperties={"witnessRegion": "us-west-2"})
        with pytest.raises(SystemExit):
            aurora_dsql_cluster.ensure_cluster_present(client, ansible_module, cluster)
        m_update.assert_called_once_with(
            client, IDENTIFIER, multiRegionProperties={"witnessRegion": "us-west-2", "clusters": [PEER_ARN]}
        )
        assert ansible_module.exit_json.call_args.kwargs["changed"] is True


@patch(module_name + ".ensure_cluster_present")
@patch(module_name + ".find_clusters")
@patch(module_name + ".AnsibleAWSModule")
class TestMain:
    @pytest.mark.parametrize("metric_groups", [["STATEMENT_STATISTICS"], []])
    def test_metric_groups_require_botocore(self, m_module_cls, m_find, m_present, ansible_module, metric_groups):
        ansible_module.params = _params(name="main", metric_groups=metric_groups)
        m_module_cls.return_value = ansible_module
        m_find.return_value = []
        aurora_dsql_cluster.main()
        ansible_module.require_botocore_at_least.assert_called_once_with("1.44.4", reason="to manage metric groups")
        m_present.assert_called_once()

    def test_no_metric_groups(self, m_module_cls, m_find, m_present, ansible_module):
        ansible_module.params = _params(name="main")
        m_module_cls.return_value = ansible_module
        m_find.return_value = []
        aurora_dsql_cluster.main()
        ansible_module.require_botocore_at_least.assert_not_called()
        m_present.assert_called_once_with(ansible_module.client.return_value, ansible_module, None)
