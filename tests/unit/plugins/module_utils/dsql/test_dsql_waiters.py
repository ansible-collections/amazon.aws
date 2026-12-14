# -*- coding: utf-8 -*-

# Copyright: Contributors to the Ansible project
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

from unittest.mock import MagicMock
from unittest.mock import patch

import pytest

from ansible_collections.amazon.aws.plugins.module_utils._dsql import waiters as dsql_waiters
from ansible_collections.amazon.aws.plugins.module_utils.botocore import HAS_BOTO3
from ansible_collections.amazon.aws.plugins.module_utils.dsql import AnsibleDSQLError
from ansible_collections.amazon.aws.plugins.module_utils.dsql import wait_for_cluster_status

if not HAS_BOTO3:
    pytestmark = pytest.mark.skip("test_dsql_waiters.py requires the python modules 'boto3' and 'botocore'")


class TestWaitForClusterStatus:
    @pytest.mark.parametrize("waiter_name", ["cluster_available", "cluster_encryption_enabled"])
    def test_factory_waiter(self, waiter_name):
        client = MagicMock()
        with patch.object(dsql_waiters, "waiter_factory") as factory:
            wait_for_cluster_status(client, "a", waiter_name, 30)
        factory.get_waiter.assert_called_once_with(client, waiter_name)
        factory.get_waiter.return_value.wait.assert_called_once_with(
            identifier="a", WaiterConfig={"Delay": 2, "MaxAttempts": 16}
        )
        client.get_waiter.assert_not_called()

    def test_botocore_waiter(self):
        client = MagicMock()
        with patch.object(dsql_waiters, "waiter_factory") as factory:
            wait_for_cluster_status(client, "a", "cluster_not_exists", 600)
        client.get_waiter.assert_called_once_with("cluster_not_exists")
        client.get_waiter.return_value.wait.assert_called_once_with(
            identifier="a", WaiterConfig={"Delay": 2, "MaxAttempts": 301}
        )
        factory.get_waiter.assert_not_called()


class TestDSQLWaiterFactory:
    @pytest.mark.parametrize(
        "waiter_name, responses",
        [
            ("cluster_available", [{"status": "CREATING"}, {"status": "UPDATING"}, {"status": "ACTIVE"}]),
            ("cluster_available", [{"status": "IDLE"}]),
            ("cluster_available", [{"status": "INACTIVE"}]),
            ("cluster_available", [{"status": "PENDING_SETUP"}]),
            ("cluster_encryption_enabled", [{"encryption_status": "ENABLING"}, {"encryption_status": "ENABLED"}]),
            ("cluster_encryption_enabled", [{"encryption_status": "UPDATING"}, {"encryption_status": "ENABLED"}]),
        ],
    )
    def test_succeeds(self, stubbed_client, make_cluster, waiter_name, responses):
        client, stubber = stubbed_client
        for response in responses:
            stubber.add_response("get_cluster", make_cluster("a", **response), {"identifier": "a"})
        with patch("botocore.waiter.time.sleep"):
            wait_for_cluster_status(client, "a", waiter_name, 30)

    @pytest.mark.parametrize(
        "waiter_name, response",
        [
            ("cluster_available", {"status": "FAILED"}),
            ("cluster_available", {"status": "DELETING"}),
            ("cluster_available", {"status": "PENDING_DELETE"}),
            ("cluster_available", {"status": "DELETED"}),
            ("cluster_encryption_enabled", {"encryption_status": "KMS_KEY_INACCESSIBLE"}),
        ],
    )
    def test_failure_state_raises(self, stubbed_client, make_cluster, waiter_name, response):
        client, stubber = stubbed_client
        stubber.add_response("get_cluster", make_cluster("a", **response), {"identifier": "a"})
        with pytest.raises(AnsibleDSQLError, match=f"Timeout trying to wait for cluster a \\({waiter_name}\\)"):
            wait_for_cluster_status(client, "a", waiter_name, 30)

    def test_timeout_raises(self, stubbed_client, make_cluster):
        client, stubber = stubbed_client
        for _ in range(3):
            stubber.add_response("get_cluster", make_cluster("a", status="CREATING"), {"identifier": "a"})
        with patch("botocore.waiter.time.sleep"):
            with pytest.raises(AnsibleDSQLError, match="Timeout trying to wait for cluster a"):
                wait_for_cluster_status(client, "a", "cluster_available", 2)
