# lms-psu-mcp

MCP server แบบอ่านอย่างเดียวสำหรับ LMSPSU ใช้กับบัญชีของตัวเอง รันบนเครื่องตัวเอง

> Token ที่ใช้เป็นชนิดเดียวกับที่ LMS ออกให้แอป Moodle มือถือ ควรถาม lms-support@psu.ac.th ก่อนว่าใช้กับโปรแกรมส่วนตัวได้ไหม ข้อมูลที่ Claude เรียกดูจะถูกส่งไปประมวลผลที่ Anthropic

## ติดตั้ง

1. ติดตั้ง [uv](https://docs.astral.sh/uv/) แล้วเปิด Terminal ในโฟลเดอร์นี้
2. ขอ token:

       uv run setup_token.py

   ถ้าหน้าเว็บไม่มีลิงก์ให้คัดลอก ให้เปิด Developer Tools > Network ก่อนโหลดหน้าใหม่ แล้วหาลิงก์ `moodlemobile://token=...` ใน header `Location` ของ `launch.php`
3. เพิ่มใน `claude_desktop_config.json` (Claude Desktop > Settings > Developer > Edit Config):

       {
         "mcpServers": {
           "lms-psu": {
             "command": "uv",
             "args": ["run", "--directory", "/path/to/lms-psu-mcp", "server.py"]
           }
         }
       }

   แก้ `/path/to/lms-psu-mcp` เป็นที่อยู่จริง ถ้า Claude หา `uv` ไม่เจอ ให้ใส่ path เต็มจาก `which uv`
4. ปิดแล้วเปิด Claude Desktop ใหม่ ลองถามว่า "มีงานอะไรต้องส่งใน 2 สัปดาห์นี้"

## Tools

| Tool | ใช้ทำอะไร |
|---|---|
| `list_courses` | วิชาที่ลงเรียน |
| `get_deadlines` | งานและควิซที่ใกล้ถึงกำหนด |
| `get_assignments` | งานในวิชา พร้อมไฟล์แนบและสถานะการส่ง |
| `get_materials` | เอกสารและลิงก์ในวิชา |
| `read_material` | อ่านข้อความจาก PDF, DOCX, PPTX, HTML และไฟล์ข้อความ |
| `get_grades` | คะแนนของตัวเอง |

## Token

เก็บที่ `~/.config/lms-psu-mcp/token` เป็นไฟล์ข้อความธรรมดาที่บัญชีของคุณอ่านได้ (บน macOS และ Linux) ห้ามแชร์หรืออัปขึ้น GitHub

ลบไฟล์นี้แล้ว MCP จะหยุดเข้าถึง LMS แต่ตัว token ยังใช้ได้จนหมดอายุหรือถูกยกเลิก ถ้า token หลุด ให้แจ้ง lms-support@psu.ac.th เพื่อยกเลิก
