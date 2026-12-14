# -*- coding: utf-8 -*-

# Copyright: Contributors to the Ansible project
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

# It would be nice to be able to use dsql.XYZ, but we're bound by Ansible's "empty-init"
# policy: https://docs.ansible.com/ansible-core/devel/dev_guide/testing/sanity/empty-init.html

from ._dsql import api as _api
from ._dsql import common as _common
from ._dsql import transformations as _transformations
from ._dsql import waiters as _waiters

# common.py re-exports
AnsibleDSQLError = _common.AnsibleDSQLError
DSQLErrorHandler = _common.DSQLErrorHandler

# api.py re-exports
get_cluster = _api.get_cluster
list_clusters = _api.list_clusters
find_clusters = _api.find_clusters
create_cluster = _api.create_cluster
update_cluster = _api.update_cluster
delete_cluster = _api.delete_cluster
tag_resource = _api.tag_resource
untag_resource = _api.untag_resource

# transformations.py re-exports
normalize_cluster = _transformations.normalize_cluster

# waiters.py re-exports
DSQLWaiterFactory = _waiters.DSQLWaiterFactory
wait_for_cluster_status = _waiters.wait_for_cluster_status
