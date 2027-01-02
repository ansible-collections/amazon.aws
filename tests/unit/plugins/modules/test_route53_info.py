# This file is part of Ansible
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

from unittest.mock import MagicMock

import pytest

from ansible_collections.amazon.aws.plugins.modules import route53_info

WWW_A_1 = {"Name": "www.example.com.", "Type": "A", "SetIdentifier": "one", "TTL": 60}
WWW_A_2 = {"Name": "www.example.com.", "Type": "A", "SetIdentifier": "two", "TTL": 60}
WWW_TXT = {"Name": "www.example.com.", "Type": "TXT", "TTL": 60}
WILDCARD = {"Name": "\\052.example.com.", "Type": "A", "TTL": 60}
OTHER = {"Name": "zzz.example.com.", "Type": "A", "TTL": 60}


@pytest.fixture(name="run_query")
def fixture_run_query(monkeypatch):
    def _run_query(pages, **params):
        client = MagicMock()
        client.get_paginator.return_value.paginate.return_value = iter(pages)
        module = MagicMock(params={"hosted_zone_id": "Z123", **params})
        monkeypatch.setattr(route53_info, "client", client, raising=False)
        monkeypatch.setattr(route53_info, "module", module, raising=False)
        result = route53_info.record_sets_details()["resource_record_sets"]
        client.get_paginator.return_value.paginate.assert_called_once_with(
            HostedZoneId="Z123", StartRecordName=params["record_name"]
        )
        return [(r["name"], r["type"], r.get("set_identifier")) for r in result]

    return _run_query


@pytest.mark.parametrize(
    "params, expected",
    [
        ({}, [WWW_A_1, WWW_A_2, WWW_TXT]),
        ({"type": "A"}, [WWW_A_1, WWW_A_2]),
        ({"type": "A", "set_identifier": "two"}, [WWW_A_2]),
        ({"type": "A", "set_identifier": "three"}, []),
        ({"type": "MX"}, []),
        ({"max_items": 1}, [WWW_A_1]),
    ],
)
@pytest.mark.parametrize("record_name", ["www.example.com", "www.example.com.", "WWW.example.com"])
def test_record_name_filters(run_query, record_name, params, expected):
    pages = [{"ResourceRecordSets": [WWW_A_1, WWW_A_2, WWW_TXT, OTHER]}]
    assert run_query(pages, record_name=record_name, **params) == [
        (r["Name"], r["Type"], r.get("SetIdentifier")) for r in expected
    ]


@pytest.mark.parametrize("record_name", ["*.example.com", "\\052.example.com"])
def test_record_name_wildcard(run_query, record_name):
    pages = [{"ResourceRecordSets": [WILDCARD, OTHER]}]
    assert run_query(pages, record_name=record_name) == [(WILDCARD["Name"], "A", None)]


def test_record_name_not_found(run_query):
    assert run_query([{"ResourceRecordSets": [OTHER]}], record_name="www.example.com") == []


def test_record_name_reads_only_needed_pages(run_query):
    def pages():
        yield {"ResourceRecordSets": [WWW_A_1], "NextRecordName": "www.example.com."}
        yield {"ResourceRecordSets": [WWW_A_2], "NextRecordName": "zzz.example.com."}
        pytest.fail("requested a page past the last match")

    assert len(run_query(pages(), record_name="www.example.com")) == 2
