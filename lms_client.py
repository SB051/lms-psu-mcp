"""ตัวเรียก Moodle Web Services เฉพาะฟังก์ชันที่อนุญาต"""
import html
import io
import os
import re
import zipfile
import zlib
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import unquote, urlsplit
from xml.etree import ElementTree

import httpx
from mcp.server.mcpserver.exceptions import ToolError

BASE_URL = os.environ.get("LMS_BASE_URL", "https://lms.psu.ac.th").rstrip("/")
TOKEN_FILE = Path.home() / ".config" / "lms-psu-mcp" / "token"
BANGKOK = timezone(timedelta(hours=7))
MAX_FILE_BYTES = 30 * 1024 * 1024
MAX_XML_BYTES = 50 * 1024 * 1024  # ขนาดหลังแตก zip กัน zip bomb

# LMS ปฏิเสธเป็นช่วงๆ เมื่อเปิด connection ใหม่ถี่ จึงใช้ซ้ำ และลองใหม่เฉพาะตอนต่อไม่ติด
# ไม่ตาม redirect เพื่อไม่ให้ token หลุดไปเว็บอื่น
_http = httpx.Client(
    transport=httpx.HTTPTransport(retries=4, limits=httpx.Limits(keepalive_expiry=60)),
    timeout=httpx.Timeout(40, connect=10),
    follow_redirects=False,
)

# เรียกได้เฉพาะฟังก์ชันในรายการนี้ สองตัวแรกใช้ส่งงาน ที่เหลืออ่านอย่างเดียว
ALLOWED_FUNCTIONS = frozenset({
    "core_files_get_unused_draft_itemid",
    "mod_assign_save_submission",
    "core_webservice_get_site_info",
    "core_enrol_get_users_courses",
    "core_course_get_contents",
    "core_calendar_get_action_events_by_timesort",
    "mod_assign_get_assignments",
    "mod_assign_get_submission_status",
    "gradereport_user_get_grade_items",
})


class LMSError(ToolError):
    """ข้อผิดพลาดที่ส่งข้อความให้ผู้ใช้เห็นได้"""


def load_token() -> str:
    token = os.environ.get("LMS_TOKEN", "").strip()
    if not token and TOKEN_FILE.exists():
        token = TOKEN_FILE.read_text().strip()
    if not token:
        raise LMSError("ยังไม่มี token ให้รัน: uv run setup_token.py")
    return token


def _post(url: str, data: dict, files: dict | None = None) -> httpx.Response:
    try:
        r = _http.post(url, data=data, files=files)
    except httpx.HTTPError as e:
        raise LMSError(f"ติดต่อ LMS ไม่ได้ ({type(e).__name__})") from None
    if r.status_code != 200:
        raise LMSError(f"LMS ตอบกลับด้วยสถานะ {r.status_code}")
    return r


def call(function: str, token: str | None = None, **params):
    if function not in ALLOWED_FUNCTIONS:
        raise LMSError(f"ไม่อนุญาตให้เรียก {function}")
    r = _post(f"{BASE_URL}/webservice/rest/server.php", {
        "wstoken": token or load_token(),
        "wsfunction": function,
        "moodlewsrestformat": "json",
        **params,
    })
    try:
        data = r.json()
    except ValueError:
        raise LMSError("LMS ไม่ได้ตอบกลับเป็น JSON") from None
    if isinstance(data, dict) and data.get("exception"):
        if data.get("errorcode") == "invalidtoken":
            raise LMSError("token หมดอายุหรือถูกยกเลิก ให้รัน setup_token.py ใหม่")
        raise LMSError(f"{data.get('errorcode')}: {data.get('message')}")
    return data


def upload(files: dict[str, bytes]) -> tuple[int, list[str]]:
    """อัปโหลดเข้าพื้นที่ชั่วคราวของผู้ใช้ ยังไม่ถือว่าส่งงาน"""
    r = _post(f"{BASE_URL}/webservice/upload.php", {"token": load_token(), "itemid": 0},
              {f"file_{i}": item for i, item in enumerate(files.items())})
    try:
        data = r.json()
    except ValueError:
        raise LMSError("LMS ไม่ได้ตอบกลับเป็น JSON") from None
    if not isinstance(data, list) or len(data) != len(files) or any("itemid" not in f for f in data):
        reason = data.get("error") if isinstance(data, dict) else "ได้ไฟล์ไม่ครบ"
        raise LMSError(f"อัปโหลดไม่สำเร็จ: {reason}")
    return data[0]["itemid"], [f["filename"] for f in data]


def clean(text: str | None) -> str:
    text = re.sub(r"(?i)<br\s*/?>|</(p|div|li|h\d|tr)>", "\n", text or "")
    text = html.unescape(re.sub(r"<[^>]+>", "", text))
    return re.sub(r"\n\s*\n+", "\n", text).strip()


def when(ts: int | None) -> str | None:
    return datetime.fromtimestamp(ts, BANGKOK).strftime("%Y-%m-%d %H:%M") if ts else None


def download(file_url: str) -> bytes:
    u, base = urlsplit(file_url), urlsplit(BASE_URL)
    prefix = f"{base.path}/webservice/pluginfile.php/"
    if ((u.scheme, u.netloc) != (base.scheme, base.netloc)
            or not u.path.startswith(prefix) or ".." in unquote(u.path)):
        raise LMSError("เปิดได้เฉพาะ file_url ที่ได้จาก get_materials")
    r = _post(f"{BASE_URL}{u.path[len(base.path):]}", {"token": load_token()})
    if "application/json" in r.headers.get("content-type", "") and b"errorcode" in r.content[:2000]:
        raise LMSError("LMS ไม่อนุญาตให้เปิดไฟล์นี้")
    if len(r.content) > MAX_FILE_BYTES:
        raise LMSError("ไฟล์ใหญ่เกิน 30 MB")
    return r.content


def _xml_text(node: ElementTree.Element) -> str:
    tag = node.tag.rsplit("}", 1)[-1]
    if tag == "t":
        return node.text or ""
    if tag in {"br", "cr"}:
        return "\n"
    if tag == "tab":
        return "\t"
    # Fallback คือสำเนาของกล่องข้อความ ส่วน pPr มีแต่การจัดหน้า
    if tag in {"Fallback", "pPr"}:
        return ""
    return "".join(map(_xml_text, node)) + ("\n" if tag == "p" else "")


def _office_text(content: bytes, ext: str) -> str:
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as z:
            budget = MAX_XML_BYTES

            def load(path: str) -> ElementTree.Element:
                nonlocal budget
                budget -= z.getinfo(path).file_size
                if budget < 0:
                    raise LMSError("เนื้อหาในไฟล์ใหญ่เกินไป")
                return ElementTree.fromstring(z.read(path))

            if ext == ".docx":
                text = _xml_text(load("word/document.xml"))
            else:
                # เลขในชื่อไฟล์สไลด์ไม่ใช่ลำดับจริง ต้องดูจาก presentation.xml
                targets = {r.get("Id"): r.get("Target", "")
                           for r in load("ppt/_rels/presentation.xml.rels")}
                rid = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
                slides = [targets[s.get(rid)] for s in load("ppt/presentation.xml").iter()
                          if s.tag.endswith("}sldId") and s.get(rid)]
                texts = [_xml_text(load(t.lstrip("/") if t.startswith("/") else f"ppt/{t}"))
                         for t in slides]
                text = "\n".join(f"[สไลด์ {i}]\n{t}" for i, t in enumerate(texts, 1))
    except (zipfile.BadZipFile, zlib.error, KeyError, ElementTree.ParseError, RuntimeError):
        raise LMSError(f"เปิดไฟล์ {ext} ไม่ได้ ไฟล์อาจเสียหรือมีรหัสผ่าน") from None
    if not re.sub(r"\[สไลด์ \d+\]|\s", "", text):
        raise LMSError("ไฟล์นี้ไม่มีข้อความให้อ่าน (น่าจะเป็นรูปภาพ)")
    return re.sub(r"\n\s*\n+", "\n", text).strip()


def extract_text(content: bytes, name: str) -> str:
    if content[:5] == b"%PDF-":
        from pypdf import PdfReader
        pages = PdfReader(io.BytesIO(content)).pages
        text = "\n".join(f"[หน้า {i}]\n{p.extract_text() or ''}" for i, p in enumerate(pages, 1))
        if not re.sub(r"\[หน้า \d+\]|\s", "", text):
            raise LMSError("PDF นี้ไม่มีข้อความให้อ่าน (น่าจะเป็นภาพสแกน)")
        return text
    ext = Path(name).suffix.lower()
    if ext in {".docx", ".pptx"}:
        return _office_text(content, ext)
    if ext in {".html", ".htm"}:
        return clean(content.decode("utf-8", "replace"))
    if ext in {".txt", ".md", ".csv", ".py", ".c", ".cpp", ".h", ".java", ".js", ".ts", ".json", ".sql"}:
        return content.decode("utf-8", "replace")
    raise LMSError(f"ยังอ่านไฟล์ {ext or 'ชนิดนี้'} ไม่ได้ รองรับ PDF, DOCX, PPTX, HTML และไฟล์ข้อความ")
