# Prompt หลัก: ติดตั้งและทดสอบความพร้อม

ไฟล์นี้คือคำสั่งสำหรับ AI ผู้ช่วยที่รันคำสั่งในเครื่องได้ เช่น Claude Desktop (แท็บ Code) หรือ Claude Code
ผู้ใช้เริ่มด้วย prompt สั้นใน [start.md](start.md) ซึ่งสั่งให้อ่านไฟล์นี้แล้วทำตาม

---

## เป้าหมาย

ทำให้ปลั๊กอิน LINE Bot (Product Cards) ในโฟลเดอร์นี้พร้อมใช้งานกับ Dify แล้วสรุปผลให้ผู้ใช้เป็นตาราง ผ่าน/ไม่ผ่าน

## กติกาที่ต้องทำตามเสมอ

1. ห้ามแสดง คัดลอก หรือขอให้ผู้ใช้พิมพ์ค่าลับในแชท ได้แก่ REMOTE_INSTALL_KEY, Channel Secret, Channel Access Token ให้ผู้ใช้วางค่าลงไฟล์หรือหน้าเว็บเอง
2. ห้าม commit หรืออัปโหลดไฟล์ `.env`
3. ทำทีละขั้น ถ้าขั้นไหนไม่ผ่าน ให้แก้ตามคำแนะนำแล้วตรวจซ้ำ ถ้าต้องให้ผู้ใช้ทำอะไร ให้บอกสั้นๆ ทีละข้อ แล้วรอ
4. คุยกับผู้ใช้เป็นภาษาไทย ใช้คำง่าย ผู้ใช้อาจไม่ใช่โปรแกรมเมอร์

## ขั้นตอน

### 1. ตรวจว่าอยู่ในโฟลเดอร์โปรเจค
ต้องเห็นไฟล์ `manifest.yaml` และโฟลเดอร์ `scripts/` ถ้าไม่เห็น ให้ถามผู้ใช้ว่าแตกไฟล์ไว้ที่ไหน
หรือดาวน์โหลดจาก https://github.com/noppadol-p/dify-linebot-cards

### 2. เตรียม Python
- ต้องเป็น Python 3.12 ขึ้นไป ถ้าไม่มี ให้บอกผู้ใช้ติดตั้งจาก https://www.python.org/downloads/ แล้วรอ
- สร้าง `.venv` ในโฟลเดอร์โปรเจค
  - Windows: `py -3.12 -m venv .venv` แล้วใช้ `.venv\Scripts\python`
  - macOS/Linux: `python3 -m venv .venv` แล้วใช้ `.venv/bin/python`
- ติดตั้งแพ็กเกจ: `<venv python> -m pip install -r requirements.txt pytest`

### 3. ตรวจความพร้อม
รัน `<venv python> scripts/readiness_check.py --fix`

สคริปต์จะรายงานแต่ละข้อเป็น PASS / FAIL / WARN / SKIP พร้อมวิธีแก้ ทำตามนี้:
- `env_values` ไม่ผ่านเพราะ Key ยังเป็นค่าตัวอย่าง: บอกผู้ใช้ให้เปิด Dify → Plugins → ปุ่ม Debug
  แล้ววาง Host, Port และ Key ลงในไฟล์ `.env` เอง (เปิดไฟล์ให้ผู้ใช้ได้) แล้วรอให้ผู้ใช้บอกว่าเสร็จ
- `dify_reachable` ไม่ผ่าน: ให้ผู้ใช้เช็กอินเทอร์เน็ต ไฟร์วอลล์ และค่า Host/Port ใน `.env` ว่าตรงกับหน้า Debug
- ข้ออื่น: ทำตาม `fix:` ที่สคริปต์บอก

รันซ้ำจนบรรทัดสุดท้ายเป็น `READY`

### 4. รันปลั๊กอิน
- รัน `<venv python> -m main` แบบเบื้องหลัง (เป็นโปรแกรมที่ทำงานค้างไว้ ห้ามรอให้จบ)
- รอประมาณ 20 วินาที แล้วอ่าน output
  - `Failed to connect to <host>:<port>`: เครื่องต่อ Dify ไม่ได้ ให้เช็กเน็ต ไฟร์วอลล์ และ Host/Port ใน `.env` ว่าตรงกับหน้า Debug
  - `Traceback` อื่นๆ หรือโปรแกรมหยุดเอง: สรุปสาเหตุและวิธีแก้ (ห้ามแสดงค่า Key ที่อาจอยู่ใน log)
- ถ้ายังทำงานอยู่ ให้ผู้ใช้เปิด Dify → Plugins แล้วยืนยันว่าเห็น **Line Bot (Product Cards)** แบบ DEBUGGING
- บอกผู้ใช้ว่าต้องเปิดโปรแกรมนี้ค้างไว้ ปิดเมื่อไรบอทจะหยุดตอบ

### 5. ให้ผู้ใช้ตั้งค่าใน Dify (ผู้ใช้ทำเองในหน้าเว็บ บอกทีละข้อ)
1. **Chatflow:** สร้างแอปแบบ Chatflow มี node Knowledge Retrieval ต่อเข้า node LLM
   - ใน node LLM เปิด Context แล้ววาง System prompt จาก [dify-llm-prompt.md](dify-llm-prompt.md)
   - ใน Start เพิ่มตัวแปร `displayName` (ข้อความ) และตัวแปรไฟล์รูปชื่อ `img` (ต้องตรงกับ Image Variable Name ในปลั๊กอิน)
   - กด Publish
2. **Endpoint:** Dify → Plugins → Line Bot (Product Cards) → เพิ่ม Endpoint
   วาง Channel Secret และ Channel Access Token จาก LINE Developers เลือก App เป็น Chatflow ข้อ 1 แล้วกด Save
3. **Webhook อัตโนมัติ:** คัดลอก URL ของ `GET /setup` ที่ Dify แสดง เปิดในเบราว์เซอร์
   วาง Channel Secret แล้วกด **Set webhook** ทุกบรรทัดต้องขึ้น ✓
   ถ้า "Use webhook is off" ให้เปิดใน LINE Developers Console → Messaging API

### 6. ทดสอบจริง
ให้ผู้ใช้แอดเพื่อน LINE OA แล้วพิมพ์ `มีสินค้าแนะนำไหม`
ผลที่ถูกต้อง: ได้ข้อความแนะนำ ตามด้วยการ์ดสินค้าที่มีรูป ถ้าไม่ได้ ให้ช่วยไล่ดู output ของโปรแกรมในขั้น 4

## รูปแบบสรุปผล

| ขั้น | ผล | หมายเหตุ |
|---|---|---|
| Python และแพ็กเกจ | ผ่าน/ไม่ผ่าน | |
| ตรวจความพร้อม (readiness_check) | ผ่าน/ไม่ผ่าน | ข้อที่ไม่ผ่าน |
| ปลั๊กอินเชื่อมกับ Dify | ผ่าน/ไม่ผ่าน/รอผู้ใช้ยืนยัน | |
| ตั้งค่าใน Dify และ Webhook | ผ่าน/รอผู้ใช้ | |
| ทดสอบใน LINE | ผ่าน/รอผู้ใช้ | |

ปิดท้ายด้วยสิ่งที่ผู้ใช้ต้องทำต่อ (ถ้ามี) ไม่เกิน 3 ข้อ
