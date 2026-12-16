# Copyright: Contributors to the Ansible project
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

from unittest.mock import MagicMock
from unittest.mock import patch

import pytest

from ansible_collections.amazon.aws.plugins.module_utils.s3vectors import AnsibleS3VectorsError
from ansible_collections.amazon.aws.plugins.modules import s3_vector_index

module_name = "ansible_collections.amazon.aws.plugins.modules.s3_vector_index"

BUCKET = "my-bucket"
NAME = "my-index"
INDEX = {
    "vectorBucketName": BUCKET,
    "indexName": NAME,
    "indexArn": f"arn:aws:s3vectors:us-east-1:123456789012:bucket/{BUCKET}/index/{NAME}",
    "dataType": "float32",
    "dimension": 3,
    "distanceMetric": "cosine",
    "indexMode": "CLASSIC",
    "metadataConfiguration": {"nonFilterableMetadataKeys": ["b", "a"]},
}


def _index(mode="ENHANCED", text_search=None):
    index = dict(INDEX, indexMode=mode)
    index["metadataConfiguration"] = dict(INDEX["metadataConfiguration"], textSearchConfigurations=text_search or [])
    return index


@pytest.fixture(name="ansible_module")
def fixture_ansible_module():
    module = MagicMock()
    module.check_mode = False
    module.params = {
        "state": "present",
        "vector_bucket_name": BUCKET,
        "index_name": NAME,
        "dimension": None,
        "distance_metric": None,
        "data_type": "float32",
        "metadata_configuration": None,
        "index_mode": None,
        "force": False,
        "wait_timeout": 600,
    }
    module.fail_json.side_effect = SystemExit(1)
    return module


@pytest.mark.parametrize(
    "desired,expected",
    [
        (
            {"dimension": None, "distance_metric": None, "data_type": "float32", "non_filterable_metadata_keys": None},
            [],
        ),
        (
            {
                "dimension": 3,
                "distance_metric": "cosine",
                "data_type": "float32",
                "non_filterable_metadata_keys": ["a", "b"],
            },
            [],
        ),
        (
            {"dimension": 4, "distance_metric": "euclidean", "data_type": None, "non_filterable_metadata_keys": []},
            ["dimension", "distance_metric", "non_filterable_metadata_keys"],
        ),
    ],
)
def test_index_properties_to_update(desired, expected):
    assert s3_vector_index._index_properties_to_update(INDEX, desired) == expected


def test_create_only_params_dedupes_and_sorts_keys(ansible_module):
    ansible_module.params["metadata_configuration"] = {"non_filterable_metadata_keys": ["b", "a", "b"]}

    assert s3_vector_index._create_only_params(ansible_module)["non_filterable_metadata_keys"] == ["a", "b"]


@pytest.mark.parametrize(
    "existing,desired,expected_delete,expected_add",
    [
        # returned status is ignored
        (
            [{"metadataKey": "t", "language": "en", "status": "ACTIVE"}],
            [{"metadataKey": "t", "language": "en"}],
            [],
            [],
        ),
        ([{"metadataKey": "t", "status": "ACTIVE"}], [{"metadataKey": "t"}], [], []),
        ([], [{"metadataKey": "t"}], [], [{"metadataKey": "t"}]),
        ([{"metadataKey": "t", "status": "ACTIVE"}], [], [{"metadataKey": "t"}], []),
        # language change is a delete plus an add
        (
            [{"metadataKey": "t", "language": "en", "status": "ACTIVE"}],
            [{"metadataKey": "t", "language": "fr"}],
            [{"metadataKey": "t"}],
            [{"metadataKey": "t", "language": "fr"}],
        ),
        (
            [{"metadataKey": "t", "language": "en", "status": "ACTIVE"}],
            [{"metadataKey": "t"}],
            [{"metadataKey": "t"}],
            [{"metadataKey": "t"}],
        ),
    ],
)
def test_text_search_configurations_to_update(existing, desired, expected_delete, expected_add):
    assert s3_vector_index._text_search_configurations_to_update(existing, desired) == (expected_delete, expected_add)


def test_desired_text_search(ansible_module):
    ansible_module.params["metadata_configuration"] = {
        "non_filterable_metadata_keys": None,
        "text_search_configurations": [
            {"metadata_key": "t", "language": None},
            {"metadata_key": "u", "language": "en"},
        ],
    }

    assert s3_vector_index._desired_text_search(ansible_module) == [
        {"metadataKey": "t"},
        {"metadataKey": "u", "language": "en"},
    ]


def test_validate_classic_with_text_search(ansible_module):
    ansible_module.params.update(
        index_mode="CLASSIC", metadata_configuration={"text_search_configurations": [{"metadata_key": "t"}]}
    )

    with pytest.raises(SystemExit):
        s3_vector_index._validate(ansible_module)
    assert "requires index_mode=ENHANCED" in ansible_module.fail_json.call_args.kwargs["msg"]


@patch(module_name + ".time.sleep")
@patch(module_name + ".get_vector_index")
def test_wait_for_text_search_status(m_get, m_sleep, ansible_module):
    building = _index(text_search=[{"metadataKey": "t", "status": "BUILDING"}])
    active = _index(text_search=[{"metadataKey": "t", "status": "ACTIVE"}])
    m_get.side_effect = [building, active]

    deadline = float("inf")
    assert s3_vector_index._wait_for_text_search_status(MagicMock(), ansible_module, BUCKET, NAME, deadline) == active
    m_sleep.assert_called_once()


@pytest.mark.parametrize(
    "index,message",
    [(None, "no longer exists"), (_index(text_search=[{"metadataKey": "t", "status": "BUILDING"}]), "Timed out")],
)
@patch(module_name + ".time.sleep")
@patch(module_name + ".get_vector_index")
def test_wait_for_text_search_status_fails(m_get, m_sleep, ansible_module, index, message):
    ansible_module.params["wait_timeout"] = 0
    m_get.return_value = index
    client = MagicMock()

    with pytest.raises(SystemExit):
        s3_vector_index._wait_for_text_search_status(client, ansible_module, BUCKET, NAME, 0)
    assert message in ansible_module.fail_json.call_args.kwargs["msg"]


@pytest.mark.parametrize("params", [{}, {"dimension": 3}])
def test_create_index_requires_properties(ansible_module, params):
    ansible_module.params.update(params)
    client = MagicMock()

    with pytest.raises(SystemExit):
        s3_vector_index._create_index(client, ansible_module, BUCKET, NAME)
    assert "dimension and distance_metric are required" in ansible_module.fail_json.call_args.kwargs["msg"]


@pytest.mark.parametrize(
    "keys,expected_extra",
    [(None, {}), (["k"], {"metadataConfiguration": {"nonFilterableMetadataKeys": ["k"]}})],
)
@patch(module_name + ".create_vector_index")
def test_create_index(m_create, ansible_module, keys, expected_extra):
    ansible_module.params.update(
        dimension=3, distance_metric="cosine", metadata_configuration={"non_filterable_metadata_keys": keys}
    )
    client = MagicMock()

    assert s3_vector_index._create_index(client, ansible_module, BUCKET, NAME) == f"S3 vector index {NAME} created."
    m_create.assert_called_once_with(
        client, BUCKET, NAME, dimension=3, distanceMetric="cosine", dataType="float32", **expected_extra
    )


@patch(module_name + ".create_vector_index")
def test_create_index_check_mode(m_create, ansible_module):
    ansible_module.check_mode = True
    ansible_module.params.update(dimension=3, distance_metric="cosine")

    assert s3_vector_index._create_index(MagicMock(), ansible_module, BUCKET, NAME).startswith(
        "Check mode: would have created"
    )
    m_create.assert_not_called()


@patch(module_name + ".create_vector_index")
def test_create_index_replacement_keeps_omitted_properties(m_create, ansible_module):
    ansible_module.params["dimension"] = 8
    client = MagicMock()

    s3_vector_index._create_index(client, ansible_module, BUCKET, NAME, INDEX)

    m_create.assert_called_once_with(
        client,
        BUCKET,
        NAME,
        dimension=8,
        distanceMetric="cosine",
        dataType="float32",
        metadataConfiguration={"nonFilterableMetadataKeys": ["a", "b"]},
    )


@patch(module_name + ".delete_vector_index")
def test_replace_index_requires_force(m_delete, ansible_module):
    ansible_module.params["dimension"] = 8
    client = MagicMock()

    with pytest.raises(SystemExit):
        s3_vector_index._replace_index(client, ansible_module, BUCKET, NAME, INDEX)
    assert "Set force=true" in ansible_module.fail_json.call_args.kwargs["msg"]
    m_delete.assert_not_called()


@pytest.mark.parametrize(
    "check_mode,prefix", [(True, "Check mode: would have replaced"), (False, f"S3 vector index {NAME} deleted")]
)
@patch(module_name + ".delete_vector_index")
def test_replace_index_force(m_delete, ansible_module, check_mode, prefix):
    ansible_module.check_mode = check_mode
    ansible_module.params.update(dimension=8, force=True)

    changed, msg = s3_vector_index._replace_index(MagicMock(), ansible_module, BUCKET, NAME, INDEX)

    assert changed is True
    assert msg.startswith(prefix)
    assert "dimension" in msg
    assert m_delete.called is not check_mode


def test_replace_index_unchanged(ansible_module):
    assert s3_vector_index._replace_index(MagicMock(), ansible_module, BUCKET, NAME, INDEX) == (False, "")


@pytest.mark.parametrize(
    "mode,check_mode,expected_changed,expected_call",
    [
        (None, False, False, False),
        ("CLASSIC", False, False, False),
        ("ENHANCED", True, True, False),
        ("ENHANCED", False, True, True),
    ],
)
@patch(module_name + ".update_vector_index_mode")
def test_ensure_index_mode(m_update, ansible_module, mode, check_mode, expected_changed, expected_call):
    ansible_module.check_mode = check_mode
    ansible_module.params["index_mode"] = mode

    changed, _msg = s3_vector_index._ensure_index_mode(MagicMock(), ansible_module, BUCKET, NAME, INDEX)

    assert changed is expected_changed
    assert m_update.called is expected_call


@patch(module_name + ".update_vector_index_metadata_configuration")
def test_ensure_text_search_omitted_or_unchanged(m_update, ansible_module):
    assert s3_vector_index._ensure_text_search(MagicMock(), ansible_module, BUCKET, NAME, _index()) == (False, "")
    ansible_module.params["metadata_configuration"] = {"text_search_configurations": []}
    assert s3_vector_index._ensure_text_search(MagicMock(), ansible_module, BUCKET, NAME, _index()) == (False, "")
    m_update.assert_not_called()


def test_ensure_text_search_requires_enhanced(ansible_module):
    ansible_module.params["metadata_configuration"] = {"text_search_configurations": [{"metadata_key": "t"}]}
    client = MagicMock()
    index = _index(mode="CLASSIC")

    with pytest.raises(SystemExit):
        s3_vector_index._ensure_text_search(client, ansible_module, BUCKET, NAME, index)
    assert "requires an ENHANCED index" in ansible_module.fail_json.call_args.kwargs["msg"]


@patch(module_name + ".update_vector_index_metadata_configuration")
def test_ensure_text_search_check_mode(m_update, ansible_module):
    ansible_module.check_mode = True
    ansible_module.params.update(
        index_mode="ENHANCED", metadata_configuration={"text_search_configurations": [{"metadata_key": "t"}]}
    )

    changed, msg = s3_vector_index._ensure_text_search(
        MagicMock(), ansible_module, BUCKET, NAME, _index(mode="CLASSIC")
    )

    assert changed is True
    assert msg.startswith("Check mode: would have updated")
    m_update.assert_not_called()


@patch(module_name + "._wait_for_text_search_status")
@patch(module_name + ".update_vector_index_metadata_configuration")
def test_ensure_text_search_deletes_then_adds(m_update, m_wait, ansible_module):
    ansible_module.params["metadata_configuration"] = {
        "text_search_configurations": [{"metadata_key": "t", "language": "fr"}]
    }
    index = _index(text_search=[{"metadataKey": "t", "language": "en", "status": "ACTIVE"}])
    client = MagicMock()

    assert s3_vector_index._ensure_text_search(client, ansible_module, BUCKET, NAME, index)[0] is True

    assert [c.kwargs for c in m_update.call_args_list] == [
        {"delete": {"textSearchConfigurations": [{"metadataKey": "t"}]}},
        {"add": {"textSearchConfigurations": [{"metadataKey": "t", "language": "fr"}]}},
    ]
    assert m_wait.call_count == 2
    # Both waits share one deadline, so wait_timeout bounds the whole update.
    assert m_wait.call_args_list[0].args[-1] == m_wait.call_args_list[1].args[-1]


@pytest.mark.parametrize(
    "mode,expected", [("ENHANCED", ["mode", "text"]), ("CLASSIC", ["text", "mode"]), (None, ["mode", "text"])]
)
@patch(module_name + "._ensure_text_search")
@patch(module_name + "._ensure_index_mode")
def test_ensure_mutable_order(m_mode, m_text, ansible_module, mode, expected):
    ansible_module.params["index_mode"] = mode
    calls = []
    m_mode.side_effect = lambda *a: calls.append("mode") or (True, "mode")
    m_text.side_effect = lambda *a: calls.append("text") or (False, "")

    assert s3_vector_index._ensure_mutable(MagicMock(), ansible_module, BUCKET, NAME, INDEX) == ["mode"]
    assert calls == expected


@patch(module_name + "._create_index")
def test_ensure_present_create_check_mode(m_create, ansible_module):
    ansible_module.check_mode = True
    m_create.return_value = "Check mode: would have created"

    assert s3_vector_index._ensure_present(MagicMock(), ansible_module, BUCKET, NAME, None) == {
        "changed": True,
        "msg": "Check mode: would have created",
        "index": {},
    }


@patch(module_name + "._ensure_mutable")
@patch(module_name + ".get_vector_index")
@patch(module_name + "._create_index")
def test_ensure_present_create(m_create, m_get, m_mutable, ansible_module):
    m_create.return_value = "created."
    m_get.return_value = INDEX
    m_mutable.return_value = ["mode changed."]

    result = s3_vector_index._ensure_present(MagicMock(), ansible_module, BUCKET, NAME, None)

    assert result["changed"] is True
    assert result["msg"] == "created. mode changed."
    assert result["index"]["index_arn"] == INDEX["indexArn"]


@patch(module_name + ".get_vector_index")
@patch(module_name + "._create_index")
@patch(module_name + ".delete_vector_index")
def test_ensure_present_force_replace(m_delete, m_create, m_get, ansible_module):
    ansible_module.params.update(dimension=8, force=True)
    m_create.return_value = "created."
    m_get.return_value = dict(INDEX, dimension=8)
    client = MagicMock()

    result = s3_vector_index._ensure_present(client, ansible_module, BUCKET, NAME, INDEX)

    m_delete.assert_called_once_with(client, BUCKET, NAME)
    m_create.assert_called_once_with(client, ansible_module, BUCKET, NAME, INDEX)
    assert result["changed"] is True
    assert result["index"]["dimension"] == 8


@patch(module_name + "._wait_for_text_search_status")
@patch(module_name + ".update_vector_index_metadata_configuration")
@patch(module_name + ".update_vector_index_mode")
@patch(module_name + ".get_vector_index")
@patch(module_name + ".create_vector_index")
@patch(module_name + ".delete_vector_index")
def test_ensure_present_force_replace_keeps_mode_and_text_search(
    m_delete, m_create, m_get, m_mode, m_text, m_wait, ansible_module
):
    ansible_module.params.update(dimension=8, force=True)
    existing = _index(text_search=[{"metadataKey": "t", "language": "en", "status": "ACTIVE"}])
    m_get.return_value = dict(INDEX, dimension=8)
    client = MagicMock()

    s3_vector_index._ensure_present(client, ansible_module, BUCKET, NAME, existing)

    m_mode.assert_called_once_with(client, BUCKET, NAME, "ENHANCED")
    m_text.assert_called_once_with(
        client, BUCKET, NAME, add={"textSearchConfigurations": [{"metadataKey": "t", "language": "en"}]}
    )


@pytest.mark.parametrize("mode,expected", [("ENHANCED", "ENHANCED"), ("CLASSIC", None)])
def test_inherit_mutable_does_not_restore_classic(ansible_module, mode, expected):
    s3_vector_index._inherit_mutable(ansible_module, _index(mode=mode))

    assert ansible_module.params["index_mode"] == expected
    assert ansible_module.params["metadata_configuration"] == {"text_search_configurations": []}


def test_inherit_mutable_skips_text_search_for_requested_classic(ansible_module):
    ansible_module.params["index_mode"] = "CLASSIC"
    replaced = _index(text_search=[{"metadataKey": "t", "language": "en", "status": "ACTIVE"}])

    s3_vector_index._inherit_mutable(ansible_module, replaced)

    assert ansible_module.params["metadata_configuration"] is None


@patch(module_name + ".get_vector_index")
@patch(module_name + "._create_index")
def test_ensure_present_index_missing_after_create(m_create, m_get, ansible_module):
    m_create.return_value = "created."
    m_get.return_value = None
    client = MagicMock()

    with pytest.raises(SystemExit):
        s3_vector_index._ensure_present(client, ansible_module, BUCKET, NAME, None)
    assert "not found after creation" in ansible_module.fail_json.call_args.kwargs["msg"]


@patch(module_name + ".delete_vector_index")
def test_ensure_present_force_replace_check_mode(m_delete, ansible_module):
    ansible_module.check_mode = True
    ansible_module.params.update(dimension=8, force=True)

    result = s3_vector_index._ensure_present(MagicMock(), ansible_module, BUCKET, NAME, INDEX)

    assert result["changed"] is True
    assert result["index"]["dimension"] == 3
    m_delete.assert_not_called()


@pytest.mark.parametrize("check_mode", [True, False])
@patch(module_name + ".get_vector_index")
def test_ensure_present_unchanged(m_get, ansible_module, check_mode):
    ansible_module.check_mode = check_mode
    m_get.return_value = INDEX

    result = s3_vector_index._ensure_present(MagicMock(), ansible_module, BUCKET, NAME, INDEX)

    assert result["changed"] is False
    assert result["msg"] == f"S3 vector index {NAME} already up to date."
    assert result["index"]["index_name"] == NAME
    assert m_get.called is not check_mode


@pytest.mark.parametrize(
    "existing,check_mode,deleted,expected",
    [
        (None, False, True, (False, f"S3 vector index {NAME} does not exist.")),
        (INDEX, True, True, (True, f"Check mode: would have deleted S3 vector index {NAME}.")),
        (INDEX, False, True, (True, f"S3 vector index {NAME} deleted.")),
        (INDEX, False, False, (False, f"S3 vector index {NAME} does not exist.")),
    ],
)
@patch(module_name + ".delete_vector_index")
def test_ensure_absent(m_delete, ansible_module, existing, check_mode, deleted, expected):
    ansible_module.check_mode = check_mode
    m_delete.return_value = deleted

    result = s3_vector_index._ensure_absent(MagicMock(), ansible_module, BUCKET, NAME, existing)

    assert (result["changed"], result["msg"], result["index"]) == expected + ({},)


@pytest.mark.parametrize("state,helper", [("present", "_ensure_present"), ("absent", "_ensure_absent")])
@patch(module_name + ".get_vector_index")
@patch(module_name + ".AnsibleAWSModule")
def test_main(m_module_cls, m_get, ansible_module, state, helper):
    ansible_module.params["state"] = state
    m_module_cls.return_value = ansible_module
    m_get.return_value = INDEX

    with patch(module_name + "." + helper) as m_helper:
        m_helper.return_value = {"changed": False, "msg": "ok", "index": {}}
        s3_vector_index.main()

    ansible_module.require_botocore_at_least.assert_called_once_with("1.44.4", reason="to manage S3 vector indexes")
    m_helper.assert_called_once_with(ansible_module.client.return_value, ansible_module, BUCKET, NAME, INDEX)
    ansible_module.exit_json.assert_called_once_with(changed=False, msg="ok", index={})


@patch(module_name + ".get_vector_index")
@patch(module_name + ".AnsibleAWSModule")
def test_main_validates_before_api_calls(m_module_cls, m_get, ansible_module):
    ansible_module.params.update(
        index_mode="CLASSIC", metadata_configuration={"text_search_configurations": [{"metadata_key": "t"}]}
    )
    m_module_cls.return_value = ansible_module

    with pytest.raises(SystemExit):
        s3_vector_index.main()
    m_get.assert_not_called()
    ansible_module.client.assert_not_called()


@patch(module_name + ".get_vector_index")
@patch(module_name + ".AnsibleAWSModule")
def test_main_aws_error(m_module_cls, m_get, ansible_module):
    m_module_cls.return_value = ansible_module
    error = AnsibleS3VectorsError(message="boom")
    m_get.side_effect = error
    ansible_module.fail_json_aws_error.side_effect = SystemExit(1)

    with pytest.raises(SystemExit):
        s3_vector_index.main()
    ansible_module.fail_json_aws_error.assert_called_once_with(error)
