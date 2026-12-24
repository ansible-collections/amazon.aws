# Copyright: Contributors to the Ansible project
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

import importlib
import json
from unittest.mock import MagicMock

import pytest
from botocore.exceptions import ClientError

from ansible.module_utils import basic

lambda_module = importlib.import_module("ansible_collections.amazon.aws.plugins.modules.lambda")

ROLE = "arn:aws:iam::123456789012:role/lambda"
PROVIDER = "arn:aws:lambda:us-east-1:123456789012:capacity-provider:provider"


@pytest.fixture(name="lambda_run")
def fixture_lambda_run(monkeypatch, tmp_path):
    module = MagicMock()
    module.check_mode = False
    module.params = {
        "name": "function",
        "state": "present",
        "role": ROLE,
        "runtime": "python3.13",
        "handler": "index.handler",
        "description": "",
        "timeout": 3,
        "memory_size": 128,
        "purge_tags": True,
    }
    client = module.client.return_value
    client.publish_version.return_value = {"Version": "$LATEST.PUBLISHED"}
    module.exit_json.side_effect = SystemExit
    module.fail_json.side_effect = AssertionError
    module.fail_json_aws.side_effect = AssertionError
    monkeypatch.setattr(lambda_module, "AnsibleAWSModule", MagicMock(return_value=module))
    monkeypatch.setattr(lambda_module, "wait_for_lambda", MagicMock())
    get_function = MagicMock()
    monkeypatch.setattr(lambda_module, "get_current_function", get_function)
    zip_file = tmp_path / "function.zip"
    zip_file.write_bytes(b"lambda code")
    current = {
        "Configuration": {
            "FunctionName": "function",
            "FunctionArn": "arn:aws:lambda:us-east-1:123456789012:function:function",
            "Role": ROLE,
            "Runtime": "python3.13",
            "Handler": "index.handler",
            "Description": "",
            "Timeout": 3,
            "MemorySize": 128,
            "PackageType": "Zip",
            "CodeSha256": lambda_module.sha256sum(zip_file),
        }
    }

    def run():
        with pytest.raises(SystemExit):
            lambda_module.main()
        return module.exit_json.call_args.kwargs

    return module, client, get_function, current, str(zip_file), run


@pytest.mark.parametrize("source", ["zip", "s3", "image"])
@pytest.mark.parametrize("check_mode", [False, True])
def test_create_legacy_function(lambda_run, source, check_mode):
    module, client, get_function, current, zip_file, run = lambda_run
    module.check_mode = check_mode
    if source == "zip":
        module.params["zip_file"] = zip_file
        code = {"ZipFile": b"lambda code"}
    elif source == "s3":
        module.params.update(s3_bucket="bucket", s3_key="key", s3_object_version="version")
        code = {"S3Bucket": "bucket", "S3Key": "key", "S3ObjectVersion": "version"}
    else:
        module.params.update(image_uri="example/image:latest", runtime=None, handler=None)
        code = {"ImageUri": "example/image:latest"}
    get_function.side_effect = [None, current]
    client.create_function.return_value = {"Version": "1"}

    result = run()

    assert result["changed"] is True
    if check_mode:
        client.create_function.assert_not_called()
        return
    kwargs = client.create_function.call_args.kwargs
    assert kwargs["Code"] == code
    assert kwargs["Publish"] is True
    assert "CapacityProviderConfig" not in kwargs
    assert "TenancyConfig" not in kwargs
    assert ("PackageType" in kwargs) == (source == "image")
    get_function.assert_any_call(client, "function", qualifier="1")


def test_legacy_create_resolves_role_name(lambda_run, monkeypatch):
    module, client, get_function, current, zip_file, run = lambda_run
    module.params.update(zip_file=zip_file, role="lambda-role")
    get_function.side_effect = [None, current]
    client.create_function.return_value = {"Version": "1"}
    get_account_info = MagicMock(return_value=("123456789012", "aws-us-gov"))
    monkeypatch.setattr(lambda_module, "get_aws_account_info", get_account_info)

    run()

    get_account_info.assert_called_once_with(module)
    assert client.create_function.call_args.kwargs["Role"] == "arn:aws-us-gov:iam::123456789012:role/lambda-role"


@pytest.mark.parametrize("check_mode", [False, True])
def test_legacy_update_and_idempotency(lambda_run, check_mode):
    module, client, get_function, current, zip_file, run = lambda_run
    module.check_mode = check_mode
    module.params.update(zip_file=zip_file, timeout=10, environment_variables={"KEY": "value"})
    get_function.return_value = current
    client.update_function_configuration.return_value = {"Version": "$LATEST"}

    result = run()

    assert result["changed"] is True
    assert result["func_kwargs"] == {
        "FunctionName": "function",
        "Timeout": 10,
        "Environment": {"Variables": {"KEY": "value"}},
    }
    if check_mode:
        client.update_function_configuration.assert_not_called()
    else:
        client.update_function_configuration.assert_called_once_with(aws_retry=True, **result["func_kwargs"])
    client.update_function_code.assert_not_called()

    module.params.update(timeout=3, environment_variables=None)
    client.reset_mock()
    result = run()
    assert result["changed"] is False
    client.update_function_configuration.assert_not_called()
    client.update_function_code.assert_not_called()


def test_legacy_default_memory_is_preserved(lambda_run):
    module, client, get_function, current, zip_file, run = lambda_run
    module.params.update(zip_file=zip_file, memory_size=None)
    get_function.side_effect = [None, current]
    client.create_function.return_value = {"Version": "1"}

    result = run()

    assert result["changed"] is True
    assert client.create_function.call_args.kwargs["MemorySize"] == 128
    client.publish_version.assert_not_called()


@pytest.mark.parametrize("check_mode", [False, True])
def test_legacy_code_architecture_and_tags(lambda_run, check_mode):
    module, client, get_function, current, zip_file, run = lambda_run
    module.check_mode = check_mode
    module.params.update(zip_file=zip_file, architecture="arm64", tags={"Name": "new"})
    current["Configuration"]["Architectures"] = ["x86_64"]
    get_function.return_value = current
    client.list_tags.return_value = {"Tags": {"Name": "old"}}
    client.update_function_code.return_value = {"Version": "2"}

    result = run()

    assert result["changed"] is True
    assert result["code_kwargs"] == {"Architectures": ["arm64"], "FunctionName": "function", "Publish": True}
    if check_mode:
        client.update_function_code.assert_not_called()
        client.tag_resource.assert_not_called()
    else:
        client.update_function_code.assert_called_once_with(
            aws_retry=True, FunctionName="function", Publish=True, Architectures=["arm64"], ZipFile=b"lambda code"
        )
        client.tag_resource.assert_called_once()


def test_legacy_tag_purge(lambda_run):
    module, client, get_function, current, _, run = lambda_run
    module.params["tags"] = {}
    get_function.return_value = current
    client.list_tags.return_value = {"Tags": {"Name": "old"}}

    result = run()

    assert result["changed"] is True
    client.untag_resource.assert_called_once_with(
        Resource=current["Configuration"]["FunctionArn"], TagKeys=["Name"], aws_retry=True
    )
    client.tag_resource.assert_not_called()


def test_legacy_configuration_options(lambda_run):
    module, client, get_function, current, zip_file, run = lambda_run
    module.params.update(
        zip_file=zip_file,
        description="description",
        vpc_subnet_ids=["subnet-1"],
        vpc_security_group_ids=["sg-1"],
        dead_letter_arn="arn:aws:sqs:us-east-1:123456789012:queue",
        tracing_mode="Active",
        kms_key_arn="arn:aws:kms:us-east-1:123456789012:key/key",
        layers=[{"layer_version_arn": "arn:aws:lambda:us-east-1:123456789012:layer:layer:1"}],
    )
    get_function.return_value = current
    client.update_function_configuration.return_value = {"Version": "$LATEST"}

    result = run()

    assert result["changed"] is True
    assert result["func_kwargs"] == {
        "FunctionName": "function",
        "Description": "description",
        "VpcConfig": {"SubnetIds": ["subnet-1"], "SecurityGroupIds": ["sg-1"]},
        "DeadLetterConfig": {"TargetArn": "arn:aws:sqs:us-east-1:123456789012:queue"},
        "TracingConfig": {"Mode": "Active"},
        "KMSKeyArn": "arn:aws:kms:us-east-1:123456789012:key/key",
        "Layers": ["arn:aws:lambda:us-east-1:123456789012:layer:layer:1"],
    }


def test_legacy_layer_name_and_version_lookup(lambda_run, monkeypatch):
    module, client, get_function, current, zip_file, run = lambda_run
    layer_arn = "arn:aws:lambda:us-east-1:123456789012:layer:layer:3"
    module.params.update(zip_file=zip_file, layers=[{"layer_name": "layer", "version": 3}])
    get_function.return_value = current
    client.update_function_configuration.return_value = {"Version": "$LATEST"}
    get_layer_version = MagicMock(return_value=layer_arn)
    monkeypatch.setattr(lambda_module, "get_layer_version_arn", get_layer_version)

    result = run()

    get_layer_version.assert_called_once_with(module, client, "layer", 3)
    assert result["func_kwargs"]["Layers"] == [layer_arn]


def test_legacy_detaches_vpc(lambda_run):
    module, client, get_function, current, zip_file, run = lambda_run
    module.params["zip_file"] = zip_file
    current["Configuration"]["VpcConfig"] = {
        "VpcId": "vpc-1",
        "SubnetIds": ["subnet-1"],
        "SecurityGroupIds": ["sg-1"],
    }
    get_function.return_value = current
    client.update_function_configuration.return_value = {"Version": "$LATEST"}

    result = run()

    assert result["func_kwargs"] == {"FunctionName": "function", "VpcConfig": {"SubnetIds": [], "SecurityGroupIds": []}}


@pytest.mark.parametrize("source", ["s3", "image"])
def test_legacy_remote_code_update(lambda_run, source):
    module, client, get_function, current, _, run = lambda_run
    if source == "s3":
        module.params.update(s3_bucket="bucket", s3_key="key")
        code = {"S3Bucket": "bucket", "S3Key": "key"}
    else:
        module.params.update(image_uri="example/image:latest", runtime=None, handler=None)
        current["Configuration"]["PackageType"] = "Image"
        code = {"ImageUri": "example/image:latest"}
    get_function.return_value = current
    client.update_function_code.return_value = {"Version": "2"}

    result = run()

    assert result["changed"] is True
    client.update_function_code.assert_called_once_with(aws_retry=True, FunctionName="function", Publish=True, **code)


@pytest.mark.parametrize("check_mode", [False, True])
def test_create_managed_function(lambda_run, check_mode):
    module, client, get_function, current, zip_file, run = lambda_run
    module.check_mode = check_mode
    module.params.update(
        zip_file=zip_file,
        memory_size=4096,
        capacity_provider_config={
            "capacity_provider_arn": PROVIDER,
            "per_execution_environment_max_concurrency": 10,
            "execution_environment_memory_gib_per_v_cpu": 4.0,
        },
    )
    get_function.side_effect = [None, current]
    client.create_function.return_value = {"Version": "1"}

    result = run()

    assert result["changed"] is True
    module.require_botocore_at_least.assert_called_once_with("1.41.6", reason="to configure Lambda Managed Instances")
    if check_mode:
        client.create_function.assert_not_called()
        client.publish_version.assert_not_called()
    else:
        assert client.create_function.call_args.kwargs["Publish"] is False
        assert client.create_function.call_args.kwargs["CapacityProviderConfig"] == {
            "LambdaManagedInstancesCapacityProviderConfig": {
                "CapacityProviderArn": PROVIDER,
                "PerExecutionEnvironmentMaxConcurrency": 10,
                "ExecutionEnvironmentMemoryGiBPerVCpu": 4.0,
            }
        }
        client.publish_version.assert_called_once_with(FunctionName="function", PublishTo="LATEST_PUBLISHED")


@pytest.mark.parametrize("check_mode", [False, True])
@pytest.mark.parametrize("matches", [False, True])
def test_update_managed_function(lambda_run, check_mode, matches):
    module, client, get_function, current, zip_file, run = lambda_run
    module.check_mode = check_mode
    module.params.update(
        zip_file=zip_file,
        memory_size=4096,
        capacity_provider_config={
            "capacity_provider_arn": PROVIDER,
            "per_execution_environment_max_concurrency": 10,
        },
    )
    current["Configuration"]["MemorySize"] = 4096
    current["Configuration"]["CapacityProviderConfig"] = {
        "LambdaManagedInstancesCapacityProviderConfig": {
            "CapacityProviderArn": PROVIDER,
            "PerExecutionEnvironmentMaxConcurrency": 10 if matches else 5,
            "ExecutionEnvironmentMemoryGiBPerVCpu": 4.0,
        }
    }
    get_function.return_value = current
    client.update_function_configuration.return_value = {"Version": "$LATEST"}

    result = run()

    assert result["changed"] is not matches
    if matches or check_mode:
        client.update_function_configuration.assert_not_called()
        client.publish_version.assert_not_called()
    else:
        client.update_function_configuration.assert_called_once_with(
            FunctionName="function",
            aws_retry=True,
            CapacityProviderConfig={
                "LambdaManagedInstancesCapacityProviderConfig": {
                    "CapacityProviderArn": PROVIDER,
                    "PerExecutionEnvironmentMaxConcurrency": 10,
                    "ExecutionEnvironmentMemoryGiBPerVCpu": 4.0,
                }
            },
        )
        client.publish_version.assert_called_once_with(FunctionName="function", PublishTo="LATEST_PUBLISHED")


def test_omitted_capacity_provider_is_not_updated(lambda_run):
    module, client, get_function, current, zip_file, run = lambda_run
    module.params.update(zip_file=zip_file, memory_size=2048)
    current["Configuration"]["MemorySize"] = 2048
    current["Configuration"]["CapacityProviderConfig"] = {
        "LambdaManagedInstancesCapacityProviderConfig": {"CapacityProviderArn": PROVIDER}
    }
    get_function.return_value = current

    result = run()

    assert result["changed"] is False
    module.require_botocore_at_least.assert_not_called()
    client.update_function_configuration.assert_not_called()
    client.publish_version.assert_not_called()


def test_legacy_update_of_managed_function_without_opt_in(lambda_run):
    module, client, get_function, current, zip_file, run = lambda_run
    module.params.update(zip_file=zip_file, memory_size=2048)
    current["Configuration"].update(
        MemorySize=2048,
        CodeSha256="different",
        CapacityProviderConfig={"LambdaManagedInstancesCapacityProviderConfig": {"CapacityProviderArn": PROVIDER}},
    )
    get_function.return_value = current
    client.update_function_code.return_value = {"Version": "2"}

    result = run()

    assert result["changed"] is True
    client.update_function_code.assert_called_once_with(
        FunctionName="function", ZipFile=b"lambda code", Publish=True, aws_retry=True
    )
    client.publish_version.assert_not_called()
    get_function.assert_any_call(client, "function", qualifier="2")


@pytest.mark.parametrize("check_mode", [False, True])
@pytest.mark.parametrize("published", ["missing", "outdated"])
def test_managed_unpublished_changes_are_recovered(lambda_run, check_mode, published):
    module, client, get_function, current, zip_file, run = lambda_run
    module.check_mode = check_mode
    module.params.update(
        zip_file=zip_file, memory_size=2048, capacity_provider_config={"capacity_provider_arn": PROVIDER}
    )
    current["Configuration"]["MemorySize"] = 2048
    current["Configuration"]["CapacityProviderConfig"] = {
        "LambdaManagedInstancesCapacityProviderConfig": {"CapacityProviderArn": PROVIDER}
    }
    if published == "missing":
        published_function = None
    else:
        published_function = {"Configuration": {**current["Configuration"], "Timeout": 10}}
    get_function.side_effect = [current, published_function, current]

    result = run()

    assert result["changed"] is True
    client.update_function_configuration.assert_not_called()
    client.update_function_code.assert_not_called()
    if check_mode:
        client.publish_version.assert_not_called()
    else:
        client.publish_version.assert_called_once_with(FunctionName="function", PublishTo="LATEST_PUBLISHED")


@pytest.mark.parametrize("check_mode", [False, True])
def test_managed_code_update_publishes_once(lambda_run, check_mode):
    module, client, get_function, current, zip_file, run = lambda_run
    module.check_mode = check_mode
    module.params.update(
        zip_file=zip_file, memory_size=2048, timeout=10, capacity_provider_config={"capacity_provider_arn": PROVIDER}
    )
    current["Configuration"].update(
        MemorySize=2048,
        CodeSha256="different",
        CapacityProviderConfig={"LambdaManagedInstancesCapacityProviderConfig": {"CapacityProviderArn": PROVIDER}},
    )
    get_function.return_value = current
    client.update_function_configuration.return_value = {"Version": "$LATEST"}
    client.update_function_code.return_value = {"Version": "$LATEST"}

    result = run()

    assert result["changed"] is True
    if check_mode:
        client.update_function_code.assert_not_called()
        client.publish_version.assert_not_called()
    else:
        client.update_function_code.assert_called_once_with(
            FunctionName="function", ZipFile=b"lambda code", Publish=False, aws_retry=True
        )
        client.publish_version.assert_called_once_with(FunctionName="function", PublishTo="LATEST_PUBLISHED")


@pytest.mark.parametrize("existing", [False, True])
def test_managed_memory_default(lambda_run, existing):
    module, client, get_function, current, zip_file, run = lambda_run
    module.params.update(
        zip_file=zip_file, memory_size=None, capacity_provider_config={"capacity_provider_arn": PROVIDER}
    )
    if existing:
        current["Configuration"]["MemorySize"] = 4096
        current["Configuration"]["CapacityProviderConfig"] = {
            "LambdaManagedInstancesCapacityProviderConfig": {"CapacityProviderArn": PROVIDER}
        }
        get_function.return_value = current
    else:
        get_function.side_effect = [None, current]
        client.create_function.return_value = {"Version": "$LATEST"}

    result = run()

    if existing:
        assert result["changed"] is False
        client.update_function_configuration.assert_not_called()
    else:
        assert client.create_function.call_args.kwargs["MemorySize"] == 2048


@pytest.mark.parametrize("existing", [False, True])
def test_managed_memory_default_respects_ratio(lambda_run, existing):
    module, client, get_function, current, zip_file, run = lambda_run
    module.params.update(
        zip_file=zip_file,
        memory_size=None,
        capacity_provider_config={
            "capacity_provider_arn": PROVIDER,
            "execution_environment_memory_gib_per_v_cpu": 4.0,
        },
    )
    if existing:
        current["Configuration"].update(
            MemorySize=2048,
            CapacityProviderConfig={
                "LambdaManagedInstancesCapacityProviderConfig": {
                    "CapacityProviderArn": PROVIDER,
                    "ExecutionEnvironmentMemoryGiBPerVCpu": 2.0,
                }
            },
        )
        get_function.return_value = current
        client.update_function_configuration.return_value = {"Version": "$LATEST"}
    else:
        get_function.side_effect = [None, current]
        client.create_function.return_value = {"Version": "$LATEST"}

    run()

    operation = client.update_function_configuration if existing else client.create_function
    assert operation.call_args.kwargs["MemorySize"] == 4096


@pytest.mark.parametrize(
    "config,memory_size,error",
    [
        ({"per_execution_environment_max_concurrency": 0}, 2048, "per_execution_environment_max_concurrency"),
        ({"per_execution_environment_max_concurrency": 1601}, 2048, "per_execution_environment_max_concurrency"),
        ({"execution_environment_memory_gib_per_v_cpu": 1.0}, 2048, "execution_environment_memory_gib_per_v_cpu"),
        ({"execution_environment_memory_gib_per_v_cpu": 8.1}, 2048, "execution_environment_memory_gib_per_v_cpu"),
        ({"execution_environment_memory_gib_per_v_cpu": 4.0}, 2048, "memory_size"),
    ],
)
def test_invalid_managed_configuration(lambda_run, config, memory_size, error):
    module, client, get_function, current, zip_file, run = lambda_run
    config["capacity_provider_arn"] = PROVIDER
    module.params.update(zip_file=zip_file, memory_size=memory_size, capacity_provider_config=config)
    get_function.return_value = None

    with pytest.raises(AssertionError):
        run()

    assert error in module.fail_json.call_args.kwargs["msg"]
    client.create_function.assert_not_called()
    client.update_function_configuration.assert_not_called()


def test_migrate_standard_function_to_managed_instances(lambda_run):
    module, client, get_function, current, zip_file, run = lambda_run
    module.params.update(
        zip_file=zip_file, memory_size=None, capacity_provider_config={"capacity_provider_arn": PROVIDER}
    )
    get_function.return_value = current
    client.update_function_configuration.return_value = {"Version": "$LATEST"}

    result = run()

    assert result["changed"] is True
    client.update_function_configuration.assert_called_once_with(
        FunctionName="function",
        MemorySize=2048,
        CapacityProviderConfig={"LambdaManagedInstancesCapacityProviderConfig": {"CapacityProviderArn": PROVIDER}},
        aws_retry=True,
    )
    client.publish_version.assert_called_once_with(FunctionName="function", PublishTo="LATEST_PUBLISHED")


def test_managed_publish_failure_is_reported(lambda_run):
    module, client, get_function, current, zip_file, run = lambda_run
    module.params.update(
        zip_file=zip_file, memory_size=2048, timeout=10, capacity_provider_config={"capacity_provider_arn": PROVIDER}
    )
    current["Configuration"].update(
        MemorySize=2048,
        CapacityProviderConfig={"LambdaManagedInstancesCapacityProviderConfig": {"CapacityProviderArn": PROVIDER}},
    )
    get_function.return_value = current
    client.update_function_configuration.return_value = {"Version": "$LATEST"}
    error = ClientError({"Error": {"Code": "ServiceException", "Message": "failure"}}, "PublishVersion")
    client.publish_version.side_effect = error

    with pytest.raises(AssertionError):
        run()

    module.fail_json_aws.assert_called_once_with(error, msg="Trying to publish Lambda Managed Instances function")


def test_managed_published_read_failure_is_reported(lambda_run):
    module, client, get_function, current, zip_file, run = lambda_run
    module.params.update(
        zip_file=zip_file, memory_size=2048, capacity_provider_config={"capacity_provider_arn": PROVIDER}
    )
    current["Configuration"].update(
        MemorySize=2048,
        CapacityProviderConfig={"LambdaManagedInstancesCapacityProviderConfig": {"CapacityProviderArn": PROVIDER}},
    )
    error = ClientError({"Error": {"Code": "ServiceException", "Message": "failure"}}, "GetFunction")
    get_function.side_effect = [current, error]

    with pytest.raises(AssertionError):
        run()

    module.fail_json_aws.assert_called_once_with(error, msg="Trying to get published Lambda Managed Instances function")
    client.publish_version.assert_not_called()


@pytest.mark.parametrize("valid", [False, True])
def test_managed_argument_spec(monkeypatch, tmp_path, valid):
    zip_file = tmp_path / "function.zip"
    zip_file.write_bytes(b"lambda code")
    config = {"capacity_provider_arn": PROVIDER} if valid else {}
    params = {
        "name": "function",
        "role": ROLE,
        "runtime": "python3.13",
        "handler": "index.handler",
        "zip_file": str(zip_file),
        "capacity_provider_config": config,
        "_ansible_check_mode": True,
    }
    monkeypatch.setattr(basic, "_ANSIBLE_ARGS", json.dumps({"ANSIBLE_MODULE_ARGS": params}).encode())
    monkeypatch.setattr(basic, "_ANSIBLE_PROFILE", "legacy", raising=False)
    monkeypatch.setattr(lambda_module.AnsibleAWSModule, "require_botocore_at_least", MagicMock())
    client = MagicMock()
    monkeypatch.setattr(lambda_module.AnsibleAWSModule, "client", MagicMock(return_value=client))
    monkeypatch.setattr(lambda_module, "get_current_function", MagicMock(return_value=None))

    with pytest.raises(SystemExit) as exc:
        lambda_module.main()

    assert exc.value.code == (0 if valid else 1)


@pytest.mark.parametrize("exists", [False, True])
@pytest.mark.parametrize("check_mode", [False, True])
def test_legacy_delete(lambda_run, exists, check_mode):
    module, client, get_function, current, _, run = lambda_run
    module.params["state"] = "absent"
    module.check_mode = check_mode
    get_function.return_value = current if exists else None

    result = run()

    assert result["changed"] is exists
    if exists and not check_mode:
        client.delete_function.assert_called_once_with(FunctionName="function", aws_retry=True)
    else:
        client.delete_function.assert_not_called()
