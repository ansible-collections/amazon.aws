#!/usr/bin/python

# Copyright: Contributors to the Ansible project
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

DOCUMENTATION = r"""
---
module: s3_vector_bucket
short_description: Manage Amazon S3 Vectors vector buckets
version_added: 12.3.0
author:
    - Peter Grlica (@petergrlica)
description:
    - Creates, tags, and deletes Amazon S3 Vectors vector buckets.
    - A vector bucket is the top-level container for vector indexes.
    - The name and the encryption configuration of a vector bucket cannot be changed after it is created.
    - Requires botocore >= 1.42.1.
options:
    state:
        description:
            - The desired state of the vector bucket.
        type: str
        choices: ['present', 'absent']
        default: 'present'
    vector_bucket_name:
        description:
            - The name of the vector bucket.
            - Must be 3 to 63 characters of lowercase letters, numbers, and hyphens, and must begin and end with a
              letter or number.
            - Must be unique within the AWS account and Region.
            - Cannot be changed after the bucket is created.
        type: str
        required: true
        aliases: ["name"]
    encryption_configuration:
        description:
            - The server-side encryption configuration of the vector bucket.
            - Only applied when the bucket is created. If the bucket already exists with a different configuration the
              module fails, because encryption cannot be changed after creation.
            - When omitted, AWS encrypts the bucket with SSE-S3 (V(AES256)) and the configuration is never compared.
        type: dict
        suboptions:
            sse_type:
                description:
                    - The server-side encryption type.
                type: str
                required: true
                choices: ['AES256', 'aws:kms']
            kms_key_arn:
                description:
                    - The full ARN of the AWS KMS key to encrypt the bucket with.
                    - Must be in the same region as the vector bucket.
                    - Key IDs and aliases are not supported.
                    - Required when O(encryption_configuration.sse_type=aws:kms), and not allowed otherwise.
                    - The key policy must allow the S3 Vectors service principal C(indexing.s3vectors.amazonaws.com)
                      to call C(kms:Decrypt), and the caller needs C(kms:GenerateDataKey).
                type: str
requirements:
    - boto3 >= 1.42.1
    - botocore >= 1.42.1
notes:
    - Requires boto3 and botocore >= 1.42.1, the first release with tagging support for the C(s3vectors) client.
    - Amazon S3 Vectors is only available in some AWS Regions. See
      U(https://docs.aws.amazon.com/AmazonS3/latest/userguide/s3-vectors-regions-quotas.html) for the current list.
    - An account can have at most 10,000 vector buckets per Region. Creating more fails with
      C(ServiceQuotaExceededException). See U(https://docs.aws.amazon.com/AmazonS3/latest/userguide/s3-vectors-limitations.html).
    - A vector bucket can have at most 50 tags. Tag keys are 1 to 128 characters and values 0 to 256 characters.
    - A vector bucket must not contain any indexes when it is deleted. This module does not delete indexes.
    - Required IAM actions include C(s3vectors:CreateVectorBucket), C(s3vectors:GetVectorBucket),
      C(s3vectors:DeleteVectorBucket), C(s3vectors:TagResource), C(s3vectors:UntagResource),
      C(s3vectors:ListTagsForResource), and C(kms:GenerateDataKey) when using SSE-KMS.
attributes:
    check_mode:
        description: Can run in check mode and report what would change without changing the target.
        support: full
    diff_mode:
        description: Will not show differences when run in diff mode.
        support: none
seealso:
    - module: amazon.aws.s3_vector_bucket_info
      description: Gather information about S3 vector buckets.
extends_documentation_fragment:
    - amazon.aws.common.modules
    - amazon.aws.region.modules
    - amazon.aws.tags
"""


EXAMPLES = r"""
- name: Create a vector bucket with default encryption
  amazon.aws.s3_vector_bucket:
    vector_bucket_name: "my-vector-bucket"

- name: Create a vector bucket encrypted with a KMS key and tagged
  amazon.aws.s3_vector_bucket:
    vector_bucket_name: "my-vector-bucket"
    encryption_configuration:
      sse_type: "aws:kms"
      kms_key_arn: "arn:aws:kms:us-east-1:123456789012:key/1234abcd-12ab-34cd-56ef-1234567890ab"
    tags:
      Environment: "dev"

- name: Add a tag without removing the existing ones
  amazon.aws.s3_vector_bucket:
    vector_bucket_name: "my-vector-bucket"
    tags:
      Team: "ml"
    purge_tags: false

- name: Delete a vector bucket
  amazon.aws.s3_vector_bucket:
    vector_bucket_name: "my-vector-bucket"
    state: "absent"
"""


RETURN = r"""
vector_bucket:
    description:
        - A dictionary describing the vector bucket.
        - Empty when the bucket does not exist, when O(state=absent), or, in check mode, when the bucket would be created.
        - With O(state=absent) it is always empty, also in check mode while the bucket still exists.
    type: dict
    returned: always
    sample:
        vector_bucket_name: "my-vector-bucket"
        vector_bucket_arn: "arn:aws:s3vectors:us-east-1:123456789012:bucket/my-vector-bucket"
        creation_time: "2025-10-01T15:36:41.199376+00:00"
        encryption_configuration:
            sse_type: "AES256"
    contains:
        vector_bucket_name:
            description: The name of the vector bucket.
            type: str
            returned: always
            sample: "my-vector-bucket"
        vector_bucket_arn:
            description: The Amazon Resource Name (ARN) of the vector bucket.
            type: str
            returned: always
            sample: "arn:aws:s3vectors:us-east-1:123456789012:bucket/my-vector-bucket"
        creation_time:
            description: The date and time the vector bucket was created.
            type: str
            returned: always
            sample: "2025-10-01T15:36:41.199376+00:00"
        encryption_configuration:
            description:
                - The server-side encryption configuration of the vector bucket.
                - Omitted when the API does not return an encryption configuration.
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
                    description: The ARN of the KMS key, when O(encryption_configuration.sse_type=aws:kms).
                    type: str
                    returned: when O(encryption_configuration.sse_type=aws:kms)
                    sample: "arn:aws:kms:us-east-1:123456789012:key/1234abcd-12ab-34cd-56ef-1234567890ab"
        default_index_mode:
            description:
                - The default index mode for new indexes, when returned by the API.
            type: str
            returned: when the API returns it
            sample: "CLASSIC"
        tags:
            description: The tags of the vector bucket. Only returned when O(tags) is specified.
            type: dict
            returned: when O(tags) is specified
            sample: {"Environment": "dev"}
msg:
    description: Informative message about the action.
    type: str
    returned: always
    sample: "S3 vector bucket my-vector-bucket created."
"""

from typing import Any
from typing import Dict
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
from ansible_collections.amazon.aws.plugins.module_utils.s3vectors import MINIMUM_BOTOCORE_VERSION
from ansible_collections.amazon.aws.plugins.module_utils.s3vectors import create_vector_bucket
from ansible_collections.amazon.aws.plugins.module_utils.s3vectors import create_vector_bucket_tags
from ansible_collections.amazon.aws.plugins.module_utils.s3vectors import delete_vector_bucket
from ansible_collections.amazon.aws.plugins.module_utils.s3vectors import delete_vector_bucket_tags
from ansible_collections.amazon.aws.plugins.module_utils.s3vectors import get_vector_bucket
from ansible_collections.amazon.aws.plugins.module_utils.s3vectors import list_vector_bucket_tags
from ansible_collections.amazon.aws.plugins.module_utils.tagging import compare_aws_tags
from ansible_collections.amazon.aws.plugins.module_utils.transformation import scrub_none_parameters


def _encryption_params(module: AnsibleAWSModule) -> Optional[Dict[str, Any]]:
    encryption = module.params.get("encryption_configuration")
    if not encryption:
        return None
    if encryption.get("kms_key_arn") and encryption["sse_type"] != "aws:kms":
        module.fail_json(msg="encryption_configuration.kms_key_arn can only be used with sse_type=aws:kms.")
    return scrub_none_parameters(encryption)


def _encryption_change_error(module: AnsibleAWSModule, existing: Dict[str, Any]) -> Optional[str]:
    """Return an error message when the requested encryption differs from the bucket's, as it is immutable."""
    desired = _encryption_params(module)
    if not desired:
        return None
    current = existing.get("encryptionConfiguration", {})
    current_sse_type = current.get("sseType", "AES256")
    if desired["sse_type"] != current_sse_type or (
        desired.get("kms_key_arn") and desired["kms_key_arn"] != current.get("kmsKeyArn")
    ):
        return (
            f"The encryption configuration of vector bucket {existing['vectorBucketName']} cannot be changed "
            "after creation. Delete and recreate the bucket to change it."
        )
    return None


def _format_bucket(bucket: Dict[str, Any], tags: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
    result = camel_dict_to_snake_dict(bucket)
    if tags is not None:
        result["tags"] = tags
    return result


def _create_bucket(client, module: AnsibleAWSModule, name: str) -> Tuple[bool, str]:
    encryption = _encryption_params(module)
    if module.check_mode:
        return True, f"Check mode: would have created S3 vector bucket {name}."

    params = snake_dict_to_camel_dict(
        scrub_none_parameters({"encryption_configuration": encryption}), capitalize_first=False
    )
    if module.params.get("tags"):
        params["tags"] = module.params["tags"]
    create_vector_bucket(client, name, **params)
    return True, f"S3 vector bucket {name} created."


def _ensure_tags(client, module: AnsibleAWSModule, arn: str, name: str) -> Tuple[bool, str]:
    """Reconcile tags honouring purge_tags and check mode; the message is empty when nothing differs."""
    tags = module.params.get("tags")
    if tags is None:
        return False, ""
    tags_to_add, tags_to_remove = compare_aws_tags(
        list_vector_bucket_tags(client, arn), tags, module.params["purge_tags"]
    )
    if not tags_to_add and not tags_to_remove:
        return False, ""
    if module.check_mode:
        return True, f"Check mode: would have updated tags of S3 vector bucket {name}."
    if tags_to_remove:
        delete_vector_bucket_tags(client, arn, tags_to_remove)
    if tags_to_add:
        create_vector_bucket_tags(client, arn, tags_to_add)
    return True, f"S3 vector bucket {name} tags updated."


def _delete_bucket(client, module: AnsibleAWSModule, name: str) -> Tuple[bool, str]:
    if module.check_mode:
        return True, f"Check mode: would have deleted S3 vector bucket {name}."
    if not delete_vector_bucket(client, name):
        return False, f"S3 vector bucket {name} does not exist."
    return True, f"S3 vector bucket {name} deleted."


def _ensure_present(client, module: AnsibleAWSModule, name: str, existing: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    if existing:
        if encryption_error := _encryption_change_error(module, existing):
            module.fail_json(msg=encryption_error)
        changed, msg = _ensure_tags(client, module, existing["vectorBucketArn"], name)
        msg = msg or f"S3 vector bucket {name} already up to date."
    else:
        changed, msg = _create_bucket(client, module, name)

    return {"changed": changed, "msg": msg, "vector_bucket": _read_bucket(client, module, name, existing)}


def _read_bucket(client, module: AnsibleAWSModule, name: str, existing: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Return the bucket as it is after the run; in check mode the existing description is reused."""
    bucket = existing if module.check_mode else get_vector_bucket(client, name)
    if not bucket:
        return {}
    tags = None
    if module.params.get("tags") is not None:
        tags = list_vector_bucket_tags(client, bucket["vectorBucketArn"])
    return _format_bucket(bucket, tags)


def _ensure_absent(client, module: AnsibleAWSModule, name: str, existing: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    result = {"changed": False, "msg": f"S3 vector bucket {name} does not exist.", "vector_bucket": {}}
    if existing:
        result["changed"], result["msg"] = _delete_bucket(client, module, name)
    return result


def main() -> None:
    argument_spec = dict(
        state=dict(type="str", default="present", choices=["present", "absent"]),
        vector_bucket_name=dict(type="str", required=True, aliases=["name"]),
        encryption_configuration=dict(
            type="dict",
            options=dict(
                sse_type=dict(type="str", required=True, choices=["AES256", "aws:kms"]),
                kms_key_arn=dict(type="str", no_log=False),
            ),
            required_if=[("sse_type", "aws:kms", ["kms_key_arn"])],
        ),
        tags=dict(type="dict", aliases=["resource_tags"]),
        purge_tags=dict(type="bool", default=True),
    )

    module = AnsibleAWSModule(argument_spec=argument_spec, supports_check_mode=True)
    module.require_botocore_at_least(MINIMUM_BOTOCORE_VERSION, reason="to use the s3vectors client")

    name = module.params["vector_bucket_name"]

    try:
        try:
            client = module.client("s3vectors")
        except (botocore.exceptions.ClientError, botocore.exceptions.BotoCoreError) as e:
            module.fail_json_aws(e, msg="Failed to connect to AWS.")

        existing = get_vector_bucket(client, name)
        if module.params["state"] == "present":
            result = _ensure_present(client, module, name, existing)
        else:
            result = _ensure_absent(client, module, name, existing)
    except AnsibleAWSError as e:
        module.fail_json_aws_error(e)

    module.exit_json(**result)


if __name__ == "__main__":
    main()
