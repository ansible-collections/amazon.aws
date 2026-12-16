#!/usr/bin/python

# Copyright: Contributors to the Ansible project
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

DOCUMENTATION = r"""
---
module: s3_vector_index
short_description: Manage Amazon S3 Vectors vector indexes
version_added: 13.0.0
author:
    - Jan Likar (@JanLikar)
description:
    - Creates, updates, and deletes vector indexes in an existing Amazon S3 Vectors vector bucket.
    - The dimension, distance metric, data type, and non-filterable metadata keys of an index cannot be changed after
      it is created. Changing them requires O(force=true), which deletes and recreates the index.
    - The index mode and the full-text search configurations of an index can be updated in place.
    - Deleting or replacing an index permanently deletes all of its vectors and their metadata.
    - Requires botocore >= 1.44.4.
options:
    state:
        description:
            - The desired state of the vector index.
        type: str
        choices: ['present', 'absent']
        default: 'present'
    vector_bucket_name:
        description:
            - The name of the existing vector bucket that contains the index.
            - The vector bucket is not managed by this module, see M(amazon.aws.s3_vector_bucket).
        type: str
        required: true
    index_name:
        description:
            - The name of the vector index.
            - Must be 3 to 63 characters and unique within the vector bucket.
        type: str
        required: true
        aliases: ["name"]
    dimension:
        description:
            - The number of values in each vector of the index, from 1 to 4096.
            - Required when the index is created.
            - Cannot be changed without O(force=true).
        type: int
    distance_metric:
        description:
            - The distance metric used for similarity search.
            - Required when the index is created.
            - Cannot be changed without O(force=true).
        type: str
        choices: ['cosine', 'euclidean']
    data_type:
        description:
            - The data type of the vectors in the index.
            - Cannot be changed without O(force=true).
        type: str
        choices: ['float32']
        default: 'float32'
    metadata_configuration:
        description:
            - The metadata configuration of the index.
        type: dict
        suboptions:
            non_filterable_metadata_keys:
                description:
                    - Metadata keys that are stored with vectors but cannot be used in query filters.
                    - At most 10 unique keys, each 1 to 63 characters.
                    - Cannot be changed without O(force=true).
                type: list
                elements: str
            text_search_configurations:
                description:
                    - The complete list of metadata keys indexed for full-text search.
                    - Keys missing from the list are removed, and keys whose O(metadata_configuration.text_search_configurations[].language)
                      changes are removed and added again.
                    - When omitted, the existing full-text search configurations are left unchanged.
                    - Full-text search requires an index in V(ENHANCED) mode.
                    - Adding a key starts a backfill of existing vectors. The module waits up to O(wait_timeout) seconds
                      for every key to become V(ACTIVE).
                type: list
                elements: dict
                suboptions:
                    metadata_key:
                        description:
                            - The metadata key to index for full-text search, 1 to 63 characters.
                        type: str
                        required: true
                    language:
                        description:
                            - The language analyzer to use for the key.
                            - When omitted, AWS uses the standard analyzer.
                        type: str
                        choices: ['en', 'fr', 'es', 'pt', 'it', 'de', 'nl', 'zh', 'ja', 'ko']
    index_mode:
        description:
            - The mode of the index.
            - When omitted, an existing index keeps its mode and a new index uses the default index mode of the bucket.
            - Changing an index back to V(CLASSIC) is only allowed for some indexes, see
              U(https://docs.aws.amazon.com/AmazonS3/latest/userguide/s3-vectors-index-mode.html).
        type: str
        choices: ['CLASSIC', 'ENHANCED']
    force:
        description:
            - Delete and recreate the index when O(dimension), O(distance_metric), O(data_type), or
              O(metadata_configuration.non_filterable_metadata_keys) differ from the existing index.
            - Options omitted from the task keep the values of the replaced index, except that O(index_mode=CLASSIC) is not
              restored because AWS rejects downgrading most indexes; set O(index_mode) to choose the mode explicitly.
            - With O(index_mode=CLASSIC), full-text search configurations of the replaced index are not kept.
            - This permanently deletes all vectors in the index and their metadata.
        type: bool
        default: false
    wait_timeout:
        description:
            - The number of seconds to wait for full-text search configurations to become V(ACTIVE), in total for one update.
        type: int
        default: 600
requirements:
    - boto3 >= 1.44.4
    - botocore >= 1.44.4
notes:
    - Requires boto3 and botocore >= 1.44.4, the first release with the C(UpdateIndexMode) and
      C(UpdateMetadataConfiguration) operations of the C(s3vectors) client.
    - Amazon S3 Vectors is only available in some AWS Regions. See
      U(https://docs.aws.amazon.com/AmazonS3/latest/userguide/s3-vectors-regions-quotas.html) for the current list.
    - Required IAM actions include C(s3vectors:CreateIndex), C(s3vectors:GetIndex), C(s3vectors:DeleteIndex),
      C(s3vectors:UpdateIndexMode), and C(s3vectors:UpdateMetadataConfiguration).
attributes:
    check_mode:
        description: Can run in check mode and report what would change without changing the target.
        support: full
    diff_mode:
        description: Will not show differences when run in diff mode.
        support: none
seealso:
    - module: amazon.aws.s3_vector_index_info
      description: Gather information about S3 vector indexes.
    - module: amazon.aws.s3_vector_bucket
      description: Create, tag, or delete S3 vector buckets.
extends_documentation_fragment:
    - amazon.aws.common.modules
    - amazon.aws.region.modules
    - amazon.aws.boto3
"""


EXAMPLES = r"""
- name: Create a vector index
  amazon.aws.s3_vector_index:
    vector_bucket_name: "my-vector-bucket"
    index_name: "my-index"
    dimension: 1024
    distance_metric: "cosine"
    metadata_configuration:
      non_filterable_metadata_keys:
        - "source_text"

- name: Enable full-text search on a metadata key
  amazon.aws.s3_vector_index:
    vector_bucket_name: "my-vector-bucket"
    index_name: "my-index"
    index_mode: "ENHANCED"
    metadata_configuration:
      text_search_configurations:
        - metadata_key: "title"
          language: "en"

- name: Recreate the index with a different dimension, deleting all its vectors
  amazon.aws.s3_vector_index:
    vector_bucket_name: "my-vector-bucket"
    index_name: "my-index"
    dimension: 1536
    distance_metric: "cosine"
    force: true

- name: Delete a vector index and all its vectors
  amazon.aws.s3_vector_index:
    vector_bucket_name: "my-vector-bucket"
    index_name: "my-index"
    state: "absent"
"""


RETURN = r"""
index:
    description:
        - A dictionary describing the vector index.
        - Empty when O(state=absent), when the index does not exist, or, in check mode, when the index would be created.
    type: dict
    returned: always
    sample:
        vector_bucket_name: "my-vector-bucket"
        index_name: "my-index"
        index_arn: "arn:aws:s3vectors:us-east-1:123456789012:bucket/my-vector-bucket/index/my-index"
        creation_time: "2026-10-01T15:36:41.199376+00:00"
        data_type: "float32"
        dimension: 1024
        distance_metric: "cosine"
        index_mode: "ENHANCED"
        metadata_configuration:
            non_filterable_metadata_keys: ["source_text"]
            text_search_configurations:
                - metadata_key: "title"
                  language: "en"
                  status: "ACTIVE"
        encryption_configuration:
            sse_type: "AES256"
    contains:
        vector_bucket_name:
            description: The name of the vector bucket that contains the index.
            type: str
            returned: always
            sample: "my-vector-bucket"
        index_name:
            description: The name of the vector index.
            type: str
            returned: always
            sample: "my-index"
        index_arn:
            description: The Amazon Resource Name (ARN) of the vector index.
            type: str
            returned: always
            sample: "arn:aws:s3vectors:us-east-1:123456789012:bucket/my-vector-bucket/index/my-index"
        creation_time:
            description: The date and time the vector index was created.
            type: str
            returned: always
            sample: "2026-10-01T15:36:41.199376+00:00"
        data_type:
            description: The data type of the vectors in the index.
            type: str
            returned: always
            sample: "float32"
        dimension:
            description: The number of values in each vector of the index.
            type: int
            returned: always
            sample: 1024
        distance_metric:
            description: The distance metric used for similarity search.
            type: str
            returned: always
            sample: "cosine"
        index_mode:
            description: The mode of the index.
            type: str
            returned: when the API returns it
            sample: "ENHANCED"
        metadata_configuration:
            description: The metadata configuration of the index.
            type: dict
            returned: when the index has a metadata configuration
            sample: {"non_filterable_metadata_keys": ["source_text"]}
            contains:
                non_filterable_metadata_keys:
                    description: Metadata keys that cannot be used in query filters.
                    type: list
                    elements: str
                    returned: when the index has non-filterable metadata keys
                    sample: ["source_text"]
                text_search_configurations:
                    description: The metadata keys indexed for full-text search.
                    type: list
                    elements: dict
                    returned: when the index has full-text search configurations
                    sample: [{"metadata_key": "title", "language": "en", "status": "ACTIVE"}]
                    contains:
                        metadata_key:
                            description: The metadata key indexed for full-text search.
                            type: str
                            returned: always
                            sample: "title"
                        language:
                            description: The language analyzer of the key.
                            type: str
                            returned: when a language is set
                            sample: "en"
                        status:
                            description: The backfill status of the key.
                            type: str
                            returned: always
                            sample: "ACTIVE"
        encryption_configuration:
            description: The server-side encryption configuration of the index.
            type: dict
            returned: when the API returns it
            sample: {"sse_type": "aws:kms", "kms_key_arn": "arn:aws:kms:us-east-1:123456789012:key/1234abcd-12ab-34cd-56ef-1234567890ab"}
            contains:
                sse_type:
                    description: The server-side encryption type.
                    type: str
                    returned: always
                    sample: "aws:kms"
                kms_key_arn:
                    description: The ARN of the KMS key, when the encryption type is V(aws:kms).
                    type: str
                    returned: when the encryption type is V(aws:kms)
                    sample: "arn:aws:kms:us-east-1:123456789012:key/1234abcd-12ab-34cd-56ef-1234567890ab"
msg:
    description: Informative message about the action.
    type: str
    returned: always
    sample: "S3 vector index my-index created."
"""

import time
from typing import Any
from typing import Dict
from typing import List
from typing import Optional
from typing import Tuple

try:
    import botocore
except ImportError:
    pass  # Handled by AnsibleAWSModule

from ansible.module_utils.common.dict_transformations import camel_dict_to_snake_dict
from ansible.module_utils.common.dict_transformations import snake_dict_to_camel_dict

from ansible_collections.amazon.aws.plugins.module_utils.exceptions import AnsibleAWSError
from ansible_collections.amazon.aws.plugins.module_utils.modules import AnsibleAWSModule
from ansible_collections.amazon.aws.plugins.module_utils.s3vectors import INDEX_MINIMUM_BOTOCORE_VERSION
from ansible_collections.amazon.aws.plugins.module_utils.s3vectors import create_vector_index
from ansible_collections.amazon.aws.plugins.module_utils.s3vectors import delete_vector_index
from ansible_collections.amazon.aws.plugins.module_utils.s3vectors import get_vector_index
from ansible_collections.amazon.aws.plugins.module_utils.s3vectors import update_vector_index_metadata_configuration
from ansible_collections.amazon.aws.plugins.module_utils.s3vectors import update_vector_index_mode
from ansible_collections.amazon.aws.plugins.module_utils.transformation import scrub_none_parameters

POLL_INTERVAL = 5


def _metadata_option(module: AnsibleAWSModule, key: str) -> Optional[List[Any]]:
    return (module.params.get("metadata_configuration") or {}).get(key)


def _create_only_params(module: AnsibleAWSModule) -> Dict[str, Any]:
    keys = _metadata_option(module, "non_filterable_metadata_keys")
    return {
        "dimension": module.params.get("dimension"),
        "distance_metric": module.params.get("distance_metric"),
        "data_type": module.params.get("data_type"),
        "non_filterable_metadata_keys": None if keys is None else sorted(set(keys)),
    }


def _desired_text_search(module: AnsibleAWSModule) -> Optional[List[Dict[str, str]]]:
    configurations = _metadata_option(module, "text_search_configurations")
    if configurations is None:
        return None
    return [snake_dict_to_camel_dict(scrub_none_parameters(c), capitalize_first=False) for c in configurations]


def _text_search(index: Dict[str, Any]) -> List[Dict[str, str]]:
    return index.get("metadataConfiguration", {}).get("textSearchConfigurations", [])


def _current_properties(existing: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "dimension": existing["dimension"],
        "distance_metric": existing["distanceMetric"],
        "data_type": existing["dataType"],
        "non_filterable_metadata_keys": sorted(
            existing.get("metadataConfiguration", {}).get("nonFilterableMetadataKeys", [])
        ),
    }


def _index_properties_to_update(existing: Dict[str, Any], desired: Dict[str, Any]) -> List[str]:
    """Return the create-only options whose requested value differs from the index; omitted options never differ."""
    current = _current_properties(existing)
    return [key for key, value in desired.items() if value is not None and value != current[key]]


def _text_search_configurations_to_update(
    existing: List[Dict[str, str]], desired: List[Dict[str, str]]
) -> Tuple[List[Dict[str, str]], List[Dict[str, str]]]:
    """Return (configurations_to_delete, configurations_to_add); a changed language is a delete plus an add."""
    current = {c["metadataKey"]: c.get("language") for c in existing}
    wanted = {c["metadataKey"]: c.get("language") for c in desired}
    configurations_to_delete = [{"metadataKey": k} for k in current if k not in wanted or wanted[k] != current[k]]
    configurations_to_add = [
        c for c in desired if c["metadataKey"] not in current or current[c["metadataKey"]] != c.get("language")
    ]
    return configurations_to_delete, configurations_to_add


def _validate(module: AnsibleAWSModule) -> None:
    if module.params.get("index_mode") == "CLASSIC" and _desired_text_search(module):
        module.fail_json(
            msg="metadata_configuration.text_search_configurations requires index_mode=ENHANCED.", index={}
        )


def _wait_for_text_search_status(
    client, module: AnsibleAWSModule, bucket: str, name: str, deadline: float
) -> Dict[str, Any]:
    """Poll until no full-text search configuration is BUILDING; AWS documents no failed status."""
    while True:
        index = get_vector_index(client, bucket, name)
        if not index:
            module.fail_json(msg=f"S3 vector index {name} no longer exists.", index={})
        building = [c["metadataKey"] for c in _text_search(index) if c.get("status") == "BUILDING"]
        if not building:
            return index
        if time.time() >= deadline:
            module.fail_json(
                msg=(
                    f"Timed out after {module.params['wait_timeout']} seconds waiting for full-text search "
                    f"configurations {', '.join(building)} of S3 vector index {name} to become ACTIVE."
                ),
                index=camel_dict_to_snake_dict(index),
            )
        time.sleep(POLL_INTERVAL)


def _create_index(
    client, module: AnsibleAWSModule, bucket: str, name: str, replaced: Optional[Dict[str, Any]] = None
) -> str:
    """Create the index; when replacing, omitted create-only options keep the replaced index's values."""
    base = _current_properties(replaced) if replaced else {}
    params = {k: base.get(k) if v is None else v for k, v in _create_only_params(module).items()}
    if params["dimension"] is None or params["distance_metric"] is None:
        module.fail_json(msg=f"dimension and distance_metric are required to create S3 vector index {name}.", index={})
    if module.check_mode:
        return f"Check mode: would have created S3 vector index {name}."

    keys = params.pop("non_filterable_metadata_keys")
    if keys:
        params["metadata_configuration"] = {"non_filterable_metadata_keys": keys}
    create_vector_index(client, bucket, name, **snake_dict_to_camel_dict(params, capitalize_first=False))
    return f"S3 vector index {name} created."


def _inherit_mutable(module: AnsibleAWSModule, replaced: Dict[str, Any]) -> None:
    """A replaced index keeps its mode and full-text search configurations unless the task sets them."""
    # Restoring CLASSIC would be a downgrade, which AWS rejects for most indexes.
    if module.params.get("index_mode") is None and replaced.get("indexMode") == "ENHANCED":
        module.params["index_mode"] = "ENHANCED"
    if _metadata_option(module, "text_search_configurations") is None and module.params.get("index_mode") != "CLASSIC":
        module.params["metadata_configuration"] = dict(
            module.params.get("metadata_configuration") or {},
            text_search_configurations=[
                {"metadata_key": c["metadataKey"], "language": c.get("language")} for c in _text_search(replaced)
            ],
        )


def _replace_index(
    client, module: AnsibleAWSModule, bucket: str, name: str, existing: Dict[str, Any]
) -> Tuple[bool, str]:
    """Return (changed, msg) after deleting the index when a create-only option differs; msg is empty otherwise."""
    properties_to_update = _index_properties_to_update(existing, _create_only_params(module))
    if not properties_to_update:
        return False, ""
    properties = ", ".join(properties_to_update)
    if not module.params["force"]:
        module.fail_json(
            msg=(
                f"Cannot change {properties} of existing S3 vector index {name}. Set force=true to delete and "
                "recreate the index, which deletes all its vectors."
            ),
            index=camel_dict_to_snake_dict(existing),
        )
    if module.check_mode:
        return True, f"Check mode: would have replaced S3 vector index {name} to change {properties}."
    delete_vector_index(client, bucket, name)
    return True, f"S3 vector index {name} deleted to change {properties}."


def _ensure_index_mode(
    client, module: AnsibleAWSModule, bucket: str, name: str, index: Dict[str, Any]
) -> Tuple[bool, str]:
    mode = module.params.get("index_mode")
    if mode is None or mode == index.get("indexMode"):
        return False, ""
    if module.check_mode:
        return True, f"Check mode: would have changed mode of S3 vector index {name} to {mode}."
    update_vector_index_mode(client, bucket, name, mode)
    return True, f"S3 vector index {name} mode changed to {mode}."


def _ensure_text_search(
    client, module: AnsibleAWSModule, bucket: str, name: str, index: Dict[str, Any]
) -> Tuple[bool, str]:
    desired = _desired_text_search(module)
    if desired is None:
        return False, ""
    configurations_to_delete, configurations_to_add = _text_search_configurations_to_update(
        _text_search(index), desired
    )
    if not configurations_to_delete and not configurations_to_add:
        return False, ""
    if configurations_to_add and (module.params.get("index_mode") or index.get("indexMode")) != "ENHANCED":
        module.fail_json(
            msg=f"Full-text search requires an ENHANCED index; set index_mode=ENHANCED on S3 vector index {name}.",
            index=camel_dict_to_snake_dict(index),
        )
    if module.check_mode:
        return True, f"Check mode: would have updated full-text search configurations of S3 vector index {name}."

    # AWS rejects metadata updates while a key is BUILDING, and accepts only one of add or delete per call.
    deadline = time.time() + module.params["wait_timeout"]
    _wait_for_text_search_status(client, module, bucket, name, deadline)
    if configurations_to_delete:
        update_vector_index_metadata_configuration(
            client, bucket, name, delete={"textSearchConfigurations": configurations_to_delete}
        )
    if configurations_to_add:
        update_vector_index_metadata_configuration(
            client, bucket, name, add={"textSearchConfigurations": configurations_to_add}
        )
    _wait_for_text_search_status(client, module, bucket, name, deadline)
    return True, f"S3 vector index {name} full-text search configurations updated."


def _ensure_mutable(client, module: AnsibleAWSModule, bucket: str, name: str, index: Dict[str, Any]) -> List[str]:
    steps = [_ensure_index_mode, _ensure_text_search]
    # Text search must be removed before downgrading to CLASSIC, and added only after upgrading to ENHANCED.
    if module.params.get("index_mode") == "CLASSIC":
        steps.reverse()
    return [msg for changed, msg in (step(client, module, bucket, name, index) for step in steps) if changed]


def _ensure_index(
    client, module: AnsibleAWSModule, bucket: str, name: str, existing: Optional[Dict[str, Any]]
) -> Tuple[List[str], Optional[Dict[str, Any]]]:
    """Create or replace the index as needed; return the messages and the index the remaining steps apply to."""
    replaced, msg = None, ""
    if existing:
        changed, msg = _replace_index(client, module, bucket, name, existing)
        if not changed or module.check_mode:
            return [msg] if changed else [], existing
        replaced = existing
        _inherit_mutable(module, replaced)
    create_msg = _create_index(client, module, bucket, name, replaced)
    if module.check_mode:
        return [create_msg], None
    index = get_vector_index(client, bucket, name)
    if not index:
        module.fail_json(msg=f"S3 vector index {name} not found after creation.", index={})
    return [m for m in (msg, create_msg) if m], index


def _ensure_present(
    client, module: AnsibleAWSModule, bucket: str, name: str, existing: Optional[Dict[str, Any]]
) -> Dict[str, Any]:
    messages, index = _ensure_index(client, module, bucket, name, existing)
    # In check mode the later steps would act on an index that does not exist yet.
    if not (messages and module.check_mode):
        messages.extend(_ensure_mutable(client, module, bucket, name, index))
        if not module.check_mode:
            index = get_vector_index(client, bucket, name)
    return {
        "changed": bool(messages),
        "msg": " ".join(messages) or f"S3 vector index {name} already up to date.",
        "index": camel_dict_to_snake_dict(index or {}),
    }


def _ensure_absent(
    client, module: AnsibleAWSModule, bucket: str, name: str, existing: Optional[Dict[str, Any]]
) -> Dict[str, Any]:
    result = {"changed": False, "msg": f"S3 vector index {name} does not exist.", "index": {}}
    if not existing:
        return result
    result["changed"] = True
    if module.check_mode:
        result["msg"] = f"Check mode: would have deleted S3 vector index {name}."
    elif delete_vector_index(client, bucket, name):
        result["msg"] = f"S3 vector index {name} deleted."
    else:
        result["changed"] = False
    return result


def main() -> None:
    argument_spec = dict(
        state=dict(type="str", default="present", choices=["present", "absent"]),
        vector_bucket_name=dict(type="str", required=True),
        index_name=dict(type="str", required=True, aliases=["name"]),
        dimension=dict(type="int"),
        distance_metric=dict(type="str", choices=["cosine", "euclidean"]),
        data_type=dict(type="str", default="float32", choices=["float32"]),
        metadata_configuration=dict(
            type="dict",
            options=dict(
                non_filterable_metadata_keys=dict(type="list", elements="str", no_log=False),
                text_search_configurations=dict(
                    type="list",
                    elements="dict",
                    options=dict(
                        metadata_key=dict(type="str", required=True, no_log=False),
                        language=dict(type="str", choices=["en", "fr", "es", "pt", "it", "de", "nl", "zh", "ja", "ko"]),
                    ),
                ),
            ),
        ),
        index_mode=dict(type="str", choices=["CLASSIC", "ENHANCED"]),
        force=dict(type="bool", default=False),
        wait_timeout=dict(type="int", default=600),
    )

    module = AnsibleAWSModule(argument_spec=argument_spec, supports_check_mode=True)
    module.require_botocore_at_least(INDEX_MINIMUM_BOTOCORE_VERSION, reason="to manage S3 vector indexes")

    bucket = module.params["vector_bucket_name"]
    name = module.params["index_name"]
    if module.params["state"] == "present":
        _validate(module)

    try:
        try:
            client = module.client("s3vectors")
        except (botocore.exceptions.ClientError, botocore.exceptions.BotoCoreError) as e:
            module.fail_json_aws(e, msg="Failed to connect to AWS.")

        existing = get_vector_index(client, bucket, name)
        if module.params["state"] == "present":
            result = _ensure_present(client, module, bucket, name, existing)
        else:
            result = _ensure_absent(client, module, bucket, name, existing)
    except AnsibleAWSError as e:
        module.fail_json_aws_error(e)

    module.exit_json(**result)


if __name__ == "__main__":
    main()
