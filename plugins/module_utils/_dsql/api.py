# -*- coding: utf-8 -*-

# Copyright: Contributors to the Ansible project
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import annotations

import typing

from ..retries import AWSRetry
from .common import DSQLErrorHandler

if typing.TYPE_CHECKING:
    from typing import Any
    from typing import Dict
    from typing import List
    from typing import Optional
    from typing import Union

# Aurora DSQL throttles with ThrottlingException, which AWSRetry does not retry by default.
_RETRY_ERROR_CODES = ["ThrottlingException"]


@DSQLErrorHandler.list_error_handler("get cluster {identifier}")
@AWSRetry.jittered_backoff(catch_extra_error_codes=_RETRY_ERROR_CODES)
def get_cluster(client, identifier: str) -> Optional[Dict[str, Any]]:
    return client.get_cluster(identifier=identifier)


@DSQLErrorHandler.list_error_handler("list clusters", default_value=[])
@AWSRetry.jittered_backoff(catch_extra_error_codes=_RETRY_ERROR_CODES)
def list_clusters(client) -> List[Dict[str, Any]]:
    paginator = client.get_paginator("list_clusters")
    return paginator.paginate().build_full_result()["clusters"]


def find_clusters(client, name: Optional[str] = None) -> List[Dict[str, Any]]:
    """
    Return the full description of every cluster in the Region, in any status.

    When name is set, only clusters whose Name tag equals name are returned. A cluster
    deleted between the list and the get call is skipped.
    """
    clusters = []
    for summary in list_clusters(client):
        cluster = get_cluster(client, summary["identifier"])
        if cluster is None:
            continue
        if name is not None and cluster.get("tags", {}).get("Name") != name:
            continue
        clusters.append(cluster)
    return clusters


@DSQLErrorHandler.common_error_handler("create cluster")
def create_cluster(client, **params) -> Dict[str, Any]:
    return client.create_cluster(**params)


@DSQLErrorHandler.common_error_handler("update cluster {identifier}")
def update_cluster(client, identifier: str, **params) -> Dict[str, Any]:
    return client.update_cluster(identifier=identifier, **params)


@DSQLErrorHandler.deletion_error_handler("delete cluster {identifier}")
def delete_cluster(client, identifier: str) -> Union[Dict[str, Any], bool]:
    """Returns the DeleteCluster response, or False when the cluster is already gone."""
    return client.delete_cluster(identifier=identifier)


@DSQLErrorHandler.common_error_handler("tag cluster {resource_arn}")
def tag_resource(client, resource_arn: str, tags: Dict[str, str]) -> None:
    client.tag_resource(resourceArn=resource_arn, tags=tags)


@DSQLErrorHandler.common_error_handler("untag cluster {resource_arn}")
def untag_resource(client, resource_arn: str, tag_keys: List[str]) -> None:
    client.untag_resource(resourceArn=resource_arn, tagKeys=tag_keys)
