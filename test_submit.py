"""รัน: uv run test_submit.py (ใช้ LMS จำลอง ไม่ส่งงานจริง)"""
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest import mock

import lms_client as lms
import server

real_dialog = server._dialog
tmp = Path(tempfile.mkdtemp())
for name, content in {"a.pdf": b"one", "b.pdf": b"two", "empty.pdf": b""}.items():
    (tmp / name).write_bytes(content)


class FakeLMS:
    def __init__(self, status="new", canedit=True, save="ok", max_files="1", **assignment):
        self.status, self.canedit, self.save, self.files, self.saved = status, canedit, save, [], []
        config = {("file", "enabled"): "1", ("file", "maxfilesubmissions"): max_files, ("onlinetext", "enabled"): "1"}
        self.assignment = {"id": 7, "cmid": 70, "name": "HW &amp; 1", "duedate": 1, **assignment, "configs": [
            {"subtype": "assignsubmission", "plugin": p, "name": n, "value": v} for (p, n), v in config.items()]}
        lms.call, lms.upload = self.call, self.upload

    def call(self, function, **params):
        if function == "mod_assign_get_assignments":
            return {"courses": [{"fullname": "SDA", "assignments": [self.assignment]}]}
        if function == "mod_assign_get_submission_status":
            return {"lastattempt": {"canedit": self.canedit, "submission": {"status": self.status, "plugins": [
                {"fileareas": [{"files": [{"filename": f} for f in self.files]}]}]}}}
        if function == "core_files_get_unused_draft_itemid":
            return {"itemid": 99}
        assert function == "mod_assign_save_submission"
        self.saved.append(params)
        if self.save == "warning":
            return [{"message": "no"}]
        self.status, self.files = "submitted", self.pending
        if self.save == "lost":
            raise lms.LMSError("timeout")
        return []

    def upload(self, files):
        self.pending = list(files)
        return 42, self.pending


def submit(*names, answer="ส่งงาน", assignment_id=7, during=lambda: None, file_paths=None):
    """คืนผลลัพธ์ หรือ None ถ้าถูกปฏิเสธ พร้อมข้อความในหน้าต่างยืนยัน"""
    shown = []

    def dialog(script, *args, timeout):
        if script == server.PICK_FILES:
            assert not file_paths, "ระบุไฟล์แล้วต้องไม่ถามซ้ำ"
            return "\n".join(str(tmp / n) for n in names)
        shown.append(args[0])
        during()
        if answer == "cancel":
            raise lms.LMSError("cancel")
        return answer

    server._dialog = dialog
    try:
        return server.submit_assignment(1, assignment_id, file_paths), shown
    except lms.LMSError:
        return None, shown


FakeLMS(allowsubmissionsfromdate=86400)
assert server.get_assignments(1)[0]["opens"] == "1970-01-02 07:00"
FakeLMS(allowsubmissionsfromdate=0)
assert server.get_assignments(1)[0]["opens"] is None

fake = FakeLMS()
result, shown = submit("a.pdf")
assert result["success"] and fake.saved[0]["assignmentid"] == 7
assert fake.saved[0]["plugindata[files_filemanager]"] == 42
assert all(text in shown[0] for text in ("SDA", "HW & 1", "a.pdf", "เลยกำหนด"))
assert submit("a.pdf") == (None, []) and len(fake.saved) == 1

for answer in ("cancel", "timeout", ""):
    fake = FakeLMS()
    assert submit("a.pdf", answer=answer)[0] is None and not fake.saved, answer

fake = FakeLMS()
assert submit("a.pdf", during=lambda: setattr(fake, "status", "submitted"))[0] is None and not fake.saved

for names in ((), ("none.pdf",), ("empty.pdf",), ("a.pdf", "a.pdf"), ("a.pdf", "b.pdf")):
    fake = FakeLMS()
    assert submit(*names) == (None, []), names
FakeLMS()
assert submit("a.pdf", assignment_id=8) == (None, [])
for blocked in ({"teamsubmission": 1}, {"submissiondrafts": 1}, {"requiresubmissionstatement": 1},
                {"status": "submitted"}, {"status": "draft"}, {"status": "reopened"}, {"canedit": False}):
    FakeLMS(**blocked)
    assert submit("a.pdf") == (None, []), blocked
FakeLMS(max_files="2")
assert submit("a.pdf", "b.pdf")[0]["success"]

fake = FakeLMS()
result, shown = submit(file_paths=[str(tmp / "a.pdf")])
assert result["success"] and fake.files == ["a.pdf"] and str((tmp / "a.pdf").resolve()) in shown[0]
fake = FakeLMS()
assert submit(file_paths=[str(tmp / "a.pdf")], answer="cancel")[0] is None and not fake.saved
for bad in ("a.pdf", str(tmp), str(tmp / "none.pdf"), str(tmp / "empty.pdf"), str(tmp / "a\n.pdf")):
    fake = FakeLMS()
    if "\n" in bad:
        try:
            Path(bad).write_bytes(b"x")
        except OSError:  # Windows ไม่ยอมให้มีชื่อแบบนี้
            pass
    assert submit(file_paths=[bad]) == (None, []) and not fake.saved, bad

for save, success in (("warning", False), ("lost", True)):
    FakeLMS(save=save)
    result, _ = submit("a.pdf")
    assert result["success"] is success and result["error"]

for platform, script, expected in (("darwin", server.PICK_FILES, ["osascript", "-e", server.PICK_FILES]),
                                   ("win32", server.PICK_FILES, [str(server.TK_DIALOG), "pick"]),
                                   ("linux", server.CONFIRM, [str(server.TK_DIALOG), "confirm"])):
    for code, out, err in ((0, "ก.pdf\n", ""), (1, "", "-128\n"), (1, "", "no display")):
        done = subprocess.CompletedProcess([], code, out, err)
        with mock.patch.object(sys, "platform", platform), mock.patch("subprocess.run", return_value=done) as run:
            try:
                assert real_dialog(script, "x", timeout=1) == "ก.pdf" and code == 0
            except lms.LMSError as e:
                assert code and ("ยกเลิก" in str(e)) == ("-128" in err)
        assert run.call_args.args[0][-len(expected) - 1:] == [*expected, "x"], platform
print("ok")
