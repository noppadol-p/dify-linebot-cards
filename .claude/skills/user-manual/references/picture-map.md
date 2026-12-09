# Manual pictures: where each one comes from

Every setup run saves numbered pictures in `screenshot/setup/<run>/` (`<NNN>-<snap label>.png`) and a
`journal.md` table (time, task, label, page URL, picture). The label is the `snap(page, "<label>")` call in
the scripts, so a picture can always be traced back to the code that took it. Pick the newest run that
has the label; numbers differ between runs, labels do not.

| Manual file (`docs/manual/images/`) | Snap label (script) | Manual section | What must be visible | Blur |
|---|---|---|---|---|
| `openrouter-01-keys.png` | not a setup snap: captured from the project Chrome (openrouter.ai/keys, signed in) | 4 | Keys menu, New key button, key list | the short key id after the key name |
| `line-00-oa-list.png` | not a setup snap: manager.line.biz after login (project Chrome) | 6 | account list with the shop's OA | names of the other OAs in the list |
| `line-00-console-signin.png` | setup run 2026-12-09 `003-line-console-messaging-api.png` (LINE Business ID login shown to a signed-out Console) | 6, tab 3 | LINE account button | none |
| `dify-00-signin.png` | `dify-signin-cloud.dify.ai-signin` (dify_console.py, when signed out) | 6 | Thai Dify login page, Google button | none |
| `dify-01-studio.png` | captured from the project Chrome (cloud.dify.ai/apps, signed in, page fully drawn) | 6 | Studio page after login | none |
| `dify-06-add-file.png` | a copy of the clean `dify-knowledge-done` picture (same as dify-03) with a callout on เพิ่มไฟล์ | 8.1 step 3 | document list, เพิ่มไฟล์ button | none |
| `dify-07-upload.png` | captured from the project Chrome: /datasets/<kb>/documents/create (view only, nothing uploaded) | 8.1 step 3 | upload drop zone, ต่อไป button | none |
| `dify-08-chunk-settings.png` | class run 2026-12-09: learner's screenshot of Add file step 2 (cropped 240,100,1400,640); overlap value edited 1 -> 0 at the user's request so it matches the table | 8.1 step 3 | separator 

, 600, 0; 'ลบ URL และที่อยู่อีเมลทั้งหมด' with the untick callout | none |
| `dify-09-faq-chunks.png` | captured: /datasets/<kb>/documents/<FAQ doc> | 8.1 step 4 | chunk list (one Q&A per chunk), status มีอยู่ | none |
| `dify-10-faq-uploaded.png` | class run: learner's screenshot of Add file step 3 (cropped 540,130,1240,560) | 8.1 step 3 | faq.md with the green check, length 600 | none |
| `line-12-faq-before.png` | class run: 3 LINE chat screenshots side by side, before the FAQ upload | 8.1 step 1 | the 3 questions and 'no data' answers | none ("nop" is the user's own test account) |
| `line-13-faq-after.png` | class run: the same 3 questions after the upload | 8.1 step 5 | answers from the FAQ, cotton-mix cards | none |
| `line-06-accounts.png` | `line-oa-manager-accounts` (line_setup.py) | 7.1 | OA home with the OA name and `@id` | other OAs' names, if any |
| `line-01-oa-form.png` | `line-oa-form-filled` / `line-oa-create-step1` (line_setup.py) | 7.1 | create-OA form filled from `.env` | e-mail field |
| `line-02-data-use-agreement.png` | `line-oa-data-use-agreement` (line_setup.py) | 7.1 | LY data-use agreement page | none |
| `line-03-messaging-api-off.png` | `line-messaging-api-off` (line_setup.py) | 7.1 | Messaging API status "ไม่ใช้งาน" + button | none |
| `line-04-choose-provider.png` | `line-enable-messaging-api-step1` (line_setup.py) | 7.1 | provider list, `LINE_OA_COMPANY` selected | other people's / personal provider names |
| `line-05-confirm-messaging-api.png` | `line-enable-messaging-api-step2` (line_setup.py) | 7.1 | confirm dialog (account + provider) | none |
| `line-07-messaging-api-on.png` | `line-oa-messaging-api-on` (line_setup.py, mask=True) | 7.1 | status "กำลังใช้งาน", channel secret shown as `(hidden)` | secret must already read `(hidden)`; never use a picture where it does not |
| `line-08-developers-console.png` | `line-console-messaging-api` (line_setup.py, mask=True) | 7.1 | LINE Developers > Messaging API tab, Bot basic ID | personal provider names in the side list; never a token |
| `line-09-response-settings.png` | `line-response-settings-after` (line_setup.py) | 7.1 | greeting + auto-reply OFF, Webhook ON | none |
| `dify-02-models.png` | `dify-models-done` (dify_setup.py) | 7.2 step 6 | OpenRouter provider card with credential `linebot-cards` | none |
| `dify-03-knowledge.png` | `dify-knowledge-done` (dify_setup.py) | 7.2 step 7 | document list, every status "มีอยู่" | none |
| `dify-04-chatflow.png` | `dify-app-done` (dify_setup.py) | 7.2 step 8 | START → knowledge → LLM (model name readable) → ANSWER | none |
| `dify-05-endpoint.png` | `dify-endpoint-done` (dify_setup.py) | 7.2 steps 9–10 | plugin card + endpoint "บริการตกลง" with its URLs | subdomain of every `*.ai-plugin.io` URL |
| `line-10-webhook-on.png` | `line-use-webhook-on` (line_setup.py, mask=True) | 7.3 | Webhook URL, Use webhook ON | subdomain of the webhook URL |
| `line-11-bot-demo.png` | not automated: a screenshot of a real LINE chat with the bot | top of manual, section 8 | question + text answer + product cards | customer names other than the user's own test account |

Labels that are never manual pictures: `dify-signin-*` (login check pages), `dify-reset-done` (only an
app list), `line-response-settings-before`, `line-failed`, `openrouter-waiting`.

## Annotations

Every manual picture carries 1-2 orange callouts (annotate.py) that point at what the text asks the reader to check.
To replace a picture, copy the clean source again, blur, then annotate again (the callouts in the README text
"ตรวจผล" lines say what each one shows).

## Consistency

All LINE pictures should come from the same OA (same `@id` in the header). When a run created a new OA,
the pictures of 7.1 may mix two OAs: say so to the user and take the rest from a run that shows one OA,
rather than mixing silently.

## Personal data rules (this project)

- Blur: e-mail addresses, names of people other than the user's own test account, personal provider
  names, the subdomain of `*.ai-plugin.io` endpoint/webhook URLs (the manual's section 10 lists the
  webhook URL as a secret).
- Do not blur: the user's own test account display name "nop" (the user decided this, 2026-12-09), the
  shop/OA name, the OA `@id`, the channel ID.
- Secrets (channel secret, access token, OpenRouter key, REMOTE_INSTALL_KEY) are never in a picture at all.
  Masking happens when the picture is taken (`snap(mask=True)`); if a source picture shows one anyway,
  do not use it: tell the user and leave the old picture in place.
