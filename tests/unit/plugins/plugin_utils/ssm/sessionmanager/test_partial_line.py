# -*- coding: utf-8 -*-

# Copyright: Contributors to the Ansible project
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

import os
from pty import openpty
from threading import Timer
from unittest.mock import Mock

import pytest

from ansible_collections.amazon.aws.plugins.plugin_utils.ssm.sessionmanager import ProcessManager
from ansible_collections.amazon.aws.plugins.plugin_utils.ssm.sessionmanager import SSMProcessManagerTimeOutFailure


@pytest.fixture(name="terminal")
def fixture_terminal():
    """A process manager that reads from a real terminal, and the side the plugin writes to."""
    master, slave = openpty()
    session = Mock()
    session.poll.return_value = None
    # No stderr output
    stderr_read, stderr_write = os.pipe()
    session.stderr = os.fdopen(stderr_read, "rb", 0)
    # Ends a read that waits for the newline, so that the test fails and does not hang
    guard = Timer(5, os.write, (slave, b"<GUARD>\n"))
    guard.start()
    with os.fdopen(master, "rb", 0) as stdout:
        manager = ProcessManager(
            instance_id="i-1234567890abcdef0", session=session, stdout=stdout, timeout=1, verbosity_display=Mock()
        )
        yield manager, slave
    guard.cancel()
    session.stderr.close()
    os.close(stderr_write)
    os.close(slave)


def test_readline_does_not_wait_for_the_newline(terminal):
    manager, slave = terminal
    os.write(slave, b"PS C:\\> ")
    assert manager.poll_stdout()
    assert manager.stdout_readline() == ""


def test_readline_returns_the_whole_line_once_complete(terminal):
    manager, slave = terminal
    # The first part ends in the middle of a character
    os.write(slave, b"caf\xc3")
    assert manager.poll_stdout()
    assert manager.stdout_readline() == ""
    os.write(slave, b"\xa9\nnext\n")
    assert manager.poll_stdout()
    assert manager.stdout_readline() == "café\r\n"
    # The second line has been read already, so it must not depend on new output
    assert manager.poll_stdout(0)
    assert manager.stdout_readline() == "next\r\n"


def test_wait_for_match_times_out_on_a_partial_line(terminal):
    manager, slave = terminal
    os.write(slave, b"PS C:\\> ")
    with pytest.raises(SSMProcessManagerTimeOutFailure):
        manager.wait_for_match(label="TEST", cmd="cmd", match="<GUARD>")
