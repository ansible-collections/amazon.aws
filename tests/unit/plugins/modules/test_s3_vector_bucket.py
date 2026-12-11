# Copyright: Contributors to the Ansible project
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

from unittest.mock import MagicMock
from unittest.mock import patch

import pytest

from ansible_collections.amazon.aws.plugins.module_utils.s3vectors import AnsibleS3VectorsError
from ansible_collections.amazon.aws.plugins.modules import s3_vector_bucket

module_name = "ansible_collections.amazon.aws.plugins.modules.s3_vector_bucket"

NAME = "my-bucket"
ARN = f"arn:aws:s3vectors:us-east-1:123456789012:bucket/{NAME}"
KMS_ARN = "arn:aws:kms:us-east-1:123456789012:key/1234abcd"
BUCKET = {
    "vectorBucketName": NAME,
    "vectorBucketArn": ARN,
    "encryptionConfiguration": {"sseType": "AES256"},
}


@pytest.fixture(name="ansible_module")
def fixture_ansible_module():
    module = MagicMock()
    module.check_mode = False
    module.params = {
        "state": "present",
        "vector_bucket_name": NAME,
        "encryption_configuration": None,
        "tags": None,
        "purge_tags": True,
    }
    module.fail_json.side_effect = SystemExit(1)
    return module


@pytest.mark.parametrize(
    "encryption,expected",
    [
        (None, None),
        ({"sse_type": "AES256", "kms_key_arn": None}, {"sse_type": "AES256"}),
        ({"sse_type": "aws:kms", "kms_key_arn": KMS_ARN}, {"sse_type": "aws:kms", "kms_key_arn": KMS_ARN}),
    ],
)
def test_encryption_params(ansible_module, encryption, expected):
    ansible_module.params["encryption_configuration"] = encryption

    assert s3_vector_bucket._encryption_params(ansible_module) == expected


def test_encryption_params_kms_key_without_kms(ansible_module):
    ansible_module.params["encryption_configuration"] = {"sse_type": "AES256", "kms_key_arn": KMS_ARN}

    with pytest.raises(SystemExit):
        s3_vector_bucket._encryption_params(ansible_module)
    ansible_module.fail_json.assert_called_once()


@pytest.mark.parametrize(
    "encryption,current,changed",
    [
        (None, {"sseType": "aws:kms", "kmsKeyArn": KMS_ARN}, False),
        ({"sse_type": "AES256", "kms_key_arn": None}, {"sseType": "AES256"}, False),
        ({"sse_type": "AES256", "kms_key_arn": None}, None, False),
        ({"sse_type": "aws:kms", "kms_key_arn": KMS_ARN}, {"sseType": "aws:kms", "kmsKeyArn": KMS_ARN}, False),
        ({"sse_type": "aws:kms", "kms_key_arn": KMS_ARN}, {"sseType": "AES256"}, True),
        ({"sse_type": "aws:kms", "kms_key_arn": KMS_ARN}, {"sseType": "aws:kms", "kmsKeyArn": "other"}, True),
        ({"sse_type": "AES256", "kms_key_arn": None}, {"sseType": "aws:kms", "kmsKeyArn": KMS_ARN}, True),
    ],
)
def test_encryption_change_error(ansible_module, encryption, current, changed):
    ansible_module.params["encryption_configuration"] = encryption
    existing = {"vectorBucketName": NAME}
    if current is not None:
        existing["encryptionConfiguration"] = current

    error = s3_vector_bucket._encryption_change_error(ansible_module, existing)

    assert (error is not None) == changed
    if changed:
        assert "cannot be changed after creation" in error


@pytest.mark.parametrize("tags,expected_tags", [(None, None), ({"Key": "Value"}, {"Key": "Value"})])
def test_format_bucket(tags, expected_tags):
    result = s3_vector_bucket._format_bucket({"vectorBucketName": NAME, "creationTime": "now"}, tags)

    assert result["vector_bucket_name"] == NAME
    assert result["creation_time"] == "now"
    assert result.get("tags") == expected_tags


@patch(module_name + ".create_vector_bucket")
def test_create_bucket_check_mode(m_create, ansible_module):
    ansible_module.check_mode = True

    assert s3_vector_bucket._create_bucket(MagicMock(), ansible_module, NAME) == (
        True,
        f"Check mode: would have created S3 vector bucket {NAME}.",
    )
    m_create.assert_not_called()


@pytest.mark.parametrize(
    "encryption,tags,expected_params",
    [
        (None, None, {}),
        (None, {}, {}),
        (
            {"sse_type": "aws:kms", "kms_key_arn": KMS_ARN},
            {"My_Key": "v"},
            {"encryptionConfiguration": {"sseType": "aws:kms", "kmsKeyArn": KMS_ARN}, "tags": {"My_Key": "v"}},
        ),
    ],
)
@patch(module_name + ".create_vector_bucket")
def test_create_bucket(m_create, ansible_module, encryption, tags, expected_params):
    ansible_module.params.update(encryption_configuration=encryption, tags=tags)
    client = MagicMock()

    assert s3_vector_bucket._create_bucket(client, ansible_module, NAME) == (True, f"S3 vector bucket {NAME} created.")
    m_create.assert_called_once_with(client, NAME, **expected_params)


@patch(module_name + ".list_vector_bucket_tags")
def test_ensure_tags_not_requested(m_list_tags, ansible_module):
    assert s3_vector_bucket._ensure_tags(MagicMock(), ansible_module, ARN, NAME) == (False, "")
    m_list_tags.assert_not_called()


@patch(module_name + ".list_vector_bucket_tags")
def test_ensure_tags_no_change(m_list_tags, ansible_module):
    ansible_module.params["tags"] = {"a": "1"}
    m_list_tags.return_value = {"a": "1"}

    assert s3_vector_bucket._ensure_tags(MagicMock(), ansible_module, ARN, NAME) == (False, "")


@patch(module_name + ".delete_vector_bucket_tags")
@patch(module_name + ".create_vector_bucket_tags")
@patch(module_name + ".list_vector_bucket_tags")
def test_ensure_tags_check_mode(m_list_tags, m_tag, m_untag, ansible_module):
    ansible_module.check_mode = True
    ansible_module.params["tags"] = {"a": "2"}
    m_list_tags.return_value = {"a": "1"}

    changed, msg = s3_vector_bucket._ensure_tags(MagicMock(), ansible_module, ARN, NAME)

    assert changed is True
    assert msg.startswith("Check mode: would have updated tags")
    m_tag.assert_not_called()
    m_untag.assert_not_called()


@pytest.mark.parametrize(
    "purge_tags,expected_add,expected_remove",
    [(True, {"a": "2", "c": "3"}, ["b"]), (False, {"a": "2", "c": "3"}, None)],
)
@patch(module_name + ".delete_vector_bucket_tags")
@patch(module_name + ".create_vector_bucket_tags")
@patch(module_name + ".list_vector_bucket_tags")
def test_ensure_tags_update(m_list_tags, m_tag, m_untag, ansible_module, purge_tags, expected_add, expected_remove):
    ansible_module.params.update(tags={"a": "2", "c": "3"}, purge_tags=purge_tags)
    m_list_tags.return_value = {"a": "1", "b": "1"}
    client = MagicMock()

    assert s3_vector_bucket._ensure_tags(client, ansible_module, ARN, NAME) == (
        True,
        f"S3 vector bucket {NAME} tags updated.",
    )
    m_tag.assert_called_once_with(client, ARN, expected_add)
    if expected_remove:
        m_untag.assert_called_once_with(client, ARN, expected_remove)
    else:
        m_untag.assert_not_called()


@pytest.mark.parametrize(
    "check_mode,deleted,expected",
    [
        (True, None, (True, f"Check mode: would have deleted S3 vector bucket {NAME}.")),
        (False, True, (True, f"S3 vector bucket {NAME} deleted.")),
        (False, False, (False, f"S3 vector bucket {NAME} does not exist.")),
    ],
)
@patch(module_name + ".delete_vector_bucket")
def test_delete_bucket(m_delete, ansible_module, check_mode, deleted, expected):
    ansible_module.check_mode = check_mode
    m_delete.return_value = deleted

    assert s3_vector_bucket._delete_bucket(MagicMock(), ansible_module, NAME) == expected
    assert m_delete.called is not check_mode


@patch(module_name + "._create_bucket")
def test_ensure_present_create_check_mode(m_create, ansible_module):
    ansible_module.check_mode = True
    m_create.return_value = (True, "Check mode: would have created")

    result = s3_vector_bucket._ensure_present(MagicMock(), ansible_module, NAME, None)

    assert result == {"changed": True, "msg": "Check mode: would have created", "vector_bucket": {}}


@patch(module_name + ".get_vector_bucket")
@patch(module_name + "._create_bucket")
def test_ensure_present_create(m_create, m_get, ansible_module):
    m_create.return_value = (True, "created")
    m_get.return_value = BUCKET

    result = s3_vector_bucket._ensure_present(MagicMock(), ansible_module, NAME, None)

    assert result["changed"] is True
    assert result["vector_bucket"]["vector_bucket_arn"] == ARN
    assert "tags" not in result["vector_bucket"]


@patch(module_name + ".list_vector_bucket_tags")
@patch(module_name + ".get_vector_bucket")
@patch(module_name + "._ensure_tags")
def test_ensure_present_unchanged(m_ensure_tags, m_get, m_list_tags, ansible_module):
    ansible_module.params["tags"] = {"a": "1"}
    m_ensure_tags.return_value = (False, "")
    m_get.return_value = BUCKET
    m_list_tags.return_value = {"a": "1"}

    result = s3_vector_bucket._ensure_present(MagicMock(), ansible_module, NAME, BUCKET)

    assert result["changed"] is False
    assert result["msg"] == f"S3 vector bucket {NAME} already up to date."
    assert result["vector_bucket"]["tags"] == {"a": "1"}


@patch(module_name + ".get_vector_bucket")
@patch(module_name + "._ensure_tags")
def test_ensure_present_check_mode_existing(m_ensure_tags, m_get, ansible_module):
    ansible_module.check_mode = True
    m_ensure_tags.return_value = (True, "Check mode: would have updated tags")

    result = s3_vector_bucket._ensure_present(MagicMock(), ansible_module, NAME, BUCKET)

    assert result["changed"] is True
    assert result["vector_bucket"]["vector_bucket_name"] == NAME
    m_get.assert_not_called()


def test_ensure_present_encryption_change(ansible_module):
    ansible_module.params["encryption_configuration"] = {"sse_type": "aws:kms", "kms_key_arn": KMS_ARN}
    client = MagicMock()

    with pytest.raises(SystemExit):
        s3_vector_bucket._ensure_present(client, ansible_module, NAME, BUCKET)
    assert "cannot be changed" in ansible_module.fail_json.call_args.kwargs["msg"]


@patch(module_name + "._delete_bucket")
def test_ensure_absent(m_delete, ansible_module):
    m_delete.return_value = (True, "deleted")

    assert s3_vector_bucket._ensure_absent(MagicMock(), ansible_module, NAME, BUCKET) == {
        "changed": True,
        "msg": "deleted",
        "vector_bucket": {},
    }


@patch(module_name + "._delete_bucket")
def test_ensure_absent_missing(m_delete, ansible_module):
    result = s3_vector_bucket._ensure_absent(MagicMock(), ansible_module, NAME, None)

    assert result == {"changed": False, "msg": f"S3 vector bucket {NAME} does not exist.", "vector_bucket": {}}
    m_delete.assert_not_called()


@pytest.mark.parametrize("state,helper", [("present", "_ensure_present"), ("absent", "_ensure_absent")])
@patch(module_name + ".get_vector_bucket")
@patch(module_name + ".AnsibleAWSModule")
def test_main(m_module_cls, m_get, ansible_module, state, helper):
    ansible_module.params["state"] = state
    m_module_cls.return_value = ansible_module
    m_get.return_value = BUCKET

    with patch(module_name + "." + helper) as m_helper:
        m_helper.return_value = {"changed": False, "msg": "ok", "vector_bucket": {}}
        s3_vector_bucket.main()

    ansible_module.require_botocore_at_least.assert_called_once_with("1.42.1", reason="to use the s3vectors client")
    ansible_module.client.assert_called_once_with("s3vectors")
    m_helper.assert_called_once_with(ansible_module.client.return_value, ansible_module, NAME, BUCKET)
    ansible_module.exit_json.assert_called_once_with(changed=False, msg="ok", vector_bucket={})


@patch(module_name + ".get_vector_bucket")
@patch(module_name + ".AnsibleAWSModule")
def test_main_aws_error(m_module_cls, m_get, ansible_module):
    m_module_cls.return_value = ansible_module
    error = AnsibleS3VectorsError(message="boom")
    m_get.side_effect = error
    ansible_module.fail_json_aws_error.side_effect = SystemExit(1)

    with pytest.raises(SystemExit):
        s3_vector_bucket.main()
    ansible_module.fail_json_aws_error.assert_called_once_with(error)
