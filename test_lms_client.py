"""รัน: uv run test_lms_client.py"""
import io
import zipfile

import lms_client as lms
import server


def make(files: dict[str, str]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, body in files.items():
            z.writestr(name, body)
    return buf.getvalue()


def fails(content: bytes, name: str) -> bool:
    try:
        lms.extract_text(content, name)
    except lms.LMSError:
        return True
    return False


docx = make({"word/document.xml": (
    '<d xmlns:w="w" xmlns:mc="mc"><w:p><w:pPr><w:tabs><w:tab/></w:tabs></w:pPr>'
    '<w:t>ข้อ</w:t><w:tab/><w:t>1</w:t></w:p>'
    '<mc:Choice><w:p><w:t>กล่อง</w:t></w:p></mc:Choice>'
    '<mc:Fallback><w:p><w:t>กล่อง</w:t></w:p></mc:Fallback></d>')})
assert lms.extract_text(docx, "a.docx") == "ข้อ\t1\nกล่อง"

R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
pptx = make({
    "ppt/presentation.xml": f'<p xmlns:p="p" xmlns:r="{R}"><p:sldId r:id="r2"/><p:sldId r:id="r1"/></p>',
    "ppt/_rels/presentation.xml.rels": '<x><y Id="r1" Target="slides/slide1.xml"/>'
                                       '<y Id="r2" Target="/ppt/slides/slide2.xml"/></x>',
    "ppt/slides/slide1.xml": '<s xmlns:a="a"><a:p><a:t>หลัง</a:t></a:p></s>',
    "ppt/slides/slide2.xml": '<s xmlns:a="a"><a:p><a:t>ก่อน</a:t></a:p></s>',
})
assert lms.extract_text(pptx, "a.PPTX") == "[สไลด์ 1]\nก่อน\n[สไลด์ 2]\nหลัง"

assert fails(b"not a zip", "a.docx")
assert fails(make({"other.xml": "<a/>"}), "a.docx")
assert fails(make({"word/document.xml": "<a/>"}), "a.docx")
lms.MAX_XML_BYTES = 10
assert fails(docx, "a.docx")

def status(last, **assignment):
    lms.call = lambda *a, **k: {"lastattempt": last} if last is not None else {}
    return server._submission({"id": 1, **assignment})["status"]


assert status({"submission": {"status": "submitted"}}) == "submitted"
assert status({"submission": {"status": "draft"}}) == "draft"
assert status({"submission": {"status": "new"}}) == "not_submitted"
assert status({"graded": False}) == "not_submitted"
assert status({"submission": {"status": "new"}, "teamsubmission": {"status": "submitted"}}) == "submitted"
assert status(None) == "unknown"
assert status({}, nosubmissions=1) == "no_online_submission"


def broken(*a, **k):
    raise lms.LMSError("x")


lms.call = broken
assert server._submission({"id": 1})["status"] == "unknown"
print("ok")
