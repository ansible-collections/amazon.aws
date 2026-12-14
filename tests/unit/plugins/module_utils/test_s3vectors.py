# Copyright: Contributors to the Ansible project
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

from unittest.mock import MagicMock

import botocore
import pytest

from ansible_collections.amazon.aws.plugins.module_utils import s3vectors

ARN = "arn:aws:s3vectors:us-east-1:123456789012:bucket/my-bucket"


def _client_error(code):
    return botocore.exceptions.ClientError({"Error": {"Code": code, "Message": code}}, "operation")


@pytest.fixture(name="client")
def fixture_client():
    return MagicMock()


def test_get_vector_bucket(client):
    client.get_vector_bucket.return_value = {"vectorBucket": {"vectorBucketName": "my-bucket"}}

    assert s3vectors.get_vector_bucket(client, "my-bucket") == {"vectorBucketName": "my-bucket"}
    client.get_vector_bucket.assert_called_once_with(vectorBucketName="my-bucket")


def test_get_vector_bucket_missing(client):
    client.get_vector_bucket.side_effect = _client_error("NotFoundException")

    assert s3vectors.get_vector_bucket(client, "my-bucket") is None


def test_get_vector_bucket_error(client):
    client.get_vector_bucket.side_effect = _client_error("AccessDeniedException")

    with pytest.raises(s3vectors.AnsibleS3VectorsError, match="Failed to get vector bucket my-bucket"):
        s3vectors.get_vector_bucket(client, "my-bucket")


@pytest.mark.parametrize("prefix,expected_params", [(None, {}), ("my-", {"prefix": "my-"})])
def test_list_vector_buckets(client, prefix, expected_params):
    paginator = client.get_paginator.return_value
    paginator.paginate.return_value.build_full_result.return_value = {"vectorBuckets": [{"vectorBucketName": "a"}]}

    assert s3vectors.list_vector_buckets(client, prefix) == [{"vectorBucketName": "a"}]
    client.get_paginator.assert_called_once_with("list_vector_buckets")
    paginator.paginate.assert_called_once_with(**expected_params)


@pytest.mark.parametrize("response,expected", [({"tags": {"k": "v"}}, {"k": "v"}), ({}, {})])
def test_list_vector_bucket_tags(client, response, expected):
    client.list_tags_for_resource.return_value = response

    assert s3vectors.list_vector_bucket_tags(client, ARN) == expected
    client.list_tags_for_resource.assert_called_once_with(resourceArn=ARN)


def test_list_vector_bucket_tags_missing(client):
    client.list_tags_for_resource.side_effect = _client_error("NotFoundException")

    assert s3vectors.list_vector_bucket_tags(client, ARN) == {}


def test_create_vector_bucket(client):
    s3vectors.create_vector_bucket(client, "my-bucket", tags={"k": "v"})

    client.create_vector_bucket.assert_called_once_with(vectorBucketName="my-bucket", tags={"k": "v"})


def test_delete_vector_bucket(client):
    assert s3vectors.delete_vector_bucket(client, "my-bucket") is True
    client.delete_vector_bucket.assert_called_once_with(vectorBucketName="my-bucket")


def test_delete_vector_bucket_missing(client):
    client.delete_vector_bucket.side_effect = _client_error("NotFoundException")

    assert s3vectors.delete_vector_bucket(client, "my-bucket") is False


def test_delete_vector_bucket_conflict(client):
    client.delete_vector_bucket.side_effect = _client_error("ConflictException")

    with pytest.raises(s3vectors.AnsibleS3VectorsError, match="delete all its indexes first"):
        s3vectors.delete_vector_bucket(client, "my-bucket")


def test_create_vector_bucket_tags(client):
    s3vectors.create_vector_bucket_tags(client, ARN, {"k": "v"})

    client.tag_resource.assert_called_once_with(resourceArn=ARN, tags={"k": "v"})


def test_delete_vector_bucket_tags(client):
    s3vectors.delete_vector_bucket_tags(client, ARN, ["k"])

    client.untag_resource.assert_called_once_with(resourceArn=ARN, tagKeys=["k"])
