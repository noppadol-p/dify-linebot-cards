# START: ตรวจความพร้อม แล้วติดตั้งอัตโนมัติ

prompt เดียวที่ต้องใช้: ตรวจ `.env` และการ login ของ LINE และ Dify ให้ครบก่อน แล้วจึงเรียก master prompt ([docs/prompts/start.md](docs/prompts/start.md) → [setup.md](docs/prompts/setup.md)) ให้ติดตั้งอัตโนมัติต่อเอง คัดลอก prompt ในกล่องด้านล่าง (ปุ่ม Copy มุมขวาของกล่อง) แล้ววางใน Claude Desktop แท็บ Code หรือ Claude Code ใน VS Code โดยเลือกโฟลเดอร์ของโปรเจคนี้ก่อน

````text
เตรียมเครื่องก่อนเริ่มติดตั้ง โดยใช้ script ของโปรเจคเท่านั้น ห้ามเปิดหรือคุม browser เองด้วยเครื่องมือของคุณ ห้ามเปิดอ่านไฟล์ .env และ .setup.env
ทำทีละขั้นตามลำดับ ห้ามข้ามขั้น <venv python> หมายถึง .venv\Scripts\python (Windows) หรือ .venv/bin/python (macOS, Linux) เครื่องต้องมี Python 3.12 ขึ้นไปและ Google Chrome
1. ตรวจไฟล์ตั้งค่า: รัน py -3 scripts/env_check.py (Windows) หรือ python3 scripts/env_check.py (macOS, Linux) ถ้ายังไม่มี .env script จะคัดลอก .env.example มาเป็น .env ให้ (ขึ้น CREATED) ถ้าขึ้น MISSING แปลว่าใน .env ไม่มีตัวแปร OPENROUTER_API_KEY หรือยังไม่มีค่า ให้แจ้งฉันในแชทเป็นข้อความสีแดง โดยใช้กล่อง diff ที่บรรทัดขึ้นต้นด้วย "-" แล้วหยุดรอ ห้ามทำขั้นต่อไป ยังไม่ต้องเปิด browser และปิดท้ายข้อความด้วยประโยคว่า หากใส่แล้ว ให้พิมพ์คำว่า "ทำต่อ" แบบนี้:
   ```diff
   - 🔴 ยังไม่มี OPENROUTER_API_KEY ใน .env: เปิดไฟล์ .env แล้ววาง OpenRouter key ต่อท้าย OPENROUTER_API_KEY= แล้วบันทึกไฟล์ (ห้ามวาง key ในแชท)
   ```
   หากใส่แล้ว ให้พิมพ์คำว่า "ทำต่อ"
   เมื่อฉันพิมพ์ "ทำต่อ" (หรือคำที่สะกดใกล้เคียง หรือบอกว่าใส่แล้ว) ให้รัน env_check.py ซ้ำ ถ้าขึ้น OK: OPENROUTER_API_KEY is set จึงไปขั้นที่ 2 ถ้ายังขึ้น MISSING ให้แจ้งสีแดงแบบเดิมแล้วหยุดรออีกครั้ง
2. ถ้ายังไม่มี .venv ในโฟลเดอร์นี้ ให้สร้าง (Windows: py -3.12 -m venv .venv / macOS, Linux: python3 -m venv .venv) แล้วติดตั้ง: <venv python> -m pip install -r requirements-setup.txt
3. เปิด browser ให้ login และตรวจ: รัน <venv python> scripts/open_logins.py --no-wait ซึ่งเปิดหน้าต่าง Chrome ของโปรเจคขึ้นมาบนหน้าจอและเปิดค้างไว้ แถบที่ 1 คือหน้า login LINE Official Account Manager แถบที่ 2 คือหน้า login Dify (ถ้าเปิดอยู่แล้วจะใช้แถบเดิม) แล้วบอกว่าแต่ละระบบ login แล้ว (signed in) หรือยัง (waiting for sign-in) ฉันจะ login ในหน้าต่างนี้เอง ห้ามกรอกอีเมลหรือรหัสผ่านแทนฉัน ห้ามปิดแถบหรือปิด Chrome
4. ถ้าขึ้น WAITING แปลว่ายังมีระบบที่ไม่ได้ login ให้ดูจากผลของ script เองว่าระบบไหนยังไม่ login (บรรทัด WAITING: not signed in: ...) แล้วแจ้งฉันเป็นข้อความสีแดงในกล่อง diff โดยระบุชื่อระบบเหล่านั้น แล้วหยุดรอ ห้ามทำขั้นต่อไป แบบนี้ (ตัวอย่างเมื่อยังไม่ login ทั้งสองระบบ):
   ```diff
   - 🔴 กรุณา login ระบบเหล่านี้ให้ครบก่อน: LINE Official Account Manager (แถบที่ 1), Dify (แถบที่ 2) ในหน้าต่าง Chrome ที่เปิดค้างไว้บนหน้าจอ
   ```
   หากทำแล้ว ให้พิมพ์คำว่า "ทำต่อ"
   เมื่อฉันพิมพ์ "ทำต่อ" (หรือคำที่สะกดใกล้เคียง หรือบอกว่า login แล้ว) ให้รัน open_logins.py --no-wait ซ้ำ (ใช้แถบเดิม ไม่เปิดซ้ำ) ถ้ายังมีระบบที่ไม่ login ให้แจ้งสีแดงเฉพาะระบบที่เหลือแล้วหยุดรออีกครั้ง
5. เมื่อขึ้น DONE (login ครบทุกระบบที่ต้องใช้) ก่อนเริ่มติดตั้งให้รัน <venv python> scripts/setup_status.py ถ้าขึ้นว่ามีการติดตั้งกำลังทำหรือรออยู่ (⏳ / ⏸) ห้ามเริ่มรอบใหม่ซ้อน ให้แจ้งฉันเป็นสีแดงแล้วหยุดรอ เพราะสองรอบใช้ Chrome และ Dify ชุดเดียวกันจะชนกัน ถ้าไม่มีรอบที่ทำอยู่ บอกฉันสั้นๆ ว่าตรวจครบแล้ว แล้วเริ่มติดตั้งอัตโนมัติต่อทันทีโดยไม่ต้องรอฉัน: ทำตาม prompt ใน docs/prompts/start.md คืออ่าน docs/prompts/setup.md (master prompt) แล้วทำตามทีละขั้น รัน scripts/auto_setup.py ผ่านเครื่องมือรันคำสั่ง ห้ามทำเองด้วย browser ของคุณ เฝ้าดูสถานะจนจบ แล้วสรุปเป็นตาราง ผ่าน/ไม่ผ่าน ตามรูปแบบในไฟล์นั้น ห้ามเริ่มขั้นนี้ถ้ายังไม่ขึ้น DONE ระหว่างติดตั้ง ถ้าสถานะขึ้นว่ารอผู้ใช้ login (เช่น WAITING FOR USER: Dify is not signed in) ให้แจ้งสีแดงว่าต้อง login ระบบไหน แล้วรอให้ฉันพิมพ์ "ทำต่อ" ห้าม login แทน ห้ามสั่งทำ task ที่ล้มซ้ำทันทีถ้าตาราง "ปัญหาที่เคยเจอ" ใน setup.md บอกให้รอ ถ้า task ล้มหรือผลทดสอบไม่ถูก ให้แก้เองตามหัวข้อ "4.1 แก้ปัญหาด้วยตนเอง" ใน setup.md แล้วทำต่อด้วย --from <task> ถามฉันเฉพาะเรื่อง login, key หรือการตัดสินใจ
ห้ามแสดงหรือขอค่าลับในแชท รวมถึง OpenRouter key คุยกับฉันเป็นภาษาไทย
````

## สิ่งที่เกิดขึ้น

ขั้นแรกตรวจ `.env` ด้วย `scripts/env_check.py` ถ้าไม่มีตัวแปร `OPENROUTER_API_KEY` หรือยังไม่มีค่า AI แจ้งเตือนเป็นข้อความสีแดงแล้วหยุดรอ ยังไม่เปิด browser ให้วาง key ในไฟล์ `.env` เอง (key ไม่ผ่านแชท) แล้วพิมพ์ "ทำต่อ" AI จะตรวจซ้ำ ผ่านแล้วจึงเปิด Chrome:

| แถบ | หน้า | ถ้ายังไม่ login | ถ้า login แล้ว |
|---|---|---|---|
| 1 | LINE Official Account Manager (`manager.line.biz`) | ค้างที่หน้า login LINE ให้ผู้ใช้ login เอง | แสดงรายชื่อบัญชี LINE OA |
| 2 | Dify (`cloud.dify.ai`) เมนูภาษาไทย | ค้างที่หน้า login Dify ให้ผู้ใช้ login เอง (เช่น Continue with Google) | แสดงหน้าสตูดิโอ |

- Chrome ที่เปิดคือ Chrome ของโปรเจค (โปรไฟล์แยก `%LOCALAPPDATA%\dify-linebot-cards-chrome`) ไม่ใช่ Chrome ปกติของคุณ การ login ถูกจำไว้ รอบหน้าไม่ต้อง login ซ้ำ
- script ไม่กดหรือพิมพ์อะไรในหน้า login รหัสผ่านพิมพ์โดยผู้ใช้เท่านั้น
- แถบและ Chrome เปิดค้างไว้ เมื่อ login ครบ AI เริ่มขั้นติดตั้งใน `docs/prompts/setup.md` ต่อเองทันที โดยใช้ Chrome หน้าต่างเดียวกันนี้ ไม่ต้องวาง prompt อื่นอีก
- คำสั่ง: `<venv python> scripts/open_logins.py [--no-wait] [--timeout 900] [--dify-url URL]` จบด้วย `DONE` (login ครบ, exit 0) หรือ `WAITING: not signed in: <ระบบ>` (ยังรอผู้ใช้, exit 3) AI แจ้งระบบที่ยังไม่ login เป็นสีแดง แล้วรอให้พิมพ์ "ทำต่อ"
