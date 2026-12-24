# -*- coding: utf-8 -*-

# Copyright: Contributors to the Ansible project
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

import datetime

import pytest

try:
    import botocore.session
    from botocore.stub import Stubber
except ImportError:
    pass


def _cluster(identifier, status="ACTIVE", name=None, encryption_status="ENABLED"):
    cluster = {
        "identifier": identifier,
        "arn": f"arn:aws:dsql:us-east-1:123456789012:cluster/{identifier}",
        "status": status,
        "creationTime": datetime.datetime(2026, 1, 1),
        "deletionProtectionEnabled": True,
        "encryptionDetails": {"encryptionType": "AWS_OWNED_KMS_KEY", "encryptionStatus": encryption_status},
        "tags": {},
    }
    if name is not None:
        cluster["tags"]["Name"] = name
    return cluster


@pytest.fixture(name="make_cluster")
def fixture_make_cluster():
    """Build a GetCluster response that passes botocore's response validation."""
    return _cluster


@pytest.fixture(name="stubbed_client")
def fixture_stubbed_client():
    """A real dsql client with botocore's Stubber active; every queued response must be used."""
    client = botocore.session.get_session().create_client(
        "dsql", region_name="us-east-1", aws_access_key_id="a", aws_secret_access_key="b"
    )
    with Stubber(client) as stubber:
        yield client, stubber
        stubber.assert_no_pending_responses()
