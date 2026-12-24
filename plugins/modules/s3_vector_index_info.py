#!/usr/bin/python

# Copyright: Contributors to the Ansible project
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

DOCUMENTATION = r"""
---
module: s3_vector_index_info
short_description: Gather information about an Amazon S3 Vectors vector index
version_added: 13.0.0
author:
    - Jan Likar (@JanLikar)
description:
    - Retrieves information about a vector index in an Amazon S3 Vectors vector bucket.
    - Returns a list, which is empty when the index does not exist.
    - Requires botocore >= 1.44.4.
options:
    vector_bucket_name:
        description:
            - The name of the vector bucket that contains the index.
        type: str
        required: true
    index_name:
        description:
            - The name of the vector index.
        type: str
        required: true
        aliases: ["name"]
requirements:
    - boto3 >= 1.44.4
    - botocore >= 1.44.4
notes:
    - Amazon S3 Vectors is only available in some AWS Regions. See
      U(https://docs.aws.amazon.com/AmazonS3/latest/userguide/s3-vectors-regions-quotas.html) for the current list.
    - Required IAM actions include C(s3vectors:GetIndex).
attributes:
    check_mode:
        description: Supports running in check mode; the module never changes anything.
        support: full
    diff_mode:
        description: Will not show differences when run in diff mode.
        support: none
seealso:
    - module: amazon.aws.s3_vector_index
      description: Create, update, or delete S3 vector indexes.
extends_documentation_fragment:
    - amazon.aws.common.modules
    - amazon.aws.region.modules
    - amazon.aws.boto3
"""


EXAMPLES = r"""
- name: Get a vector index
  amazon.aws.s3_vector_index_info:
    vector_bucket_name: "my-vector-bucket"
    index_name: "my-index"
"""


RETURN = r"""
indexes:
    description: A list with the vector index, empty when it does not exist.
    type: list
    elements: dict
    returned: always
    sample:
        - vector_bucket_name: "my-vector-bucket"
          index_name: "my-index"
          index_arn: "arn:aws:s3vectors:us-east-1:123456789012:bucket/my-vector-bucket/index/my-index"
          creation_time: "2026-10-01T15:36:41.199376+00:00"
          data_type: "float32"
          dimension: 1024
          distance_metric: "cosine"
          index_mode: "CLASSIC"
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
            sample: "CLASSIC"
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
    description: Informative message about the lookup.
    type: str
    returned: always
    sample: "Found 1 S3 vector index(es)."
"""

try:
    import botocore
except ImportError:
    pass  # Handled by AnsibleAWSModule

from ansible.module_utils.common.dict_transformations import camel_dict_to_snake_dict

from ansible_collections.amazon.aws.plugins.module_utils.exceptions import AnsibleAWSError
from ansible_collections.amazon.aws.plugins.module_utils.modules import AnsibleAWSModule
from ansible_collections.amazon.aws.plugins.module_utils.s3vectors import INDEX_MINIMUM_BOTOCORE_VERSION
from ansible_collections.amazon.aws.plugins.module_utils.s3vectors import get_vector_index


def main() -> None:
    argument_spec = dict(
        vector_bucket_name=dict(type="str", required=True),
        index_name=dict(type="str", required=True, aliases=["name"]),
    )

    module = AnsibleAWSModule(argument_spec=argument_spec, supports_check_mode=True)
    module.require_botocore_at_least(INDEX_MINIMUM_BOTOCORE_VERSION, reason="to read S3 vector indexes")

    try:
        try:
            client = module.client("s3vectors")
        except (botocore.exceptions.ClientError, botocore.exceptions.BotoCoreError) as e:
            module.fail_json_aws(e, msg="Failed to connect to AWS.")

        index = get_vector_index(client, module.params["vector_bucket_name"], module.params["index_name"])
    except AnsibleAWSError as e:
        module.fail_json_aws_error(e)

    indexes = [camel_dict_to_snake_dict(index)] if index else []
    module.exit_json(changed=False, msg=f"Found {len(indexes)} S3 vector index(es).", indexes=indexes)


if __name__ == "__main__":
    main()
