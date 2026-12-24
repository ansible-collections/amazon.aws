# Copyright: Contributors to the Ansible project
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

from unittest.mock import MagicMock
from unittest.mock import patch

import pytest

from ansible_collections.amazon.aws.plugins.module_utils.s3vectors import AnsibleS3VectorsError
from ansible_collections.amazon.aws.plugins.modules import s3_vector_index_info

module_name = "ansible_collections.amazon.aws.plugins.modules.s3_vector_index_info"


@pytest.fixture(name="ansible_module")
def fixture_ansible_module():
    module = MagicMock()
    module.params = {"vector_bucket_name": "my-bucket", "index_name": "idx"}
    return module


@pytest.mark.parametrize(
    "index,expected",
    [
        ({"indexName": "idx", "indexArn": "arn"}, [{"index_name": "idx", "index_arn": "arn"}]),
        (None, []),
    ],
)
@patch(module_name + ".get_vector_index")
@patch(module_name + ".AnsibleAWSModule")
def test_main(m_module_cls, m_get, ansible_module, index, expected):
    m_module_cls.return_value = ansible_module
    m_get.return_value = index

    s3_vector_index_info.main()

    m_get.assert_called_once_with(ansible_module.client.return_value, "my-bucket", "idx")
    ansible_module.exit_json.assert_called_once_with(
        changed=False, msg=f"Found {len(expected)} S3 vector index(es).", indexes=expected
    )


@patch(module_name + ".get_vector_index")
@patch(module_name + ".AnsibleAWSModule")
def test_main_aws_error(m_module_cls, m_get, ansible_module):
    m_module_cls.return_value = ansible_module
    error = AnsibleS3VectorsError(message="boom")
    m_get.side_effect = error
    ansible_module.fail_json_aws_error.side_effect = SystemExit(1)

    with pytest.raises(SystemExit):
        s3_vector_index_info.main()
    ansible_module.fail_json_aws_error.assert_called_once_with(error)
