# -*- coding: utf-8 -*-

# Copyright: Contributors to the Ansible project
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

from ..botocore import is_boto3_error_code
from ..errors import AWSErrorHandler
from ..exceptions import AnsibleAWSError


class AnsibleDSQLError(AnsibleAWSError):
    pass


class DSQLErrorHandler(AWSErrorHandler):
    _CUSTOM_EXCEPTION = AnsibleDSQLError

    @classmethod
    def _is_missing(cls):
        return is_boto3_error_code("ResourceNotFoundException")
