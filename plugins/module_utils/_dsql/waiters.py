# -*- coding: utf-8 -*-

# Copyright: Contributors to the Ansible project
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import annotations

import typing

from ..waiter import BaseWaiterFactory
from ..waiter import custom_waiter_config
from .common import DSQLErrorHandler

if typing.TYPE_CHECKING:
    from typing import Any
    from typing import Dict

_CLUSTER_AVAILABLE = ["ACTIVE", "IDLE", "INACTIVE", "PENDING_SETUP"]
_CLUSTER_UNAVAILABLE = ["FAILED", "DELETING", "PENDING_DELETE", "DELETED"]
_CLUSTER_TRANSITIONAL = ["CREATING", "UPDATING"]


class DSQLWaiterFactory(BaseWaiterFactory):
    """Factory for creating Aurora DSQL waiters that botocore does not ship."""

    @property
    def _waiter_model_data(self) -> Dict[str, Any]:
        cluster_available_acceptors = (
            [dict(state="success", matcher="path", argument="status", expected=s) for s in _CLUSTER_AVAILABLE]
            + [dict(state="failure", matcher="path", argument="status", expected=s) for s in _CLUSTER_UNAVAILABLE]
            + [dict(state="retry", matcher="path", argument="status", expected=s) for s in _CLUSTER_TRANSITIONAL]
        )
        encryption_status = "encryptionDetails.encryptionStatus"
        return dict(
            cluster_available=dict(
                operation="GetCluster",
                delay=2,
                maxAttempts=60,
                acceptors=cluster_available_acceptors,
            ),
            cluster_encryption_enabled=dict(
                operation="GetCluster",
                delay=2,
                maxAttempts=60,
                acceptors=[
                    dict(state="success", matcher="path", argument=encryption_status, expected="ENABLED"),
                    dict(state="failure", matcher="path", argument=encryption_status, expected="KMS_KEY_INACCESSIBLE"),
                    dict(state="retry", matcher="path", argument=encryption_status, expected="UPDATING"),
                    dict(state="retry", matcher="path", argument=encryption_status, expected="ENABLING"),
                ],
            ),
        )


waiter_factory = DSQLWaiterFactory()


@DSQLErrorHandler.common_error_handler("wait for cluster {identifier} ({waiter_name})")
def wait_for_cluster_status(client, identifier: str, waiter_name: str, wait_timeout: int) -> None:
    if waiter_name == "cluster_not_exists":
        waiter = client.get_waiter(waiter_name)
    else:
        waiter = waiter_factory.get_waiter(client, waiter_name)
    waiter.wait(identifier=identifier, WaiterConfig=custom_waiter_config(wait_timeout))
