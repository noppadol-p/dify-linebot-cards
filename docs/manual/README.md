# คู่มือติดตั้ง LINE OA AI Chatbot แนะนำสินค้า

คู่มือนี้พาติดตั้งระบบตั้งแต่ต้นจนลูกค้าคุยกับ bot ใน LINE ได้ ทุกขั้นมีภาพประกอบ ระบบติดตั้งให้อัตโนมัติเกือบทั้งหมด สิ่งที่คุณต้องทำเองมีแค่ 3 อย่าง:

1. ใส่ OpenRouter API key ในไฟล์ `.env`
2. วาง prompt เริ่มต้น (START.MD) ใน Claude
3. Login LINE และ Dify ในหน้าต่าง Chrome ที่ระบบเปิดให้

ใช้เวลาประมาณ 15–20 นาที (ติดตั้งอัตโนมัติจริงราว 7–10 นาที)

![ตัวอย่างผลลัพธ์: ลูกค้าถามใน LINE แล้ว bot ตอบพร้อมการ์ดสินค้า](images/line-11-bot-demo.png)

*ผลลัพธ์จริงหลังติดตั้ง: ลูกค้าถาม "สวัสดี มีสินค้าแนะนำไหม" ใน LINE แล้ว bot ตอบเป็นข้อความพร้อมการ์ดสินค้าที่เลื่อนดูได้ แตะการ์ดเพื่อเปิดหน้าสินค้า*

---

## สารบัญ

1. [ระบบทำงานอย่างไร](#1-ระบบทำงานอย่างไร)
2. [สิ่งที่ต้องเตรียม](#2-สิ่งที่ต้องเตรียม)
3. [ขั้นที่ 1: เตรียมโปรเจคบนเครื่อง](#3-ขั้นที่-1-เตรียมโปรเจคบนเครื่อง)
4. [ขั้นที่ 2: ใส่ OpenRouter key ใน .env](#4-ขั้นที่-2-ใส่-openrouter-key-ใน-env)
5. [ขั้นที่ 3: วาง prompt START.MD](#5-ขั้นที่-3-วาง-prompt-startmd)
6. [ขั้นที่ 4: Login LINE และ Dify](#6-ขั้นที่-4-login-line-และ-dify)
7. [ขั้นที่ 5: ติดตั้งอัตโนมัติ (ระบบทำเอง)](#7-ขั้นที่-5-ติดตั้งอัตโนมัติ-ระบบทำเอง)
8. [ขั้นที่ 6: ทดสอบใน LINE](#8-ขั้นที่-6-ทดสอบใน-line)
9. [ติดตามสถานะและแก้ปัญหา](#9-ติดตามสถานะและแก้ปัญหา)
10. [ความปลอดภัยของค่าลับ](#10-ความปลอดภัยของค่าลับ)

---

## 1. ระบบทำงานอย่างไร

```
ลูกค้า (แอป LINE)
      │  ข้อความ / รูป
      ▼
LINE Official Account ── webhook ──▶ Dify (ปลั๊กอินนี้ + Chatflow + Knowledge สินค้า)
      ▲                                       │
      │  ข้อความ + การ์ดสินค้า                  ▼
      └──────────────────────────────── AI Model (OpenRouter: GLM 5.3 Flash)
```

| ส่วน | หน้าที่ |
|---|---|
| **LINE Official Account** | ช่องทางที่ลูกค้าคุย ส่งข้อความไป Dify และแสดงคำตอบกับการ์ดสินค้า |
| **Dify** | สมองของ bot: ค้นข้อมูลสินค้าจาก Knowledge แล้วให้ AI เขียนคำตอบ ปลั๊กอินแปลงคำตอบเป็นการ์ดสินค้าของ LINE |
| **OpenRouter** | ผู้ให้บริการโมเดล AI ที่เขียนคำตอบ (คิดค่าใช้จ่ายตามการใช้งาน หรือใช้โมเดลฟรีได้) |

ข้อมูลสินค้าดึงจากเว็บ https://dev.jongstit.com อัตโนมัติ และรวมกับเอกสารบริษัทใน `docs/knowledge/jongstit/company/`

---

## 2. สิ่งที่ต้องเตรียม

### โปรแกรมบนเครื่อง

| โปรแกรม | ใช้ทำอะไร | ถ้ายังไม่มี |
|---|---|---|
| **Python 3.12 ขึ้นไป** | รันสคริปต์ติดตั้ง | Windows: `winget install Python.Python.3.12` หรือ https://www.python.org/downloads/ (ติ๊ก "Add python.exe to PATH") · macOS: `brew install python@3.12` |
| **Google Chrome** | ระบบใช้ Chrome เปิดหน้า LINE, Dify, OpenRouter ให้ | Windows: `winget install Google.Chrome` · macOS: `brew install --cask google-chrome` |
| **Claude Desktop** (แท็บ Code) หรือ **Claude Code ใน VS Code** | ใช้วาง prompt START.MD | https://claude.com/download |

### บัญชี

| บัญชี | ใช้ทำอะไร |
|---|---|
| **OpenRouter** (https://openrouter.ai) | สร้าง API key ที่ https://openrouter.ai/keys ไม่ต้องเติมเงินก็ได้ (ใช้โมเดลฟรี) |
| **LINE** (https://manager.line.biz) | Login LINE Official Account Manager ถ้ายังไม่มี OA ชื่อร้านของคุณ ระบบสร้างให้ |
| **Dify Cloud** (https://cloud.dify.ai) | แพ็กเกจฟรี (Sandbox) ใช้ได้ |

---

## 3. ขั้นที่ 1: เตรียมโปรเจคบนเครื่อง

1. ดาวน์โหลดโปรเจคจาก GitHub (ปุ่ม **Code > Download ZIP** แล้วแตกไฟล์) หรือใช้ `git clone`
2. เปิดโฟลเดอร์โปรเจคใน Claude Desktop (แท็บ Code) หรือใน VS Code

ไม่ต้องติดตั้งแพ็กเกจ Python เอง START.MD สร้าง `.venv` และติดตั้งให้ (`requirements-setup.txt`)

---

## 4. ขั้นที่ 2: ใส่ OpenRouter key ใน .env

`.env` คือไฟล์ตั้งค่าที่คุณกำหนดเอง ถ้ายังไม่มี START.MD จะคัดลอกจาก `.env.example` ให้

1. สร้าง key ที่ https://openrouter.ai/keys แล้วคัดลอกไว้
2. เปิดไฟล์ `.env` ในโฟลเดอร์โปรเจค
3. วาง key ต่อท้าย `OPENROUTER_API_KEY=` แล้วบันทึกไฟล์

```
OPENROUTER_API_KEY=sk-or-v1-xxxxxxxxxxxxxxxx
```

> **ห้ามวาง key ในแชทของ Claude** ใส่ในไฟล์ `.env` เท่านั้น ระบบตรวจแค่ว่ามี key โดยไม่แสดงค่า

ค่าอื่นใน `.env` ที่ควรตรวจ:

| ค่า | ความหมาย | ตัวอย่าง |
|---|---|---|
| `LINE_DISPLAY_NAME` | ชื่อร้าน / ชื่อ bot ใช้เป็นชื่อ LINE OA และชื่อแอปใน Dify | `Jong Stit (V1)` |
| `LINE_OA_COMPANY` | ชื่อบริษัทในฟอร์มสร้าง OA และชื่อโพรไวเดอร์ใน LINE | `Jong Stit` |
| `LINE_OA_EMAIL` | อีเมลติดต่อในฟอร์มสร้าง OA (เว้นว่าง = ใช้ Gmail บัญชีแรกใน Chrome ของโปรเจค) | |
| `OPENROUTER_LLM_MODEL` | โมเดลที่ใช้ตอบ เมื่อ key มีเครดิต | `z-ai/glm-5.3-flash` |

---

## 5. ขั้นที่ 3: วาง prompt START.MD

1. เปิดไฟล์ [START.MD](../../START.MD) กดปุ่ม **Copy** มุมขวาของกล่อง prompt
2. วางในแชทของ Claude แล้วกดส่ง

Claude จะทำตามลำดับนี้ และหยุดรอคุณทุกครั้งที่ต้องให้คุณทำอะไร:

| ขั้น | Claude ทำอะไร | ถ้าไม่ผ่าน |
|---|---|---|
| ตรวจ `.env` | ดูว่ามี `OPENROUTER_API_KEY` และมีค่าหรือยัง | แจ้งข้อความสีแดงแล้วหยุดรอ ยังไม่เปิด browser |
| เตรียม Python | สร้าง `.venv` ติดตั้งแพ็กเกจ (ครั้งแรกเท่านั้น) | แจ้งสาเหตุ |
| ตรวจ login | เปิด Chrome ของโปรเจค แถบ 1 LINE แถบ 2 Dify | แจ้งสีแดงว่าระบบไหนยังไม่ login แล้วหยุดรอ |
| ติดตั้งอัตโนมัติ | login ครบแล้วเริ่มติดตั้งเองทันที | แจ้งว่าหยุดที่ขั้นไหน และวิธีทำต่อ |

ตัวอย่างเมื่อยังไม่มี key:

```diff
- 🔴 ยังไม่มี OPENROUTER_API_KEY ใน .env: เปิดไฟล์ .env แล้ววาง OpenRouter key ต่อท้าย OPENROUTER_API_KEY= แล้วบันทึกไฟล์ (ห้ามวาง key ในแชท)
```

หากใส่แล้ว ให้พิมพ์คำว่า **"ทำต่อ"** ระบบจะตรวจซ้ำ

---

## 6. ขั้นที่ 4: Login LINE และ Dify

เมื่อ key ผ่าน ระบบเปิดหน้าต่าง Chrome ของโปรเจคค้างไว้บนหน้าจอ:

| แถบ | หน้า | ถ้ายังไม่ login |
|---|---|---|
| 1 | LINE Official Account Manager (`manager.line.biz`) | ค้างที่หน้า login LINE ให้คุณ login เอง |
| 2 | Dify (`cloud.dify.ai`) เมนูภาษาไทย | ค้างที่หน้า login Dify ให้คุณ login เอง (เช่น Continue with Google) |

ตัวอย่างข้อความเมื่อยังไม่ login:

```diff
- 🔴 กรุณา login ระบบเหล่านี้ให้ครบก่อน: LINE Official Account Manager (แถบที่ 1), Dify (แถบที่ 2) ในหน้าต่าง Chrome ที่เปิดค้างไว้บนหน้าจอ
```

Login ในหน้าต่างนั้นให้ครบ แล้วพิมพ์ **"ทำต่อ"**

- Chrome นี้เป็นของโปรเจค (โปรไฟล์แยก) ไม่ใช่ Chrome ปกติของคุณ login แล้วจำไว้ รอบหน้าไม่ต้อง login ซ้ำ
- ระบบไม่พิมพ์รหัสผ่านหรือกดปุ่ม login แทนคุณ
- อย่าปิดหน้าต่าง Chrome นี้จนกว่าการติดตั้งจะเสร็จ

---

## 7. ขั้นที่ 5: ติดตั้งอัตโนมัติ (ระบบทำเอง)

เมื่อ login ครบ Claude เริ่มติดตั้งเองทันที 11 ขั้น และรายงานความคืบหน้าทุก 1–2 นาที **ช่วงนี้คุณไม่ต้องกดอะไร** ภาพในหัวข้อนี้คือสิ่งที่ระบบทำในหน้าต่าง Chrome ให้คุณเห็นว่าแต่ละขั้นได้ผลอะไร

| # | ขั้น | ทำอะไร | เวลาโดยประมาณ |
|---|---|---|---|
| 1 | crawl | ดึงข้อมูลสินค้าจากเว็บ (รอบหลังใช้ข้อมูลที่เก็บไว้) | หลายนาทีในครั้งแรก |
| 2 | openrouter | ตรวจ OpenRouter key | ไม่กี่วินาที |
| 3 | knowledge-check | เตรียมและตรวจไฟล์ Knowledge บนเครื่อง | ไม่กี่วินาที |
| 4 | line | หา/สร้าง LINE OA เปิด Messaging API อ่านค่า Channel | 20 วินาที – 5 นาที |
| 5 | dify-reset | ลบของเก่าใน Dify จากรอบก่อน | ไม่กี่วินาที |
| 6 | dify-models | ตั้งค่าโมเดล OpenRouter ใน Dify | ~30 วินาที |
| 7 | dify-knowledge | อัปโหลด Knowledge สินค้า | ~2 นาที |
| 8 | dify-app | สร้าง Chatflow | ~10 วินาที |
| 9 | dify-plugin | ติดตั้งปลั๊กอิน LINE Bot | ~3 นาที |
| 10 | dify-endpoint | สร้าง endpoint และใส่ค่า LINE | ~15 วินาที |
| 11 | line-webhook | ตั้ง webhook ของ LINE ไปที่ Dify และทดสอบ | ~20 วินาที |

> ทุกครั้งที่รัน START.MD คือการติดตั้งใหม่ทั้งหมด: ของใน Dify จากรอบก่อน (Knowledge, Chatflow, ปลั๊กอิน, endpoint) ถูกลบแล้วสร้างใหม่ ถ้าต้องการเก็บระบบเดิมไว้ ให้บอก Claude ว่า "ทำต่อจากระบบเดิม" ส่วน LINE OA ไม่ถูกลบ ระบบใช้ OA ชื่อเดิมต่อ

### 7.1 LINE Official Account (ขั้นที่ 4)

ระบบหา OA ที่ชื่อตรงกับ `LINE_DISPLAY_NAME` ถ้ามีอยู่แล้วจะใช้ตัวนั้นต่อ:

![หน้า OA ใน LINE Official Account Manager](images/line-06-accounts.png)

**ถ้ายังไม่มี OA ชื่อนี้** ระบบสร้างให้ครั้งเดียว โดยกรอกฟอร์มจากค่าใน `.env` (ชื่อบัญชี อีเมล ชื่อบริษัท ประเภทธุรกิจ):

![ฟอร์มสร้าง LINE Official Account ที่ระบบกรอกให้](images/line-01-oa-form.png)

ถ้า LINE ถามข้อตกลงการใช้ข้อมูลของบัญชีใหม่ ระบบกดยอมรับให้ (ครั้งแรกเท่านั้น):

![ข้อตกลงเกี่ยวกับการใช้ข้อมูลของ LINE](images/line-02-data-use-agreement.png)

> ถ้ามี reCAPTCHA ขึ้นตอนส่งฟอร์ม ระบบจะรอให้คุณกดยืนยันเองในหน้าต่าง Chrome

**เปิด Messaging API:** ที่หน้า ตั้งค่า > Messaging API ระบบกด **ใช้ Messaging API**:

![Messaging API ยังไม่ใช้งาน](images/line-03-messaging-api-off.png)

เลือกโพรไวเดอร์ที่ชื่อตรงกับ `LINE_OA_COMPANY` (ถ้ายังไม่มี ระบบสร้างโพรไวเดอร์ชื่อนี้) แล้วกด **ยอมรับ**:

![เลือกโพรไวเดอร์](images/line-04-choose-provider.png)

ยืนยันการเชื่อมต่อ แล้วกด **ตกลง** (เชื่อมโพรไวเดอร์แล้วแก้ไขไม่ได้):

![ยืนยันการใช้ Messaging API](images/line-05-confirm-messaging-api.png)

เมื่อสถานะเป็น **กำลังใช้งาน** ระบบอ่าน Channel ID และ Channel secret แล้วเก็บในไฟล์ `.setup.env` (ภาพจริงจะปิดค่าลับเป็น `(hidden)`):

![Messaging API กำลังใช้งาน ค่าลับถูกปิดไว้](images/line-07-messaging-api-on.png)

จากนั้นระบบเปิด LINE Developers Console เพื่อออก/อ่าน Channel access token แล้วเก็บใน `.setup.env` เช่นกัน:

![LINE Developers Console หน้า Messaging API](images/line-08-developers-console.png)

สุดท้ายตั้งค่าการตอบกลับ: ปิด **ข้อความทักทายเพื่อนใหม่** และ **ข้อความตอบกลับอัตโนมัติ** ของ LINE เพื่อให้ bot เป็นผู้ตอบ:

![ตั้งค่าการตอบกลับ: Webhook เปิด ข้อความอัตโนมัติของ LINE ปิด](images/line-09-response-settings.png)

### 7.2 Dify (ขั้นที่ 5–10)

**ขั้นที่ 5 ลบของเดิม:** ระบบลบแอปและ Knowledge ที่ชื่อขึ้นต้นด้วยชื่อร้าน ปลั๊กอินของระบบนี้กับ endpoint และค่าโมเดลที่ระบบเคยเพิ่ม แล้วรายงานจำนวนที่ลบ เช่น `reset: deleted apps=1, knowledge=1, ...` ของอื่นใน Dify ที่ไม่ใช่ของระบบนี้ไม่ถูกแตะ

**ขั้นที่ 6 ตั้งค่าโมเดล:** ติดตั้งผู้ให้บริการ OpenRouter ใน Dify ใส่ OpenRouter key จาก `.env` (ชื่อ `linebot-cards`) และเพิ่มเฉพาะโมเดลที่ระบุใน `.env`:

![ผู้ให้บริการโมเดล OpenRouter ใน Dify](images/dify-02-models.png)

**ขั้นที่ 7 Knowledge:** อัปโหลดไฟล์สินค้าที่เตรียมและตรวจบนเครื่องแล้วทีละไฟล์ รอจนทุกไฟล์ขึ้นสถานะ **มีอยู่**:

![Knowledge สินค้าและข้อมูลบริษัท ทุกไฟล์พร้อมใช้](images/dify-03-knowledge.png)

**ขั้นที่ 8 Chatflow:** สร้างแอป "ชื่อร้าน LINE Bot" มี 4 ขั้น: START → ค้นข้อมูลสินค้า (Knowledge) → ตอบลูกค้า (โมเดล `glm-5.3-flash`) → ANSWER แล้วเผยแพร่:

![Chatflow ของ bot ใน Dify](images/dify-04-chatflow.png)

ภาพนี้ใช้ดูได้ว่า bot ใช้โมเดลอะไร (ในกล่อง **ตอบลูกค้า**)

**ขั้นที่ 9–10 ปลั๊กอินและ endpoint:** ติดตั้งปลั๊กอิน **Line Bot (Product Cards)** แล้วสร้าง endpoint "LINE ชื่อร้าน" ใส่ค่า Channel secret / access token และเลือกแอป Chatflow ให้ เมื่อเสร็จ endpoint ขึ้น **บริการตกลง** และมี URL สำหรับ webhook:

![ปลั๊กอิน Line Bot (Product Cards) และ endpoint ที่สร้าง](images/dify-05-endpoint.png)

ดูหน้านี้เองได้ที่ Dify > **การผสานรวม** > **การเพิ่ม** แล้วคลิกการ์ดปลั๊กอิน

### 7.3 Webhook ของ LINE (ขั้นที่ 11)

ระบบตั้ง Webhook URL ของ LINE เป็น URL ของ endpoint ใน Dify เปิด **Use webhook** แล้วให้ LINE ทดสอบส่งข้อความไปที่ Dify ผ่าน = `success=True status=200`:

![Webhook settings ใน LINE Developers Console: Use webhook เปิด](images/line-10-webhook-on.png)

เมื่อจบ Claude สรุปเป็นตาราง ผ่าน/ไม่ผ่าน ของทุกขั้น และหน้าต่าง Chrome ปิดเอง

---

## 8. ขั้นที่ 6: ทดสอบใน LINE

1. เปิดแอป LINE บนมือถือ แอดเพื่อน OA ของร้าน (สแกน QR code ใน LINE Official Account Manager > หน้าหลัก หรือค้นด้วย ID เช่น `@411xkkxs`)
2. พิมพ์ทักทาย เช่น "สวัสดี"
3. ถามเรื่องสินค้า เช่น "มีสินค้าแนะนำไหม" หรือ "มีผ้าโปโลไหม"

bot ตอบเป็นข้อความ และถ้ามีสินค้าที่เกี่ยวข้อง จะส่ง **การ์ดสินค้า** ที่เลื่อนดูได้ (ดูภาพตัวอย่างต้นคู่มือ) แตะการ์ดเพื่อเปิดหน้าสินค้าบนเว็บ

ถ้ามีสินค้ามากกว่าที่แสดง การ์ดใบสุดท้ายจะเป็นปุ่ม **More** แตะแล้ว LINE ส่งข้อความ `More: <หัวข้อ>` (เช่น `More: สินค้าแนะนำ`) ให้ bot เอง และ bot ตอบสินค้าชุดถัดไปพร้อมการ์ดใหม่

คำสั่งพิเศษ: พิมพ์ `/clearconversationhistory` เพื่อเริ่มบทสนทนาใหม่

---

## 9. ติดตามสถานะและแก้ปัญหา

ระหว่างติดตั้ง ถาม Claude ได้ตลอดว่า "ตอนนี้ถึงไหนแล้ว" หรือรันเองในโฟลเดอร์โปรเจค:

```bash
.venv\Scripts\python scripts\setup_status.py          # Windows
.venv/bin/python scripts/setup_status.py              # macOS / Linux
```

สถานะที่เป็นไปได้: ⏳ กำลังทำ · ⏸ รอตามแผนหรือรอคุณ · ⚠️ ค้าง · ❌ หยุด · ✅ เสร็จ

ถ้าหยุดกลางทาง ไม่ต้องเริ่มใหม่ทั้งหมด Claude จะบอกคำสั่งทำต่อจากขั้นที่หยุด เช่น:

```bash
.venv\Scripts\python scripts\auto_setup.py --from dify-knowledge
```

ภาพทุกขั้นของการติดตั้งแต่ละรอบอยู่ใน `screenshot/setup/<วันเวลา>/` พร้อม `journal.md` และ `log.txt`

| อาการ | สาเหตุ | ทำอย่างไร |
|---|---|---|
| ข้อความสีแดง "ยังไม่มี OPENROUTER_API_KEY" | `.env` ไม่มี key หรือยังไม่บันทึกไฟล์ | ใส่ key ใน `.env` บันทึก แล้วพิมพ์ "ทำต่อ" |
| ข้อความสีแดง "กรุณา login ระบบเหล่านี้" | ยังไม่ login ในหน้าต่าง Chrome ของโปรเจค | login ในแถบที่ระบุ แล้วพิมพ์ "ทำต่อ" |
| `WAITING FOR USER: Dify is not signed in` ระหว่างติดตั้ง | Dify หลุด login | login ในแถบ Dify แล้วพิมพ์ "ทำต่อ" ระบบไม่ login Dify ให้อัตโนมัติ |
| `Vector storage is estimated ...` ที่ขั้น dify-knowledge | แพ็กเกจฟรีของ Dify จองพื้นที่ไว้ 30 นาทีหลังอัปโหลดแต่ละครั้ง | ระบบรอ 31 นาทีแล้วลองใหม่เอง อย่าสั่งซ้ำทันที |
| หน้าต่าง Chrome หายไประหว่าง login | ปิดหน้าต่างไปเอง | บอก Claude ให้ตรวจ login ใหม่ (Chrome จะเปิดแถบเดิมให้) |
| bot ไม่ตอบใน LINE | webhook ยังไม่เปิด หรือ endpoint ใน Dify ปิดอยู่ | ให้ Claude รัน `--only line-webhook` แล้วดูผลทดสอบ webhook |
| bot ตอบ "Sorry, something went wrong" | Dify หาค่า OpenRouter key ของโมเดลไม่เจอ (log ของแอปใน Dify ขึ้น `Model is not configured`) | ให้ Claude รัน `--only dify-models` ระบบใส่ key ระดับผู้ให้บริการชื่อ `linebot-cards` ให้ แล้วทักใหม่ใน LINE |
| bot ตอบช้าหรือไม่ตอบในครั้งแรก | ระบบเพิ่งเปิดหรือโมเดลกำลังเริ่มทำงาน | รอสักครู่แล้วพิมพ์ใหม่ ถ้ายังไม่ตอบดูแถว "bot ไม่ตอบใน LINE" |
| คำตอบใน LINE มีข้อความแปลก ๆ เช่น `<think>` | โมเดลส่งความคิดออกมาด้วย | ระบบตัดให้แล้ว ถ้ายังเจอ แจ้งผู้ดูแลพร้อมภาพแชท |

รายการปัญหาที่เคยเจอทั้งหมดและวิธีที่ระบบจัดการอยู่ใน [docs/prompts/setup.md](../prompts/setup.md) หัวข้อ "ปัญหาที่เคยเจอและระบบจัดการเองแล้ว"

---

## 10. ความปลอดภัยของค่าลับ

| ค่าลับ | อยู่ที่ไหน | ใครใส่ |
|---|---|---|
| OpenRouter API key | `.env` | คุณใส่เอง |
| LINE Channel ID / Channel secret / Channel access token | `.setup.env` | ระบบอ่านจาก LINE แล้วเขียนเอง |
| LINE Webhook URL | `.setup.env` | ระบบเขียนหลังสร้าง endpoint |

- ห้ามวาง key หรือ secret ในแชทของ Claude Claude ไม่เปิดอ่าน `.env` และ `.setup.env` และไม่แสดงค่าลับ
- ภาพหน้าจอที่ระบบถ่าย ถ้ามีค่าลับปรากฏบนหน้า จะปิดค่าไว้หรือไม่ถ่ายภาพนั้น
- `.env` และ `.setup.env` ไม่ถูกส่งขึ้น GitHub (อยู่ใน `.gitignore`)
- ถ้าเผลอเปิดเผย key หรือ secret ให้สร้างใหม่ทันที: OpenRouter ที่ https://openrouter.ai/keys, LINE ที่ LINE Developers Console > Basic settings > Channel secret (Issue) แล้วบอก Claude ให้รันต่อด้วย `--from line`
- ถ้า `.setup.env` หายไป ไม่เป็นไร การรัน START.MD รอบถัดไปจะสร้างค่ากลับมาเอง
