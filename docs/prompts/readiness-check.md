# Prompt: เริ่มต้นและทดสอบความพร้อม

คัดลอก prompt ด้านล่าง (กดปุ่ม Copy มุมขวาของกล่อง) แล้ววางใน AI ผู้ช่วยเขียนโค้ด เช่น Claude Code ที่เปิดอยู่ในโฟลเดอร์ของโปรเจคนี้

```text
ช่วยเตรียมและทดสอบความพร้อมของปลั๊กอิน LINE Bot สำหรับ Dify ในโฟลเดอร์นี้ ทีละขั้น:
1. เช็กว่ามี Python 3.12 ขึ้นไป แล้วสร้าง .venv และติดตั้ง requirements.txt
2. เช็กไฟล์ .env ว่ามี REMOTE_INSTALL_HOST, REMOTE_INSTALL_PORT, REMOTE_INSTALL_KEY ครบ ถ้าเป็น Windows ต้องมี GEVENT_RESOLVER=block ห้ามแสดงค่า KEY ออกมา
3. รัน python -m pytest tests แล้วสรุปผล
4. รัน python -m main แล้วยืนยันว่าปลั๊กอินเชื่อมกับ Dify ได้
5. บอกขั้นตอนต่อไป: เพิ่ม Endpoint ใน Dify ใส่ Channel Secret กับ Access Token แล้วเปิด URL GET /setup เพื่อตั้ง Webhook ของ LINE อัตโนมัติ
สรุปเป็นรายการ ผ่าน/ไม่ผ่าน และบอกวิธีแก้ทุกข้อที่ไม่ผ่าน
```
