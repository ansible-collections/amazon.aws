# Copyright: Contributors to the Ansible project
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

from unittest.mock import MagicMock
from unittest.mock import patch

import pytest

from ansible_collections.amazon.aws.plugins.module_utils.s3vectors import AnsibleS3VectorsError
from ansible_collections.amazon.aws.plugins.modules import s3_vector_bucket_info

module_name = "ansible_collections.amazon.aws.plugins.modules.s3_vector_bucket_info"


def _bucket(name):
    return {"vectorBucketName": name, "vectorBucketArn": f"arn:aws:s3vectors:us-east-1:123456789012:bucket/{name}"}


@pytest.fixture(name="ansible_module")
def fixture_ansible_module():
    module = MagicMock()
    module.params = {"vector_bucket_name": None, "name_prefix": None}
    return module


@pytest.mark.parametrize("found", [True, False])
@patch(module_name + ".list_vector_buckets")
@patch(module_name + ".list_vector_bucket_tags")
@patch(module_name + ".get_vector_bucket")
def test_get_buckets_by_name(m_get, m_list_tags, m_list, ansible_module, found):
    ansible_module.params["vector_bucket_name"] = "a"
    m_get.return_value = _bucket("a") if found else None
    m_list_tags.return_value = {"My_Key": "v"}
    client = MagicMock()

    result = s3_vector_bucket_info._get_buckets(client, ansible_module)

    m_list.assert_not_called()
    m_get.assert_called_once_with(client, "a")
    if found:
        expected = {
            "vector_bucket_name": "a",
            "vector_bucket_arn": _bucket("a")["vectorBucketArn"],
            "tags": {"My_Key": "v"},
        }
        assert result == [expected]
    else:
        assert result == []
        m_list_tags.assert_not_called()


@patch(module_name + ".list_vector_buckets")
@patch(module_name + ".list_vector_bucket_tags")
@patch(module_name + ".get_vector_bucket")
def test_get_buckets_by_prefix_skips_vanished(m_get, m_list_tags, m_list, ansible_module):
    ansible_module.params["name_prefix"] = "my-"
    m_list.return_value = [{"vectorBucketName": "my-a"}, {"vectorBucketName": "my-b"}]
    m_get.side_effect = [_bucket("my-a"), None]
    m_list_tags.return_value = {}
    client = MagicMock()

    result = s3_vector_bucket_info._get_buckets(client, ansible_module)

    m_list.assert_called_once_with(client, "my-")
    assert [b["vector_bucket_name"] for b in result] == ["my-a"]
    assert result[0]["tags"] == {}


@patch(module_name + "._get_buckets")
@patch(module_name + ".AnsibleAWSModule")
def test_main(m_module_cls, m_get_buckets, ansible_module):
    m_module_cls.return_value = ansible_module
    m_get_buckets.return_value = [{"vector_bucket_name": "a"}]

    s3_vector_bucket_info.main()

    ansible_module.client.assert_called_once_with("s3vectors")
    ansible_module.exit_json.assert_called_once_with(
        changed=False, msg="Found 1 S3 vector bucket(s).", vector_buckets=[{"vector_bucket_name": "a"}]
    )


@patch(module_name + "._get_buckets")
@patch(module_name + ".AnsibleAWSModule")
def test_main_aws_error(m_module_cls, m_get_buckets, ansible_module):
    m_module_cls.return_value = ansible_module
    error = AnsibleS3VectorsError(message="boom")
    m_get_buckets.side_effect = error
    ansible_module.fail_json_aws_error.side_effect = SystemExit(1)

    with pytest.raises(SystemExit):
        s3_vector_bucket_info.main()
    ansible_module.fail_json_aws_error.assert_called_once_with(error)
