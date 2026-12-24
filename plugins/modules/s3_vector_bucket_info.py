#!/usr/bin/python

# Copyright: Contributors to the Ansible project
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

DOCUMENTATION = r"""
---
module: s3_vector_bucket_info
short_description: Gather information about Amazon S3 Vectors vector buckets
version_added: 12.3.0
author:
    - Peter Grlica (@petergrlica)
description:
    - Retrieves information about Amazon S3 Vectors vector buckets.
    - Returns a list, which is empty when no bucket matches.
    - Requires botocore >= 1.42.1.
options:
    vector_bucket_name:
        description:
            - The name of a vector bucket to look up.
            - Mutually exclusive with O(name_prefix).
        type: str
        aliases: ["name"]
    name_prefix:
        description:
            - Only return vector buckets whose name starts with this prefix, 1 to 63 characters.
            - Mutually exclusive with O(vector_bucket_name).
        type: str
requirements:
    - boto3 >= 1.42.1
    - botocore >= 1.42.1
notes:
    - Requires boto3 and botocore >= 1.42.1, the first release with tagging support for the C(s3vectors) client.
    - Amazon S3 Vectors is only available in some AWS Regions. See
      U(https://docs.aws.amazon.com/AmazonS3/latest/userguide/s3-vectors-regions-quotas.html) for the current list.
    - Required IAM actions include C(s3vectors:GetVectorBucket), C(s3vectors:ListVectorBuckets),
      and C(s3vectors:ListTagsForResource).
attributes:
    check_mode:
        description: Supports running in check mode; the module never changes anything.
        support: full
    diff_mode:
        description: Will not show differences when run in diff mode.
        support: none
seealso:
    - module: amazon.aws.s3_vector_bucket
      description: Create, tag, or delete S3 vector buckets.
extends_documentation_fragment:
    - amazon.aws.common.modules
    - amazon.aws.region.modules
"""


EXAMPLES = r"""
- name: Get a vector bucket by name
  amazon.aws.s3_vector_bucket_info:
    vector_bucket_name: "my-vector-bucket"

- name: List vector buckets whose name starts with a prefix
  amazon.aws.s3_vector_bucket_info:
    name_prefix: "my-"

- name: List all vector buckets in the Region
  amazon.aws.s3_vector_bucket_info:
"""


RETURN = r"""
vector_buckets:
    description: A list of vector buckets, empty when none match.
    type: list
    elements: dict
    returned: always
    sample:
        - vector_bucket_name: "my-vector-bucket"
          vector_bucket_arn: "arn:aws:s3vectors:us-east-1:123456789012:bucket/my-vector-bucket"
          creation_time: "2025-10-01T15:36:41.199376+00:00"
          encryption_configuration:
              sse_type: "AES256"
          tags:
              Environment: "dev"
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
                    description: The ARN of the KMS key, when the encryption type is V(aws:kms).
                    type: str
                    returned: when the encryption type is V(aws:kms)
                    sample: "arn:aws:kms:us-east-1:123456789012:key/1234abcd-12ab-34cd-56ef-1234567890ab"
        default_index_mode:
            description:
                - The default index mode for new indexes, when returned by the API.
            type: str
            returned: when the API returns it
            sample: "CLASSIC"
        tags:
            description: The tags of the vector bucket.
            type: dict
            returned: always
            sample: {"Environment": "dev"}
msg:
    description: Informative message about the lookup.
    type: str
    returned: always
    sample: "Found 1 S3 vector bucket(s)."
"""

from typing import Any
from typing import Dict
from typing import List

try:
    import botocore
except ImportError:
    pass  # Handled by AnsibleAWSModule

from ansible.module_utils.common.dict_transformations import camel_dict_to_snake_dict

from ansible_collections.amazon.aws.plugins.module_utils.exceptions import AnsibleAWSError
from ansible_collections.amazon.aws.plugins.module_utils.modules import AnsibleAWSModule
from ansible_collections.amazon.aws.plugins.module_utils.s3vectors import MINIMUM_BOTOCORE_VERSION
from ansible_collections.amazon.aws.plugins.module_utils.s3vectors import get_vector_bucket
from ansible_collections.amazon.aws.plugins.module_utils.s3vectors import list_vector_bucket_tags
from ansible_collections.amazon.aws.plugins.module_utils.s3vectors import list_vector_buckets


def _get_buckets(client, module: AnsibleAWSModule) -> List[Dict[str, Any]]:
    name = module.params.get("vector_bucket_name")
    if name is not None:
        names = [name]
    else:
        names = [s["vectorBucketName"] for s in list_vector_buckets(client, module.params.get("name_prefix"))]

    vector_buckets = []
    for bucket_name in names:
        # A bucket deleted between list and get is skipped.
        bucket = get_vector_bucket(client, bucket_name)
        if bucket:
            result = camel_dict_to_snake_dict(bucket)
            result["tags"] = list_vector_bucket_tags(client, bucket["vectorBucketArn"])
            vector_buckets.append(result)
    return vector_buckets


def main() -> None:
    argument_spec = dict(
        vector_bucket_name=dict(type="str", aliases=["name"]),
        name_prefix=dict(type="str"),
    )

    module = AnsibleAWSModule(
        argument_spec=argument_spec,
        supports_check_mode=True,
        mutually_exclusive=[("vector_bucket_name", "name_prefix")],
    )
    module.require_botocore_at_least(MINIMUM_BOTOCORE_VERSION, reason="to use the s3vectors client")

    try:
        try:
            client = module.client("s3vectors")
        except (botocore.exceptions.ClientError, botocore.exceptions.BotoCoreError) as e:
            module.fail_json_aws(e, msg="Failed to connect to AWS.")

        vector_buckets = _get_buckets(client, module)
    except AnsibleAWSError as e:
        module.fail_json_aws_error(e)

    module.exit_json(
        changed=False,
        msg=f"Found {len(vector_buckets)} S3 vector bucket(s).",
        vector_buckets=vector_buckets,
    )


if __name__ == "__main__":
    main()
