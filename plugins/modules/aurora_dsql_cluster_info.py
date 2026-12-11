#!/usr/bin/python
# -*- coding: utf-8 -*-

# Copyright: Contributors to the Ansible project
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

DOCUMENTATION = r"""
---
module: aurora_dsql_cluster_info
version_added: 13.0.0
short_description: Retrieve information about Amazon Aurora DSQL clusters
description:
  - Retrieves information about Amazon Aurora DSQL clusters in the current Region.
  - By default, all clusters in the Region are returned.
  - Aurora DSQL clusters have no name, so O(name) matches the value of the cluster's C(Name) tag.
author:
  - "Domen Dobnikar (@domendobnikar)"
options:
  identifier:
    description:
      - The ID of the cluster to return.
      - An empty list is returned when the cluster does not exist.
      - Mutually exclusive with O(name).
    type: str
  name:
    description:
      - Return every cluster whose C(Name) tag equals this value.
      - An empty list is returned when no cluster has this name.
      - Mutually exclusive with O(identifier).
    type: str
notes:
  - The module needs the IAM permissions C(dsql:GetCluster) and C(dsql:ListClusters).
seealso:
  - module: amazon.aws.aurora_dsql_cluster
extends_documentation_fragment:
  - amazon.aws.common.modules
  - amazon.aws.region.modules
  - amazon.aws.boto3
"""

EXAMPLES = r"""
# Note: These examples do not set authentication details, see the AWS Guide for details.

- name: Get information about all clusters in the Region
  amazon.aws.aurora_dsql_cluster_info:
  register: all_clusters

- name: Get information about a cluster by ID
  amazon.aws.aurora_dsql_cluster_info:
    identifier: "abcdefghijklmnopqrstuvwxyz"
  register: cluster_by_id

- name: Get information about clusters by name
  amazon.aws.aurora_dsql_cluster_info:
    name: "my-cluster"
  register: cluster_by_name
"""

RETURN = r"""
clusters:
  description:
    - Information about the clusters.
    - Empty when no cluster matches.
  returned: always
  type: list
  elements: dict
  contains:
    name:
      description: The value of the cluster's C(Name) tag.
      returned: when the cluster has a C(Name) tag
      type: str
      sample: "my-cluster"
    identifier:
      description: The ID of the cluster.
      returned: always
      type: str
      sample: "abcdefghijklmnopqrstuvwxyz"
    arn:
      description: The ARN of the cluster.
      returned: always
      type: str
      sample: "arn:aws:dsql:us-east-1:123456789012:cluster/abcdefghijklmnopqrstuvwxyz"
    status:
      description: The status of the cluster.
      returned: always
      type: str
      sample: "ACTIVE"
    creation_time:
      description: The time the cluster was created.
      returned: always
      type: str
      sample: "2026-01-01T12:00:00.000000+00:00"
    deletion_protection_enabled:
      description: Whether deletion protection is enabled on the cluster.
      returned: always
      type: bool
      sample: true
    encryption_details:
      description: The encryption configuration of the cluster.
      returned: always
      type: dict
      contains:
        encryption_type:
          description: The type of KMS key that encrypts the cluster.
          returned: always
          type: str
          sample: "CUSTOMER_MANAGED_KMS_KEY"
        kms_key_arn:
          description: The ARN of the customer managed KMS key that encrypts the cluster.
          returned: when the cluster is encrypted with a customer managed KMS key
          type: str
          sample: "arn:aws:kms:us-east-1:123456789012:key/1234abcd-12ab-34cd-56ef-1234567890ab"
        encryption_status:
          description: The status of the cluster's encryption.
          returned: always
          type: str
          sample: "ENABLED"
    endpoint:
      description: The connection endpoint of the cluster.
      returned: when botocore >= 1.40.70 is installed
      type: str
      sample: "abcdefghijklmnopqrstuvwxyz.dsql.us-east-1.on.aws"
    metric_groups:
      description: The metric groups enabled for advanced monitoring of the cluster.
      returned: when botocore >= 1.44.4 is installed
      type: list
      elements: dict
      contains:
        metric_group:
          description: The name of the metric group.
          returned: always
          type: str
          sample: "STATEMENT_STATISTICS"
    multi_region_properties:
      description: The multi-Region configuration of the cluster.
      returned: when the cluster is a multi-Region cluster
      type: dict
      contains:
        witness_region:
          description: The witness Region of the multi-Region cluster.
          returned: always
          type: str
          sample: "us-west-2"
        clusters:
          description: The ARNs of the clusters that form the multi-Region cluster.
          returned: when the cluster is peered
          type: list
          elements: str
          sample: ["arn:aws:dsql:us-east-1:123456789012:cluster/abcdefghijklmnopqrstuvwxyz"]
    tags:
      description: The tags of the cluster, including the C(Name) tag.
      returned: always
      type: dict
      sample: {"Name": "my-cluster", "Environment": "production"}
msg:
  description: A message describing what the module found.
  returned: always
  type: str
  sample: "Found 1 cluster(s)."
"""

from typing import Any
from typing import Dict
from typing import List

try:
    from botocore.exceptions import BotoCoreError
    from botocore.exceptions import ClientError
except ImportError:
    pass  # Handled by AnsibleAWSModule

from ansible_collections.amazon.aws.plugins.module_utils.dsql import find_clusters
from ansible_collections.amazon.aws.plugins.module_utils.dsql import get_cluster
from ansible_collections.amazon.aws.plugins.module_utils.dsql import normalize_cluster
from ansible_collections.amazon.aws.plugins.module_utils.exceptions import AnsibleAWSError
from ansible_collections.amazon.aws.plugins.module_utils.modules import AnsibleAWSModule


def _describe_clusters(client, module: AnsibleAWSModule) -> List[Dict[str, Any]]:
    identifier = module.params.get("identifier")
    if identifier is not None:
        cluster = get_cluster(client, identifier)
        return [normalize_cluster(cluster)] if cluster else []

    return [normalize_cluster(cluster) for cluster in find_clusters(client, module.params.get("name"))]


def main() -> None:
    argument_spec = dict(
        identifier=dict(type="str"),
        name=dict(type="str"),
    )

    module = AnsibleAWSModule(
        argument_spec=argument_spec,
        mutually_exclusive=[["identifier", "name"]],
        supports_check_mode=True,
    )

    try:
        client = module.client("dsql")
        clusters = _describe_clusters(client, module)
        module.exit_json(changed=False, msg=f"Found {len(clusters)} cluster(s).", clusters=clusters)
    except (BotoCoreError, ClientError) as e:
        module.fail_json_aws(e, msg="Failed to connect to AWS.")
    except AnsibleAWSError as e:
        module.fail_json_aws_error(e)


if __name__ == "__main__":
    main()
