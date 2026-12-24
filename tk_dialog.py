"""หน้าต่างเลือกไฟล์และยืนยันสำหรับ Windows/Linux server.py รันไฟล์นี้เป็น process แยก

ใช้ผลลัพธ์แบบเดียวกับ osascript: คำตอบออกทาง stdout ถ้ายกเลิกจะจบด้วย -128 ใน stderr
"""
import sys

CANCELLED = "-128"


def pick(root, prompt: str) -> str:
    from tkinter import filedialog
    root.withdraw()
    return "\n".join(filedialog.askopenfilenames(parent=root, title=prompt))


def confirm(root, message: str, seconds: str) -> str:
    import tkinter as tk
    answer = []

    def close(value: str) -> None:
        answer.append(value)
        root.destroy()

    root.title("ส่งงานเข้า LMS")
    root.resizable(False, False)
    buttons = tk.Frame(root)
    buttons.pack(side="bottom", anchor="e", padx=16, pady=12)
    tk.Label(root, text=message, justify="left", wraplength=480).pack(padx=16, pady=(16, 0), anchor="w")
    cancel = tk.Button(buttons, text="ยกเลิก", command=lambda: close(""))
    send = tk.Button(buttons, text="ส่งงาน", command=lambda: close("ส่งงาน"))
    cancel.pack(side="left", padx=8)
    send.pack(side="left")
    # Enter กดปุ่มที่โฟกัสอยู่ เริ่มที่ยกเลิก กันเผลอส่ง
    for button in (cancel, send):
        button.bind("<Return>", lambda e: e.widget.invoke())
    root.bind("<Escape>", lambda e: close(""))
    root.protocol("WM_DELETE_WINDOW", lambda: close(""))
    root.after(int(seconds) * 1000, lambda: close("timeout"))
    cancel.focus_force()
    root.mainloop()
    return answer[0]


def main() -> None:
    try:
        import tkinter as tk
    except ImportError:
        sys.exit("ไม่พบ tkinter ให้ติดตั้งก่อน เช่น sudo apt install python3-tk")
    try:
        root = tk.Tk()
    except tk.TclError as e:
        sys.exit(str(e))
    root.attributes("-topmost", True)
    result = {"pick": pick, "confirm": confirm}[sys.argv[1]](root, *sys.argv[2:])
    if not result:
        sys.exit(CANCELLED)
    print(result)


if __name__ == "__main__":
    main()
