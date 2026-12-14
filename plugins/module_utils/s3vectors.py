# Copyright: Contributors to the Ansible project
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

"""Thin wrappers around the Amazon S3 Vectors (s3vectors) client."""

from typing import Any
from typing import Callable
from typing import Dict
from typing import List
from typing import Optional

from .botocore import is_boto3_error_code
from .errors import AWSErrorHandler
from .exceptions import AnsibleAWSError
from .retries import AWSRetry
from .transformation import scrub_none_parameters

# First botocore release with tagging support for the s3vectors client.
MINIMUM_BOTOCORE_VERSION = "1.42.1"


class AnsibleS3VectorsError(AnsibleAWSError):
    pass


class S3VectorsErrorHandler(AWSErrorHandler):
    _CUSTOM_EXCEPTION = AnsibleS3VectorsError

    @classmethod
    def _is_missing(cls) -> Callable:
        return is_boto3_error_code("NotFoundException")


@S3VectorsErrorHandler.list_error_handler("get vector bucket {name}")
@AWSRetry.jittered_backoff()
def get_vector_bucket(client, name: str) -> Optional[Dict[str, Any]]:
    return client.get_vector_bucket(vectorBucketName=name)["vectorBucket"]


@S3VectorsErrorHandler.list_error_handler("list vector buckets", [])
@AWSRetry.jittered_backoff()
def list_vector_buckets(client, prefix: Optional[str] = None) -> List[Dict[str, Any]]:
    params = scrub_none_parameters({"prefix": prefix})
    paginator = client.get_paginator("list_vector_buckets")
    return paginator.paginate(**params).build_full_result()["vectorBuckets"]


@S3VectorsErrorHandler.list_error_handler("list tags for {arn}", {})
@AWSRetry.jittered_backoff()
def list_vector_bucket_tags(client, arn: str) -> Dict[str, str]:
    return client.list_tags_for_resource(resourceArn=arn).get("tags", {})


@S3VectorsErrorHandler.common_error_handler("create vector bucket {name}")
def create_vector_bucket(client, name: str, **params: Any) -> Dict[str, Any]:
    return client.create_vector_bucket(vectorBucketName=name, **params)


@S3VectorsErrorHandler.deletion_error_handler("delete vector bucket {name}")
def delete_vector_bucket(client, name: str) -> bool:
    try:
        client.delete_vector_bucket(vectorBucketName=name)
    except is_boto3_error_code("ConflictException") as e:
        raise AnsibleS3VectorsError(
            message=f"Failed to delete vector bucket {name}; delete all its indexes first.", exception=e
        ) from e
    return True


@S3VectorsErrorHandler.common_error_handler("tag vector bucket {arn}")
def create_vector_bucket_tags(client, arn: str, tags: Dict[str, str]) -> None:
    client.tag_resource(resourceArn=arn, tags=tags)


@S3VectorsErrorHandler.common_error_handler("untag vector bucket {arn}")
def delete_vector_bucket_tags(client, arn: str, tag_keys: List[str]) -> None:
    client.untag_resource(resourceArn=arn, tagKeys=tag_keys)
