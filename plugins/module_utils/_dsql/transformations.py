# -*- coding: utf-8 -*-

# Copyright: Contributors to the Ansible project
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import annotations

import typing

from ansible.module_utils.common.dict_transformations import camel_dict_to_snake_dict

if typing.TYPE_CHECKING:
    from typing import Any
    from typing import Dict


def normalize_cluster(cluster: Dict[str, Any]) -> Dict[str, Any]:
    """
    Convert a GetCluster response to the snake_case shape the modules return.

    Tag keys are left untouched, and name is set from the Name tag when the cluster has one.
    """
    cluster = {k: v for k, v in cluster.items() if k != "ResponseMetadata"}
    normalized = camel_dict_to_snake_dict(cluster, ignore_list=["tags"])
    name = normalized.get("tags", {}).get("Name")
    if name is not None:
        normalized["name"] = name
    return normalized
