"""ขอ token ของบัญชีตัวเองผ่านหน้าล็อกอินของ LMS แล้วเก็บไว้ในเครื่อง"""
import base64
import binascii
import getpass
import hashlib
import os
import secrets
import sys
import webbrowser
from urllib.parse import unquote, urlencode

import lms_client as lms


def decode(pasted: str, passport: str) -> str:
    raw = pasted.strip().strip("\"'")
    if "token=" not in raw:
        raise ValueError("ลิงก์ต้องขึ้นต้นด้วย moodlemobile://token=")
    raw = unquote(raw.split("token=", 1)[1])
    try:
        parts = base64.b64decode(raw + "=" * (-len(raw) % 4)).decode().split(":::")
    except (binascii.Error, UnicodeDecodeError):
        raise ValueError("ลิงก์ไม่ครบ ลองคัดลอกใหม่") from None
    expected = hashlib.md5((lms.BASE_URL + passport).encode()).hexdigest()
    if len(parts) < 2 or not secrets.compare_digest(parts[0].encode(), expected.encode()):
        raise ValueError("ลิงก์นี้ไม่ได้มาจากการล็อกอินรอบนี้")
    return parts[1]


def save(token: str) -> None:
    lms.TOKEN_FILE.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    lms.TOKEN_FILE.unlink(missing_ok=True)
    fd = os.open(lms.TOKEN_FILE, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(token)


def main() -> None:
    passport = secrets.token_hex(12)
    url = f"{lms.BASE_URL}/admin/tool/mobile/launch.php?" + urlencode({
        "service": "moodle_mobile_app", "passport": passport,
        "urlscheme": "moodlemobile", "confirmed": 1})
    print("1) ล็อกอิน LMS ในเบราว์เซอร์ที่เปิดขึ้นมา ถ้าไม่เปิด ใช้ลิงก์นี้:\n   " + url)
    print("2) คลิกขวาลิงก์เปิดแอปในหน้าที่ได้ แล้วคัดลอกลิงก์ที่ขึ้นต้นด้วย moodlemobile://token=")
    print("3) วางที่นี่แล้วกด Enter (ข้อความจะไม่แสดงบนจอ และอย่าส่งลิงก์นี้ให้ใคร)")
    webbrowser.open(url)
    try:
        token = decode(getpass.getpass("ลิงก์: "), passport)
        info = lms.call("core_webservice_get_site_info", token=token)
    except (ValueError, lms.LMSError) as e:
        sys.exit(f"ไม่สำเร็จ: {e}")
    save(token)
    print(f"สำเร็จ เชื่อมกับบัญชี {info.get('fullname')} แล้ว")
    available = {f["name"] for f in info.get("functions", [])}
    if missing := sorted(lms.READ_ONLY_FUNCTIONS - available):
        print("LMS ไม่ได้เปิดฟังก์ชันเหล่านี้ บาง tool จะใช้ไม่ได้: " + ", ".join(missing))


if __name__ == "__main__":
    main()
