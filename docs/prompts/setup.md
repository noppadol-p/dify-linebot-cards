# Prompt หลัก: ติดตั้งและทดสอบความพร้อม

ไฟล์นี้คือคำสั่งสำหรับ AI ผู้ช่วยที่รันคำสั่งในเครื่องได้ ใช้ได้เหมือนกันทั้ง Claude Desktop (แท็บ Code), Claude Code ใน VS Code และ Codex (Codex Desktop / Codex ใน VS Code อ่าน [AGENTS.md](../../AGENTS.md) ซึ่งชี้มาที่ไฟล์นี้)
ผู้ใช้เริ่มด้วย prompt ใน [START.MD](../../START.MD) ที่โฟลเดอร์หลักของโปรเจค ซึ่งตรวจ `.env` (ต้องมี `OPENROUTER_API_KEY`) และการ login ของ LINE และ Dify ให้ครบก่อน แล้วจึงสั่งให้ทำตามไฟล์นี้ (ผ่าน [start.md](start.md)) ถ้าผู้ใช้วาง start.md ตรงๆ โดยยังไม่ได้ผ่าน START.MD ให้ทำขั้นตรวจของ START.MD ก่อน

---

## เป้าหมาย

ทำให้ปลั๊กอิน LINE Bot (Product Cards) ในโฟลเดอร์นี้พร้อมใช้งานกับ Dify แล้วสรุปผลให้ผู้ใช้เป็นตาราง ผ่าน/ไม่ผ่าน

## กติกาที่ต้องทำตามเสมอ

0. **ทำงานผ่าน script ของโปรเจคเท่านั้น** (สำคัญที่สุด โดยเฉพาะใน Claude Desktop): ทุกขั้นมี script ใน `scripts/` อยู่แล้ว ให้รันด้วย `<venv python> scripts/<ชื่อ>.py` ผ่านเครื่องมือรันคำสั่ง (Terminal / Bash / PowerShell) เสมอ ตามตาราง "task กับ script" ในขั้นที่ 4
   - ห้ามทำขั้นเหล่านี้เองด้วยเครื่องมือ browser ของ AI (Claude in Chrome, browser ในแอป, Playwright MCP, computer use) ห้ามคลิกตั้งค่า Dify / LINE / OpenRouter เองในหน้าเว็บ ห้ามเขียน script ใหม่มาแทน เพราะ script ของโปรเจคจัดการ rate limit, การรอ vector 30 นาที, การ reset, การซ่อนค่าลับ, ภาพประกอบคู่มือ และบันทึกสถานะ (`.setup.status.json`) ไว้แล้ว ทำเองจะเจอปัญหาเดิมที่แก้ไปแล้ว (ดูตาราง "ปัญหาที่เคยเจอ")
   - เครื่องมือ browser ของ AI ใช้ได้แค่**ดู**หน้าต่าง Chrome ของโปรเจคตอน task ค้าง (กติกาข้อ 9) และห้ามเปิด Chrome อีกตัวด้วยโปรไฟล์ของโปรเจค
   - ถ้ารันคำสั่งไม่ได้ (เช่น เปิดในแท็บ Chat ที่ไม่มีเครื่องมือรันคำสั่ง) ให้บอกผู้ใช้เปิดโปรแกรมที่รันคำสั่งได้ (Claude Desktop **แท็บ Code**, Claude Code ใน VS Code หรือ Codex) แล้วเลือกโฟลเดอร์โปรเจคนี้ อย่าทำต่อด้วยวิธีอื่น
   - ใช้ "วิธีสำรอง" ท้ายไฟล์เฉพาะเมื่อ script ใช้ไม่ได้จริงและแจ้งผู้ใช้แล้วเท่านั้น
1. ห้ามแสดง คัดลอก หรือขอให้ผู้ใช้พิมพ์ค่าลับในแชท ได้แก่ REMOTE_INSTALL_KEY, Channel Secret, Channel Access Token ให้สคริปต์เขียนลงไฟล์เอง หรือให้ผู้ใช้วางค่าลงไฟล์/หน้าเว็บเอง ห้ามเปิดอ่านไฟล์ `.env` และ `.setup.env`
2. ห้าม commit หรืออัปโหลดไฟล์ `.env` และ `.setup.env`
3. ทำทีละขั้น ถ้าขั้นไหนไม่ผ่าน ให้แก้ตามคำแนะนำแล้วตรวจซ้ำ ถ้าต้องให้ผู้ใช้ทำอะไร ให้บอกสั้นๆ ทีละข้อ แล้วรอ
4. คุยกับผู้ใช้เป็นภาษาไทยเสมอ ยกเว้นคำศัพท์ทางเทคนิคที่จำเป็น (เช่น API Key, Webhook, Chatflow) ใช้คำง่าย ผู้ใช้อาจไม่ใช่โปรแกรมเมอร์หรือเป็นนักเรียน
5. การรัน prompt นี้ทุกครั้งคือการ reset: ถ้าพบข้อมูลหรือการตั้งค่าเดิมจากรอบก่อน (ข้อมูลที่ดึงจากเว็บใน `docs/knowledge/jongstit/products/` และ `categories/`, Knowledge, แอป Chatflow, ปลั๊กอิน, Endpoint ใน Dify) ให้ลบทิ้งแล้วสร้างใหม่ทั้งหมด ยกเว้นผู้ใช้บอกเองว่า "ทำต่อจากระบบเดิม" จึงเก็บของเดิมไว้และทำต่อ การ login ใน Chrome, API Key ที่ผู้ใช้มีอยู่แล้ว และเอกสารบริษัทที่คนเขียนใน `docs/knowledge/jongstit/company/` ไม่นับเป็นข้อมูลที่ต้องลบ การ reset หรือสร้างระบบใหม่ต้องลบของเก่าออกให้หมด ไม่ใช่แค่ชื่อที่ตรงกับรอบล่าสุด: แอปและ Knowledge ใน Dify ทุกตัวที่ชื่อขึ้นต้นด้วยชื่อร้าน (`LINE_DISPLAY_NAME` เช่น "Jong Stit สินค้า" ของเวอร์ชันเก่า), ปลั๊กอินของเราและ Endpoint ทั้งหมด, credential ของโมเดลที่เราเพิ่ม เพราะของค้างกินโควตาของแพ็กเกจฟรี (พื้นที่ vector, จำนวนเอกสาร) ทำให้ขั้นต่อไปล้ม ถ้าผู้ใช้สั่งให้ "ลบทุกอย่างบน Dify" (รวมของที่ระบบนี้ไม่ได้สร้าง เช่น plugin LINE ตัวเก่า) ใช้ `<venv python> scripts/dify_setup.py --wipe-all` (ลบแอป Knowledge endpoint และ plugin ทั้งหมดใน workspace ไม่แตะบัญชี สมาชิก LINE OA และ `.env`) ห้ามใช้เองโดยผู้ใช้ไม่ได้สั่ง แล้วเริ่ม `auto_setup.py` ใหม่หลังการอัปโหลด Knowledge ครั้งล่าสุดครบ 30 นาที ตรวจว่าลบหมดจริงด้วย `<venv python> scripts/dify_setup.py --inventory` (แสดงจำนวนและชื่อแอป Knowledge endpoint plugin และ credential ของโมเดล ไม่แสดงคีย์) ทุกบรรทัดต้องเป็น 0
6. OpenRouter API Key: รัน `scripts/openrouter_key.py` ก่อนตั้งค่า Dify ลำดับการเลือก key: `OPENROUTER_API_KEY` ใน `.env` (key ของผู้ใช้ START.MD บังคับให้มี) ถ้าใช้ได้ใช้ทันที ถ้าใช้ไม่ได้ให้หยุดแล้วแจ้งผู้ใช้ ถ้า `.env` ไม่มี key จึงดู `.setup.env` ถ้ามี key ที่ใช้ได้ ให้ใช้ key นั้น ถ้าไม่มี key (หรือว่าง/ใช้ไม่ได้) และยังไม่ได้ login OpenRouter ระบบจะพาสมัครสมาชิก/login ทันทีด้วย Google โดยเลือกบัญชี Gmail บัญชีแรกในหน้าเลือกบัญชี แล้วสร้าง key ชื่อ `linebot-cards` เขียนลง `.setup.env` เอง (ไม่แสดง key ในแชท) ถ้า Chrome ยังไม่มีบัญชี Google เลย ให้บอกผู้ใช้ login Gmail ในหน้าต่าง Chrome ครั้งเดียว key ที่ไม่มีเครดิตใช้ได้ ระบบจะเลือกโมเดลฟรีให้
7. ทำงานอัตโนมัติต่อเนื่อง: ใช้ `scripts/auto_setup.py` รันทุกขั้นต่อกัน (ดึงข้อมูลสินค้า → OpenRouter → Dify) แต่ละขั้นตรวจก่อนว่าแพลตฟอร์มนั้น login อยู่แล้วหรือยัง ถ้า login แล้วให้ทำขั้นต่อไปทันที ไม่ต้องถามหรือรอผู้ใช้ ฝั่ง OpenRouter ระบบกดปุ่มเอง (Sign in, Continue with Google, เลือกบัญชี Gmail บัญชีแรก, ยืนยันสิทธิ์) ผู้ใช้แค่นั่งดู ยกเว้นกรอกอีเมลและรหัสผ่าน Google ครั้งแรกครั้งเดียวในหน้าต่าง Chrome ถ้าโปรไฟล์ยังไม่เคย login ส่วน Dify ระบบไม่ login ให้อัตโนมัติ: START.MD ตรวจว่า LINE และ Dify login ครบก่อนเริ่มติดตั้ง ถ้า Dify หลุด login ระหว่างทาง script จะรอและขึ้น `WAITING FOR USER: Dify is not signed in` (ตัวติดตามสถานะขึ้นว่ารอผู้ใช้) ให้แจ้งผู้ใช้เป็นข้อความสีแดงให้ login Dify ในแถบ Dify ของ Chrome เอง ห้ามกด login แทน
8. แบ่งงานเป็น task: `auto_setup.py` มี 11 task (`crawl`, `openrouter`, `knowledge-check`, `line`, `dify-reset`, `dify-models`, `dify-knowledge`, `dify-app`, `dify-plugin`, `dify-endpoint`, `line-webhook`) task ที่เสร็จแล้วบันทึกใน `.setup.progress.json` ถ้า task ไหนพัง สคริปต์จะหยุดและบอกคำสั่งทำต่อ เช่น `auto_setup.py --from dify-knowledge` ให้แก้ปัญหาแล้วทำต่อจาก task นั้น ไม่ต้องเริ่มใหม่ทั้งหมด (`--continue` ทำต่อจาก task แรกที่ยังไม่เสร็จ, `--only <task>` ทำ task เดียวซ้ำ, `--list` ดูสถานะ) แต่ละ task ลบของที่ตัวเองสร้างค้างไว้ก่อนทำใหม่ จึงสั่งซ้ำได้ปลอดภัย การทำต่อจาก task ที่พังในรอบเดียวกันไม่ใช่การ reset ตามข้อ 5
9. main agent ต้องเฝ้าดู task ที่กำลังทำไม่ให้ค้าง: รัน `auto_setup.py` แบบเบื้องหลัง แล้วอ่าน output เป็นระยะ (อย่างน้อยทุก 1-2 นาที) ถ้าเห็น `STALLED:` (ไม่มี output นาน 3 นาที) หรือ output ไม่ขยับ ให้แจ้งผู้ใช้ทันทีว่าค้างอยู่ที่ task ไหน ขั้นไหน แล้วดำเนินการแทนให้ได้: ดูหน้าต่าง Chrome ว่าติดหน้าอะไร (ปุ่มที่ต้องกด, popup, หน้า error, 429) จัดการเองถ้าทำได้ ถ้าแก้ไม่ได้ให้หยุดรอบนั้นแล้วสั่ง `auto_setup.py --from <task>` ใหม่ ห้ามปล่อยให้ค้างเงียบ ถ้าต้องให้ผู้ใช้ช่วย (เช่น กรอกรหัสผ่าน Google) ให้บอกสั้นๆ ว่าต้องทำอะไรในหน้าต่างไหน
10. ห้ามกดปุ่ม login ซ้ำรัวๆ: ถ้าเว็บแจ้ง 429 / Too many requests ให้รอ (สคริปต์รอเอง 60 วินาทีขึ้นไป) ห้ามสั่งรันใหม่ทันที
11. ไฟล์ สคริปต์ และข้อมูลทั้งหมดใช้ encoding UTF-8 เสมอ (อ่าน/เขียนไฟล์ต้องระบุ `encoding="utf-8"`, task ทุกตัวรันด้วย `PYTHONUTF8=1`) เพื่อไม่ให้ภาษาไทยเป็นตัวอ่านไม่ออกบน Windows
12. ห้ามใช้โมเดลอื่นที่ไม่ได้กำหนด: ใช้เฉพาะโมเดลที่ระบุใน `.env` (`OPENROUTER_LLM_MODEL`, `OPENROUTER_EMBEDDING_MODEL`, `OPENROUTER_FREE_LLM_MODELS`, `OPENROUTER_FREE_EMBEDDING_MODELS` ค่าเริ่มต้นอยู่ใน `.env.example`) ห้ามเลือกโมเดลอื่นเอง ห้ามสลับ key ที่มีเครดิตไปใช้โมเดลฟรี ถ้าโมเดลในรายการใช้ไม่ได้ ให้หยุดแล้วแจ้งผู้ใช้ ถ้าจะเปลี่ยนโมเดลต้องให้ผู้ใช้แก้ใน `.env` เอง
13. ต้องมีตัวติดตามสถานะเสมอขณะสั่งงาน: `auto_setup.py` เขียนสถานะลง `.setup.status.json` ทุกบรรทัด ดูได้ด้วย `<venv python> scripts/setup_status.py` (หรือ `--watch`, `--json`) ซึ่งบอกว่าอยู่ task ไหน ความคืบหน้า เวลาที่เหลือ และแยกได้ว่า กำลังทำ / รอตามแผน (rate limit) / รอผู้ใช้ทำอะไร / ค้าง / โปรแกรมหยุดไปเงียบๆ / ล้มพร้อมสาเหตุที่รู้จักและคำสั่งทำต่อ main agent ต้องเรียกดูสถานะเป็นระยะ (ทุก 1-2 นาที) และรายงานผู้ใช้สั้นๆ แม้ไม่มีอะไรเปลี่ยน เพื่อไม่ให้งานค้างโดยผู้ใช้ไม่รู้ตัว
14. งานที่ไม่ต้องรอกันให้ทำคู่ขนานเพื่อให้เสร็จเร็ว: ปล่อย sub agent หรือเปิดแท็บ browser ใหม่ (ใน Chrome ตัวเดียวกัน) ทำงานที่ไม่ขึ้นต่อกันพร้อมกันได้ เช่น ดึงข้อมูลสินค้าระหว่างสร้าง OpenRouter key, ตั้งค่า LINE ระหว่างรอ Dify ทำ index, เขียนคู่มือระหว่างระบบรัน ข้อควรระวัง: โปรไฟล์ Chrome ของโปรเจคเปิดได้ทีละโปรเซส ระบบจึงเปิด Chrome ตัวเดียว (พอร์ต `127.0.0.1:9333`) ทุก script ต่อเข้า Chrome ตัวนี้แล้วเปิดแท็บของตัวเองต่างโดเมนกัน (Dify / LINE / OpenRouter) แตะเฉพาะแท็บของตัวเอง Chrome เปิดค้างไว้จนทุก task เสร็จ (auto_setup ปิดให้ตอนจบ) ห้ามปิด Chrome ระหว่างทาง และห้ามเปิดอีกโปรเซสด้วยโปรไฟล์เดียวกัน และงานที่ใช้ผลของงานก่อนหน้า (เช่น endpoint ต้องรอแอปและ plugin) ต้องรอตามลำดับ
15. ไฟล์ตั้งค่ามี 2 ไฟล์ (ไม่ขึ้น git ทั้งคู่): `.env` (ต้นแบบคือ `.env.example`) เก็บเฉพาะค่าที่ผู้ใช้ตั้งเอง ได้แก่ `LINE_DISPLAY_NAME`, `LINE_CHANNEL_NAME` (ว่าง = ใช้ `LINE_DISPLAY_NAME`), `LINE_OA_*`, OpenRouter key ของผู้ใช้เอง และรายชื่อโมเดล ส่วน `.setup.env` เก็บค่าที่ script ได้มาหรือสร้างเอง ได้แก่ `LINE_CHANNEL_ID`, `LINE_CHANNEL_SECRET`, `LINE_CHANNEL_ACCESS_TOKEN`, `LINE_WEBHOOK_URL`, Host/Port/Key ของ remote debug, OpenRouter key ที่ระบบสร้าง ถ้าผู้ใช้ใส่ค่าเดียวกันใน `.env` ค่าใน `.env` ชนะ ห้ามเขียนค่าที่ระบบสร้างลง `.env` ระบบส่งค่า LINE ต่อให้ Dify และ LINE เอง ห้ามวางค่าเหล่านี้ในแชท ฝั่ง LINE ใช้ channel ที่ชื่อตรงกับ `LINE_CHANNEL_NAME`/`LINE_DISPLAY_NAME` ถ้าไม่มีจึงสร้าง Official Account ชื่อนี้ครั้งเดียวแล้วใช้ซ้ำ ด้วย `LINE_OA_EMAIL` (ว่าง = Gmail บัญชีแรกที่ login ใน Chrome), `LINE_OA_COMPANY` (เป็นชื่อ provider ใน LINE Developers ด้วย), `LINE_OA_CATEGORY_GROUP`, `LINE_OA_CATEGORY` ห้ามแตะ OA อื่นที่ชื่อไม่ตรง (เช่น "Jong Stit Demo") (ไม่สร้างใหม่ทุกครั้งที่ reset เพื่อไม่ให้เพื่อนและ QR หาย)
16. **เตรียมไฟล์ Knowledge ให้พร้อมก่อน แล้วอัปโหลดเข้า Dify ครั้งเดียว**: ห้ามอัปโหลดเข้า Dify เพื่อลองผล ห้ามลบแล้วอัปโหลดซ้ำเพื่อแก้คุณภาพคำตอบ (Dify ฟรีจองพื้นที่ vector ไว้ 30 นาทีต่อการอัปโหลดแต่ละครั้ง อัปโหลดซ้ำติดกัน 2-3 ครั้งจะเกิน 50 MB แล้วต้องรอ 31 นาที ระหว่างนั้นบอตตอบไม่ได้) ถ้าจะแก้ข้อมูล: แก้ที่ `docs/knowledge/jongstit/` (หรือ crawl ใหม่) → รัน `auto_setup.py --only knowledge-check` จนผ่าน (สร้างไฟล์ใน `docs/knowledge/dify/` + ตรวจ + ลองค้นในเครื่อง ถ้าคำถามทดสอบไม่เจอสิ่งที่ควรเจอ ให้แก้ไฟล์แล้วตรวจซ้ำ ไม่เสียโควตา Dify) → จึงรัน `--from dify-knowledge` ครั้งเดียว ห้ามแก้ไฟล์ใน `docs/knowledge/dify/` เอง (สร้างจาก script) คำถามทดสอบอยู่ใน `TESTS` ของ `scripts/knowledge_check.py` เพิ่มได้เมื่อพบคำถามที่บอตตอบไม่ดี ถ้าเพิ่งมีการอัปโหลดหรือเพิ่งเจอ `Vector storage is estimated ...` ต้องรอให้ครบ 30 นาทีนับจากการอัปโหลดครั้งล่าสุดก่อนสั่ง `--from dify-knowledge` (ดูเวลาใน `screenshot/setup/<รอบ>/log.txt` บรรทัด `added file` ล่าสุด)
17. **หยุดรอผู้ใช้ทุกครั้งที่ถึง "จุดหยุด"** (ตารางด้านล่าง) ไม่ว่าจะใช้ Claude Desktop, Claude Code ใน VS Code หรือ Codex: แจ้งเป็นข้อความสีแดงในกล่อง diff แล้วหยุด ห้ามทำขั้นต่อไปจนกว่าผู้ใช้พิมพ์ "ทำต่อ"

## จุดหยุดรอผู้ใช้ (ใช้เหมือนกันทุกโปรแกรม)

เมื่อเจอสัญญาณในตารางนี้ ให้ทำ 4 อย่างตามลำดับ แล้ว**จบคำตอบรอบนั้นทันที**:
1. แจ้งเป็นข้อความสีแดง: กล่อง ```` ```diff ```` ที่ทุกบรรทัดขึ้นต้นด้วย `-` บอกสั้นๆ ว่าผู้ใช้ต้องทำอะไร ที่ไหน (แถบไหนของ Chrome / ไฟล์ไหน)
2. หยุด: ห้ามเรียกเครื่องมือหรือรันคำสั่งอื่นต่อ ห้ามเริ่มขั้นถัดไป ห้ามเดาว่าผู้ใช้ทำเสร็จแล้ว ห้ามรอแบบวนเช็กเอง (sleep / poll) แทนการหยุด ถ้า `auto_setup.py` รันเบื้องหลังอยู่ ปล่อยให้รันต่อ (script รอผู้ใช้เอง) ไม่ต้องหยุดโปรเซส
3. ปิดท้ายด้วยประโยคนี้ (บรรทัดสุดท้ายของคำตอบ นอกกล่อง diff): หากทำแล้ว ให้พิมพ์คำว่า "ทำต่อ"
4. เมื่อผู้ใช้พิมพ์ "ทำต่อ" (หรือคำที่สะกดใกล้เคียง หรือบอกว่าทำแล้ว) ให้รันคำสั่งตรวจในคอลัมน์ "หลังพิมพ์ ทำต่อ" ผ่านแล้วจึงไปขั้นถัดไป ยังไม่ผ่านให้แจ้งสีแดงแบบเดิมเฉพาะสิ่งที่เหลือ แล้วหยุดอีกครั้ง

ตัวอย่าง:
```diff
- 🔴 กรุณา login Dify ในแถบ Dify ของหน้าต่าง Chrome ที่เปิดค้างไว้ (ระบบไม่ login ให้อัตโนมัติ)
```
หากทำแล้ว ให้พิมพ์คำว่า "ทำต่อ"

| # | ขั้น | สัญญาณ (จาก output หรือ `setup_status.py`) | ผู้ใช้ต้องทำ | หลังพิมพ์ "ทำต่อ" |
|---|---|---|---|---|
| 1 | START.MD ขั้น 1 | `env_check.py` ขึ้น `MISSING:` | วาง OpenRouter key ใน `.env` เอง (ไม่ใช่ในแชท) | รัน `env_check.py` ซ้ำ ต้องขึ้น `OK` |
| 2 | START.MD ขั้น 3-4 | `open_logins.py --no-wait` ขึ้น `WAITING: not signed in: <ระบบ>` | login ระบบที่ระบุในหน้าต่าง Chrome | รัน `open_logins.py --no-wait` ซ้ำ ต้องขึ้น `DONE` |
| 3 | START.MD ขั้น 5 | `setup_status.py` ขึ้น ⏳ / ⏸ (มีรอบติดตั้งทำอยู่) | รอรอบเดิมจบ หรือบอกให้หยุดรอบเดิม | รัน `setup_status.py` ซ้ำ |
| 4 | ระหว่างติดตั้ง | `WAITING FOR USER: Dify is not signed in` | login Dify ในแถบ Dify ของ Chrome | รัน `setup_status.py` ถ้ายังทำต่ออยู่ (⏳) เฝ้าต่อ ถ้า dead / failed ทำต่อ `--from <task>` |
| 5 | ระหว่างติดตั้ง (task `openrouter`) | `google: waiting for the user to sign in` | กรอกอีเมล/รหัสผ่าน Google ในหน้าต่าง Chrome | เหมือนข้อ 4 |
| 6 | ระหว่างติดตั้ง (task `line`) | `LINE: reCAPTCHA asks for a check` | ทำ reCAPTCHA ในแถบ LINE (ระบบรอ 5 นาที) | เหมือนข้อ 4 |
| 7 | task ล้มด้วยเรื่องที่ AI ทำแทนไม่ได้ (4.1 ข้อ 5) | เช่น `OPENROUTER_API_KEY ... does not work`, ต้องเติมเครดิต, ต้องตัดสินใจลบของที่ไม่ใช่ของโปรเจค | แก้ `.env` / เติมเครดิต / ตอบการตัดสินใจ | ทำต่อ `--from <task>` |
| 8 | ขั้น 5 ทดสอบจริง | `ALL TASKS DONE` | แอดเพื่อน LINE OA แล้วพิมพ์ `มีสินค้าแนะนำไหม` แล้วบอกผลในแชท | ถ้าผลไม่ถูก แก้ตามขั้น 5 ถ้าถูกสรุปผล (หรือไปขั้น 6 ถ้าเป็นโหมดคลาส) |
| 9 | ขั้น 6 แบบฝึกหัดคลาส ก่อนอัปโหลด | `STOP FOR USER: class exercise` | ถามบอตใน LINE ด้วยคำถาม FAQ (เช่น `ขอผ้าตัวอย่างได้ไหม`) แล้วจดคำตอบไว้ | รัน `class_check.py --open` แล้วไปข้อ 10 |
| 10 | ขั้น 6 อัปโหลด FAQ | `class_check.py --open` ขึ้น `OPEN:` | อัปโหลด `docs/knowledge/dify/class/faq.md` เข้า Knowledge เองในแถบ Dify ตามขั้น 6 | รัน `class_check.py` |
| 11 | ขั้น 6 ตรวจ | `class_check.py` ขึ้น `NOT YET:` | แก้ตามข้อความ (รอ index, ตั้งค่า chunk, เปิดเอกสาร) | รัน `class_check.py` ซ้ำ |
| 12 | ขั้น 6 ทดสอบหลังอัปโหลด | `class_check.py` ขึ้น `DONE:` | ถามบอตใน LINE ด้วยคำถามเดิมอีกครั้ง แล้วเทียบคำตอบ | สรุปผล |

## ขั้นตอน

### 1. ตรวจว่าอยู่ในโฟลเดอร์โปรเจค
ต้องเห็นไฟล์ `manifest.yaml` และโฟลเดอร์ `scripts/` ถ้าไม่เห็น ให้ถามผู้ใช้ว่าแตกไฟล์ไว้ที่ไหน
หรือดาวน์โหลดจาก https://github.com/noppadol-p/dify-linebot-cards

### 2. เตรียม Python
- ต้องเป็น Python 3.12 ขึ้นไป ถ้าไม่มี ให้บอกผู้ใช้ติดตั้งจาก https://www.python.org/downloads/ แล้วรอ
- สร้าง `.venv` ในโฟลเดอร์โปรเจค
  - Windows: `py -3.12 -m venv .venv` แล้วใช้ `.venv\Scripts\python`
  - macOS/Linux: `python3 -m venv .venv` แล้วใช้ `.venv/bin/python`
- ติดตั้งแพ็กเกจ: `<venv python> -m pip install -r requirements-setup.txt` (ไฟล์นี้รวม `requirements.txt` ของปลั๊กอิน + playwright, pytest; `requirements.txt` ถูกแพ็กไปกับปลั๊กอิน ห้ามเพิ่มเครื่องมือติดตั้งลงไป)
- ต้องมี Google Chrome ในเครื่อง (สคริปต์ใช้ Chrome โปรไฟล์ของโปรเจคเอง ไม่ยุ่งกับ Chrome ปกติของผู้ใช้)

### 3. (ถ้ามี) API Key ของผู้ใช้เอง
- START.MD ตรวจแล้วว่า `.env` มี `OPENROUTER_API_KEY` (ผู้ใช้วางเองในไฟล์ ห้ามวางในแชท ถ้าไม่มี START.MD แจ้งสีแดงแล้วรอ) ระบบใช้ key นี้ก่อนเสมอ และใช้โมเดลตาม `.env` (`OPENROUTER_LLM_MODEL`, `OPENROUTER_EMBEDDING_MODEL`)
- ถ้าไม่มี ระบบสร้าง key ฟรีให้เอง (ข้อ 6) แต่ key ฟรีใช้โมเดลฟรีได้ประมาณ 50 ครั้งต่อวัน ไม่พอทำ index ข้อมูลสินค้าทั้งหมด ให้แนะนำผู้ใช้เติมเครดิต OpenRouter (เช่น $10) แล้วใส่ key ใน `.env`

### 4. รันระบบอัตโนมัติ
- รัน `<venv python> scripts/auto_setup.py` แบบเบื้องหลัง (ใช้ Dify อื่นเพิ่ม `--dify-url <ที่อยู่ Dify>`)
- เฝ้าดู output ตามกติกาข้อ 9 รายงานผู้ใช้สั้นๆ ทุกครั้งที่ task ผ่าน
- task ทั้งหมด (ภาพทุกหน้าจอและบันทึกอยู่ที่ `screenshot/setup/<รอบ>/` ได้แก่ `journal.md`, `log.txt`):

| # | task | script ที่รัน (auto_setup เรียกให้) | ระบบทำอะไร | ผู้ใช้ต้องทำ |
|---|---|---|---|---|
| 1 | `crawl` | `crawl_jongstit.py` | ดึงข้อมูลสินค้า (ภาษาไทย) จาก https://dev.jongstit.com ลง `docs/knowledge/jongstit/` | ไม่ต้อง |
| 2 | `openrouter` | `openrouter_key.py` | ใช้ key ใน `.env` ถ้ามี ไม่มีก็ login OpenRouter ด้วย Gmail บัญชีแรกแล้วสร้าง key `linebot-cards` | กรอกรหัส Google ครั้งแรกครั้งเดียว (ถ้าโปรไฟล์ไม่เคย login) |
| 3 | `knowledge-check` | `knowledge_check.py` | สร้างไฟล์ format สำเร็จสำหรับ Dify ใน `docs/knowledge/dify/` (1 ช่วงระหว่างบรรทัดว่าง = 1 chunk: สินค้า 1 ตัว / คำถาม-คำตอบ 1 ข้อ, มี `recommended.md`) แล้วตรวจในเครื่อง: โครงสร้าง, ขนาด chunk, พื้นที่ vector (< 25 MB) และลองค้นด้วยคำถามทดสอบด้วยโมเดล embedding ตัวเดียวกับ Dify ผ่านแล้วจึงเขียน `.checked` (โหมดคลาส: FAQ สร้างไว้ที่ `docs/knowledge/dify/class/faq.md` แยกจากชุดอัปโหลด) | ไม่ต้อง |
| 4 | `line` | `line_setup.py` | หา LINE OA ชื่อ `LINE_CHANNEL_NAME`/`LINE_DISPLAY_NAME` ถ้าไม่มีสร้างใหม่ครั้งเดียว (อีเมล `LINE_OA_EMAIL` ว่าง = Gmail บัญชีแรกที่ login ใน Chrome) เปิด Messaging API ใต้ provider `LINE_OA_COMPANY` อ่าน Channel ID / secret ออก access token เขียนลง `.setup.env` | ทำ reCAPTCHA ถ้า LINE ขอ |
| 5 | `dify-reset` | `dify_setup.py --only reset` | ตรวจว่า Dify login อยู่ (ไม่ login ให้เอง ถ้าหลุดจะรอผู้ใช้ login) แล้วลบแอป Knowledge plugin endpoint และ credential เดิม | ไม่ต้อง |
| 6 | `dify-models` | `dify_setup.py --only models` | ติดตั้ง plugin OpenRouter ลบค่าเก่าที่ค้าง ใส่ key ให้โมเดลที่กำหนดใน `.env` และใส่ key ระดับผู้ให้บริการชื่อ `linebot-cards` (ไม่มี = bot ตอบ "Sorry, something went wrong") | ไม่ต้อง |
| 7 | `dify-knowledge` | `dify_setup.py --only knowledge` | อัปโหลดเฉพาะไฟล์ใน `docs/knowledge/dify/` ที่ผ่าน `knowledge-check` แล้ว (ไม่ผ่านหรือแก้หลังตรวจ = ไม่อัปโหลด) สร้าง Knowledge จากไฟล์แรก แล้วเพิ่มทีละไฟล์ (Dify ฟรีไม่ให้อัปโหลดหลายไฟล์พร้อมกัน และจำกัดจำนวนครั้งต่อนาที ระบบเว้นระยะและรอเอง) รอ index จนครบ (ไฟล์ใน `class/` ไม่ถูกอัปโหลด) | ไม่ต้อง (ใช้เวลาหลายนาที) |
| 8 | `dify-app` | `dify_setup.py --only app` | import Chatflow (Start มี `displayName` และ `img`, Knowledge Retrieval → LLM → Answer) แล้ว Publish | ไม่ต้อง |
| 9 | `dify-plugin` | `dify_setup.py --only plugin` | สร้างไฟล์ `.difypkg` แล้วติดตั้ง plugin LINE Bot แบบถาวร | ไม่ต้อง |
| 10 | `dify-endpoint` | `dify_setup.py --only endpoint` | สร้าง Endpoint ใส่ Channel Secret / Access Token จาก `.setup.env` เขียน `LINE_WEBHOOK_URL` ลง `.setup.env` | ไม่ต้อง |
| 11 | `line-webhook` | `line_setup.py --webhook` | ตั้ง Webhook URL ใน LINE เป็น Dify endpoint เปิด Use webhook แล้วทดสอบ (verify) | ไม่ต้อง |

- สั่งทั้งหมดด้วย `auto_setup.py` คำเดียว ไม่ต้องรันทีละ script เอง (ยกเว้นทำ task เดียวซ้ำด้วย `auto_setup.py --only <task>`)
- ถ้าหยุดกลางทาง สคริปต์บอกคำสั่งทำต่อ เช่น `auto_setup.py --from dify-knowledge` ให้แก้แล้วทำต่อ ไม่ต้องเริ่มใหม่

### 4.1 แก้ปัญหาด้วยตนเอง (ทำเองก่อน ไม่โยนให้ผู้ใช้)
เมื่อ task ล้ม ค้าง หรือผลไม่ถูก ให้ AI แก้เองตามลำดับนี้ แล้วรายงานผู้ใช้สั้นๆ ว่าเจออะไรและแก้อย่างไร
1. ดูสาเหตุ: `<venv python> scripts/setup_status.py` (บอกสถานะ สาเหตุที่รู้จัก และคำสั่งทำต่อ) แล้วอ่านท้าย `screenshot/setup/<รอบ>/log.txt` และภาพล่าสุดของ task นั้น
2. เทียบกับตาราง "ปัญหาที่เคยเจอและระบบจัดการเองแล้ว" ด้านล่าง ถ้าตรง ทำตามคอลัมน์ "ระบบทำอะไร" แล้วรัน `auto_setup.py --from <task>` (หรือ `--only <task>` ถ้าแก้ task เดียว) ทุก task ลบของค้างของตัวเองก่อน จึงรันซ้ำได้
3. ถ้าไม่ตรงกับตาราง: ตรวจหน้าจอ Chrome ของโปรเจค (แท็บของ task นั้น) หาสาเหตุ แก้ที่ script ใน `scripts/` เพิ่ม unit test รัน `<venv python> -m pytest tests -q` ให้ผ่าน แล้วทำต่อด้วย `--from <task>`
4. ปัญหาใหม่ทุกเรื่องที่แก้ได้ ให้เพิ่มแถวในตารางด้านล่าง (อาการ / สาเหตุ / ระบบทำอะไร พร้อมวันที่) และอัปเดต `docs/manual/README.md` หัวข้อ 9 ถ้าผู้ใช้อาจเจอ เพื่อให้รอบถัดไปไม่เจออีก
5. หยุดถามผู้ใช้เฉพาะเรื่องที่ AI ทำแทนไม่ได้หรือไม่ควรทำ:
   - login (Dify, LINE, รหัส Google) หรือใส่ key ใน `.env`
   - การตัดสินใจ: ลบของที่ไม่ใช่ของโปรเจค, เปลี่ยนโมเดลนอกรายการใน `.env`, จ่ายเงิน/เติมเครดิต
   - error `Vector storage is estimated ...` ห้ามลองซ้ำทันที (ระบบรอ 31 นาทีเอง)
6. ห้ามวนกด login ซ้ำ (HTTP 429) ห้ามอัปโหลด Knowledge เพื่อทดลอง ห้ามแสดงค่าลับระหว่างแก้

### 5. ทดสอบจริง (จุดหยุดข้อ 8)
แจ้งสีแดงให้ผู้ใช้แอดเพื่อน LINE OA แล้วพิมพ์ `มีสินค้าแนะนำไหม` แล้วหยุดรอ "ทำต่อ"
ผลที่ถูกต้อง: ได้ข้อความแนะนำ ตามด้วยการ์ดสินค้าที่มีรูป และการ์ดใบสุดท้าย **More** แตะแล้ว bot ตอบสินค้าชุดถัดไป (LINE ส่ง `More: <หัวข้อ>` ให้เอง)

ถ้าผลไม่ถูก AI ตรวจและแก้เอง:
- bot ตอบ "Sorry, something went wrong": เปิด Dify > แอป > บันทึก (Logs) ดู error ล่าสุด ถ้าเป็น `Model is not configured` รัน `--only dify-models` แล้วให้ผู้ใช้ทักใหม่ error อื่นเทียบกับตารางด้านล่าง
- bot ไม่ตอบเลย: รัน `--only line-webhook` (ตั้ง webhook และ verify ใหม่) ตรวจว่า endpoint ใน Dify เปิดอยู่ และ Greeting / Auto-reply ใน OA Manager ปิดอยู่
- ตอบแต่ไม่มีการ์ด: ตรวจว่า LLM prompt ในแอปตรงกับ `docs/prompts/dify-llm-prompt.md` และ Knowledge มีสินค้า (`--only knowledge-check` ดูผล preview)

### 6. แบบฝึกหัดในคลาส: ผู้เรียนอัปโหลด FAQ เอง (เฉพาะ `CLASS_MODE=1` ใน `.env`)
โหมดคลาส: ทุกคนติดตั้งอัตโนมัติไปพร้อมกันจนจบขั้น 5 แต่ระบบเก็บเอกสารคำถามที่พบบ่อย (`docs/knowledge/jongstit/company/คำถามที่พบบ่อย.md`) ไว้ไม่อัปโหลด สร้างเป็น `docs/knowledge/dify/class/faq.md` (ตรวจแล้วใน `knowledge-check`) ให้ผู้เรียนอัปโหลดเองเข้า Knowledge เดิม แล้วเห็นว่าบอตตอบได้ดีขึ้น auto_setup จบด้วย `STOP FOR USER: class exercise` (ถ้า `CLASS_MODE` ว่าง ข้ามขั้นนี้ ระบบอัปโหลด FAQ ไปแล้ว) ทำทีละข้อ ทุกข้อเป็นจุดหยุด:
1. (จุดหยุด 9) ให้ผู้เรียนถามบอตใน LINE: `ขอผ้าตัวอย่างได้ไหม`, `ซื้อผ้าปลีกจำนวนน้อยได้ไหม`, `มีผ้าคอตตอน 100% ไหม` แล้วจดคำตอบ (ตอนนี้บอตยังไม่รู้คำตอบเหล่านี้)
2. รัน `<venv python> scripts/class_check.py --open` (เปิดหน้าเอกสารของ Knowledge ในแถบ Dify ค้างไว้) แล้ว (จุดหยุด 10) แจ้งสีแดงให้ผู้เรียนอัปโหลดเอง:
   - กด **เพิ่มไฟล์** (Add file) เลือก `docs/knowledge/dify/class/faq.md`
   - ตั้งค่า chunk แบบกำหนดเอง: ตัวคั่น `\n\n`, ความยาวสูงสุด `600`, ซ้อนทับ `0` (1 chunk = คำถาม-คำตอบ 1 ข้อ) โหมด index และโมเดล embedding ใช้ตามที่ Knowledge ตั้งไว้แล้ว
   - เอาติ๊ก **ลบ URL และที่อยู่อีเมลทั้งหมด** ออก (Dify ติ๊กไว้ให้เอง) ไม่อย่างนั้นลิงก์ใน FAQ เช่น ร้านปลีก taladpha.com จะหายไป บอตให้ลิงก์ไม่ได้
   - กด **บันทึกและประมวลผล** แล้วรอจน index เสร็จ (ไม่ต้อง Publish แอปใหม่ แอปใช้ Knowledge นี้อยู่แล้ว)
3. รัน `<venv python> scripts/class_check.py` ถ้าขึ้น `NOT YET:` (จุดหยุด 11) แจ้งสีแดงตามข้อความแล้วหยุด ถ้าขึ้น `DONE:` ไปข้อ 4 (`WARN:` เรื่องตั้งค่า chunk ให้เล่าให้ผู้เรียนฟังว่าควรตั้งอย่างไร ไม่ต้องอัปโหลดใหม่)
4. (จุดหยุด 12) ให้ผู้เรียนถามคำถามเดิมในข้อ 1 อีกครั้ง เทียบกับคำตอบที่จดไว้ (เช่น ขอผ้าตัวอย่างได้ ติดต่อฝ่ายขาย) แล้วสรุปผล
- อย่าอัปโหลด FAQ แทนผู้เรียน และอย่าสั่ง `--from dify-knowledge` (จะสร้าง Knowledge ใหม่ทั้งชุด) ไฟล์เดียวขนาดเล็ก ไม่ติดโควตา vector ของแพ็กเกจฟรี

## ปัญหาที่เคยเจอและระบบจัดการเองแล้ว

| อาการ | สาเหตุ | ระบบทำอะไร |
|---|---|---|
| OpenRouter ขึ้น 429 / Too many requests ตอน login | กดปุ่ม login ซ้ำเร็วเกินไป | กดแต่ละปุ่มไม่ถี่กว่า 45 วินาที ไม่เกิน 3 ครั้ง และรอ 60 วินาทีขึ้นไปเมื่อเจอ 429 |
| login OpenRouter แล้วแต่ไม่สร้าง key | หน้า Keys ย้ายไป `/workspace-redirect/keys` ปุ่มเป็น "New key" และต้องเลือก Expiration / Credit limit | รู้จักหน้าใหม่ เลือก "No expiration" และ "$50" เอง |
| key ถูกสร้างแต่อ่านค่าไม่ได้ | key แสดงในช่อง input | อ่านจากช่อง input หรือปุ่ม Copy และลบ key ชื่อเดิมที่ค้างก่อนสร้างใหม่ |
| `Credentials validation failed ... 429 ... rate-limited upstream` | โมเดลฟรีมีคนใช้เยอะ | ลองโมเดลฟรีตัวถัดไปในรายการ `OPENROUTER_FREE_LLM_MODELS` ถ้าไม่ว่างทั้งหมดรอ 60 วินาทีแล้วลองใหม่ (ไม่ใช้โมเดลนอกรายการ) |
| `Vector storage is estimated to reach 61 MB ... 50 MB limit` | Dify ฟรีมีพื้นที่ vector 50 MB คิดจาก จำนวน chunk × (มิติ × 8 byte + 3.5 KB) (qwen3 4096 มิติ ≈ 36 KB/chunk ข้อมูล Jongstit ≈ 28 MB) และ Dify จองพื้นที่ของทุกเอกสารที่รับเข้า index ไว้ 30 นาที นับใหม่ทุกครั้งที่อัปโหลด รวมถึง Knowledge เก่าชื่อร้าน (เช่น "Jong Stit สินค้า") ที่กินพื้นที่ | reset ลบ Knowledge เก่าทุกตัวที่ชื่อขึ้นต้นด้วยชื่อร้าน แล้ว**หยุดอัปโหลดอย่างน้อย 30 นาที** (ห้ามลองซ้ำทันที ยอดจองจะยิ่งค้าง) จากนั้นทำต่อ `--from dify-knowledge` ห้ามเปลี่ยนโมเดลเอง |
| อัปโหลด Knowledge ใหม่ซ้ำภายใน 30 นาทีแล้วติด `Vector storage is estimated ...` | แต่ละรอบจองพื้นที่ไว้ 30 นาที รอบใหม่จึงนับซ้อนกับรอบก่อน | ระบบลบ Knowledge ของตัวเองแล้วรอ 31 นาทีเอง (ระหว่างนั้นบอตตอบจาก Knowledge ไม่ได้) ทางที่ดี: ตรวจไฟล์ใน `docs/knowledge/` ให้เรียบร้อยก่อนอัปโหลด และอย่าสั่ง `--from dify-knowledge` ซ้ำติดกัน |
| คำถามกว้างๆ ("มีสินค้าแนะนำไหม") ได้แต่ลิงก์หมวด ไม่มีการ์ด | ไฟล์รายการลิงก์หมวด (`applications.md`, `fabric-types.md`) เป็น chunk สั้นที่คล้ายทุกคำถาม และหน้า `/enduse/` ทุกหน้าเคยชื่อ "สินค้าทั้งหมด" | crawl ตั้งชื่อหมวด `End-Use: <ชื่อ>` และสร้าง `products/recommended.md` (สินค้าแนะนำ 3 รายการต่อชนิดผ้า) ไม่อัปโหลดไฟล์รายการลิงก์หมวด, top_k 8, prompt ข้อ 5 |
| คำตอบใน LINE มี `<think>...</think>` | โมเดลแบบ reasoning (เช่น DeepSeek, GLM) ส่งความคิดมาในคำตอบ | ปลั๊กอินตัด `<think>` ทิ้งก่อนส่ง (`strip_thinking`) และ prompt ข้อ 6 ห้ามเขียนขั้นตอนคิด |
| Chrome ของโปรเจคเปิด Dify แล้วเมนูเป็นภาษาอังกฤษ แต่ผู้ใช้เห็นภาษาไทย | Dify ไม่ได้ใช้ภาษาของบัญชีเอง: อ่าน cookie `locale` แค่หน้าแรกแล้วลบทิ้ง หน้าถัดไปใช้ภาษาของ browser ซึ่ง Chrome ของโปรเจคเป็น en-US (เจอในรอบทดสอบ 2026-12-08: หน้าแรกเป็นไทย ภาพหลังจากนั้นเป็นอังกฤษ) | `dify_console.dify_language` ทำให้ทุกหน้าของโดเมน Dify ใช้ภาษาของบัญชี (`interface_language` เช่น th-TH): ส่ง header `Accept-Language` และตั้ง `navigator.language` เฉพาะโดเมน Dify ทุกครั้งที่ script เปิด Dify ไม่เปลี่ยนภาษาของ Chrome เพราะปุ่ม Google, OpenRouter และ LINE ที่ script กดยังต้องเป็นข้อความเดิม |
| task `line` ขึ้น `STALLED: no output for 180s` ระหว่างเปิด Messaging API แต่จริงๆ ยังทำงานอยู่ | ขั้นเปิด Messaging API มีหลาย dialog ใช้เวลาราว 3 นาทีโดยไม่มีข้อความออกมา auto_setup เลยเข้าใจว่าค้าง | `enable_messaging_api` พิมพ์ความคืบหน้าทุก dialog (`LINE: Messaging API dialog N: confirmed`) จึงไม่ขึ้น STALLED ผิดอีก ถ้ายังขึ้นจริง ให้ดูหน้าต่าง Chrome แถบ LINE |
| `dify-reset` ไม่บอกว่าลบอะไรไปบ้าง | เดิมพิมพ์เฉพาะตอนเจอของเก่า | reset พิมพ์สรุปทุกครั้ง `reset: deleted apps=N, knowledge=N, plugin=N, endpoints=N, credentials=N` (ถ้าไม่มีของเก่าจะต่อท้าย `nothing old was found`) |
| ภาพ `dify-*-done` สำหรับคู่มือมีแต่กล่องเทา / ไอคอนโหลด หรือถ่ายผิดหน้า (เช่น endpoint ได้หน้าผู้ให้บริการโมเดล) | ถ่ายหลังเปิดหน้า 3 วินาทีแบบตายตัว และ Dify ย้ายเมนูไปที่ `/integrations/...` | `show_result` เปิดหน้าของแต่ละ task (`RESULT_PAGES`) แล้ว `browser_util.wait_ready` รอ network ว่าง กล่องเทาหาย และสิ่งที่ต้องเห็น (node ของ workflow, แถวเอกสาร) ก่อนถ่าย ภาพ endpoint เปิดแผงรายละเอียดปลั๊กอินที่ `/integrations/extension` |
| ไฟล์ใน `docs/knowledge/jongstit/products/` และ `categories/` เปลี่ยนใน git ทุกครั้งหลังติดตั้ง | ทุกรอบ crawl เว็บใหม่ (reset) ข้อมูลสินค้าเปลี่ยนตามเว็บ | เลิกเก็บใน git แล้ว (อยู่ใน `.gitignore` ตั้งแต่ 2026-12-08) task `crawl` สร้างใหม่ทุกรอบ ส่วน `company/` ยังอยู่ใน git |
| bot ใน LINE ตอบ "Sorry, something went wrong" และ log ของแอปใน Dify ขึ้น `Model is not configured` (เจอ 2026-12-08) | ปลั๊กอิน OpenRouter 0.4.0 มี `z-ai/glm-5.3-flash` เป็นโมเดลสำเร็จรูปของตัวเอง Dify ใช้ตัวนั้นตอนรันแอป ซึ่งต้องมี key ระดับผู้ให้บริการ (ตัวที่ setup เพิ่มเองมี key แต่ไม่ถูกเลือก) | `dify-models` ใส่ OpenRouter key ระดับผู้ให้บริการด้วย (ชื่อ `linebot-cards`) แก้ระบบที่ติดตั้งไปแล้วด้วย `--only dify-models` |
| ค่าโมเดลของรอบก่อน (เช่น deepseek, nemotron) ยังค้างใน Dify ทั้งที่ reset แล้ว | ตอน reset ปลั๊กอิน OpenRouter ถูกลบไปแล้ว จึงมองไม่เห็นค่าเหล่านั้น พอติดตั้งปลั๊กอินใหม่ค่าเก่าก็กลับมา | `dify-models` ลบค่าที่ชื่อ `linebot-cards` ทันทีหลังติดตั้งปลั๊กอิน ก่อนเพิ่มของใหม่ โดยลบทั้งแถวโมเดลและ credential ของโมเดลนั้น (ลบแค่แถว credential ยังค้าง Dify ยังแสดงชื่อโมเดล `unadded_to_model_list`) และหลังตั้งโมเดลเสร็จ ลบค่าของโมเดลที่ลองแล้วไม่ได้ใช้ (แก้ 2026-12-08) |
| ข้อความ "ทำต่อด้วย" บอกให้รัน `python scripts/auto_setup.py ...` แล้ว error ไม่มีแพ็กเกจ | `python` ของเครื่องไม่ใช่ python ใน `.venv` ของโปรเจค | auto_setup และ setup_status แสดงคำสั่งด้วย python ของ `.venv` (เช่น `.venv\Scripts\python scripts/auto_setup.py --from <task>`) |
| หน้าต่าง Chrome ของโปรเจคหายไปหลังคำสั่งจบ ผู้ใช้ไม่มีที่ให้ login | Claude Desktop / Claude Code ปิดทุกโปรเซสของคำสั่งเมื่อคำสั่งจบ (Windows job) Chrome ที่ script เปิดจึงถูกปิดไปด้วย | `_start_chrome` เปิด Chrome แบบแยกออกจาก job (CREATE_BREAKAWAY_FROM_JOB) หน้าต่างจึงเปิดค้างไว้ให้ login ได้ |
| `dify-knowledge` ล้มด้วย `HTTP 401: Invalid Authorization token` หรือ `Target page, context or browser has been closed` | ผู้ใช้ logout Dify หรือปิด Chrome ระหว่างที่ระบบกำลังอัปโหลด | ห้ามสั่ง `--from dify-knowledge` ซ้ำทันที เพราะแต่ละรอบอัปโหลดและจองพื้นที่ vector ไว้ 30 นาที ให้ผู้ใช้ login Dify ให้ครบ (ตรวจด้วย START.MD) แล้วรอ 30 นาทีหลังการอัปโหลดครั้งล่าสุดก่อน จึงทำต่อ `--from dify-knowledge` ครั้งเดียว ระบบไม่ login Dify ให้อัตโนมัติ |
| ภาพขั้นเปิด Messaging API เห็นความลับแชนแนล (Channel secret) | ภาพขั้นสุดท้ายของการเปิด Messaging API ถ่ายตอนหน้าเว็บแสดง secret ไม่ได้ปิดค่าลับ (ปิดไม่ได้ เพราะ script ต้องอ่าน secret จากหน้าเดียวกันต่อ) | `snap` ไม่ถ่ายภาพเมื่อเห็น secret 32 หลักหรือ token ยาวบนหน้าจอ ภาพที่เห็น secret ให้ลบทิ้ง แล้วออก Channel secret ใหม่ |
| ลบ LINE OA แล้ว แต่ชื่อยังอยู่ในรายชื่อบัญชีของ OA Manager | LINE ลบข้อมูลจริงหลังผ่านไประยะหนึ่ง ระหว่างนั้นบัญชีที่ลบแล้วยังอยู่ในรายการโดยไม่มีเครื่องหมาย ต้องเข้าไปในหน้าบัญชีถึงจะเห็นข้อความ "บัญชีนี้ถูกลบแล้ว" | `find_oa` เปิดหน้าบัญชีทุกตัวที่ชื่อตรงกัน แล้วข้ามบัญชีที่ถูกลบ ถ้าไม่มีบัญชีที่ยังใช้งานได้ ระบบจะสร้าง OA ชื่อเดิมใหม่ |
| สถิติ OpenRouter มีโมเดลที่ไม่ได้ใช้ (เช่น GPT-6 Luna $0.00) | Dify ทดสอบ key ระดับ provider ด้วยโมเดลตั้งต้น | เดิมไม่ใส่ key ระดับ provider แต่ตั้งแต่ 2026-12-08 ต้องใส่ (ดูแถว `Model is not configured`) ผู้ใช้ตัดสินใจแล้ว ค่าทดสอบ key เล็กน้อย ($0.00) ยอมรับได้ |
| `class_check.py` เตือนว่า chunk ยาว 1500 ทั้งที่ผู้เรียนตั้ง 600 (เจอ 2026-12-09) | `/datasets/process-rule` ของ Dify ส่งค่าการแบ่ง chunk ของทั้ง Knowledge (ไฟล์แรก) ไม่ใช่ของเอกสารนั้น | `class_check.py` อ่านค่าจากรายละเอียดเอกสาร (`document_process_rule`) แทน |
| โหมดคลาส: `knowledge-check` ล้มที่ `FAIL 'ขอผ้าตัวอย่างได้ไหม' -> company` (เจอ 2026-12-09) | คำถามทดสอบนี้ต้องหาเจอใน FAQ แต่โหมดคลาสเก็บ FAQ ไว้ให้ผู้เรียนอัปโหลดเอง | ในโหมดคลาส `knowledge_check.py` ข้ามคำถามที่อยู่ใน `CLASS_QUESTIONS` (`tests_for`) คำถามพวกนี้ตรวจด้วย `class_check.py` หลังผู้เรียนอัปโหลด |
| task `line` ล้มที่ `Page.goto: net::ERR_ABORTED at https://manager.line.biz/` (เจอ 2026-12-09) | หน้า LINE redirect ไปหน้าอื่นเองระหว่างโหลด Playwright จึงยกเลิกการเปิดหน้าเดิม | `line_setup.goto` รอหน้าที่ redirect ไปโหลดเสร็จแล้วทำต่อ ถ้าหน้าไม่เปลี่ยนเลยจึงลองเปิดใหม่ 1 ครั้ง |
| task `dify-plugin` ขึ้น `STALLED: no output for 180s` แต่ติดตั้งเสร็จเองในราว 3-4 นาที (เจอ 2026-12-09) | Dify ติดตั้งแพ็กเกจของ plugin นานหลายนาที ระหว่างนั้น `wait_task` ไม่พิมพ์อะไร | `wait_task` พิมพ์ `plugin install: <status> (N s)` ทุก 30 วินาที (รอสูงสุด 10 นาที) ถ้ายังค้างเกินนั้นจะล้มเองพร้อมข้อความ ให้รัน `--from dify-plugin` |
| `class_check.py` ขึ้น `NOT YET` ที่ `ซื้อผ้าปลีกจำนวนน้อยได้ไหม` ทั้งที่ค้นเจอ FAQ แล้ว (เจอ 2026-12-09) | ผู้เรียนไม่ได้เอาติ๊ก "ลบ URL และที่อยู่อีเมลทั้งหมด" ออก (Dify ติ๊กไว้ให้) ลิงก์ taladpha.com ถูกตัด ซึ่งคำที่ใช้ตรวจอยู่ในลิงก์ | `CLASS_QUESTIONS` ใช้คำ `ตลาดผ้า` ที่ไม่ถูกตัด และ `class_check.py` ขึ้น `WARN` ว่าลิงก์หาย ให้เอาติ๊กออกในการอัปโหลดครั้งต่อไป |
| โหมดคลาส: `class_check.py` ผ่าน แต่บอตใน LINE ยังตอบ "ไม่มีข้อมูล" กับคำถาม FAQ เดิม (เจอ 2026-12-09) | Knowledge Retrieval ได้ FAQ อันดับ 1 แล้ว แต่ LLM จำบทสนทนา 10 ข้อความ เห็นคำตอบเดิมของตัวเองแล้วตอบซ้ำ | กติกาข้อ 7 ใน `dify-llm-prompt.md`: ตอบจาก `<context>` ของคำถามนี้เสมอ แม้เคยตอบว่าไม่มีข้อมูล (แอปที่สร้างก่อนหน้านี้ ให้รัน `--from dify-app`) |
| task `line` ล้มที่ `could not issue / read the channel access token` หน้า Console ขึ้นหน้า login LINE Business ID (เจอ 2026-12-09) | LINE Developers Console ใช้ session แยกจาก OA Manager ซึ่งหมดอายุไปแล้ว | `open_logins.py` ตรวจ Console เป็นแถบที่ 3 ตั้งแต่ START.MD (`WAITING: not signed in: LINE Developers Console`) ถ้ายังหลุดกลางทาง: เปิดแถบ `https://developers.line.biz/console/` ให้ผู้ใช้ login เอง (จุดหยุด) แล้วรัน `--from line` |
| `Your current plan does not support batch upload` | Dify Cloud แพ็กเกจฟรี (Sandbox) | สร้าง Knowledge จากไฟล์แรก แล้วเพิ่มทีละไฟล์ |
| `knowledge base request rate limit of your subscription` | Dify ฟรีจำกัดจำนวนครั้งต่อนาที | เว้นระยะ 7 วินาที และรอ 60 วินาทีแล้วลองใหม่ (ทุกคำสั่งที่ส่งไป Dify) |
| `indexing failed ... 429 ... openrouter.ai/api/v1/embeddings` | key ฟรีใช้ได้ประมาณ 50 ครั้งต่อวัน | ต้องให้ผู้ใช้เติมเครดิตแล้วใส่ key ใน `.env` (ข้อ 3) แล้วทำต่อ `--from openrouter` |
| `Model credential ... already exists` | credential ของโมเดลค้างจากรอบก่อน (ลบทั้งโมเดลแล้วยังค้าง) | ลบ credential ตาม id แล้วเพิ่มใหม่เอง |
| `the browser profile ... is in use` / งานคู่ขนานแย่ง Chrome | Chrome profile ของโปรเจกต์เปิดได้ทีละโปรเซส | ทุก script ใช้ Chrome ตัวเดียว (เปิดเป็นโปรเซสแยกที่ `127.0.0.1:9333`) แต่ละงานเปิด**แท็บของตัวเอง**ต่างโดเมนกัน (Dify / LINE / OpenRouter) งานเสร็จปิดเฉพาะแท็บตัวเอง Chrome เปิดค้างจนทุก task เสร็จ แล้ว auto_setup ปิดให้ ห้ามปิด Chrome ระหว่างทาง |
| งานหนึ่งไปเปิดหน้าทับแท็บของอีกงาน | script ที่ต่อเข้ามาทีหลังหยิบแท็บที่มีอยู่ไปใช้ | แต่ละ script เปิดแท็บใหม่ของตัวเองเสมอ และแตะเฉพาะแท็บของตัวเอง (`own_pages`) |
| สถานะ (`setup_status.py`) ขึ้น "dead" ทั้งที่ไม่ได้รัน / มีโฟลเดอร์ run ว่าง ๆ ใน `screenshot/setup/` | unit test เขียนทับ `.setup.status.json` และ log จริง | `tests/conftest.py` ย้ายไฟล์เหล่านี้ไปโฟลเดอร์ชั่วคราวทุก test |
| LINE Developers สร้างแชนแนล Messaging API ตรง ๆ ไม่ได้ | LINE เปลี่ยนให้สร้าง LINE Official Account ก่อน | สร้าง OA ที่ `entry.line.biz/form/entry/unverified` (ชื่อ = `LINE_CHANNEL_NAME` หรือ `LINE_DISPLAY_NAME`, อีเมล `LINE_OA_EMAIL`, บริษัท `LINE_OA_COMPANY`, ประเภท `LINE_OA_CATEGORY_GROUP/LINE_OA_CATEGORY`) แล้วเปิด Messaging API ใน OA Manager → ตั้งค่า → Messaging API เลือก provider ชื่อ `LINE_OA_COMPANY` |
| ไม่รู้จะใช้ LINE OA ตัวไหน (มี OA เก่าหลายตัว เช่น "Jong Stit Demo") | ชื่อไม่ตรง | ใช้เฉพาะ OA ที่ชื่อตรงกับ `LINE_CHANNEL_NAME` (ว่าง = `LINE_DISPLAY_NAME`) ถ้าไม่มีจึงสร้างใหม่ครั้งเดียว ไม่แตะ OA อื่น |
| สร้าง OA ไม่ได้เพราะ `LINE_OA_EMAIL` ว่าง | ฟอร์ม LINE บังคับอีเมลติดต่อ | ระบบใช้ Gmail บัญชีแรกที่ login ใน Chrome ของโปรเจค (เขียนลง `.setup.env`) ถ้าไม่มีบัญชี Google ใน Chrome ให้ผู้ใช้ใส่อีเมลใน `.env` เอง |
| สร้าง OA แล้วค้างที่หน้า "ตรวจสอบรายละเอียด" | ฟอร์มมี 2 ขั้น: "ตกลง" ไปหน้าตรวจสอบ แล้วต้องกด "เสร็จสิ้น" (คำว่า "เสร็จสิ้นการสมัคร" บนแถบขั้นตอนไม่ได้แปลว่าเสร็จ) | กด "ตกลง" แล้ว "เสร็จสิ้น" แต่ละปุ่มครั้งเดียว จนออกจากหน้าฟอร์ม |
| OA ใหม่เปิดหน้า Messaging API ไม่ได้ มีแต่ปุ่ม "ยอมรับ" | OA ใหม่ต้องยอมรับ "ข้อตกลงเกี่ยวกับการใช้ข้อมูล" ครั้งแรก | ถ่ายภาพแล้วกด "ยอมรับ" ครั้งเดียว |
| เปิด Messaging API แล้วกด "ตกลง" ไม่ได้ ช่องแดง "โปรดใส่ลิงก์ที่ถูกต้อง" | ช่องนโยบายความเป็นส่วนตัว / ข้อกำหนดต้องเป็น URL (ไม่บังคับ) | เลือก provider ชื่อ `LINE_OA_COMPANY` (ถ้าไม่มีเลือก "สร้างโพรไวเดอร์" แล้วพิมพ์ชื่อ) ส่วนช่อง URL ปล่อยว่าง |
| Greeting / Auto-reply ยัง Enabled บอตตอบซ้อน | OA ใหม่เปิดไว้เป็นค่าตั้งต้น | OA Manager → ตั้งค่า → ตั้งค่าการตอบกลับ: ปิด "ข้อความทักทายเพื่อนใหม่" และ "ข้อความตอบกลับอัตโนมัติ" (สวิตช์ `shared-switch`) ส่วน "Webhook" เปิดได้หลังตั้ง URL แล้ว (task `line-webhook`) |
| `line-webhook` ล้ม `Locator.click: Element is not visible` | สวิตช์ "Use webhook" ใน LINE Developers Console เป็น checkbox ที่ถูกซ่อน (`input[name=active]`) | คลิก label ของ checkbox (หรือคลิกผ่าน script) แล้วตรวจว่าเปิดจริง จากนั้นทดสอบ webhook ต้องได้ `success=True status=200` |
| `dify-endpoint` ขึ้น "Use webhook off / test not yet" | ตอนนั้นยังไม่ได้เปิด Use webhook | ปกติ: task `line-webhook` ถัดไปเปิดและทดสอบให้ |
| ภาพหน้า LINE มี Channel secret / token | หน้าแชนแนลแสดงค่าลับ | ถ่ายภาพด้วย `snap(..., mask=True)` ซึ่งซ่อนค่าเป็น `••••••••(hidden)` ก่อนถ่าย ถ้าซ่อนไม่ได้จะไม่ถ่าย |

## วิธีสำรอง (ทำเองทีละขั้น ถ้าระบบอัตโนมัติใช้ไม่ได้)

1. ตรวจความพร้อม: `<venv python> scripts/readiness_check.py --fix` ทำตาม `fix:` จนบรรทัดสุดท้ายเป็น `READY`
   - ถ้ายังไม่มี Key ของ remote debug: รัน `<venv python> scripts/fetch_debug_key.py` (ผู้ใช้ login Dify ในหน้าต่างที่เปิด) สคริปต์เขียน Host, Port, Key ลง `.setup.env` เอง ห้ามเปิดอ่าน `.env` และ `.setup.env`
2. รันปลั๊กอินแบบ debug: `<venv python> -m main` แบบเบื้องหลัง (Windows ตั้ง `GEVENT_RESOLVER=block`) ต้องเปิดค้างไว้
3. ใน Dify สร้าง Chatflow: Knowledge Retrieval → LLM (เปิด Context วาง System prompt จาก [dify-llm-prompt.md](dify-llm-prompt.md)) Start มีตัวแปร `displayName` (ข้อความ) และไฟล์รูป `img` แล้ว Publish
4. Plugins → Line Bot (Product Cards) → เพิ่ม Endpoint ใส่ Channel Secret และ Channel Access Token เลือก App แล้ว Save
5. เปิด URL ของ `GET /setup` วาง Channel Secret แล้วกด **Set webhook** ถ้า "Use webhook is off" ให้เปิดใน LINE Developers Console → Messaging API

## รูปแบบสรุปผล

| task | ผล | หมายเหตุ |
|---|---|---|
| crawl | ผ่าน/ไม่ผ่าน | จำนวนสินค้า |
| openrouter | ผ่าน/ไม่ผ่าน | key จาก .env หรือสร้างใหม่, มีเครดิตไหม |
| dify-reset ... dify-endpoint | ผ่าน/ไม่ผ่าน | ข้อความ FAIL ถ้ามี |
| ทดสอบใน LINE | ผ่าน/รอผู้ใช้ | |
| แบบฝึกหัด FAQ (โหมดคลาส) | ผ่าน/รอผู้เรียน | ผล `class_check.py`, คำตอบก่อน/หลังอัปโหลด |

แนบที่อยู่โฟลเดอร์ภาพ `screenshot/setup/<รอบ>/` ปิดท้ายด้วยสิ่งที่ผู้ใช้ต้องทำต่อ (ถ้ามี) ไม่เกิน 3 ข้อ
