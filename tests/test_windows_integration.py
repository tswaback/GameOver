import sys
from pathlib import Path
from unittest.mock import Mock
from uuid import uuid4
from xml.etree import ElementTree

import pytest

from app import windows_integration as win


def test_task_uses_current_account_and_all_three_triggers():
    sid = "S-1-5-21-1-2-3-1001"
    executable = Path("A&B / GameOVER.exe")
    namespace = {"t": "http://schemas.microsoft.com/windows/2004/02/mit/task"}
    tree = ElementTree.fromstring(win.task_xml(sid, executable, "--scheduled"))

    def get(path):
        return tree.findtext(path, namespaces=namespace)

    assert get("t:Triggers/t:LogonTrigger/t:UserId") == sid
    assert get("t:Triggers/t:SessionStateChangeTrigger/t:StateChange") == "SessionUnlock"
    assert "Power-Troubleshooter" in get("t:Triggers/t:EventTrigger/t:Subscription")
    assert get("t:Principals/t:Principal/t:LogonType") == "InteractiveToken"
    assert get("t:Settings/t:MultipleInstancesPolicy") == "IgnoreNew"
    assert get("t:Settings/t:ExecutionTimeLimit") == "PT0S"
    assert get("t:Actions/t:Exec/t:Command") == str(executable)


def test_duplicate_instance_checks_already_exists(monkeypatch):
    handles = iter([0, 183])
    closed = Mock()
    monkeypatch.setattr(win.C, "set_last_error", Mock(), raising=False)
    monkeypatch.setattr(win.C, "get_last_error", lambda: next(handles), raising=False)
    monkeypatch.setattr(
        win,
        "_api",
        lambda _dll, name, *_: Mock(return_value=42) if name == "CreateMutexW" else closed,
    )
    first, second = win.SingleInstance("test"), win.SingleInstance("test")
    assert first.acquired and not second.acquired
    first.close()
    second.close()
    assert closed.call_count == 2


@pytest.mark.skipif(sys.platform != "win32", reason="Requires the Windows kernel mutex")
def test_windows_kernel_single_instance():
    sid = uuid4().hex
    first = win.SingleInstance(sid)
    second = win.SingleInstance(sid)
    try:
        assert first.acquired
        assert not second.acquired
    finally:
        first.close()
        second.close()
    third = win.SingleInstance(sid)
    try:
        assert third.acquired
    finally:
        third.close()


@pytest.mark.skipif(sys.platform != "win32", reason="Requires Windows Task Scheduler")
def test_task_scheduler_accepts_disabled_inert_definition(tmp_path):
    sid = win.current_sid()
    name = f"GameOVER-test-{uuid4().hex}"
    definition = win.task_xml(sid, Path(sys.executable), "-c pass")
    definition = definition.replace("<Settings>", "<Settings><Enabled>false</Enabled>")
    path = tmp_path / "task.xml"
    path.write_text(definition, encoding="utf-16")
    win._system_command("schtasks.exe", "/Create", "/TN", name, "/XML", str(path))
    try:
        output = win._system_command("schtasks.exe", "/Query", "/TN", name, "/XML")
        assert output
    finally:
        win._system_command("schtasks.exe", "/Delete", "/TN", name, "/F")
