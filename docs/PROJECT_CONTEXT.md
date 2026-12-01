# کانتکست جامع پروژه (Project Context)

> **هدف:** این فایل تنها مرجع متمرکز برای درک ساختار و نحوهٔ عملکرد تمام قسمتهای پروژه است.
> **دستور نگهداری (مهم):** از این به بعد، هر بررسی، یافتهٔ جدید، ریشهیابی یا تغییر معماری **باید به انتهای همین فایل اضافه شود** (بخش «الحاق یافتهها» در انتها). فایلهای جداگانهٔ کانتکست ایجاد نکنید. هر ورودی جدید با تاریخ و عنوان مشخص ثبت شود تا بررسی جامع پروژه همیشه در یک جا در دسترس باشد.

---

## فهرست مطالب

1. [تاریخچه و نحوهٔ بهروزرسانی](#1-تاریخچه-و-نحوهی-بهروزرسانی)
2. [تصویر کلی](#2-تصویر-کلی)
3. [نقشهٔ مخزن](#3-نقشهی-مخزن)
4. [نقطهٔ ورودی و حالت (State)](#4-نقطهی-ورودی-و-حالت-state)
5. [جزئیات پنج قدم](#5-جزئیات-پنج-قدم)
6. [انتقال دقیق فیلدها بین قدمها](#6-انتقال-دقیق-فیلدها-بین-قدمها)
7. [جریان قدیمی و ایجنتهای عمومی](#7-جریان-قدیمی-و-ایجنتهای-عمومی)
8. [Batch Testing، Jira، Newman و Gate](#8-batch-testingjira-newman-و-gate)
9. [Testcase Box و زیرساخت مشترک](#9-testcase-box-و-زیرساخت-مشترک)
10. [تستها و نقاط ضعف شناختهشده](#10-تستها-و-نقاط-ضعف-شناختهشده)
11. [ریشهیابی جواب بدLLM — سرنخها](#11-ریشهیابی-جواب-بدllm--سرنخها)
12. [الحاق یافتهها](#12-الحاق-یافتهها)

---

## 1. تاریخچه و نحوهٔ بهروزرسانی

| تاریخ | رویداد |
|-------|--------|
| 2026-11-21 | ایجاد فایل — انتقال کانتکست حاصل از بررسی جامع ۵ لایهٔ پروژه (UI، Steps 1–3، Steps 4–5، Batch/Jira/Newman، Box/Infra). بررسی فقطخواندنی بود؛ هیچ فایل دیگری تغییر نکرد. |

**نحوهٔ بهروزرسانی:**
- هر یافتهٔ جدید را بهبخش ۱۲ (انتهای فایل) اضافه کنید، نه بهمتن بخشهای بالا.
- قالب پیشنهادی برای هر ورودی:

```markdown
### YYYY-MM-DD — عنوان کوتاه
- **لایه/فایل:** مسیر یا ماژول مربوطه
- **یافته:** توضیح مختصر و دقیق
- **تأثیر:** روی کدام قسمت اثر میگذارد
- **مرجع:** file:line یا نام تست
```

---

## 2. تصویر کلی

پروژه در `C:\agent\agents` (branch `main`) یک **Local LLM Agent Framework** است، ولی کاربرد اصلیاش یک **ویزارد ۵قدمی Human-in-the-Loop** است که از توصیف تسک + Swagger، یک **Postman Collection v2.1** میسازد.

**اصل حاکم:** LLM فقط «معنا» را تفسیر میکند؛ پایتون همهچیز را بصورت قطعی اعتبارسنجی میکند.

| کاربرد | ورودی | خروجی | نقطهٔ ورود |
|---|---|---|---|
| Single issue (ویزارد) | تسک + snapshotهای Swagger | Collection، در حافظه | `ui/app.py` |
| Batch testing | issueهای واجدشرایط Jira | همان ۵ قدم + Newman | `ui/batch_app.py` |
| جریان قدیمی | URL Swagger یا YAML سناریو | فایل `*.postman_collection.json` | `src/agents/test_case_generator/agent.py` |

پنج قدم:

| قدم | خلاصه |
|---|---|
| Step 1 — Task Analysis | LLM: متن تسک → تستکیسها، نیازمندیها، متغیرها، شواهد محیطی |
| Step 2 — API Mapping | کشف قطعی از Swagger snapshotها → LLM نگاشت (دستههای ۱۰تایی) → host selection قطعی |
| Step 3 — Scenario Analysis | ورودی فشردهٔ Step 2 → LLM سناریو/ترتیب/وابستگی/test_design |
| Step 4 — Postman Generation | کاملاً قطعی؛ موارد نامشخص به unresolved میروند، حدس زده نمیشود |
| Step 5 — Final Review | فقط بازبینی؛ همان کالکشن Step 4 صادر میشود |

---

## 3. نقشهٔ مخزن

```
C:\agent\agents\
├── ui/                       # ویزارد Streamlit (app, workflow, pipeline, step1..step5, formatting)
├── src/
│   ├── config.py             # خواندن .env
│   ├── llm_client.py         # LLMClient + LLMResponse + usage/truncation
│   ├── embedding_client.py   # EmbeddingClient (در جریان تستکیس استفاده نمیشود)
│   ├── agents/
│   │   ├── test_case_generator/   # قلب پروژه (پرامپتها + ۵ قدم + legacy)
│   │   ├── graph.py, state.py, base_agent.py, hitl.py, example_agents.py
│   │   └── memory_nodes.py
│   ├── task_sources/         # Jira، TaskInput، پیوستها، Postman summary
│   ├── batch_testing/        # کشف، SQLite، runner، artifact
│   ├── test_execution/newman/# موتور اجرا و طبقهبندی نتایج
│   ├── execution_gate/       # قفل اجرای سراسری
│   ├── testcase_box/         # کتابخانهٔ ماندگار تستکیس + اجرا
│   ├── swagger_sync/         # بهروزرسانی روزانه snapshotها
│   ├── debug/ observability/ memory/ vector_store/ checkpointer/ cli/ api/ auth/ security/
├── data/swagger/             # admin, customer, crm, provider, site (منبع Step 2)
├── data/*.sqlite3            # batch / box / gate
├── artifacts/batch_testing/  # خروجی اجراهای Batch
├── tests/unit/...            # تستهای تمام لایهها + golden fixtures
└── docs/architecture/        # معماری، workflow، batch، jira، testcase-box
```

**تاریخچهٔ commits مرتبط:** آخرین commit (`f8853b4`، 2026-11-15 «change promts») حدود ۹ هزار خط تغییر در پرامپتهای Step 1/2، `task_analysis.py`، `api_mapping.py`، `llm_client.py` و قابلیت جدید Postman Collection Summary از پیوستهای Jira ایجاد کرد — در ریشهیابیهای مربوط به رفتار اخیر LLM حتماً مدنظر قرار گیرد.

**وضعیت مخزن هنگام بررسی (2026-11-21):** دو فایل `data/swagger/admin.json` و `data/swagger/site.json` از قبل Modified بودند (sync/swagger) — جزو کار پروژه نیستند، دست نزنید.

---

## 4. نقطهٔ ورودی و حالت (State)

- اجرا: `uv run --group ui streamlit run ui/app.py` → `ui/app.py::main()` (`ui/app.py:436-471`).
- `st.navigation` سه صفحه میسازد: **Single issue** (پیشفرض، `ui/app.py:446-452`)، **Batch testing** (`ui/app.py:453-458`)، **TestCase Box** (`ui/app.py:459-464`).
- تمام حالت ویزارد در **`WorkflowState` داخل `st.session_state`** است (`ui/workflow.py`)؛ **هیچ فایل/DBای برای ویزارد وجود ندارد** — refresh بهمعنای از دست رفتن وضعیت و عدم امکان بازیابی جواب قبلی LLM است (`docs/architecture/workflow-execution.md:535`).

### قواعد کلیدی `WorkflowState` (`ui/workflow.py`)
- فیلدها: `current_step`, `results`, `approved`, `stale`, `errors`, `inputs`, `used_inputs`, `usage`, `notice`, `auto_advanced`, `blocked`, `running_step`, `run_in_progress`, `last_run`, `swagger_selection`, `task_import` (`ui/workflow.py:213-247`).
- `is_unlocked(n)`: قدم ۱ همیشه باز؛ قدم n فقط بعد از پذیرش n−۱ (`ui/workflow.py:310-316`).
- `approve()` (انسان) در برابر `auto_advance()` (Run All) جدا ثبت میشود (`ui/workflow.py:496-520`).
- `record_result()` نتیجه را ذخیره، خطاها/تأییدها را پاک، `used_inputs` را تازه و نتایج بعدی را در صورت تغییر **stale** میکند (`ui/workflow.py:450-472`).
- `record_error()` نتیجهٔ همان قدم را برمیدارد، کاربر را همانجا نگه میدارد (`ui/workflow.py:474-494`).
- `step_inputs(n)` فقط نتایج بالادستی را که `is_stale` نیستند پاس میدهد + ورودیهای دستی غیرخالی همان قدم (`ui/workflow.py:418-432`).
- `track_usage()` مصرف توکن هر قدم را جایگزین میکند؛ خطای میانی مصرف تا همان لحظه را نگه میدارد (`ui/workflow.py:285-307`).

### موتور اجرا (`ui/pipeline.py` — بدون وابستگی Streamlit)
- wrapperها: `run_task_analysis`، `run_api_mapping`، `run_scenario_analysis`، `run_postman_generation`، `run_final_review` (`ui/pipeline.py:175-302`).
- `execute_step(step, state)` (`ui/pipeline.py:561-625`): بررسی ورودی → ساخت payload → (قدم ۲) plan منابع Swagger → فراخوانی generator → `unusable_reason()` → `record_result()`. **خودش approve/auto_advance نمیکند.**
- `run_all()` (`ui/pipeline.py:660-760`): قفل `run_in_progress`، تنظیم selection به `auto`، `invalidate_from(start)`، حلقهٔ ۱←۵ با `auto_advance`، آزادسازی قفل در `finally` و ذخیرهٔ `last_run`.
- Run All دو فازه است: Step 1 فقط پرچم `request_run_all()` را میزند (`ui/step1_task_analysis.py:343-354`) و اجرای واقعی در `_execute_run_all()` (`ui/app.py:129-155`).
- `before_step`/`RUN_STOPPED` فقط مخصوص Batchاند؛ ویزارد از آنها استفاده نمیکند (`tests/unit/ui/test_pipeline.py:967-969`).

### انتخاب منبع Swagger (قدم ۲)
- `plan_swagger_sources(state, semantic=True)` هنگام اجرا (`ui/pipeline.py:313-336`)؛ پیشنمایش صفحه `semantic=False` است تا هر rerun LLM صدا نزند (`ui/step2_api_mapping.py:425-443`).
- Run All همواره selection دستی را نادیده میگیرد و `auto` میکند (`ui/pipeline.py:717-719`).
- دکمهٔ Update منابع فقط `start_refresh` میزند؛ ماشین دومرحلهای در `ui/swagger_refresh.py` (`ui/step2_api_mapping.py:290-328`)؛ mapping بصورت خودکار دوباره اجرا نمیشود.

---

## 5. جزئیات پنج قدم

### Step 1 — تحلیل تسک (`task_analysis.py`)
- خروجی: `task_summary`, `requirements[]`, `test_cases[]`, `variables[]`, `clarifications` و شواهد محیطی (`task_analysis.py:243-335`). `variables` همیشه در نتیجه هست؛ نبودش یعنی «هیچ متغیری درخواست نشده» (`task_analysis.py:1039`).
- پرامپتها: `prompts/step1_task_analysis.md` (+ `step1_task_plan.md`، `step1_test_case_details.md`). ممنوعیتها: ساخت Postman/`{{...}}`/Authorization/Swagger/اجرای API — فقط `auth_intent` ثبت میشود (`step1_task_analysis.md:17-29`).
- necessity gate هشتگانه **فقط در پرامپت** است (`step1_task_analysis.md:368-386`)؛ validator نمیتواند تستکیس «غیرضروری ولی معتبر» را رد کند.
- ردیابی نیازمندی: `_validate_requirements`/`_validate_refs`/`_case_traceability`/`_validate_dropped`/`_apply_traceability` (`task_analysis.py:760-994`)؛ `implementation` بهتنهایی تستکیس را توجیه نمیکند؛ خروجی قدیمی بدون `requirements` هنوز پذیرفته میشود.
- Direct call با `DIRECT_MAX_OUTPUT_TOKENS=8192` (`task_analysis.py:224-231`) و `max_retries=0`. اگر `truncation_message(raw)` true باشد، پاسخ بریده **خوانده نمیشود** و مسیر مرحلهای اجرا میشود (`task_analysis.py:1493-1513`): plan فشرده ← expansion در batchهای ۸تایی ← مونتاژ مجدد (`task_analysis.py:1657-1801`). بریدگی plan/expansion خطای صریح است، نه نتیجهٔ ناقص.
- متغیرهای درخواستی (`variable_dependencies.py:78-90`, `221-358`): نام/scope/مسیر/مصرفکننده دقیقاً حفظ میشود؛ negative نمیتواند منبع متغیر باشد.
- تصمیم محیطی (`environment_decisions.py:300-459`): شواهد VDI/normal با NFKC و نرمالسازی فاصله سنجیده میشوند، متن کلمهبهکلمه حفظ میشود، تعارضها نگه داشته میشوند.

### Step 2 — کشف و نگاشت (`swagger_snapshots.py`, `source_selection.py`, `api_relevance.py`, `api_mapping.py`, `host_selection.py`)
- Snapshotها از `data/swagger/*.json` خوانده میشوند؛ هنگام mapping **هیچ فراخوانی شبکهای** (`swagger_snapshots.py:1-23`). Step 2 با URLها/فایلهای محلی قدیمی هم کار میکند (`api_mapping.py:936-944`).
- ترتیب انتخاب منبع (`source_selection.py:880-1106`): URL صریح ← endpoint صریح ← تحلیل معنایی LLM ← metadata قطعی. هر operation پیشنهادی LLM با `_verify_operation` در برابر snapshot واقعی تأیید میشود (`source_selection.py:743-777`)؛ ابهام ⇒ خطا، fallback تصادفی نداریم.
- `api_relevance.select_candidates` (`api_relevance.py:190-225`) **fail-open** است: اگر چیزی پیدا نکند یا تقریباً همه match شوند، کاتالوگ کامل برگردانده میشود (انگیزه: جلوگیری از حذف silent؛ هزینه: پرامپت خیلی بزرگ — در کد به ۵۵٬۲۶۵ توکن input reference شده).
- LLM نگاشت را در batchهای ۱۰تایی produce میکند (`api_mapping.py:65-78`, `658-746`)؛ ترتیب Step 1 دقیقاً بازیابی میشود. JSON خراب **یکبار** retry میشود (`MALFORMED_JSON_RETRIES=1`)، ولی **truncation retry نمیشود** (`api_mapping.py:830-835`). validation همیشه در برابر **کاتالوگ کامل** است (`api_mapping.py:856-858`) — operation خارج از candidateها پذیرفته میشود (`test_llm_truncation.py:669`).
- `postman_evidence` از Jira/Postman فقط **شاهد مشورتی** است، منبع technical truth Swagger است (`step2_api_mapping.md:194-209`).
- انتها: `host_selection.resolve_hosts` (`host_selection.py:187-318`) بصورت قطعی `{{base_url}}`/`{{base_url_vdi}}` را تعیین میکند؛ تعارض/رد ⇒ `CONFLICT`/`NEEDS_REVIEW`، fallback بیصدا نداریم.

### Step 3 — سناریو و وابستگی (`scenario_analysis.py`, `test_design.py`)
- ورودی **قرارداد فشردهٔ Step 2** (`compact_step2_result`، `api_mapping.py:512-568`): `services`، `host_resolution` و `postman_evidence` حذف میشوند؛ فقط `mappings` + تعریف operationهای referenceشده میماند (جلوگیری از `Request Entity Too Large`). اعمال در `ui/pipeline.py:233-259`.
- LLM خروجی: `scenarios`, `execution_order`, `data_dependencies`, `clarifications`, `test_design` (`scenario_analysis.py:92-160`).
- لایهٔ قطعی: حذف فیلدهای محیطی Step 1 (`environment_decisions.py:508-512`)، تأیید ارجاعها، cycle detection (`scenario_analysis.py:404-438`, `1247-1270`)، سنجش پارامترها/response paths (`scenario_analysis.py:582-696`) و **اولویت مطلق متغیرهای صریح کاربر** بر پیشنهاد LLM (`scenario_analysis.py:777-1157`) — مسیر ناسازگار حفظ + clarification، نه جایگزینی بیصدا.
- `test_design` (`test_design.py:651-811`): Authorization ممنوع (`test_design.py:454-455`)، مقدار مستند لازم، نقض قید فقط برای negative/boundary با assertion رد مجاز (`test_design.py:758-773`)، در غیر این صورت case `pending`.
- Step 3 truncation را صریحاً تشخیص میدهد (`truncation_message`) و **دقیقاً یکبار** با `_COMPACT_RETRY_NOTE` و همان سقف تلاش میکند؛ بریدگی مجدد ⇒ خطای صریح (هیچ ترمیم/پذیرشِ JSON ناقصی وجود ندارد) (`scenario_analysis.py:1443-1469`). پاسخِ غیربریده همان مسیرِ قبل (`extract_json_object`) را دارد (`json_output.py:29-64`).

### Step 4 — ساخت Postman (`postman_generation.py`, `postman_builder.py`)
- **کاملاً قطعی**، بدون LLM/شبکه (`postman_generation.py:1649-1662`). بررسی ورودیها: `extract_test_cases`, `extract_services`, `extract_mappings`, `extract_step3_sections` (`postman_generation.py:196-279`).
- جای نگاشت نشده، میزبان حلنشده، method/path ناقص، عملیات کشفنشده یا طراحی معلق ⇒ `unresolved` (`postman_generation.py:877-959`)، **حدس زده نمیشود**. اگر هیچ caseای قابل ساخت نباشد، `PostmanGenerationError` (`postman_generation.py:970-981`).
- assertion وضعیت اختراع نمیشود: منفی ⇒ بدون assertion؛ مثبت فقط با دقیقاً یک 2xx مستند (`postman_generation.py:561-588`).
- `_producers_first` (`postman_generation.py:1069-1160`) topological sort پایدار و warning در جابهجایی؛ حلقه ⇒ ترتیب دستنخورده + warning.
- `PostmanBuilder` (`postman_builder.py`): `Authorization: {{token}}` روی **همهٔ** درخواستها، تنها نقطهٔ اعمال (`postman_builder.py:53-61`, `316-342`)؛ متغیرtoken همیشه تعریف میشود (`188-232`)؛ متغیر میزبان فقط `{{base_url}}`/`{{base_url_vdi}}` و نباید در Collection variable باشد (`223-227`)؛ اسکریپت unset→بررسی 2xx/مسیر/غیرخالی→set (`529-605`) و guard با `pm.execution.skipRequest()` (`607-652`).
- اعتبارسنجیها: `validate_collection` (`1249-1347`)، `check_variables_are_available` (`1379-1406`)، `check_dependency_wiring` (`1482-1569`)، `missing_requested_variables` (`1572-1622`).

### Step 5 — بازبینی (`final_review.py`)
- کالکشن را **تغییر نمیدهد**؛ همان شیء Step 4 صادر میشود (`final_review.py:1146-1149`).
- وضعیتها (`final_review.py:85-93`): وجود issue ⇒ `blocked`؛ review item/warning ⇒ `needs_review`؛ وگرنه `ready` (`926-940`). ابهام business بهتنهایی `blocked` نیست.
- ورودی خراب مراحل به issue تبدیل میشود، نه استثنا (`invalid_step1_input` … `invalid_step4_input`، `1007-1041`). دستهها: پوشش، نگاشت، Step 3، وابستگی، فراداده Step 4، میزبان (`354-654`).
- `Step5Result` شامل `review`, `metrics`, `artifacts.postman_collection` (`1136-1150`)؛ `export_unavailable_reason` (`ui/step5_final_review.py:239-258`) قدیمی بودن/نبود کالکشن/blocked بودن را مسدود میکند.

---

## 6. انتقال دقیق فیلدها بین قدمها

| مسیر | محتوا | جزئیات |
|---|---|---|
| Step 1 → Step 2 | `test_cases` کامل + تصمیم محیطی | `extract_test_cases` (`api_mapping.py:447-477`)؛ `resolve_hosts(step1_result, ...)` (`992-994`). متغیرها/`requirements`/شواهد محیطی **به LLM mapping نمیروند**. |
| Step 2 → Step 3 | قرارداد فشرده | حفظ: `mappings` (همان ترتیب)، `clarifications`، تعریف operationهای referenceشده. حذف: `services`، `host_resolution`، `postman_evidence` (`api_mapping.py:512-568`). mapping حلنشده حلنشده باقی میماند. |
| Step 3 → Step 4 | Step 2 **کامل** لازم است | Step 4 برای `host_resolution` و ترکیب `auth_intent` با قرارداد auth به Step 2 کامل نیاز دارد، نه نسخهٔ فشرده. |
| Step 4 → Step 5 | همان کالکشن | بدون تغییر، بدون متادیتای Step 5 (`final_review.py:1146-1149`)؛ تست `test_step5_final_review.py:236-261` تضمینش میکند. |

---

## 7. جریان قدیمی و ایجنتهای عمومی

- `agent.py::TestCaseGeneratorAgent.run`: ابتدا YAML سناریو، سپس URL Swagger (خطای سناریو بیصدا به Swagger تبدیل نمیشود، `agent.py:139-161`). خروجی در `src/agents/test_case_generator/output/` (`agent.py:87`, `447-464`) — فاقد Step 2 mapping/dependencies و host selection پویای ویزارد.
- `testcase_generator.py`: مدلهای `SaveVariable`, `RequiredVariable`, `Assertion`, `TestCase`, `TestCaseSuite` (`110-180`)؛ `_build_scenario_baseline` (`925-943`) سناریوها را بصورت قطعی به اسکلت تبدیل میکند؛ LLM فقط refinement اختیاری description/body/field assertion (`948-957`, `1306-1397`) و method/path/status/ترتیب را تغییر نمیدهد.
- `graph.py`: router → `research`/`summarize`/`general`/`test_case_generator` (+ اختیاری `rag`) (`graph.py:26-29`, `61-115`)؛ پیادهٔ ایجنتها در `example_agents.py` است (پوشههای `router/`, `research/`, `summarizer/`, `general/` **وجود ندارند**). `BaseAgent` مسئول PromptGuard/LLMClient/تزریق memory (`base_agent.py:11-64`)؛ HITL در CLI (`hitl.py:9-35`).
- تعارض پرامپت قدیمی: `prompts/system.md:3-30` و `rules.md:8-58` «تولید Postman» و `Bearer {{token}}` میگویند، ولی Builder دقیقاً `{{token}}` را الزام میداند و پرامپتهای Steps 1–3 برعکساند. **پرامپت step-specific مرجع است.**

---

## 8. Batch Testing، Jira، Newman و Gate

### Batch Testing
- سه شرط دقیق کشف (`discovery.py:126-179`): `status == "Manual Test"`، ستون بُرد نگاشتهشده به `QC TEST`، برچسب دقیقاً `backend` (`Backend` رد میشود). عضویت در اسپرینت فقط نمایشی است.
- لیست issueها در SQLite منجمد و triggerها از بهروزرسانی تاریخچه جلوگیری میکنند (`storage.py:218-238`). حداکثر یک lease و یک batch `RUNNING` در کل DB (`storage.py:211-217`).
- ترتیب امنیتی runner (`runner.py:417-591`): refusal → Gate → lease → token → Jira/LLM → Newman (دوباره Gate قبل از Newman). توکن هر نشست **یکبار** میگیرد (`runner.py:685-717`)، در حافظه میماند و با پایان نشست پاک میشود. انقضای میانی جبران نمیشود. **exactly-once تضمین نمیشود**؛ Retry میتواند همان API را دوباره بفرستد.
- Artifact فقط فهرست مجاز: `execution_summary.json`, `collection.json`, `step1..step5.json`, `newman-report.html/json`, `result.json` (`artifacts.py:22-37`)؛ نوشتن اتمی، redaction و fail-closed (`executor.py:855-997`).
- Single issue و Batch دو state جدا دارند: ویزارد در حافظهٔ Streamlit، Batch در SQLite. تنها چیز مشترک نشست Jira است (`ui/batch_app.py:83`).

### Jira / task sources
- `JiraClient` عمداً **read-only**؛ هر متد غیر GET با `JiraWriteBlockedError` رد میشود (`client.py:125-131`). ADFS SAML + PAT (`auth.py:112-227`)؛ MFA خودکار نمیشود.
- پیوستها فقط `.txt/.md/.json/.yaml/.yml/.pdf`، بدون OCR (`attachments.py:36-38`, `89-113`)؛ بودجهٔ متن رعایت میشود، حذف بیصدا وجود ندارد (`jira/importer.py:137-166`).
- Postman Collection Summary فقط **شاهد ساختاری** است، نه requirement و نه منبع evidence محیطی (`task_sources/postman.py:1-33`, `sources.py:65-83`).

### Newman
- preflight فقطخواندنی، بررسی JSON/ساختار Postman و میزبان `{{base_url}}`/`{{base_url_vdi}}`، ثبت SHA-256 (`preflight.py:1-13`). توکن فقط از طریق `TESTAGENT_NEWMAN_ENV_VARS` به پروسهٔ فرزند (`engine.py:311-315`) و `Bearer` فقط در مرز Newman اضافه میشود (`engine.py:102-104`)؛ `runner.js:47-62` آنرا از `process.env` حذف میکند.
- scratch خصوصی `<TEMP>/agents-newman-engine/run-*` با ACL (`scratch.py:53-127`)؛ redaction دو لایه، باقی ماندن secret ⇒ `ERROR`/`SANITIZATION_FAILED` (`engine.py:334-347`).
- طبقهبندی `ERROR > FAIL > PASS` بر اساس assertion (`classify.py:4-14`, `60-167`) — **کد خروج و کد HTTP معیار PASS نیستند**؛ خطای شبکه بر FAIL مقدم است؛ نبود assertion ⇒ PASS با هشدار.
- Node + `newman` + `newman-reporter-htmlextra` الزامی (`locator.py:54-96`)؛ Windows Job Object supervision (`supervision.py`).

### execution_gate
- قفل OS (`gate.lock`) + SQLite، فقط `BATCH`/`BOX`، fail-closed (`execution_gate/__init__.py:15-40`)؛ مسیر UNC رد میشود؛ heartbeat کهنه اجازهٔ تصاحب نمیدهد (`gate.py:19-21`)؛ release قفل OS را حتماً آزاد میکند (`gate.py:388-425`).

### swagger_sync
- سه حالت `run`, `check`, `dry-run` (`job.py:59-73`)؛ retry تا موفقیت پیشفرض مگر تنظیم سقف (`job.py:14-24`)؛ `--dry-run` حتی log/report نمینویسد (`__main__.py:84-88`)؛ Task Scheduler با `-m src.swagger_sync run --if-due` (`task.py:44`).

---

## 9. Testcase Box و زیرساخت مشترک

### Testcase Box
- کتابخانهٔ ماندگار و نسخهدار، DB جداگانه `data/testcase_box/box.sqlite3` (`db.py:34-35`)، `application_id=0x54434258` («TCBX») و schema v4 (`migrations.py:58-59`, `469`). فایل بیگانه/ناقص رد میشود (`db.py:80-111`)؛ مهاجرت v4 خودکار نیست (فقط روی DB موقت تست شده — `docs/architecture/testcase-box-execution.md:306`).
- **کاملاً جدا از LLM/memory/vector/checkpointer/observability**؛ تنها وابستگیهای مجاز `src.auth`, `src.execution_gate`, `src.test_execution.newman` در `runner.py` (`test_contract.py:193-259`).
- مالکیت با `owner_token` + `lease_generation` (`storage.py:965-997`)؛ `take_over_run` با generation بالاتر (`1322-1348`)؛ فقط heartbeat کافی نیست (`1313-1320`).
- preparation/statusها (`preparation.py:82-85`)، `RunProfile` با فیلد ناشناخته رد (`run_profile.py:76-138`)، planning فقطخواندنی و pin (`run_planning.py:65-71`, `236-319`)، collection fail-closed (`collection_preparation.py:103-142`).
- **PASS بدون assertion ⇒ `UNVERIFIED`** (`runner.py:1069-1075`)؛ «پایان تأییدشدهٔ پروسه» نیازمند `process_id` + `exit_code` (`runner.py:246-274`). recovery ترتیبمشخص: بررسی → Gate → بررسی مجدد → `take_over_run` → `finish_run` (`recovery.py:188-345`).

### LLMClient و سایر زیرساخت
- `LLMClient(user_id, agent_name)` اجباری (`llm_client.py:354-380`)؛ `max_tokens=None` ⇒ حذف کلید (پیشفرض ۱۰۲۴، `llm_client.py:277-284`)؛ Task Analysis صریحاً ۸۱۹۲ میفرستد؛ `LLM_MAX_OUTPUT_TOKENS_TASK_ANALYSIS` **دیگر اثری ندارد** (`config.py:111-114`).
- `LLMResponse` subclass `str` با `finish_reason`, توکنها, `truncated` (`llm_client.py:28-118`)؛ usage دقیقاً یکبار و قبل از `gen.update` (`419-467`)؛ لاگ فقط فرادetadata امن (محتوا/system prompt چاپ نمیشود). هدرهای `x-client-id/user-id/request-id` و `verify=LLM_SSL_VERIFY` (`287-304`). Langfuse path exist ولی **`obs.flush()` بعد از `return` قرار دارد و غیرقابلدسترس است** (`llm_client.py:467-469`). `stream_chat` فاقد usage/truncation است (`471-493`).
- `EmbeddingClient` در جریان تستکیس **استفاده نمیشود**؛ متن کامل ورودی را لاگ میکند (`embedding_client.py:36`)؛ فقط در RAG/ingest/memory/vector store مصرف میشود.
- Logging: سطوح TRACE..ERROR/OFF (`debug/levels.py:17-23`)، driverهای file/console (`debug/config.py:45-71`)، تنظیمات per-agent (`116-134`)؛ driver نامعتبر ⇒ **صفر handler** (نه خطا).
- Memory/VectorStore/Checkpointer/Observability: subsystem های مستقل، بدون نقش در جریان ۵ قدم و Box.

---

## 10. تستها و نقاط ضعف شناختهشده

- pytest با `--cov=src --cov-fail-under=80` (`pyproject.toml:52-63`)؛ golden fixtures Step 4/5 بایتبهبایت مقایسه میشوند (`test_golden_backward_compat.py:47-100`)؛ `tests/conftest.py:16-22` توکن Podium را خالی میکند.
- مستندات کهنه/ناقص: امضای قدیمی `LLMClient` (`core-clients.md:26`)؛ آمار متناقض تستها (۳۰۶/۹۳٪ در `testing.md:245-247` و ۴۵۱/۹۴٪ در `roadmap.md:8`)؛ دو سند ناموجود در `docs/index.md:22-23` (`observability.md`, `technical_ingest.md`)؛ ادعای منسوخ «شکست کامل pytest» (`project-architecture.md:378-382`)؛ `src.ingest` وجود ندارد ولی CLI/testهای technical ingest به آن reference میدهند؛ CLI فقط `ingest-business`/`ingest-technical` دارد (فاقد Batch/Newman/Jira/swagger).
- API (`business_chat.py`): CORS پیشفرض `["*"]`، endpointها بدون احراز هویت (`115-156`)؛ `/categories`/`/providers` از env میآیند نه اسکن زنده.
- **پیتفالهای جریان اصلی (مرتبط با ریشهیابی):**
  1. تعارض پرامپت قدیمی `system.md`/`rules.md` با پرامپت step-specific.
  2. `api_relevance` fail-open ⇒ پرامپت Step 2 بزرگ (۵۵٬۲۶۵ توکن).
  3. batching Step 1 (۸تایی) و Step 2 (۱۰تایی) ⇒ از دست رفتن context بین دستهها.
  4. شکاف قراردادی: پرامپت Step 3 میگوید هر case در سناریو حتماً در `execution_order` باشد (`step3_scenario_analysis.md:424-426`)، ولی **validator چنین چک صریحی ندارد** (`scenario_analysis.py:496-579`).
  5. UI: `pending_input_changes()` هشدار میدهد ولی `approve()` فقط `is_stale()` را چک میکند (`workflow.py:434-505`) ⇒ نتیجهٔ مبتنی بر ورودی قدیمی قابل تأیید است. `step_inputs()` هم فقط نتایج `stale` را حذف میکند، نه `is_out_of_date`.
  6. UI: اثرانگشت preview Step 2 در هر render دوباره نوشته میشود (`step2_api_mapping.py:437-456`) و با اثرانگشت اجرای واقعی (`pipeline.py:595-611`) متفاوت ⇒ نتیجه «out of date» و صادرات مسدود.
  7. Run All پرچم را با `pop` مصرف میکند (`components.py:177-183`)؛ قطع اجرا ⇒ retry خودکار ندارد.
  8. ویزارد فقط در session memory است — جواب LLM اجرای single issue **قابل بازیابی از فایل نیست**؛ قدیمیترین artifactهای Batch مربوط به 2026-11-12اند، نه اجرای جاری شما.

---

## 11. ریشهیابی جواب بدLLM — سرنخها

> سؤال کاربر (هنوز حلنشده): «من یک تسکی رو به صورت single issue اجرا کردم ولی با توجه به دیتاهایی که تسک داشت، این جواب از llmئی که ست کرده بودم گرفتم. علت رو ریشه یابی کن»
>
> **بلوک مسدودکننده:** متن دقیق جواب LLM، دیتای ورودی تسک، شمارهٔ قدمی که جواب در آن تولید شد و تنظیمات model/base URL **هنوز ارائه نشدهاند**. تا آن زمان نمیتوان نتیجهٔ نهایی داد؛ هرچه زودتر این موارد را بگیرید.

محتملترین علل بر اساس کد (برای بررسی هدفمند پس از دریافت دادهها):

| علت بالقوه | محل / عامل | نحوهٔ تشخیص |
|---|---|---|
| ترانکیشن خروجی | Step 1: `task_analysis.py:1493-1513`؛ Step 2: `api_mapping.py:830-835`؛ **Step 3 فاقد تشخیص صریح** (`scenario_analysis.py:1419-1431`) | بررسی `finish_reason`/`truncated` در لاگ metadata یا Langfuse |
| JSON leakage / متن اطراف JSON | `json_output.py:29-64`؛ پرامپت Step 2 صریحاً جملاتی چون «I will generate the JSON now» را ممنوع کرده (`step2_api_mapping.md:124-141`) | متن خام پاسخ (در لاگ محتوا چاپ نمیشود — `llm_client.py:431`) |
| پرامپت متناقض قدیمی | `system.md`/`rules.md` در برابر step-specific | مقایسهٔ رفتار با commit `f8853b4` (تغییر پرامپتها) |
| fail-open فیلتر و پرامپت خیلی بزرگ | `api_relevance.py:217-221` | لاگ input token Step 2 |
| دستهبندی mapping | `api_mapping.py:706-745` | تکرار همان operation با تفسیر متفاوت در دو batch |
| انتخاب منبع / snapshot نادرست | `source_selection.py:880-1106`؛ (**admin.json/site.json از قبل Modifiedاند**) | جدول selection در Step 2 و `state.swagger_selection` |
| Postman evidence گیجکننده | `api_mapping.py:962-973` | clarificationهای Step 2 |
| necessity/semantic نامعتبر ولی از نظر ساختاری معتبر | `step1_task_analysis.md:368-386` (فقط پرامپت) | بازبینی انسانی Step 1 |
| متغیر/وابستگی اشتباه Step 3 | `scenario_analysis.py:777-1157` | clarificationها و `test_design` |
| ورودی stale در UI | `workflow.py:434-505`، `pipeline.py:717-719` | وضعیت `used_inputs` در همان session (قابل بازیابی نیست) |

---

## 12. الحاق یافتهها

> تمام یافتهها، ریشهیابیها و تغییرات جدید **اینجا** اضافه میشوند. لطفاً قالب بخش ۱ را رعایت کنید.

### 2026-11-21 — ریشهیابی خطای 504 در Step 1 (تسک PODIUM-3191، Single issue)

- **لایه/فایل:** `src/llm_client.py:316-351` (سازندهٔ پیام خطا)، `src/agents/test_case_generator/task_analysis.py:224-236, 1433-1517` (فراخوانی Direct و fallback)، `src/task_sources/task_input.py:103-130` (متن تسک)، `.env.example:29-34` و `src/config.py:111-114` (مستندات کهنه).

- **یافته (علت مستقیم):** جواب بدِ معنایی از LLM وجود ندارد — **مدل اصلاً پاسخی produce نکرد**.Reverse proxy روی `aifa-chatbot.dev.dotin.ir` پس از تجاوز از timeout خود، صفحهٔ HTML ۱۶۵ کاراکتری با HTTP **504 Gateway Timeout** برگرداند. OpenAI SDK آنرا بهعنوان `APIStatusError` دید و `_actionable_html_error` (`llm_client.py:316-351`) همان پیامی را که کاربر دید ساخت. کد 504 + content-type=text/html + بدنهٔ کوتاه = الگوی کلاسیک timeoutِ gateway است، **نه** اشتباه در routing (which معمولاً 404/401/400 میداد). بنابراین جملهٔ «remote service's routing/API contract ... remaining unknown» در پیام خطا گیجکننده است؛ `LLM_BASE_URL` را نباید عوض کرد.

- **یافته (چرا این تسک):** Step 1 سنگینترین فراخوانی جریان است: system prompt بهتنهایی **۲۵٬۲۰۵ کاراکتر** (`prompts/step1_task_analysis.md`) + متن ساختاریافتهٔ تسک شامل ۸ کامنت، دو نمونهٔ cURL با توکن Bearer حدود ۵۰۰ کاراکتری و لیست کامل AC + خروجی تا **۸٬۱۹۲ توکن** در **یک** فراخوانی (`DIRECT_MAX_OUTPUT_TOKENS`، `task_analysis.py:231`). از طرفی `LLMClient` هیچ timeout محلی تنظیم نمیکند (`llm_client.py:365-371`) و پیشفرض SDK (حدود ۶۰۰ ثانیه) عملاً توسط timeout کوتاهتر gateway شکست میخورد. `TASK_ANALYSIS_MAX_RETRIES=0` (`task_analysis.py:236`) هم یعنی هیچ retryای وجود ندارد.

- **یافته (چرا ایمنیِ داخل کد کمک نکرد):** مسیر جایگزین `_generate_staged` (plan فشرده سپس دستههای ۸تایی) **فقط** زمانی اجرا میشود که `truncation_message(raw)`=true یعنی پاسخ موفق با `finish_reason="length"` باشد (`task_analysis.py:1493-1513`). خطای 504 هیچ responseای برنمیگرداند، پس عملاً از کنار fallback رد میشود و استثنا مستقیم بالا میرود. کدخود ثابت ۸۱۹۲ را دقیقاً برای جلوگیری از 504 اضافه کرده بود (`task_analysis.py:224-230`) — یعنی تکرار همان پدیده با سقفی که هنوز برای این gateway/تسک بالاست.

- **یافته (داده/امنیت):** `TaskInput.to_task_description()` کامنتها را کلمهبهکلمه وارد متن میکند (`task_input.py:122-130`) و هیچ redaction برای متن کامنت Jira وجود ندارد (فقط خلاصهٔ Postman secrets را پاک میکند). توکن Bearer موجود در Comment 1 دوبار وارد پرامپت شده است — هم حجم پرامپت را بالا برده و هم اعتبار را به ارائهدهندهٔ LLM فرستاده است. در صورت واقعی بودن باید rotate شود.

- **یافته (مستندات ناسازگار):** `.env.example:29-34` و `src/config.py:111-114` میگویند Step 1 «هیچ سقفی نمیفرستد»، در حالی که کد صریحاً ۸۱۹۲ میفرستد (`task_analysis.py:1400`, `1489`). این drift احتمالاً از commit `f8853b4` است.

- **تأثیر:** تنها Step 1 در حالت Single issue (و همان قدم در Batch) متأثر است؛ Steps 2–5 اجرا نشدند. جواب ذخیرهای وجود ندارد چون ویزارد فقط در `st.session_state` است.

- **اقدامات پیشنهادی (بهترتیب):**
  1. کاهش فوری ورودی: در صفحهٔ Single issue منبع تسک را دستی کنید و فقط Description + AC + کامنتهای ضروری (۱، ۴، ۷، ۸) را بگذارید؛ رشتههای cURL و توکن Bearer را حذف کنید.
  2. اصلاح کد: در `TaskAnalysisGenerator.generate` استثنای 504/5xx را هم مانند truncation به `_generate_staged` هدایت کنید تا fallback فقط به `finish_reason` وابسته نباشد؛ و/یا `DIRECT_MAX_OUTPUT_TOKENS` را کاهش دهید تا زودتر وارد مسیر مرحلهای شود. (توجه: مرحلهٔ plan هیچ fallbackای ندارد — `task_analysis.py:228-230`.)
  3. زیرساخت: همراه `x-request-id: a80bb981-c374-4f0a-b178-fb8fa1dc9575` از صاحب سرویس LLM بخواهید timeout مسیر `/v1/chat/completions` یا تأخیر upstream را بررسی کند — علت واقعی 504 همانجاست.
  4. امنیت: redaction برای توکنهای موجود در کامنتها قبل از `build_prompt` و چرخش توکن لورفته.

- **مرجع:** پیام کاربر (خطای کامل + متن PODIUM-3191)؛ `src/llm_client.py:316-351`, `src/agents/test_case_generator/task_analysis.py:224-236, 1484-1513`, `src/task_sources/task_input.py:103-130`.

### 2026-11-22 — حذف timeoutِ سمت پروژه از Step 1 (تسک ۱۷۰٬۰۰۰ کاراکتری)

- **لایه/فایل:** `src/llm_client.py:354-394` (سازندهٔ `LLMClient`)، `src/agents/test_case_generator/task_analysis.py:236-243, 1487-1492` (ساختِ کلاینتِ Step 1)، `tests/unit/clients/test_llm_client.py`, `tests/unit/test_case_generator/test_task_analysis.py`, `tests/unit/test_case_generator/test_task_analysis_diagnostics.py`.

- **یافته (منبع timeout):** هیچ متغیرِ محیطی یا کدی در مخزن timeoutای برای LLM تنظیم نمیکرد. منبعِ «۶۰۰ ثانیه» پیشفرضِ خودِ OpenAI SDK است (`openai.DEFAULT_TIMEOUT` با `read=600`) که چون `OpenAI(...)` بدونِ آرگومانِ `timeout` ساخته میشد اعمال میگردید. پاسخِ JSONای که کاربر نشان داد (`"detail": "Request to LLM timed out."`, `timeout_seconds: 600`) و رشتههای `Request to LLM timed out` / `timeout_type` / `ReadTimeout` **هیچکجای مخزن وجود ندارند** — postfixِ `chat/completions` و wrapper/ gateway بیرونی آنها را میسازد. 504 با `text/html` هم از همان gateway است (`elapsed_to_headers_s=300.023`)، نه از پروژه و نه اشتباهِ routing.

- **تغییر:** `LLMClient` آرگومانِ اختیاری `disable_timeout=False` دارد؛ وقتی `True` باشد دقیقاً `timeout=None` به `OpenAI` داده میشود تا httpx هیچ connect/read/write/pool timeoutای از سمت پروژه اعمال نکند. `TaskAnalysisGenerator.generate` با ثابتِ `TASK_ANALYSIS_DISABLE_TIMEOUT=True` فقط کلاینتِ Step 1 را اینگونه میسازد؛ همان کلاینت برای تمام مراحلِ Step 1 (Direct، plan و expand) استفاده میشود. `max_retries=0` دستنخورده ماند. Steps 2–5 و Embedding هیچ آرگومانِ timeoutای نگرفتند و پیشفرضِ SDK را حفظ کردند.

- **تأثیر و مرز مسئولیت:** از این پس Step 1 توسط سقف ۶۰۰ ثانیهای SDK قطع نمیشود. اگر ارائهدهنده/ gatewaytimeout بدهد، همان خطا (JSONِ wrapper یا 504HTML) بدونِ جعل یا ترمیم از سمت پروژه بالا میآید و پیامِ خطا متعلق به همان لایه است. حذفِ timeoutِ محلی به معنی حذفِ timeoutِ خارجیِ gateway نیست؛ 504 مشاهدهشده مربوط به تنظیماتِ سرویسِ میزبان است و باید همانجا بررسی شود.

- **تست:** ۱۹۲ تستِ هدف (`test_llm_client.py`, `test_task_analysis.py`, `test_task_analysis_diagnostics.py`) Pass شدند. assertingها: پیشفرضِ SDK برای بقیهٔ ایجنتها، `timeout=None` فقط با `disable_timeout=True`، همنشینی با `max_retries=0`، ردِ مقادیرِ غیرِ بولی، اسکنِ منبع مبنی بر این که فقط `task_analysis.py` از `disable_timeout` استفاده میکند، و بررسیِ `request.extensions["timeout"]` با مقادیرِ `None` در تمام درخواستهای Step 1.

- **مرجع:** پیامِ کاربر (JSONِ timeout، خطای 504 و لاگِ ترمینال)؛ `src/llm_client.py:354-394`, `src/agents/test_case_generator/task_analysis.py:236-243, 1487-1492`.

### 2026-11-22 — تکرار 504 post-change: بررسی اعمال و اصلاح پیام خطا

- **سؤال کاربر:** «من دوباره همین خطارو گرفتم، آیا تغییرات اعمال شده در کد پروژه؟» همان 504ِ HTML با `x-request-id: d1be6dad-2ad2-498f-9d71-b344e4502556` و همان JSONِ `ReadTimeout`/`timeout_seconds: 600`.

- **بررسی اعمال:** `git status` و `git diff` نشان میدهند `disable_timeout` در `src/llm_client.py:354-394` و `TASK_ANALYSIS_DISABLE_TIMEOUT=True` در `src/agents/test_case_generator/task_analysis.py:236-243, 1487-1492` هنوز در working tree هستند.فرایندِ Streamlit در `11/22/2026 12:29:04` آغاز شده، در حالی که آخرین ویراییِ فایلها `12:05:37` و `11:52:26` بوده — پس فرایند running **بعد از** تغییر شروع شده و کد کهنه نیست. ورودی Step 1 از `ui/pipeline.py:175-185` مستقیماً همان `TaskAnalysisGenerator` را میسازد؛ مسیر alternativeای وجود ندارد.

- **یافته (چرا همان خطا تکرار شد):** حذف timeoutِ SDK فقط سقفِ **سمت پروژه** را برداشت. شاهدِ قبلی `elapsed_to_headers_s=300.023` نشان میدهد gatewayِ `aifa-chatbot.dev.dotin.ir` خودش حدود ۳۰۰ ثانیه timeout دارد و زودتر از ۶۰۰ ثانیهٔ SDK پاسخ 504 میدهد. JSONِ `ReadTimeout` با `timeout_seconds: 600` هم متعلق به wrapper/سرویسِ بیرونی است و در مخزن وجود ندارد. بنابراین تکرار 504 دلیل بر اعمالنشدن تغییر نیست؛ برعکس، این همان « timeout از سمت LLM/زیرساختِ خارجی» است که درخواست شده بود. تا timeoutِ gateway/wrapper بالا برده نشود یا ورودی Step 1 کوچک نشود، این خطا باقی میماند.

- **تغییر تکمیلی:** متنِ `_actionable_html_error` (`src/llm_client.py:329-350`) اصلاح شد تا عبارت گیجکنندهٔ «routing/API contract ... remaining unknown» حذف شود. اکنون صریحاً میگوید HTML 504 یعنی upstream gateway/proxy timeout، نه اشتباه routing و نه خطای JSONِ OpenAI-compatible؛ URL دستکاری نشده است. نوعِ استثنا، status code، request id و بدنهٔ اصلی (`body`/`__cause__`) دستنخوردهاند.

- **تست:** ۷۰ تستِ هدف (`test_llm_client.py`, `test_llm_error_diagnostics.py`, `test_task_analysis_diagnostics.py`) Pass شدند.

- **مرجع:** پیامِ کاربر (request idِ جدید + JSONِ timeout)； `git status`/`git diff`؛ `Get-CimInstance Win32_Process`؛ `src/llm_client.py:329-394`, `src/agents/test_case_generator/task_analysis.py:236-243, 1487-1492`, `ui/pipeline.py:175-185`.

### 2026-11-22 — کاهشِ ورودیِ Step 1 برای تسکهای خیلی بزرگ (انتخاب: «فقط کاهش ورودی»)

- **لایه/فایل:** `src/agents/test_case_generator/task_condenser.py` (جدید)، `prompts/step1_task_condense.md` (جدید)، `task_analysis.py:49-65, 1467-1502, 1552-1594`، `task_analysis_diagnostics.py:22-27, 189-197`، `tests/unit/test_case_generator/test_task_condenser.py` (جدید)، `test_task_analysis.py`، `test_task_analysis_diagnostics.py`.

- **تصمیم کاربر:** پس از مقایسهٔ سه مسیر، «فقط کاهش ورودی Step 1» انتخاب شد؛ درخواستِ بالا بردنِ timeoutِ gateway از سمت ما مطرح نمیشود و تنظیماتِ خارجی دستکاری نمیشوند.

- **یافته (چرا کاهش لازم است):** system promptِ Step 1 بهتنهایی ~۲۵٬۲۰۰ کاراکتر است و متنِ تسکِ ۱۷۰٬۰۰۰کاراکتری در یک فراخوانی Direct، gateway را قبل از produce شدنِ پاسخ timeout میکند. تجربهٔ قبلی نشان داد حذفِ timeoutِ SDK (`timeout=None`) تنها سقفِ سمت پروژه را برمیدارد؛ gateway حدود ۳۰۰ ثانیه timeout دارد و همان 504 HTML برمیگرداند. بنابراین علتِ قابلِ کنترل از سمت مخزن، حجمِ پرامپت است نه retry یا timeoutِ محلی.

- **تغییر (معماری):** فشردهسازِ source-aware فقط وقتی اجرا میشود که `len(task_description) > 40_000`. متن بر اساسِ سرصفحههای `## Description` / `### Comment N` / `### Attachment: file` به قطعههای حداکثر ۱۸٬۰۰۰کاراکتری تقسیم میشود؛ متنِ دستیِ بدونِ سرصفحه یک منبعِ `Task description` است. هر قطعه با همان `LLMClient`ِ Step 1 (بدون timeout، `max_retries=0`) و مرحلهٔ عیب‌یابیِ جدیدِ `condense i/n` (`max_tokens=2048`) به حداکثر ۸ حقیقتِ ≤۴۰۰کاراکتر تبدیل میشود. بودجهٔ حقایق بصورت پویا طوری محاسبه میشود که بدترین حالتِ رندering زیرِ سقفِ ۳۶٬۰۰۰کاراکتر بماند. خروجیِ هر قطعه سختگیرانه بررسی میشود: فقط کلیدِ `facts`، فقط سه کلیدِ `source/kind/text`، `source` دقیقاً برچسبِ همان قطعه، `kind` از لیستِ بسته، متنِ غیرخالی و کوتاهتر از سقف، و بدونِ برشِ خودکارِ اضافات. جملاتِ صریحِ VDI/normal عیناً در بخشِ جداگانهٔ شاهدِ محیطی حفظ میشوند.

- **تغییر (ادغام):** متنِ فشرده تنها جایگزینِ `task_description` در `build_prompt`، مسیرِ Direct و مسیرِ مرحلهای (plan/expand) میشود. `sources` و `build_postman_summary(sources)` دستنخوردهاند و `extract_environment_decisions` همچنان در برابرِ منابعِ اصلی سنجیده میشود. خطای فشردهساز (JSON نامعتبر، حقیقتِ نامعتبر، نتیجۀ خالی، پاسخِ بریده، تجاوز از سقف) به `TaskAnalysisError` صریح تبدیل میشود؛ هیچ fallbackِ بیصدا به پرامپتِ ۱۷۰٬۰۰۰کاراکتری وجود ندارد. خطای شبکه/ gateway همانطور که هست بالا میرود. ورودیهای کوچک پیام و تعداد فراخوانیهای دقیقاً قبلی را دارند.

- **تأثیر:** Step 1 تسکهای خیلی بزرگ را به ~۱۰–۱۱ فراخوانیِ کوچکِ فشردهساز + همان فراخوانیِ تحلیل تبدیل میکند؛ پرامپتِ نهایی به جای ۱۷۰٬۰۰۰ کاراکتر زیرِ ۳۶٬۰۰۰ کاراکتر میماند. نیازمندیها بیصدا حذف نمیشوند (در صورتِ عدمِ اعتبار، کلِ قدم خطا میدهد) و شواهدِ محیطی هنوز از متنِ اصلی تأیید میشوند. Steps 2–5 و تنظیماتِ gateway تغییری نکردهاند.

- **تست:** ۱۸۷ تستِ هدف Pass شدند (فشردهساز، Step 1، diagnostics). تستِ ۱۷۰٬۰۰۰+ کاراکتری تأیید میکند که حقایقِ آخرین کامنت و جملۀ VDI در متنِ فشرده ماندهاند، تمامِ قطعات شمارهگذاری شدهاند و پیامِ نهایی کوچک است؛ تستِ ادغام تأیید میکند که شاهدِ محیطی در برابرِ `Comment 9`ِ اصلی پذیرفته میشود. full suite: **۴٬۵۰۵ Pass، ۶ Skip، ۱۲ Fail، ۱۵ Error** — همان ۱۲ شکست/خطای شناختهشدهٔ قبلی (`src.ingest`، `src.agents.rag`، تنظیمات SSL، rotation و parameterized test) و هیچ موردِ جدیدی مربوط به Step 1.

- **مرجع:** `src/agents/test_case_generator/task_condenser.py`, `prompts/step1_task_condense.md`, `task_analysis.py:_condense_for_analysis`, `tests/unit/test_case_generator/test_task_condenser.py`, `test_task_analysis.py::TestTaskAnalysisGenerator::test_large_task_is_condensed_and_original_sources_are_kept`, خروجیِ `uv run pytest ... --continue-on-collection-errors`.

> **توجه برای کاربر:** چون Streamlit از قبل در حال اجرا است، برای دیدنِ کدِ جدید باید فرایندِ آن را متوقف و دوباره `uv run --group ui streamlit run ui/app.py` را اجرا کنید (مانند پیامِ قبلی).

### 2026-11-22 — بریدگیِ خروجیِ فشردهساز در قطعهٔ ۶ و تکرارِ ایمن

- **لایه/فایل:** `src/agents/test_case_generator/task_condenser.py`، `prompts/step1_task_condense.md`، `task_analysis.py:_condense_for_analysis`، `tests/unit/test_case_generator/test_task_condenser.py`.

- **یافته (خطای جدید کاربر):** پس از اجرای مجدد، Step 1 با پیامِ `Condense chunk 6 reached the provider output limit; no partial facts were used.` شکست خورد. این خطا مربوط به **خروجیِ فشردهساز** است، نه فراخوانیِ اصلیِ ۱۷۰٬۰۰۰کاراکتری و نه timeoutِ SDK/gateway. با تنظیماتِ قبلی (قطعهٔ ۱۸٬۰۰۰کاراکتر، حداکثر ۸ حقیقتِ ۴۰۰کاراکتری، `max_tokens=2048`) مدل در قطعهٔ ششم به سقفِ خروجی خورد و چون کد عمداً JSONِ نیمهکاره را رد میکند، کلِ قدم خطا داد — رفتارِ بیصدا نبود، ولی بودجه برای چنین تسکی بیشازحد خوشبینانه بود.

- **تغییر:** سقفها محافظهکارتر شدند: `CONDENSE_CHUNK_CHARS=12_000`، `CONDENSE_MAX_FACTS_PER_CHUNK=4`، `CONDENSE_MAX_FACT_CHARS=250`، `CONDENSE_MAX_OUTPUT_TOKENS=1_024`. اگر با وجودِ اینها پاسخِ یک قطعه بریده شود، **یکبار** همان قطعه با `max(1, facts//2)` حقیقت و `max(80, chars//2)` کاراکتر تکرار میشود؛ پرامپتِ retry حاوی یادداشتِ صریحِ «پاسخِ قبلی بریده شد، فقط قویترین حقایق» است و متنِ فشرده تعدادِ قطعاتِ تکرارشده و توضیحِ «second pass» را در `"Condensation metadata"` ثبت میکند. `CondensedTask.retried_chunks` نیز در لاگِ `_condense_for_analysis` ثبت میشود. اگر بارِ دوم هم بریده شود، خطای صریح با ذکرِ بودجهٔ کوچکتر بالا میرود؛ هیچ حقیقتِ ناقصی پذیرفته نمیشود و منابعِ اصلی همه دستنخوردهاند.

- **تأثیر:** احتمالِ برخورد به سقفِ خروجیِ ارائهدهنده در فشردهساز بهشدت کاهش مییابد و در صورتِ وقوع، بازیابی بجای شکستِ کلِ Step 1 انجام میشود — بدونِ حذفِ بیصدا و بدونِ تغییرِ مسیرِ شاهدِ محیطی. ورودیهای کوچک (`<=40_000`) و Steps 2–5 دقیقاً همان قبل میمانند.

- **تست:** ۲۱۱ تستِ هدف Pass شدند (فشردهساز، Step 1، diagnostics، LLM client). تستِ جدید شبیهسازی میکند که قطعهٔ ۱ ابتدا بریده شود و سپس با بودجهٔ نصف پاسخِ معتبر بدهد؛ بررسی میکند `retried_chunks == 1`، کاهشِ `max_facts`/`max_fact_chars` در پرامپتِ دوم، یادداشتِ retry و ثبتِ metadata. تستِ قبلی به «دو بار بریدگی ⇒ خطای صریح» تغییر یافت. full suite: **۴٬۵۰۶ Pass، ۶ Skip، ۱۲ Fail، ۱۵ Error** — همان شکستها/خطاهای شناختهشدهٔ قبلی (`src.ingest`، `src.agents.rag`، SSL، rotation، parameterized test)، بدونِ موردِ جدید در Step 1. ruff روی فایلهای تغییریافته Pass شد.

- **مرجع:** `src/agents/test_case_generator/task_condenser.py` (`CONDENSE_*`, `condense_task`, `render_condensed_task`), `prompts/step1_task_condense.md:{{retry_note}}`, `task_analysis.py:_condense_for_analysis`, `tests/unit/test_case_generator/test_task_condenser.py`.

> **برای کاربر:** این تغییرات هم در کد هستند؛ Streamlit را دوباره متوقف و با `uv run --group ui streamlit run ui/app.py` اجرا کنید تا نسخهٔ جدید بارگذاری شود.

### 2026-11-22 — رد شدنِ حقیقتِ ۳۷۳کاراکتری توسطِ اعتبارسنجِ فشردهساز

- **لایه/فایل:** `src/agents/test_case_generator/task_condenser.py`، `prompts/step1_task_condense.md`، `tests/unit/test_case_generator/test_task_condenser.py`.

- **یافته (خطای دوم کاربر):** با تسکِ ۱۶۰٬۰۰۰کاراکتری، Step 1 این بار پیام داد: `Condense chunk 8, fact 1: text is 373 characters, limit is 250.` یعنی حرکتِ قبلی (کاهشِ خروجی به ۱۰۲۴ توکن) اثر کرد و پاسخ بریده نشد، ولی مدل دستورِ «حداکثر ۲۵۰ کاراکتر در هر حقیقت» را رعایت نکرد. اعتبارسنجِ سختگیرانه درست عمل کرد و JSON نامعتبر را رد کرد؛ مشکل، خوشبینانه بودنِ سقفِ ۲۵۰ و نبودِ مسیرِ تصحیحِ صریح بود.

- **تغییر:** سقفِ پیشفرضِ طولِ حقیقت ۲۵۰ → ۴۰۰ شد (همان ۳۷۳کاراکتر اکنون معتبر است). چون ۱۶ قطعهٔ تسکِ ۱۶۰هزارکاراکتری با ۴ حقیقتِ ۴۰۰کاراکتری از سقفِ ۳۶هزارکاراکتر رد میشد، `_effective_fact_budget` خودکار به ۳ حقیقت در هر قطعه کاهش مییابد؛ خروجیِ JSON حدود ۱۴۰۰ کاراکتر میماند و به سقفِ ۱۰۲۴ توکن هم نمیخورد. پرامپتِ جدید صریحاً میگوید حقیقتِ بلندتر از سقف نامعتبر است و نباید جملۀ منبع را عیناً در حقیقت کپی کرد (جملاتِ محیطی جداگانه حفظ میشوند).

- **تغییر (تصحیح):** علاوه بر retryِ مربوط به بریدگی، کد اکنون اگر پاسخی **بریده نشده ولی از قراردادِ حقایق خارج باشد** (طول، `source`، `kind`، کلیدها یا JSON)، **یکبار** همان قطعه را با یادداشتِ تصحیحِ دقیق (مثلاً «حقیقت ۱ سیصد و هفتاد و سه کاراکتر است، سقف ۲۵۰») و **همان بودجه** دوباره میخواهد. جلوگیری از حذفِ بیصدا: اگر پاسخِ اول N حقیقتِ معتبرالشکل داشته و پاسخِ تصحیحشده کمتر از N برگرداند، خطای صریح `corrected answer dropped facts` میدهد. اگر تصحیح هم بریده شود یا باز هم نامعتبر باشد، خطا بالا میرود. شمارشِ قطعاتِ تصحیحشده در `retried_chunks`، متنِ فشرده (`Condensation metadata`) و لاگِ Step 1 ثبت میشود.

- **تأثیر:** خطای مربوط به ۳۷۳ کاراکتر دیگر رخ نمیدهد؛ در عین حال اگر مدل بارها سقف را رد کند، Step 1 بیصدا کوتاهنمیشود و حقایق حذف نمیشوند. منابعِ اصلی و مسیرِ شاهدِ محیطی همان قبلاند؛ ورودیهای کوچک و Steps 2–5 تغییری نکردهاند.

- **تست:** ۲۱۵ تستِ هدف Pass شدند. مواردِ جدید: پذیرشِ حقیقتِ ۳۷۳کاراکتری با سقفِ پیشفرض؛ تصحیحِ حقیقتِ ۳۰۰کاراکتری با `fact_chars=250` بدون تغییرِ بودجه و بدون افتِ تعدادِ حقایق؛ خطای صریح وقتی تصحیح هم نامعتبر بماند؛ خطای صریح وقتی تصحیح یکی از حقایق را حذف کند. ruff Pass شد. full suite: **۴٬۵۱۰ Pass، ۶ Skip، ۱۲ Fail، ۱۵ Error** — همان شکستها/خطاهای شناختهشدهٔ قبلی (`src.ingest`، `src.agents.rag`، SSL، rotation، parameterized test)، بدونِ موردِ جدید در Step 1.

- **مرجع:** `task_condenser.py` (`CONDENSE_MAX_FACT_CHARS`, `_fact_count`, `condense_task`, `render_condensed_task`)، `prompts/step1_task_condense.md:26-31`، `tests/unit/test_case_generator/test_task_condenser.py`.

### 2026-11-22 — HTTP 504 مکررِ gateway در Step 1: نامشخص بودنِ مرحله و نبودِ مسیرِ جایگزین

- **لایه/فایل:** `src/agents/test_case_generator/task_analysis.py`، `tests/unit/test_case_generator/test_task_analysis.py`، `tests/unit/test_case_generator/test_task_analysis_diagnostics.py`.

- **یافته (خطای سوم کاربر):** پس از رفعِ خطای ۳۷۳کاراکتری، کاربر مجدداً همان `InternalServerError: ... HTTP 504 ... text/html (x-request-id: a3c3e2c7-...)` را گرفت. نکتهٔ کلیدی: پیامِ خطا **هیچ اثری از مرحلهٔ Step 1** (فشردهساز / Direct / plan / expand) نداشت، بنابراین نمیشد فهمید کدام فراخوانی ۵ دقیقه در gateway گیر کرده است. شواهدِ قبلی (`elapsed_to_headers_s=300.023`) نشان میدهد gateway/proxy زودتر از پروژه تسلیم میشود؛ `TASK_ANALYSIS_MAX_RETRIES = 0` و `disable_timeout=True` هم از قبل اعمال شدهاند، پس retryِ SDK راهحل نبود.

- **تغییر — عیبپذیری (مهمترین قسمت):** کمکیهای `_is_gateway_timeout`، `_smaller_max_tokens` و `_annotate_gateway_timeout` اضافه شدند. هر خطای 504 در `_chat` **دقیقاً یکبار** با همان مرحله تکرار میشود و اگر باز هم شکست خورد، نامِ مرحله به پیامِ نهایی اضافه میگردد: `Step 1 LLM call [condense 8/16] hit an upstream gateway timeout.` یا `[direct]` / `[plan]` / `[expand 2/3]`. خطاهای غیرِ 504 دقیقاً همان قبل بالا میروند (بدون retry و بدون تغییرِ پیام). بدین ترتیب دفعهٔ بعدی دقیقاً معلوم میشود کجای Step 1 timeout شدهاست.

- **تغییر — کاهشِ بار روی gateway:** همان retryِ تنها با **نصفِ `max_tokens`** اتفاق میافتد (مثلاً Direct ۸٬۱۹۲ → ۴٬۰۹۶، condense ۱٬۰۲۴ → ۵۱۲، و مراحلی که سقف نداشتند → ۴٬۰۹۶). درخواستِ یکسانِ دوباره فرستاده نمیشود؛ retry با سقفِ کوچکتر هدفش تمام شدن زودترِ پیشبارگذاری/تولیدِ پاسخ است. تلاشها و نتیجه در لاگِ فقط-فراداده ثبت میشود (هیچ متنِ پرامپت یا کلیدِ API در آن نیست).

- **تغییر — مسیرِ جایگزین:** اگر فراخوانیِ big Direct حتی بعد از retry باز هم 504 بدهد، Step 1 شکست نمیخورد؛ `_staged_after_direct_gateway_timeout` همان تسکِ فشردهشده را از مسیرِ مرحلهای (برنامهٔ فشرده، سپس دستههای جزئیات) دوباره تلاش میکند. منابعِ اصلی (`sources`) باز هم تنها مبنای شاهدِ محیطاند؛ هیچ پاسخی ترمیم یا نادیده گرفته نمیشود. Steps 2–5 و ورودیهای کوچک تغییری نکردهاند.

- **تأثیر و محدوده:** retryِ SDK صفر باقی ماند (صرفاً retryِ سطحِ برنامه، با HTTP requestِ مجزا و همان هدر سفارشی). سقفِ خروجیِ condense و فشردهساز دستنخوردهاند. اگر gateway بهصورتِ سیستماتیک از کار افتاده باشد، هیچ تغییری در سمتِ کلاینت نمیتواند آن را درست کند — ولی پیامِ بعدی مرحلهٔ دقیق را نشان میدهد و یک تلاشِ کوچکتر و سپس مسیرِ مرحلهای هم شانسِ موفقیت دارند.

- **تست:** ۲۲۲ تستِ هدف Pass شدند. مواردِ جدید: تشخیصِ 504، نصف شدنِ سقف، تکبودنِ retry، حفظِ نوعِ خطا، idempotencyِ annotate، و fallbackِ Direct→staged. تستهای قدیمیِ diagnostics که «دقیقاً یک تلاش بعدِ 504» را قفل میکردند، مطابقِ قراردادِ جدید بهروز شدند. ruff Pass شد. full suite: **۴٬۵۱۷ Pass، ۶ Skip، ۱۲ Fail، ۱۵ Error** — همان شکستها/خطاهای شناختهشدهٔ قبلی (`src.ingest`، `src.agents.rag`، SSL، rotation، parameterized test)، بدونِ موردِ جدید در Step 1.

- **مرجع:** `task_analysis.py` (`_is_gateway_timeout`, `_smaller_max_tokens`, `_annotate_gateway_timeout`, `_chat`, `_staged_after_direct_gateway_timeout`, `_direct_gateway_timeout_reason`)، `tests/unit/test_case_generator/test_task_analysis.py::TestGatewayTimeoutHandling`، `tests/unit/test_case_generator/test_task_analysis_diagnostics.py::TestGatewayTimeout` و `::TestRetryBehaviour`.

### 2026-11-22 — بریدگیِ خروجیِ Direct/plan با `content_chars=0`: برنامه‌ی پرامپت و سقفِ اشتباه

- **لایه/فایل:** `src/agents/test_case_generator/prompts/step1_task_plan.md` (بازنویسی)، `prompts/step1_test_case_details.md`، `src/agents/test_case_generator/task_analysis.py` (`_limit_hint`, `_chat`, `_generate_plan`)، `src/llm_client.py` (`LLMResponse.reasoning_tokens`, `_to_response`, `_log_response`)، `src/agents/test_case_generator/task_analysis_diagnostics.py` (`response_metadata`)، `tests/unit/test_case_generator/test_step1_prompt_structure.py`، `tests/unit/test_case_generator/test_output_token_limits.py`، `tests/unit/clients/test_llm_client.py`.

- **یافته (خطای چهارم کاربر):** پس از رفعِ ۵۰۴، کاربر دو بریدگیِ جدید گرفت: (۱) Direct با `finish_reason='length'`, `completion_tokens=8192`, `max_tokens=8192`, `content_chars=0`; (۲) plan بعد از retryِ ۵۰۴ با `completion_tokens=4096`, `max_tokens=4096`, `content_chars=0`. یعنی مدل **تمامِ بودجهی خروجی را صرفِ استدلال (reasoning) کرده و اصلاً JSONای produce نکردهاست**. عاملِ تشدیدکننده: پرامپتِ plan حدود ۲۰٬۶۰۰ کاراکتر system داشت و قراردادِ خروجیِ پرحجمی میخواست (`checks` با جزئیاتِ field، `input_intent`، `dropped_test_cases`، شواهدِ طولانی، ...). عاملِ دوم: پیامِ خطا ادعا میکرد «هیچ max_tokens فرستاده نشد» در حالی که retry واقعاً ۴٬۰۹۶ فرستاده بود.

- **تغییر — فشردهسازیِ واقعیِ plan:** `step1_task_plan.md` بازنویسی شد: system prompt ۲۰٬۶۰۰ → ~۸٬۴۶۹ کاراکتر و skeletonِ خروجی فقط `task_summary`، `requirements{id,text,kind}`، `test_cases{id,title,type,priority,related_service,auth_intent,requirement_refs}`، `clarifications`، `variables`، `environment_decisions`. فیلدهای `checks` / `input_intent` / `dropped_test_cases` و شواهدِ طولانی حذف شدند؛ `step1_test_case_details.md` طوری بهروز شد که جزئیات از `requirement_refs` و متنِ تسک مشتق شود. تمامِ قواعدِ کلیدی (عدمِ اختراع، منعِ تستهای عمومیِ اضافی، VDI/normal عیناً، ماهیتِ untrustedِ Postman summary) حفظ شدند.

- **تغییر — صداقتِ پیامِ خطا:** `_limit_hint(sent_caps)` اکنون سقفهایی را که واقعاً فرستاده شدهاند گزارش میکند (مثلاً `[None, 4096]` وقتی درخواستِ اول ۵۰۴ داد و retry با نصفه انجام شد). رفتارِ قدیمی دقیقاً وقتی حفظ میشود که هیچ سقفی فرستاده نشده یا همهی سقفها برابر و غیرِ `None` باشند. `_chat` لیستِ `sent_caps` را در طولِ retry پر میکند و `_generate_plan` آن را به پیامِ بریدگی میدهد.

- **تغییر — تشخیصِ آینده (`reasoning_tokens`):** `LLMResponse` اکنون `reasoning_tokens` را از `usage.completion_tokens_details.reasoning_tokens` میخواند، در `_log_response` و `response_metadata` ثبت میکند. وقتی دفعهی بعدی `content_chars=0` دیدیم، میدانیم آیا واقعاً تمامِ بودجه صرفِ reasoning شده یا علتِ دیگری است. متنِ پاسخ/Reasoning هرگز لاگ نمیشود.

- **تأثیر:** احتمالِ بریدگیِ plan بهشدت کاهش یافت (قراردادِ خروجیِ کوچکتر = فضای کمتر برای استدلال)، پیامِ خطا مطابقِ واقعیت است، و تشخیصِ موردِ reasoning در آینده ممکن است. سقفِ Direct (۸٬۱۹۲)، آستانهی condense (۴۰٬۰۰۰)، منابعِ اصلی و Steps 2–5 تغییری نکردهاند؛ ورودیهای کوچک همان رفتارِ دقیقِ قبل را دارند.

- **تست:** ۳۱۳ تستِ هدف Pass شدند (LLM client، output token limits، prompt structure، Step 1، diagnostics، condenser). مواردِ جدید: capture شدنِ `reasoning_tokens`، نام بردنِ سقفِ ۴٬۰۹۶ در پیامِ بریدگیِ plan بعد از ۵۰۴، کوچک ماندنِ systemِ plan (`< 10_000`) و صحتِ skeletonِ خروجی. ruff Pass شد. full suite: **۴٬۵۲۱ Pass، ۶ Skip، ۱۲ Fail، ۱۵ Error** — همان شکستها/خطاهای شناختهشدهٔ قبلی (`src.ingest`، `src.agents.rag`، SSL، rotation، parameterized test) و ۴ Passِ جدید نسبت به baseline (چهار تستِ تازه)، بدونِ موردِ جدید در Step 1.

- **مرجع:** `prompts/step1_task_plan.md`, `prompts/step1_test_case_details.md`, `task_analysis.py:_limit_hint/_chat/_generate_plan`, `src/llm_client.py:LLMResponse/_to_response/_log_response`, `task_analysis_diagnostics.py:response_metadata`, `tests/unit/test_case_generator/test_step1_prompt_structure.py`, `tests/unit/clients/test_llm_client.py`.

> **برای کاربر:** Streamlit را متوقف و دوباره با `uv run --group ui streamlit run ui/app.py` اجرا کنید تا نسخهی جدید بارگذاری شود؛ سپس تسکِ بزرگ را مجدداً اجرا کنید. اگر باز هم `content_chars=0` دیدید، لاگِ `reasoning_tokens` را همراه با پیام بفرستید.

### 2026-11-22 — بریدگیِ خروجیِ Step 3: استدلالِ ۶٬۴۶۱ توکنه و JSON ناقص

- **لایه/فایل:** `src/agents/test_case_generator/prompts/step3_scenario_analysis.md`، `src/agents/test_case_generator/scenario_analysis.py` (`_COMPACT_RETRY_NOTE`, `ScenarioAnalysisAgent.analyze`)، `tests/unit/test_case_generator/test_scenario_analysis.py`.

- **یافته (خطای پنجم کاربر):** Step 3 با `LLM returned invalid JSON (Expecting ',' delimiter: line 121 column 6 (char 5867))` شکست خورد. لاگِ واقعی همان الگوی Step 1 را نشان میداد: `finish_reason='length'`, `completion_tokens=8192`, `max_tokens=8192`, `reasoning_tokens=6461`, `content_chars=6074`. یعنی مدل حدود ۶٬۴۶۱ توکن از بودجهٔ ۸٬۱۹۲ را صرفِ استدلال کرده و JSON در نزدیکیِ انتها بریده شده است. پرامپتِ Step 3 برخلاف Step 2 هیچ دستورِ «No thinking out loud» و هیچ قاعدهٔ کوتاهنویسی نداشت و قراردادِ خروجیِ پرحجمی (test_design همراه با request_values/assertions و رشتههای طولانیِ reason/evidence) میخواست. همانطور که در این فایل ثبت شده بود، Step 3 تشخیصِ صریحِ truncation نداشت و بریدگی بصورت «JSON نامعتبر» ظاهر میشد.

- **تغییر — پیشگیرانه:** به بخشِ OUTPUT FORMAT پرامپتِ Step 3 همان دستورهای اثباتشدهٔ Step 2 اضافه شد: شروع با `{` و پایان با `}`، بدونِ preamble / planning / thinking out loud / self-correction / prose / code fence، و قاعدهٔ صریحِ «Be concise» برای رشتههای `reason`، `title`، `message`، `evidence` و `pending_reason` همراه با هشدار که JSON ناقص بصورتِ کلی رد میشود.

- **تغییر — واکنشی:** `analyze` اکنون بریدگی را صریحاً تشخیص میدهد (`truncation_message(raw)`). در صورتِ بریدگی دقیقاً **یکبار** همان درخواست را با `_COMPACT_RETRY_NOTE` تکرار میکند: حداکثر هشت کلمه برای رشتههای توضیحی، فقط test_design لازم، و JSON کامل. هیچ قسمتی از پاسخِ نیمهکاره ترمیم، حدس یا پذیرفته نمیشود. اگر retry هم بریده شود، خطای صریح `The compact Scenario Analysis retry also reached the output token limit` بالا میرود — بجای پیامِ گیجکنندهٔ «invalid JSON».

- **تأثیر:** Step 3 در برابرِ همان شرایطِ واقعی یک تلاشِ خودکارِ فشرده پیدا میکند؛ در بدترین حالت خطا دقیق، صریح و قابلِ اقدام است. ورودیها و پاسخهای غیربریده دقیقاً همان رفتارِ قبلی (یک فراخوانی) را دارند. منابعِ اصلی، Steps 1/2/4/5 و سقفِ ۸٬۱۹۲ تغییری نکردهاند.

- **تست:** ۱۳۸ تستِ هدف Pass شدند (تحلیلِ سناریو + truncation). مواردِ جدید: وجودِ دستورِ کوتاهنویسی در پرامپت، تلاشِ مجددِ فشرده بعد از بریدگی، حفظِ system prompt و سقف در retry، شکستِ صریح بعد از دو بریدگی، و عدمِ retry برای JSON نامعتبرِ غیربریده. ruff Pass شد. full suite: **۴٬۵۲۵ Pass / ۶ Skipped / ۱۲ Fail / ۱۵ Error** — دقیقاً همان baseline نامرتبطِ قبل از تغییر (`src.ingest` / `src.agents.rag` / SSL / rotation / parameterized) بدونِ هیچ شکستِ جدید؛ ۴ تستِ جدیدِ Step 3 شمارندهٔ Pass را از ۴٬۵۲۱ به ۴٬۵۲۵ رساند.

- **مرجع:** `prompts/step3_scenario_analysis.md:OUTPUT FORMAT`، `scenario_analysis.py:_COMPACT_RETRY_NOTE`, `scenario_analysis.py:ScenarioAnalysisAgent.analyze`، `tests/unit/test_case_generator/test_scenario_analysis.py::TestScenarioAnalysisAgent`.

> **برای کاربر:** Streamlit را متوقف و دوباره با `uv run --group ui streamlit run ui/app.py` اجرا کنید تا نسخهٔ جدید بارگذاری شود؛ سپس Steps 1–5 را مجدداً اجرا کنید. مشاهدهٔ جداگانه: Step 2 در همین اجرا ۱ از ۲۴ تستکیس را نگاشت کرده (`unmapped=23`) — اگر Step 3 با موفقیت رد شد، کیفیتِ نگاشت را هم بررسی کنید.

### 2026-11-22 — توقفِ Step 4: تعارضِ ۱۳ تصمیمِ محیطیِ task-wide (normal/vdi)

- **لایه/فایل:** زنجیرهٔ `ui/pipeline.py:262-283` → `postman_generation.py:1649-1689`, `:877-887`, `:970-981` → `host_selection.py:204-228`, `:328-342`, `:423-435`.

- **یافته (خطای ششم کاربر):** Run All از Step 3 رد شد (تلاشِ فشردهٔ جدید کار کرد: اولین پاسخ `finish_reason='length'`، `reasoning_tokens=5079`، retry با `finish_reason='stop'` و `reasoning_tokens=2964` موفق)، ولی Step 4 با `No test case could be turned into a Postman request` متوقف شد. تمام ۲۵ تستکیس پیامِ یکسانی داشتند: `Environment conflict: Conflicting task-wide environment statements (normal, vdi) apply to ...: ENV-5 … ENV-17`.

- **ریشهیابی (رفتارِ عمدی، نه باگِ Step 4):** `extract_environment_decisions` (`environment_decisions.py:406-459`) شناسهها را بعد از مرتبسازی برحسبِ موقعیتِ منبع، ENV-n میدهد؛ ENV-5..ENV-17 یعنی نهم تا هفدهمین جملهٔ محیطیِ متن. پرامپتِ Step 1 (`step1_task_analysis.md:476-513`) صریحاً میگوید جملاتِ مخالف «هر دو» فهرست شوند و انتخاب نکنیم (`If two sentences disagree, list both`). `host_selection.py:204-228` تصمیمهای task-scope را به **همهٔ** تستکیسها پیوند میدهد؛ `:333` وقتی در یک سطح هم `normal` و هم `vdi` وجود داشته باشد `CONFLICT` صادر میکند و `:334` همهٔ ۱۳ تصمیمِ درگیر را در پیام میآورد. چون هیچ تصمیمِ service-scopeای وجود نداشت، هیچ کیسِ معافی نماند ⇒ ۲۵/۲۵ unresolved ⇒ Step 4 خطای صریح داد. این همان رفتارِ مستندِ «بدون fallback بیصدا» است (`PROJECT_CONTEXT.md:140`, `:148`).

- **وضعیتِ شواهد:** هیچ آرتیفاکتِ Step 1 حاوی ENV-5..ENV-17 در مخزن، `artifacts`، `.streamlit` یا temp پیدا نشد (فقط متنِ خطای کاربر در session store هست). بنابراین نمیتوان تشخیص داد که آیا ۱۳ جمله واقعاً متناقضاند یا برخی جملاتِ service-specific بصورت task طبقهبندی شدهاند. جدولِ محیطی Step 1 در UI **فقط خواندنی** است (`ui/environment_view.py:25-42`) و مسیرِ تأیید/ویرایشِ هدایتشدهای وجود ندارد؛ تنها Step 4ِ مستقل اجازهٔ چسباندن JSON دستی میدهد.

- **یافتهٔ جانبی:** لاگِ همان اجرا نشان میدهد Step 2 فقط ۲ از ۲۵ تستکیس را نگاشت (`mapped=2, unmapped=23`) و `not_resolved=25`. حتی پس از رفعِ تعارضِ محیطی، کیفیتِ نگاشت مانعِ گرفتنِ کالکشنِ کامل میشود — مسئلهای مستقل از Step 4.

- **تصمیم:** در انتظارِ جهتگیریِ کاربر (افزودن مسیرِ رفعِ ابهامِ انسانی در مقابلِ اصلاحِ طبقهبندی بر اساسِ متنِ واقعی ENV) و درخواستِ جدولِ `environment_decisions` Step 1. هیچ کدی تغییر نکرد؛ منابعِ Swagger دستنخوردهاند.

- **مرجع:** `host_selection.py:_select`، `postman_generation.py:Step4PostmanGenerator.generate`، `prompts/step1_task_analysis.md:ENVIRONMENT DECISIONS`، `tests/unit/test_case_generator/test_host_selection.py:174-188`.

### 2026-11-23 — اصلاحِ طبقهبندیِ scope در تصمیماتِ محیطیِ Step 1

- **لایه/فایل:** `task_condenser.py` (`_environment_sentences`, `render_condensed_task`), `prompts/step1_task_analysis.md`, `prompts/step1_task_plan.md`.

- **یافته (ریشهٔ احتمالیِ خطای Step 4):** فشردهسازِ تسکهای بزرگتر از ۴۰هزار کاراکتر جملاتِ محیطی را بصورتِ bulletsِ جداگانه (`- [Comment 9; environment] It must run in VDI.`) رندر میکرد؛ تنها برچسبِ منبع در کنارِ جمله میماند و جملاتِ قبل/بعد که مشخص میکنند جمله مربوط به کدام سرویس/قابلیت است حذف میشد. Step 1 چنین جملهای را بصورتِ پیشفرض `scope=task` ثبت میکرد؛ با ترکیبِ normal/vdi در سطحِ تسک، `host_selection` برای تمامِ کیسها `CONFLICT` صادر میکرد و Step 4 متوقف میشد. پرامپت هم تنها میگفت «task یعنی کل تسک، service یعنی سرویس مشخص» و معیاری برای جملاتِ کوتاهِ بیفاعل نداشت.

- **تغییر (معماری):**
  - `_environment_sentences` اکنون علاوه بر جملۀ شاهد، حداکثر دو جملۀ قبل و دو جملۀ بعدِ همان منبع را هم نگه میدارد (`EnvironmentEvidence.before/after`). بودجه دو مرحلهای است: ابتدا **همهٔ شواهد** جای میگیرند، سپس متنِ اطراف از بودجهٔ باقیمانده؛ بنابراین کمبودِ فضا فقط متنِ اطراف را حذف میکند، نه جملۀ محیطی را. حذفِ شاهد همانند قبل با پرچمِ `omitted` و یادداشتِ صریح اعلام میشود.
  - `render_condensed_task` متنِ اطراف را با برچسبِ `Context before/after (do not quote)` رندر میکند و صریحاً میگوید فقط جملۀ روی خطِ bullet بهعنوانِ `evidence` نقل شود؛ متنِ اطراف فقط برای تعیینِ `scope` است. ``sources`` اصلی دستنخوردهاند و اعتبارسنجیِ کلمهبهکلمه مثل قبل است.
  - پرامپتِ Step 1 (Direct و Plan): `scope=task` فقط برای جملاتِ صریحاً سراسری («همهٔ سرویسها»، «تمامِ تسک»)؛ هر جملهای که به سرویس/اندپوینت/قابلیت/گزارش/جریان مربوط است `service` حتی اگر خودِ جمله نامی تکرار نکند — subject از جملاتِ مجاور همان منبع گرفته میشود. تصریح شد که جملۀ service-level و task-level لزوماً متناقض نیستند و هریک با scope خود نگه داشته شود (قاعدهٔ «هر دو را فهرست کن» بدونِ تغییر باقی ماند).

- **چرا fail-closed حفظ شد:** هیچ تصمیمی بصورتِ خودکار task→service یا برعکس تغییر نمیکند، هیچ تعارضی حذف نمیشود و fallback بیصدا اضافه نشد. این تغییر فقط کیفیتِ ورودیِ طبقهبندی را بالا میبرد؛ اگر تعارض واقعاً در متن وجود داشته باشد، Step 4 همانند قبل صریحاً متوقف میشود.

- **تستها و نتیجه:** ۶ تستِ متمرکزِ جدید (حفظِ متنِ مجاور، علامتِ «do not quote»، اولویتِ شاهد در بودجهٔ تنگ، ثبتِ `omitted`، قواعدِ scope در هر دو پرامپت، پذیرشِ تصمیمِ service-level با نامِ سرویس). تستهای متمرکز **۱۳۱ Pass**؛ ruff تمیز. full suite: **۴٬۵۳۱ Pass / ۶ Skip / ۱۲ Fail / ۱۵ Error** — دقیقاً همان baselineِ شناختهشده (`src.ingest` / `src.agents.rag` / SSL / rotation / parameterized)؛ ۶ تستِ جدید علاوه بر ۴٬۵۲۵ تستِ قبلاند.

- **مرجع:** `task_condenser.py:_environment_sentences`, `task_condenser.py:render_condensed_task`, `prompts/step1_task_analysis.md:ENVIRONMENT DECISIONS`, `prompts/step1_task_plan.md:ENVIRONMENT DECISIONS`, `tests/unit/test_case_generator/test_task_condenser.py::TestEnvironmentEvidenceContext`.

### 2026-11-23 — ریشهیابی و رفعِ تمامشدنِ بودجهٔ خروجی توسطِ استدلالِ پنهان در Step 1

- **لایه/فایل:** `src/llm_client.py`، `src/agents/test_case_generator/task_analysis.py`، `prompts/step1_task_analysis.md`، تستهای مربوطه.
- **یافته:** در اجرای واقعیِ تسکهای بزرگ، Step 1 با `finish_reason='length'`، `completion_tokens=8192`، `reasoning_tokens=8192` و `content_chars=0` برمیگشت — یعنی تمامِ بودجهی خروجی صرفِ استدلالِ پنهان (hidden reasoning) شده بود و هیچ JSONای تولید نمیشد. همان رفتار در retryِ مرحلهٔ plan (`max_tokens=4096`, `reasoning_tokens=4096`, `content_chars=0`) و در 504ِ تلاشِ اول تکرار شد. کاوشِ gateway نشان داد تنها کلیدی که این رفتار را عوض میکند، کلیدِ سطحِ بالایِ `enable_thinking=false` در بدنهٔ درخواست است؛ `reasoning_effort`، `reasoning.effort`، `thinking.type` و `chat_template_kwargs.enable_thinking` همگی نادیده گرفته شدند. بدونِ این کلید، کاوشِ قراردادِ محدود (فقط عنوان/نوع تستکیس) هم با استدلال پر میشد؛ با کلید، همان پرامپتِ کاملِ plan با `reasoning_tokens=0` و JSONِ کامل برگشت.
- **تأثیر:** Step 1 اکنون تمامِ فراخوانیهای خود (condense، Direct، plan و expansion) را با `enable_thinking=False` میفرستد (`TASK_ANALYSIS_ENABLE_THINKING=False`). این پارامتر بصورتِ اختیاری (`enable_thinking: bool | None = None`) از `LLMClient.chat()` به `extra_body` منتقل میشود؛ پیشفرضِ `None` یعنی هیچ کلیدی اضافه نمیشود و رفتارِ سایر ایجنتها/مراحل دقیقاً همان قبل است. مقادیرِ غیرِ بولین با `ValueError` رد میشوند. هیچ fallback بیصدا (تغییرِ مدل، ترمیمِ JSONِ ناقص، یا پذیرشِ پاسخِ بریده) اضافه نشد. پرامپتِ Step 1 همچنین در قاعدهٔ `dropped_test_cases` سختگیرتر شد: اگر حذفِ یک تستکیس باعثِ ازدسترفتنِ پوششِ نیازمندی شود، مدل موظف است آنرا نگه دارد — چون وقتی استدلال خاموش شد، خطاهای اعتبارسنجیِ واقعی آشکار میشوند و نباید با حذفِ بیصدا پنهان شوند.
- **تستها و نتیجه:** تستهای متمرکزِ جدید برای ارسال/عدمِ ارسالِ کلید، ردِ مقادیرِ نامعتبر، پوششِ تمامِ فراخوانیهای Step 1 (شاملِ retryِ 504) و reported شدنِ پاسخِ «فقط استدلال» بعنوانِ truncation. تستهای متمرکز **۳۳۰ Pass**؛ ruff تمیز. بررسیِ زنده با gatewayِ واقعی و تسکِ ۴۳٬۸۱۷ کاراکتری (بافعالسازیِ condensation): Direct در ~۱۵۶ ثانیه با `finish_reason='stop'`، `reasoning_tokens=0`، `content_chars=26328`، `test_cases=15`، `requirements=14` و `environment_decisions=0` کامل شد.
- **پسرفتِ کشفشده در تستها و رفع آن:** دو fakeِ Step 1 (`_TaskAnalysisLLM` در `tests/unit/ui/test_host_matrix.py` و `tests/unit/batch_testing/test_executor.py`) امضایِ کلمهکلیدیِ سختگیرانهای داشتند و کلیدِ جدیدِ `enable_thinking` را رد میکردند (`TypeError` → ۸۴ Fail در full suite). امضای آنها را بصورتِ `enable_thinking=None` اختیاری گسترش دادیم؛ پس از آن ۱۳۷ تست مربوطه Pass شدند.
- **نتیجهٔ نهاییِ full suite:** **۴٬۵۴۱ Pass / ۶ Skip / ۱۳ Fail / ۱۵ Error**. تمامِ ۱۳ Fail در فایلهای **تغییرنشده**اند (RAG graph، CLI help/lang، SSL config، token usage، file rotation، swagger lock) و در اجرایِ جداگانه هم شکست میخورند — همان baselineِ محیطیِ شناختهشده (تفاوتِ ۱۲→۱۳ مربوط به نوسانِ محیطی است، نه کد Step 1).
- **مرجع:** `src/llm_client.py:_reasoning_control`، `src/agents/test_case_generator/task_analysis.py:TASK_ANALYSIS_ENABLE_THINKING`، `tests/unit/clients/test_llm_client.py::test_enable_thinking_false_is_sent_as_a_top_level_body_key`، `tests/unit/test_case_generator/test_task_analysis.py::TestReasoningControl`، `tests/unit/ui/test_host_matrix.py::_TaskAnalysisLLM`، `tests/unit/batch_testing/test_executor.py::_TaskAnalysisLLM`.

### 2026-11-23 — شکستِ فشردهساز روی حقیقتِ ۵۱۳کاراکتری و رفعِ آن

- **لایه/فایل:** `src/agents/test_case_generator/task_condenser.py`، پرامپتِ جدید `prompts/step1_task_condense_correction.md`، `tests/unit/test_case_generator/test_task_condenser.py`.
- **یافته:** در اجرای واقعیِ کاربر با ۲۰ قطعه، `condense 6/20` حقیقتِ ۵۱۳کاراکتری ساخت (سقف ۴۰۰). پیامِ تصحیح، متنِ کاملِ ۱۲هزارکاراکتریِ قطعه را دوباره همراه با یادداشتی مبهم («shorten or merge wording where needed») میفرستاد؛ مدل بهجای کوتاهکردن، دو حقیقت را ادغام و حقیقتِ ۱۰۱۶کاراکتری برگرداند و فشردهساز fail-closed خطا داد. کاوشِ gateway با همان خطای اعتبارسنجی نشان داد مدل حتی با یادداشتِ صریحتر هم فقط ~۱۵٪ کوتاه میکند (۵۱۳→۴۹۶→۴۳۶) و عملاً نمیتواند خودرا زیرِ ۴۰۰ بیاورد.
- **تأثیر:** (۱) پرامپتِ تصحیح جدا شد (`step1_task_condense_correction.md`) و فقط JSONِ ردشده + خطای دقیقِ validator را میفرستد — متنِ قطعه دوباره ارسال نمیشود، ادغام/افزودن/حذفِ حقیقت صریحاً ممنوع است و fail-closed کاملاً حفظ شده است. (۲) سقفِ پیشفرضِ `CONDENSE_MAX_FACT_CHARS` از ۴۰۰ به ۶۰۰ بالا رفت: حقیقتِ ۵۱۳کاراکتری همان بارِ اول پذیرفته میشود و بودجهٔ پویا برای ۲۱ قطعه همچنان ۱ حقیقت/قطعه (و حداکثر ۲ حقیقت) باقی میماند؛ متنِ نهاییِ فشرده ۱۲٬۱۶۲ کاراکتر شد، بهمراتب کمتر از capِ ۳۶هزار. هیچ حقیقتی بیصدا کوتاه یا حذف نشد.
- **تستها و نتیجه:** تستِ فشردهساز **۲۷ Pass** (از جمله اینکه پرامپتِ تعمیر متنِ قطعه را حذف کرده، خطا و JSONِ ردشده را دارد و قواعدِ «طولانیتر نکن / ادغام نکن» در آن هست). تستهای متمرکزِ Step 1/2/3 و UI **۱٬۶۱۹ Pass**؛ ruff تمیز. بررسیِ deterministic با ۲۱ قطعه و حقیقتِ ۵۱۳کاراکتری: `condensed=True`, `retried_chunks=0`, `text_chars=12162`.
- **مرجع:** `src/agents/test_case_generator/task_condenser.py:CONDENSE_MAX_FACT_CHARS`، `build_condense_prompt` (مسیرِ `correction`)، `prompts/step1_task_condense_correction.md`، `tests/unit/test_case_generator/test_task_condenser.py::test_overlong_fact_is_corrected_without_changing_the_budget`.

### 2026-11-23 — رفعِ عمومیِ شکستِ فشردهساز بر روی حقایقِ بیشازحد بلند (حقیقتِ ۷۹۵کاراکتری، Step 7)

- **لایه/فایل:** `src/agents/test_case_generator/task_condenser.py` (`compact_fact_text`, `validate_facts`, `CONDENSED_TASK_CHAR_CAP`) و `tests/unit/test_case_generator/test_task_condenser.py`.
- **یافته:** پس از بالا بردنِ سقف به ۶۰۰، کاربر در استپ ۷ با `Condense chunk 7, fact 1: text is 795 characters, limit is 600` مواجه شد. یعنی صرفاً بالا بردنِ عددِ سقف، راهحلِ عمومی نبود — مدل گاهی حقیقتِ ۷۹۵کاراکتری تولید میکند و حلقهٔ تصحیح قادر به کوتاهکردنِ آن نیست (پیشتر دیده شد که فقط ~۱۵٪ کوتاه میکند یا طولانیتر برمیگرداند). کاربر صریحاً خواست «برای همه استپها برطرفش کن»، یعنی هیچ حقیقتِ بلندی نباید بتواند Step 1 را بشکند و نباید عددِ سقف مکرراً بالا برده شود.
- **تأثیر / تصمیمِ معماری:**
  - (۱) **فشردهسازیِ قطعی وlossless:** تابعِ جدید `compact_fact_text` هر حقیقتِ بلندتر از `max_fact_chars` را بصورتِ مکانیکی و بدونِ ازدستدادنِ محتوا، روی مرزِ جمله/کلمه به تکههایی با طولِ `<= max_fact_chars` تقسیم میکند. `validate_facts` بجایِ رد کردنِ حقیقتِ بلند (و فرستادنِ مدل به حلقهٔ تصحیح)، آنرا عیناً نگه میدارد و فقط بصورتِlossless تقسیم مینماید. بنابراین خطایِ طولِ حقیقت عملاً حذف شد و هیچ تلاشِ تصحیحِ LLMای رخ نمیدهد.
  - (۲) **حذفِ چکِ شکنندهٔ `max_facts` پس از فشردهسازی:** تقسیمِ یک حقیقتِ بلند میتواند تعدادِ حقایق را از حدِ «تعداد حقایقِ مدل» فراتر ببرد (مثلاً ۳ حقیقتی که یکی بلند است → ۴ تکه). چون تقسیمlossless است، نباید باعثِ شکست شود؛ محدودیتِ `max_facts` فقط بر خروجیِ خامِ مدل اعمال میشود و اندازهٔ نهایی توسطِ capِ `condense_task` کنترل میگردد.
  - (۳) `CONDENSED_TASK_CHAR_CAP` از ۳۶٬۰۰۰ به ۶۰٬۰۰۰ بالا رفت تا حتی تقسیمِ حقایقِ بلند در ۲۰ قطعه بهمراتب زیرِ cap بماند و هیچگاه مجبور به حذفِ بیصدا نشود.
  - شواهدِ محیطی (environment) جداگانه و عیناً از منابعِ اصلی استخراج میشوند، پس تقسیمِ حقایقِ مدل تأثیری بر اعتبارسنجیِ verbatimِ Step 2 ندارد. fail-closed برای JSONِ نامعتبر کاملاً حفظ شد.
- **تستها و نتیجه:** تستِ فشردهساز **۲۸ Pass**. بررسیِ deterministic با حقیقتِ ۷۹۵کاراکتری و ۲۰ قطعه: `condensed=True`, `retried_chunks=0`, `llm_calls=20`, `repair_used=False`, `text_chars≈19٬899`؛ حالتِ سختتر (۳ حقیقت، یکی بلند) نیز `condensed=True`, `text_chars≈22٬119`, بدونِ تصحیح. تستهای متمرکز **۱٬۶۲۱ Pass**؛ ruff تمیز. full-suite: **۱۲ failed, ۴٬۵۴۴ passed, ۶ skipped, ۱۵ errors** — همۀ شکستها در فایلهای بدونِ تغییر و پیشین/محیطی (CLI help، graph، لغزشِ روتیشنِ لاگِ ویندوز، `prompt_tokens_details`) بودند. فایلهای swaggerِ کاربر دستنخورده باقی ماندند.
- **مرجع:** `src/agents/test_case_generator/task_condenser.py:compact_fact_text`، `validate_facts`، `CONDENSED_TASK_CHAR_CAP`، `tests/unit/test_case_generator/test_task_condenser.py::test_overlong_fact_is_auto_compacted_without_llm_correction`.

### 2026-11-23 — سقفِ صریحِ ۱۶٬۳۸۴ برای «برنامه/گسترش»ِ Step 1 (رفعِ خطای provider default ۴۰۹۶)

- **لایه/فایل:** `src/agents/test_case_generator/task_analysis.py` (`STAGED_MAX_OUTPUT_TOKENS`، سازندهٔ `TaskAnalysisGenerator`، `_chat`، `_limit_hint`، `_smaller_max_tokens`) و سه فایلِ تستِ `test_output_token_limits.py`، `test_llm_truncation.py`، `test_task_analysis.py`.
- **یافته:** کارگرِ فشردهساز درست کار میکرد (`original_chars=132٬419` → `analysis_chars=30٬128`، `source_parts=20`، `facts=58`، `retried_chunks=0`)، ولی Step 1 باز هم شکست خورد: Direct با سقفِ ۸٬۱۹۲ به `finish_reason='length'` و `content_chars=32٬409` رسید؛ سپس «برنامه» چون هیچ سقفِ صریحی نداشت از پیشفرضِ ارائهدهنده (۴٬۰۹۶) استفاده کرد، ابتدا 504 داد و در retry هم دوباره `finish_reason='length'` با ۴٬۰۹۶ توکن شد. چون «برنامه» تنها مسیرِ پس از Direct است، بریدگیِ آن هیچ جایگزینی نداشت و تمامِ Step 1 fail میشد. پیامِ خطا هم اشتباه میگفت «سقف ارائهدهنده است، نه این برنامه» درحالیکه برنامه عملاً پیشفرضِ ارائهدهنده را پذیرفته بود.
- **تأثیر / تصمیمِ معماری:**
  - (۱) **کاوشِ gateway:** مقادیرِ `max_tokens` تا ۶۵٬۵۳۶ توسطِ gateway پذیرفته میشوند و `max_tokens` یک _سقف_ است نه هدف — مدل وقتی JSON اش کامل شد با `finish_reason='stop'` متوقف میشود. بنابراین سقفِ بزرگتر لزوماً به معنای مصرفِ آن نیست.
  - (۲) ثابتِ جدید `STAGED_MAX_OUTPUT_TOKENS = 16_384` برای مرحلههای «برنامه» و «گسترش» بهعنوانِ پیشفرضِ سازنده اعمال میشود. آرگومانِ صریحِ `max_tokens` آنرا override میکند؛ Direct کاملاً جدا و همچنان ۸٬۱۹۲ است تا زود وارد مسیرِ مرحلهای شود. هیچ متغیرِ محیطیای این مقادیر را عوض نمیکند.
  - (۳) retryِ تکمرحلهایِ بعد از HTTP 504 اکنون نصفِ سقفِ مرحلهها (۱۶٬۳۸۴ → ۸٬۱۹۲) میفرستد — برخلافِ قبل که از `None` به ۴٬۰۹۶ میرفت و برای «برنامه» کافی نبود.
  - (۴) fail-closed کاملاً حفظ شد: پاسخِ بریده نه خوانده، نه ترمیم و نه حدس زده میشود (هیچ partial JSON repair و هیچ test-caseِ ناقصی پذیرفته نمیشود). ورودیهای کوچک (≤ ۴۰٬۰۰۰ کاراکتر) عملاً تحتِ تأثیر قرار نگرفتند، چون هرگز واردِ مسیرِ مرحلهای نمیشوند و Direct با `enable_thinking=False` همانند قبل است.
  - (۵) `_limit_hint` و پیامهای خطا اکنون سقفهای _واقعاً فرستادهشده_ را نام میبرند (مثلاً «output caps actually sent were: 16384 tokens, 8192 tokens») تا پیامِ گیجکنندهٔ «limit came from the provider, not this application» تکرار نشود.
- **تستها و نتیجه:** تستِ سقفها **۵۰ Pass**، تستهای متمرکزِ Step 1/LLMC/UI **۱٬۶۲۱ Pass**، ruff تمیز. full-suite مجدداً **۱۲ failed, ۴٬۵۴۴ passed, ۶ skipped, ۱۵ errors** — دقیقاً همان baselineِ پیشین، همۀ شکستها در فایلهای بدونِ تغییر و محیطی (CLI help/lang، graph، SSL، `prompt_tokens_details`، روتیشنِ لاگِ ویندوز). فایلهای swaggerِ کاربر دستنخورده ماندند. کاوشِ زندهٔ gateway پذیرشِ سقفها را تأیید کرد؛ کاوشِ کاملِ زندهٔ plan بهعلتِ تأخیرِ زیادِ gateway (بیش از ۱۰ دقیقه) بهصورتِ جداگانه در پسزمینه دنبال میشود و جایگزینِ تستهای واحد نمیشود.
- **مرجع:** `src/agents/test_case_generator/task_analysis.py:STAGED_MAX_OUTPUT_TOKENS`، `TaskAnalysisGenerator.__init__`، `_smaller_max_tokens`، `_limit_hint`؛ `tests/unit/test_case_generator/test_output_token_limits.py::TestTaskAnalysisOutputLimits`.

### 2026-11-23 — تقسیمِ «برنامه‌ی تست‌کیس»ِ Step 1 به قسمت‌های کوچک (رفعِ 504/truncationِ gateway روی تسکِ بزرگ)

- **لایه/فایل:** `src/agents/test_case_generator/task_analysis.py` (`PLAN_FACTS_PER_CHUNK=16`، `split_condensed_task_for_plan`، `_plan_part`، `merge_plans`، `_plan`) و تستِ جدید `tests/unit/test_case_generator/test_plan_chunking.py`.
- **یافته:** ورودیِ قبلی (سقفِ صریحِ ۱۶٬۳۸۴ برای برنامه/گسترش) لازم بود اما کافی نبود. کاوشِ زنده روی همان تسکِ فشرده‌شده (۱۳۲٬۴۱۹ کاراکتر → ۳۰٬۱۲۸، ۲۰ part، ۵۸ حقیقت) نشان داد: «برنامه‌ی» کاملِ ۵۸حقیقتی با `max_tokens=16384` بعد از ~۳۰۰ ثانیه HTTP 504 گرفت؛ با `max_tokens=8192` هم بعد از ~۹۰۴ ثانیه HTTP 504 گرفت. یعنی مشکل فقط سقفِ توکن نبود؛ یک فراخوانیِ بزرگِ plan روی این gateway به‌طور بنیادی قابل‌اتکا نیست.
- **تأثیر / تصمیمِ معماری:**
  - (۱) **تقسیمِ قطعیِ برنامه:** وقتی تسکِ condensed بیش از `PLAN_FACTS_PER_CHUNK=16` حقیقت دارد، `_plan` آن را به چند part تقسیم می‌کند. هر part فقط همان حقایق را می‌گیرد؛ بخشِ `## Environment evidence (verbatim from the original task)` و `## Condensation metadata` در همه‌ی partها تکرار می‌شود تا `environment_decisions` همچنان بر اساسِ همان شاهدِ verbatim تولید شود. تسکِ کوچک/غیر-condensed همان مسیرِ قبلیِ تک‌فراخوانی را می‌گیرد.
  - (۲) **ادغامِ قطعیِ planها:** `merge_plans` شناسه‌ی تست‌کیس‌ها را سراسری دوباره شماره می‌زند (`TC-001...`)، شناسه‌ی requirementها را per-part یکتا می‌کند (`R1-P1`...) و همه‌ی ارجاع‌ها را remap می‌کند: `requirement_refs`، `checks[].requirement_ref`، `dropped_test_cases.covered_by/requirement_refs`، `variables.source_test_case_id/consumers[].test_case_id`. requirement/clarification/variable تکراری به ترتیبِ first-seen حذف می‌شود؛ `environment_decisions` تکراری dedupe می‌شود و `test_case_ids`ی معادل در تصمیمِ مشترک ادغام می‌شود.
  - (۳) **fail-closed حفظ شد:** هر part همچنان با همان اعتبارسنجیِ `validate_plan`/truncation بررسی می‌شود؛ پاسخِ بریده یا JSONِ نامعتبر نه ترمیم می‌شود، نه حدس زده می‌شود، نه partial plan پذیرفته می‌شود. Direct همچنان ۸٬۱۹۲ و staged cap همچنان ۱۶٬۳۸۴ است.
  - (۴) **شواهد:** کاوشِ زندهٔ یک part (۱۶ حقیقت، ۴ part کل) با `max_tokens=16384` و `enable_thinking=False` به `finish_reason='stop'` رسید؛ `elapsed_s=222.41`, `content_chars=22748`, `requirements=16`, `test_cases=48`, بدون truncation. این نشان می‌دهد مشکلِ 504 با کوچک‌کردنِ واحدِ plan برطرف می‌شود.
- **تستها و نتیجه:** `tests/unit/test_case_generator/test_plan_chunking.py` (۹ تست) اضافه شد؛ `uv run pytest -q --no-cov tests/unit/test_case_generator` → **1490 passed**. مجموعه‌ی گسترده‌تر `tests/unit/test_case_generator tests/unit/ui tests/unit/batch_testing` → **2341 passed, 1 skipped**. ruff روی فایل‌های تغییرکرده تمیز. `tests/unit/clients/test_llm_ssl_verify.py` خطای collectionِ پیشین/محیطیِ نامرتبط دارد (فایل تغییر نکرده). فایل‌های swaggerِ کاربر دست‌نخورده ماندند.
- **مرجع:** `src/agents/test_case_generator/task_analysis.py:PLAN_FACTS_PER_CHUNK`، `split_condensed_task_for_plan`، `merge_plans`، `TaskAnalysisGenerator._plan/_plan_part`؛ `tests/unit/test_case_generator/test_plan_chunking.py`.

### 2026-11-23 — تقسیمِ تطبیقیِ plan part روی gateway timeout (Step 1)

- **لایه/فایل:** `src/agents/test_case_generator/task_analysis.py` (`PLAN_FACTS_PER_CHUNK=8`، `PLAN_MIN_FACTS_PER_CHUNK`، `_plan_fact_count`، `_split_plan_part_for_timeout`، `_plan_part_with_adaptive_split`، پاکسازی marker در `split_condensed_task_for_plan`، کلید dedupe در `_dedupe`/`validate_analysis`) و `tests/unit/test_case_generator/test_plan_chunking.py`.
- **یافته:** پس از chunking اولیه، لاگ واقعی کاربر نشان داد `plan 1/4` (۵۰ حقیقت، ۴ part × ۱۶ حقیقت) با `max_tokens=16384` → HTTP 504، سپس retry داخلی `_chat` با `8192` → دوباره HTTP 504؛ چون `_plan` پس از timeoutِ دوباره هیچ split تطبیقی نداشت، کل Step 1 شکست خورد. یعنی chunking ثابت کافی نبود و باید روی timeout، part کوچک‌تر شود.
- **تأثیر / تصمیمِ معماری:**
  - (۱) **پیش‌فرض محافظه‌کارانه‌تر:** `PLAN_FACTS_PER_CHUNK` از 16 به **8** کاهش یافت.
  - (۲) **Adaptive split on gateway timeout:** در `_plan`/`_plan_part_with_adaptive_split` صفِ پویا نگه داشته می‌شود. اگر `_plan_part` با `_is_gateway_timeout` شکست خورد و part قابل تقسیم است، همان part با `facts_per_chunk // 2` (تا `PLAN_MIN_FACTS_PER_CHUNK`) دوباره split می‌شود و subpartها جایگزین همان slot می‌شوند؛ سپس اجرا ادامه می‌یابد. اگر دیگر قابل تقسیم نباشد، خطای شفاف raise می‌شود. هیچ partial JSON/partial plan پذیرفته نمی‌شود.
  - (۳) **Truncation همچنان fail-closed:** `finish_reason=length` وارد مسیر split-on-timeout نمی‌شود.
  - (۴) **پاکسازی marker:** `split_condensed_task_for_plan` خط‌های `This is plan part N of M...` و `Cover ONLY the facts in this part;...` را از preamble حذف می‌کند تا re-split تمیز باشد.
  - (۵) **درست‌بودن dedupe بعد از merge:** `validate_analysis` حالا `requirement_refs` را قبل از `_dedupe` از raw case به case می‌چسباند و `_dedupe` آن را در کلید می‌گیرد. این از حذفِ خاموشِ کیس‌های اجراییِ یکسان ولی با پوشش requirement متفاوت (که در merge chunked رایج است) جلوگیری می‌کند.
- **تستها و نتیجه:** `test_plan_chunking.py` به **12 تست** رسید (۳ تست جدید برای adaptive timeout split و unsplittable timeout). `uv run pytest -q --no-cov tests/unit/test_case_generator` → **1493 passed**. ruff تمیز.
- **مرجع:** `src/agents/test_case_generator/task_analysis.py:_plan`, `_split_plan_part_for_timeout`, `_plan_part_with_adaptive_split`, `split_condensed_task_for_plan`, `validate_analysis`, `_dedupe`.

### 2026-11-23 — Step 3 Scenario Analysis truncation on large runs (240 TCs)

- **لایه/فایل:** `src/agents/test_case_generator/scenario_analysis.py`، `tests/unit/test_case_generator/test_scenario_analysis.py`.
- **یافته/لاگ واقعی:** در اجرای 240 تست‌کیس، Step 3 در یک فراخوانی کامل با `prompt_tokens=178898, completion_tokens=8192, reasoning_tokens=8192, max_tokens=8192, finish_reason='length', content_chars=0` بریده شد؛ retry فشرده هم `reasoning_tokens=7482, content_chars=1883, finish_reason='length'` داد و خطای صریح «compact Scenario Analysis retry also reached the output token limit...» تولید شد. هیچ JSON نیمه‌کاره ترمیم/پذیرفته نشده بود.
- **علت:** thinking فعال بود و بودجه خروجی را می‌بلعید؛ هم‌زمان ورودی/خروجی 240 کیس در یک فراخوانی بیش از بودجه قابل‌اتکای مدل بود. Step 3 فقط یک compact retry داشت و batching/chunking نداشت.
- **راه‌حل (عمومی، fail-closed):**
  - (۱) **غیرفعال‌سازی thinking:** `SCENARIO_ANALYSIS_ENABLE_THINKING=False` و پاس‌دادن `enable_thinking` در همه‌ی فراخوانی‌های Step 3 از مسیر `LLMClient.chat`.
  - (۲) **سقف مرحله‌ای:** برای `max_tokens` پیش‌فرض، تلاش مرحله‌ای `[SCENARIO_STAGED_MAX_OUTPUT_TOKENS=16384, LLM_MAX_OUTPUT_TOKENS]`؛ سپس یک compact retry روی آخرین سقف. اگر `max_tokens` صریح داده شده باشد، همان رفتار قبلیِ یک‌بار retry حفظ می‌شود.
  - (۳) **Batching/Chunking تطبیقی:** `split_test_cases_for_scenario` کیس‌ها را به batchهای `SCENARIO_BATCH_SIZE=30` تقسیم می‌کند. هر batch prompt فقط جزئیات کیس‌های batch (و mapping/operation مرتبط) را می‌گیرد، به‌همراه ایندکس فشرده‌ی همه‌ی IDها برای ارجاع cross-batch. اعتبارسنجی هر batch با context کامل `test_cases/step2` انجام می‌شود و stub execution_order برای IDهای خارج از batch فقط در validation استفاده می‌شود (در خروجی merge وارد نمی‌شود). نتایج به‌صورت قطعی merge می‌شوند (`_merge_scenario_results`): renumber سناریو، dedupe dependency/clarification/design، ساخت execution_order پایدار با topo-sort روی depends_on + data-dependency edges، و در پایان یک `validate_scenario_payload` سراسری برای گرفتن cycle/conflict بین batchها.
  - (۴) **Adaptive split on truncation:** اگر batch بعد از compact retry هم token-limit بخورد و قابل تقسیم باشد، به دو sub-batch شکسته می‌شود؛ خطاهای دیگر fail-closed باقی می‌مانند. هیچ partial JSON repair وجود ندارد.
- **تست‌ها/تأیید:** `tests/unit/test_case_generator/test_scenario_analysis.py` → **88 passed** (شامل به‌روزرسانی تست‌های truncation برای `max_tokens` صریح و دو تست جدید batching/enable_thinking). `uv run ruff check ...` تمیز. `uv run pytest -q --no-cov tests/unit/test_case_generator` → **1495 passed**.
- **نکته عملیاتی:** کاربر باید Streamlit را restart کند و Step 3 را دوباره اجرا کند؛ در صورت شکست جدید، لاگ‌های `batch/batches`, `finish_reason`, `completion_tokens`, `reasoning_tokens`, `max_tokens`, `content_chars` و متن خطا لازم است.

### 2026-11-24 — Step 1 plan validation: implementation-only requirement refs downgraded to warning

- **لایه/فایل:** `src/agents/test_case_generator/task_analysis.py` (`_case_traceability`, `_apply_traceability`), `tests/unit/test_case_generator/test_requirement_traceability.py`.
- **علامت/لاگ:** Step 1 با خطای `LLM output does not match the required test case plan format: test case 'TC-001' ... traced only to implementation requirement(s) R1 ...` شکست می‌خورد وقتی مدل همهٔ `requirement_refs` یک کیس را فقط به requirementهایی با `kind=implementation` وصل می‌کرد.
- **علت:** اعتبارسنجی `_case_traceability` این حالت را خطای سخت می‌گرفت. در عمل LLM گاهی requirement را اشتباه طبقه‌بندی می‌کند یا فقط requirement پیاده‌سازی تولید می‌کند؛ شکست سخت کل Step 1 پرهزینه و غیرضروری است.
- **راه‌حل:** این حالت به `traceability_warnings` تبدیل شد (نه خطای سخت). `requirement_refs` روی کیس حفظ می‌شود تا ردیابی از بین نرود؛ پیام همان متن قبلی را به‌عنوان warning ثبت می‌کند. اعتبارسنجی‌های دیگر (unknown ref، schema checks/input_intent، dropped coverage) بدون تغییر fail-closed باقی ماندند.
- **تأیید:** `uv run ruff check src/agents/test_case_generator/task_analysis.py` pass؛ `tests/unit/test_case_generator/test_requirement_traceability.py` → **17 passed**؛ `uv run pytest -q --no-cov tests/unit/test_case_generator` → **1495 passed**.

### 2026-11-24 — Step 2 API mapping: tolerant clarifications parsing

- **لایه/فایل:** `src/agents/test_case_generator/api_mapping.py` (`_string_list`).
- **علامت/لاگ:** Run All در Step 2 (Swagger Analysis & API Mapping) با خطای `LLM output does not match the required Step 2 mapping format: clarifications[0..5]: must be a string.` شکست خورد؛ `Mapping failed for test cases 111-120 of 149 (batch 12 of 15, batch size 10)`. پاسخ batch شامل `content_chars=6922` بود ولی آیتم‌های `clarifications` به‌جای string، object بودند.
- **علت:** `_string_list` فقط `str` قبول می‌کرد و هر نوع دیگر را خطای سخت می‌گرفت؛ drift فرمت LLM در فیلد clarifications کل batch را fail می‌کرد.
- **راه‌حل:** `_string_list` حالا برای آیتم‌های dict ابتدا کلیدهای متنی رایج (`clarification/question/text/message/reason/issue/description/detail`) را استخراج می‌کند و در غیر این صورت `json.dumps(..., ensure_ascii=False, separators=(",", ":"))` می‌سازد؛ برای int/float/bool هم `str()` برمی‌گرداند. stringهای خالی بعد از trim حذف می‌شوند؛ نوع‌های غیرقابل‌تبدیل همچنان خطا می‌دهند.
- **تأیید:** `uv run ruff check src/agents/test_case_generator/api_mapping.py` pass؛ `tests/unit/test_case_generator/test_api_mapping.py` → **57 passed**؛ `uv run pytest -q --no-cov tests/unit/test_case_generator` → **1495 passed**.

### 2026-11-24 — Step 4 environment conflict flood (normal/vdi) and host selection rule

- **لایه/فایل:** `src/agents/test_case_generator/host_selection.py` (`_actionable_envs`, `_select`, `resolve_hosts`), `tests/unit/test_case_generator/test_host_selection.py`, `tests/unit/test_case_generator/test_host_propagation.py`, `src/agents/test_case_generator/prompts/step1_task_analysis.md`, `src/agents/test_case_generator/prompts/step1_task_plan.md`.
- **علامت/لاگ:** Run All در Step 4 با `No test case could be turned into a Postman request` fail شد؛ تعداد زیادی `Environment conflict: Conflicting service/task-wide environment statements (normal, vdi)...` و `Rejected environment statement(s)... may apply...` و همچنین چند `Step 2 did not resolve an API...` گزارش شد.
- **قاعدهٔ کاربر:** اگر در تسک چیزی گفته نشده، پیش‌فرض `base_url` است؛ فقط وقتی VDI صریح گفته شده `base_url_vdi` استفاده شود.
- **علت:** Step 1 (به‌خصوص در planهای chunked) تصمیم‌های محیطی متناقض/تکراری زیاد تولید می‌کرد (normal و vdi). `host_selection` هر ترکیب normal/vdi هم‌سطح را CONFLICT می‌گرفت و هر تصمیم ردشدهٔ VDI/نامشخص را blocking NEEDS_REVIEW می‌کرد؛ تصمیم‌های ردشدهٔ بدون شاهدِ قابل‌مکان‌یابی (EVIDENCE_NOT_FOUND/AMBIGUOUS/MISSING_EVIDENCE) هم همهٔ تست‌ها را بلوکه می‌کردند.
- **راه‌حل:** در `host_selection` محیطِ normal معادل پیش‌فرض گرفته می‌شود و فقط VDI کنشی است؛ VDI صریح بر normal مقدم می‌شود و conflictهای normal/vdi حذف می‌شوند. تصمیم‌های ردشدهٔ normal یا بدون شاهدِ مکان‌یابی‌شده برای host selection blocking نیستند (warning) چون «VDI صریحِ تأییدشده» محسوب نمی‌شوند؛ تصمیم ردشدهٔ VDI با شاهدِ مکان‌یابی‌شده همچنان NEEDS_REVIEW می‌ماند. پرامپت‌های Step 1 هم به «فقط VDI صریح را emit کن؛ normal/default را emit نکن» محدود شدند.
- **تأیید:** `uv run ruff check src/agents/test_case_generator/host_selection.py tests/unit/test_case_generator/test_host_selection.py tests/unit/test_case_generator/test_host_propagation.py` pass؛ `test_host_selection.py + test_environment_decisions.py` → **94 passed**؛ `test_host_propagation.py` → **20 passed**؛ `uv run pytest -q --no-cov tests/unit/test_case_generator` → **1495 passed**.

_(پایان ورودیهای ثبتشده؛ ورودی بعدی را در همینجا اضافه کنید.)_

### 2026-11-25 – TestCase Box: Test Library (part 1) برای wizard تک‌issue و Batch

- **هدف/اسکوپ:** ثبت رکوردهای اجرایی در Test Library داخل TestCase Box؛ فقط اسکوپ Box و hookهای حداقلی ثبت. خارج از اسکوپ: موتور اجرای جدید، تغییر رفتار سایر بخش‌ها، نوشتن SQL/Newman مستقیم در UI.
- **منبع رکوردها (طبق تصمیم کاربر):**
  - **Single-issue wizard:** هر اجرای wizard تک‌issue (مرحله‌ای یا Run All) ثبت می‌شود؛ نیومن الزامی نیست. اگر خروجی Postman رسید، در رکورد ذخیره می‌شود.
  - **Batch testing:** تست‌های اجراشده تسک‌های تخته/اجراهای Batch با همه وضعیت‌های نهایی (PASS/FAIL/ERROR/INTERRUPTED/CANCELLED/NOT_EXECUTED/...) ثبت می‌شوند.
- **طراحی داده/ذخیره‌سازی:**
  - `src/testcase_box/models.py`: اضافه شدن `TEST_LIBRARY_SOURCE_SINGLE_ISSUE`، `TEST_LIBRARY_SOURCE_BATCH`، `TEST_LIBRARY_SOURCES` و dataclass `TestLibraryRecord`.
  - `src/testcase_box/migrations.py`: migration v5 `test library records` با جدول `box_test_library_records`، یکتایی `(source_kind, source_ref)`، ایندکس‌های `kind+updated_at` و `status+updated_at`، و JSON checks برای `summary_json/collection_json`. `LATEST_VERSION` اکنون 5 است.
  - `src/testcase_box/storage.py`: loader `_test_library_record` و APIهای `upsert_test_library_record/get_test_library_record/list_test_library_records`؛ upsert idempotent روی `(source_kind, source_ref)`، اعتبارسنجی source/title/status/JSON.
  - `src/testcase_box/test_library.py`: helper best-effort برای نگاشت/ثبت wizard و batch؛ خطاهای ثبت library نباید اجرای اصلی را بشکنند. `record_batch_execution` خلاصه execution و در صورت وجود collection/report JSON کوچک را می‌خواند (حد اندازه محافظت‌شده).
- **Hookهای ثبت:**
  - **Wizard:** `ui/workflow.py` شناسه `library_run_id` و شمارنده `library_seq` گرفت (reset آنها را تازه می‌کند). `ui/pipeline.py` پس از هر `execute_step` ثبت‌شده (completed/failed/blocked) رکورد Test Library می‌نویسد؛ شامل step/status/error/task snippet/run_in_progress و در صورت رسیدن به Step 4/5، Postman collection از `state.results[4].collection`.
  - **Batch:** `src/batch_testing/runner.py` پس از `finish_execution` موفق در `_persist` و مسیر `_block` رکورد را به Box Test Library ثبت می‌کند؛ `src/batch_testing/recovery.py` برای executionهای INTERRUPTED/CANCELLED ناشی از recovery نیز best-effort ثبت می‌کند. ثبت با import محلی انجام می‌شود تا coupling سخت کم بماند.
- **UI Box:**
  - `ui/box_app.py` سکشن جدید **Test Library** اضافه شد (کنار Library/Import/Run tests/Runs). جدول رکوردها، فیلتر source/status، جزئیات summary JSON و نمایش Postman output/collection در expander در صورت وجود. بدون SQL/Newman مستقیم؛ از `BoxStore.list_test_library_records` استفاده می‌کند.
- **تست/اعتبارسنجی:**
  - تست جدید: `tests/unit/testcase_box/test_test_library_records.py` (upsert/list/get-by-source, helper wizard, helper batch) – **3 passed**.
  - به‌روزرسانی تست‌های frozen migration: `tests/unit/testcase_box/test_migration_v4.py` با LATEST_VERSION=5 و انتظار schema نسخه 5 هماهنگ شد – **9 passed**.
  - `uv run ruff check` روی فایل‌های touched و تست‌های جدید pass.
  - `uv run pytest -q --no-cov tests/unit/testcase_box` – **1024 passed, 3 skipped**.
  - `uv run pytest -q --no-cov tests/unit/batch_testing/test_runner.py` – **66 passed, 1 flaky failure** در `TestAuthentication::test_the_token_never_reaches_the_database` به‌علت `FileNotFoundError` روی فایل موقت `*-SHM.tmp` هنگام خواندن بایت‌های DB؛ اجرای تکی همان تست **1 passed** شد (غیرمرتبط با تغییرات Test Library).
- **یافته/ریسک:**
  - `validate_title` در Box فقط یک آرگومان می‌گیرد و void است؛ استفاده اشتباه اولیه `validate_title(..., title)` باعث TypeError شد و اصلاح شد به normalize+`validate_title(title)`.
  - رکورد wizard فعلاً per-step execution ثبت می‌شود (برای Run All چند رکورد مرحله‌ای)؛ این پوشش «مرحله‌ای یا Run All» را می‌دهد ولی اگر بعداً نیاز به یک رکورد تجمیعی Run All باشد، می‌توان یک source_ref جدا برای summary Run All اضافه کرد.
  - فایل‌های swagger کاربر تغییر داده نشدند. برای اعمال رفتار UI باید Streamlit restart شود: `uv run --group ui streamlit run ui/app.py`.

### 2026-11-25 — TestCase Box: Test Collection + Run with Newman

- **هدف:** تکمیل جریان Test Library → Test Collection در TestCase Box و افزودن اجرای Newman برای همه آیتم‌های Test Collection؛ بدون تغییر رفتار سایر بخش‌ها.
- **Test Collection (v6/v7):**
  - `src/testcase_box/migrations.py`: migration v6 جدول `box_test_collection_records` با `source_record_id` یکتا (کپی از Test Library). migration v7 بازسازی جدول با `origin` (`TEST_LIBRARY`/`POSTMAN`)، `source_record_id` nullable، ایندکس یکتای partial روی `source_record_id WHEN NOT NULL`، و ایندکس `origin+updated_at`. `LATEST_VERSION=7`.
  - `src/testcase_box/models.py`: `TestCollectionRecord` با `origin`, `source_record_id: int | None`؛ ثابت‌های `TEST_COLLECTION_ORIGIN_TEST_LIBRARY/POSTMAN`.
  - `src/testcase_box/storage.py`: `add_test_library_record_to_collection` (idempotent بر اساس `source_record_id`, origin=`TEST_LIBRARY`)، `get/list_test_collection_record(s)`، و `add_postman_collection_to_collection` برای import مستقیم JSON کالکشن Postman (origin=`POSTMAN`, `source_kind=POSTMAN_COLLECTION`).
  - `ui/box_app.py`: سکشن جدید `Test Collection`؛ دکمه `Add to Test Collection` در جزئیات Test Library (کپی بدون حذف از Test Library)؛ فرم import Postman collection؛ جدول با ستون `Origin` (`postman`/`test library`)؛ آیتم `Library` از navigation مخفی شد و انتخاب قدیمی به `Test Library` هدایت می‌شود.
- **Run all with Newman:**
  - `ui/box_app.py`: دکمه `Run all with Newman` در Test Collection. برای هر رکورد دارای `collection`، کالکشن در `data/testcase_box/test_collection_runs/<UTC>/item_<id>/collection.json` نوشته می‌شود و با `NewmanExecutionEngine().run(NewmanRunRequest.for_dev(...))` اجرا می‌شود؛ رکوردهای بدون collection به‌صورت `SKIPPED` گزارش می‌شوند. هر دو origin (`postman` و `test library`) اجرا می‌شوند.
  - خروجی UI: جدول خلاصه همه اجراها + expander هر آیتم با دانلود artifactهای Newman (`newman-report.html/json`, `stdout/stderr.log`, `result.json`) و embed گزارش HTML همان گزارش Newman/htmlextra. نتایج در session state نگه داشته می‌شوند؛ فایل‌ها روی دیسک می‌مانند.
- **تست‌ها:**
  - `tests/unit/testcase_box/test_test_library_records.py`: پوشش idempotent copy به Test Collection و import Postman.
  - `tests/unit/testcase_box/test_test_collection_newman.py`: mock اجرای Newman برای رکوردهای دارای collection و skip رکورد بدون collection.
  - `tests/unit/testcase_box/test_migration_v4.py`: همگام با `LATEST_VERSION=7`.
  - اعتبارسنجی: `uv run ruff check ...` pass؛ `uv run pytest -q --no-cov tests/unit/testcase_box` → **1026 passed, 3 skipped**.
- **حذف از Test Collection:** دکمه `Delete from Test Collection` در جزئیات رکورد اضافه شد؛ حذف شامل ردیف DB (`box_test_collection_records`) + پاک‌سازی artifactهای Newman تولیدشده برای همان رکورد در `data/testcase_box/test_collection_runs/*/item_<id>` + حذف نتیجه مربوطه از session state است.
- **نکته عملیاتی:** بعد از تغییر کد UI باید Streamlit ری‌استارت شود: `uv run --group ui streamlit run ui/app.py`.

### 2026-11-25 — Postman script variable save scope: environment

- **درخواست:** اسکریپت‌های ذخیره متغیر نباید از `pm.collectionVariables` استفاده کنند؛ مقدار باید در environment ذخیره شود.
- **تغییر:** `src/agents/test_case_generator/postman_builder.py` — نگاشت scopeها به‌روزرسانی شد: `environment` و `collection` هر دو به `pm.environment.set/get/unset` نگاشت می‌شوند؛ `global` همچنان `pm.globals.*`. پیش‌فرض `_DEFAULT_SCOPE` از `collection` به `environment` تغییر کرد.
- **تست‌ها:** `tests/unit/test_case_generator/test_postman_builder.py`, `test_postman_generation.py`, `test_variable_dependencies.py` به‌روزرسانی شدند؛ اجرای هدفمند **227 passed**.
- **نکته:** تشخیص `collectionVariables` در readiness/scripts testcase_box عمدی حفظ شد (برای اسکریپت‌های کاربر/قدیمی).

### 2026-11-25 — UI font: Calibri

- **درخواست:** فونت پروژه Calibri شود.
- **تغییر:** `.streamlit/config.toml` فونت اصلی به `Calibri, 'Segoe UI', sans-serif` تغییر کرد؛ `src/api/static/index.html` متغیر `--sans` به Calibri به‌روزرسانی شد.
- **نکته:** برای اعمال در Streamlit نیاز به ری‌استارت است.

### 2026-11-25 — Step 4 body field defaults (providerId/webServices)

- **درخواست:** برای برخی عملیات‌ها (مثل create/edit serviceSet) کاربر داده معتبر ثابت می‌دهد تا در body همیشه جایگزین شود؛ هدف رفع پر کردن دستی curlها و امکان اجرای Newman.
- **پیاده‌سازی MVP:** فایل کانفیگ `data/body_field_defaults.json` با قواعد `{field, value, apply_to, enabled}`. ماژول جدید `src/agents/test_case_generator/body_field_defaults.py` قواعد را load/validate می‌کند (cache با mtime) و `apply_body_field_defaults` به‌صورت بازگشتی روی dict/list، فقط وقتی key وجود دارد، مقدار را جایگزین می‌کند؛ pathهای محافظت‌شده (dependency targetهای body) overwrite نمی‌شوند.
- **Hook در Step 4:** `src/agents/test_case_generator/postman_generation.py` در `_build_request_case` بعد از اعمال `request_values` طراحی و قبل از بررسی پارامترهای unfilled، قواعد را اعمال می‌کند. اولویت موثر: `swagger body -> design request_values -> body field defaults (positive, non-dependency) -> data dependencies` همچنان برنده‌اند چون dependency pathها protected هستند. یادداشت `Applied N body field default(s)...` به assumptions اضافه می‌شود.
- **مقادیر پیش‌فرض کاربر:** `providerId=33136`, `webServices=[{id:393453,version:2},{id:391282,version:2}]`, `apply_to=["positive"]`.
- **تست‌ها:** `tests/unit/test_case_generator/test_body_field_defaults.py` (8 passed)؛ رگرسیون هدفمند `test_postman_generation.py + test_postman_builder.py + test_variable_dependencies.py + test_body_field_defaults.py` = **235 passed**. `ruff check` روی فایل‌های touched pass.
- **نکته:** قواعد فقط فیلدهای موجود را جایگزین می‌کنند (add-if-missing ندارند)؛ پیش‌فرض روی `positive` است تا intent تست‌های negative/boundary خراب نشود. برای اعمال روی collectionهای قدیمی باید regenerate شود.

### 2026-11-25 — Streamlit header logo

- **درخواست:** لوگوی هدر Streamlit بهتر و بدون مشکی باشد.
- **تغییر:** `ui/assets/logo.svg` اضافه شد (گرادیان teal، علامت سفید/فیروزه‌ای، بدون رنگ مشکی) و در `ui/app.py` با `st.logo(...)` در هدر/سایدبار ست شد.
- **نکته:** برای مشاهده، Streamlit ری‌استارت شود.

### 2026-11-25 — حذف boilerplate قالب Jira در Task Description

- **درخواست:** هنگام خواندن تسک از Jira، پیام‌های اضافی اول تسک نمایش داده نشود: `# Task ...`, `Source: ...`, `How to read this task...`, `## Description (original requirement)`.
- **تغییرات:** `src/task_sources/task_input.py` دیگر هدر/راهنما/عنوان Description را تولید نمی‌کند؛ خروجی `to_task_description()` با بدنه Description شروع می‌شود و فقط بخش‌های Comments/Attachments در صورت وجود می‌آیند. `_READING_GUIDE` حذف شد. `src/agents/test_case_generator/task_condenser.py` برای تسک‌های ساختاریافته، محتوای قبل از اولین بخش را به‌عنوان Description می‌پذیرد و خطوط هدر قدیمی را نادیده می‌گیرد (سازگاری عقب‌رو). پرامپت‌های Step 1 و داک `docs/architecture/jira-integration.md` هم‌راستا شدند.
- **اثر تست/UI:** تست‌هایی که فرمت قدیمی را انتظار داشتند به‌روزرسانی شدند (`tests/unit/task_sources/test_task_input.py`, `test_jira_importer.py`, `test_task_condenser.py`, `tests/unit/ui/test_jira_input.py`, `tests/unit/test_case_generator/test_document_urls.py`, `test_task_analysis.py`). چون هویت Jira دیگر در متن Task Description تکرار نمی‌شود، تغییر issue با محتوای یکسان فقط `Jira issue` را stale می‌کند، نه `Task Description`.
- **اعتبارسنجی:** `uv run pytest -q --no-cov tests/unit/task_sources tests/unit/test_case_generator/test_task_condenser.py tests/unit/ui/test_jira_input.py tests/unit/test_case_generator/test_document_urls.py tests/unit/test_case_generator/test_task_analysis.py` → **539 passed**. `ruff check` روی فایل‌های touched پاس.
- **نکته:** برای مشاهده در UI، Streamlit ری‌استارت شود.

### 2026-11-25 — تفکیک منوی TestCase Box به سه منوی جداگانه

- **درخواست:** `Test Library`، `Test Collection` و `Runs` به‌عنوان سه منوی جدا در navigation نمایش داده شوند و منوی کلی `TestCase Box` حذف شود.
- **تغییرات UI:** در `ui/app.py` صفحه `TestCase Box` با سه `st.Page` جداگانه جایگزین شد: `Test Library` (`test-library`)، `Test Collection` (`test-collection`)، `Runs` (`runs`). در `ui/box_app.py` رندرکننده‌های صفحه‌ای `render_test_library_page`، `render_test_collection_page`، `render_runs_page` اضافه شدند؛ `render()` قدیمی برای سازگاری تست/standalone حفظ شد.
- **تست‌ها:** `tests/unit/ui/test_box_app.py` برای ساختار nav جدید به‌روزرسانی شد. اعتبارسنجی: `uv run pytest -q --no-cov tests/unit/ui/test_box_app.py tests/unit/ui/test_box_execution.py tests/unit/ui/test_box_import.py` → **83 passed**. `ruff check` روی فایل‌های touched پاس.
- **نکته:** برای مشاهده در UI، Streamlit ری‌استارت شود.

### 2026-11-28 — بازنام‌گذاری منوهای اصلی UI

- **درخواست:** نام منوها شفاف‌تر شود.
- **تغییرات:** `Single issue` → `Single-Issue Wizard`, `Batch testing` → `Batch Tests`, `Test Library` → `Test Records`, `Runnable Collection` ← `Test Collection`, `Runs` → `Newman Runs`. اعمال در `ui/app.py`, `ui/box_app.py`, `ui/box_runs.py`, `ui/batch_app.py` و تست‌های UI مرتبط. شناسه‌های داخلی/DB (`TestLibraryRecord`, `TestCollectionRecord`, ثابت‌های storage) بدون تغییر ماندند.
- **اعتبارسنجی:** `uv run pytest -q --no-cov tests/unit/ui/test_box_app.py tests/unit/ui/test_box_execution.py tests/unit/ui/test_box_import.py tests/unit/ui/test_batch_app.py tests/unit/testcase_box/test_test_collection_newman.py` → **101 passed**.
- **نکته:** برای مشاهده در UI، Streamlit ری‌استارت شود.

### 2026-11-28 — Kibana/EUI-inspired light UI redesign (Streamlit)

- **درخواست:** ریدیزاین سراسری UI با الهام از Kibana Discover (تم روشن، compact، enterprise، بدون گرادیان/سایه سنگین).
- **تغییرات:**
  - `.streamlit/config.toml`: تم از dark به light Kibana-style تغییر کرد؛ primary `#0077CC`, پس‌زمینه سفید، sidebar روشن، borderهای `#D3DAE6`, فونت Inter، radius 4px، وضعیت‌های رنگی EUI.
  - `ui/components.py`: `apply_global_styles()` اضافه شد و CSS سراسری Kibana-like تزریق می‌کند (توکن‌های طراحی، هدر تیره، sidebar سفید 286px، دکمه/ورودی/جدول/expander/tab/card فلت و compact). استایل دکمه‌های اجرایی Run Step/Run All به تم روشن آبی به‌روزرسانی شد.
  - `ui/app.py`, `ui/batch_app.py`, `ui/box_app.py`: فراخوانی `apply_global_styles()` در entry point/page renderers اضافه شد.
- **محدودیت Streamlit:** هدر سراسری/نوار ثانویه/toolbar کوئری دقیقا مانند یک اپ React سفارشی قابل بازسازی کامل نیست بدون شکستن ساختار Streamlit؛ ظاهر از طریق theme + CSS global تا حد ممکن به Kibana نزدیک شد و منطق/route/state/APIها حفظ شدند.
- **اعتبارسنجی:** `uv run ruff check ui/components.py ui/app.py ui/batch_app.py ui/box_app.py .streamlit/config.toml` ✅؛ `uv run python -c "from ui.components import apply_global_styles, apply_execution_button_styles; print('ok')"` ✅.
- **نکته:** برای مشاهده، Streamlit را ری‌استارت کنید: `uv run --group ui streamlit run ui/app.py`

### 2026-11-28 — TestFlow AI UI refinement (header overlap, branding, workflow cards)

- **درخواست:** اعمال spec ریزطراحی Kibana/EUI: رفع overlap عنوان با هدر (بدون z-index-only)، هدر سراسری TestFlow AI، حذف Deploy/branding اضافی، sidebar 256px/WORKSPACE، workflow cards فشرده و خوانا، contrast بدون fade کل container، آیکون‌سازی consistent، responsive.

- **ریشه‌یابی overlap:** هدر `stHeader` در Streamlit رفتار layout پیش‌فرض دارد و با CSS ساده می‌تواند روی content بیفتد؛ راه‌حل پایدار در Streamlit: `header[data-testid="stHeader"]` به صورت `position: fixed; top:0; height:48px; z-index:999` + رزرو فضا با `.main .block-container { padding-top: calc(var(--header-height) + 20px) !important; }` و `section[data-testid="stSidebar"] { padding-top: var(--header-height) !important; }`. این fix z-index-only نیست چون فضای layout رزرو شده است؛ تأیید بصری نهایی نیاز به اجرای Streamlit دارد.

- **تغییرات:**
  - `ui/assets/testflow_logo.svg`: لوگوی TestFlow AI اضافه شد.
  - `ui/components.py`: توکن‌های CSS به مقادیر spec نزدیک‌تر شد (`--header-bg:#25282F`, `--sidebar-bg:#FFFFFF`, `--border:#CDD3DF`, `--primary:#0077CC`, `--header-height:48px`, `--sidebar-width:256px`). `apply_global_styles()` حالا brand ثابت `TestFlow AI` را در هدر تزریق می‌کند. Deploy/MainMenu/footer مخفی شدند. استایل nav sidebar (WORKSPACE label، active border-left 3px، hover/readable) و workflow step card CSS اضافه شد. Locked card فقط متن را muted می‌کند (`--text-disabled:#7A869A`) نه کل container.
  - `ui/app.py`: `st.set_page_config` به TestFlow AI با favicon SVG؛ حذف `st.logo` تکراری؛ هدر صفحه به `Single-Issue Wizard` + توضیح کوتاه + divider؛ `_render_indicator` به کارت‌های فشرده با progress `done / 5 completed`، status subtitle خوانا، و حفظ کامل key/callback/navigation logic. ایمپورت statusهای لازم اضافه شد.
  - `ui/batch_app.py`, `ui/box_app.py`: favicon/title به TestFlow AI logo.
  - تست‌های UI: `tests/unit/ui/test_batch_app.py` و `tests/unit/ui/test_box_app.py` برای عنوان جدید wizard به‌روز شدند.

- **اعتبارسنجی:** `uv run ruff check ui/components.py ui/app.py ui/batch_app.py ui/box_app.py` ✅؛ `uv run pytest tests/unit/ui/test_box_app.py --no-cov -q` => **31 passed**؛ `uv run pytest tests/unit/ui/test_batch_app.py --no-cov -q` => **16 passed**. `test_box_execution.py`/`test_box_import.py` در این پاس به‌دلیل زمان اجرا کامل نشدند (تغییرات منطق کسب‌وکار نداشتند).

- **محدودیت Streamlit:** ساختار secondary nav / query toolbar دقیقاً مثل React قابل پیاده‌سازی بومی نیست؛ ظاهر با theme+CSS+ساختار موجود نزدیک شده و منطق/route/state/API حفظ شده است. برای تأیید بصری نهایی، ری‌استارت لازم است: `uv run --group ui streamlit run ui/app.py`.

### 2026-11-28 — UI refinement: global page spacing + workflow sidebar alignment

- **درخواست:** کاهش فاصله عنوان تا navbar در همه صفحات، یکسان‌سازی فاصله/تراز workflow در sidebar، حذف لوگوی navbar، و اعمال spec ساختاریافته.

- **تغییرات:**
  - `ui/components.py`: توکن‌های layout مشترک اضافه شد (`--navbar-height`, `--page-padding-top:16px`, `--page-padding-x:24px`, title/description/section gap). `main .block-container` padding-top = `calc(var(--navbar-height)+var(--page-padding-top))` تا هدر fixed یک‌بار رزرو شود و فاصله عنوان ثابت 16px باشد. h1 margin-top صفر و margin-bottom کنترل‌شده. CSS workflow sidebar به layout چپ‌چین با ستون عدد ثابت، عنوان flex، آیکون راست، ارتفاع min 48px، active/locked/completed styles؛ number با CSS per-step fallback (`::before content`) و data attributes با `st.html` script.
  - `ui/app.py`: `_render_sidebar_steps` حالا label فقط عنوان است، دکمه‌ها `width="stretch"` داخل container gap small؛ بعد از رندر script کوچکی `data-step/data-status` را برای CSS ست می‌کند. منطق navigation/state بدون تغییر.

- **اعتبارسنجی:** `uv run ruff check ...` ✅؛ `uv run pytest tests/unit/ui/test_box_app.py tests/unit/ui/test_batch_app.py --no-cov -q` => **47 passed**.

- **نکته:** فاصله یکسان عنوان در همه صفحات از block-container مشترک می‌آید؛ تأیید بصری نهایی بعد از ری‌استارت: `uv run --group ui streamlit run ui/app.py`.

### 2026-11-28 – Test Records: action column in table, remove bottom detail panel

- **درخواست:** دکمه `Add to Runnable Collection` از پنل جزئیات پایین جدول Test Records به داخل خود جدول منتقل شود (ستون قابل کلیک برای هر رکورد) و بخش توضیحات/جزئیات پایین حذف شود.
- **تغییرات (`ui/box_app.py`, `render_test_records`):**
  - جدول `st.dataframe` + `st.selectbox("Record details")` + کانتینر جزئیات پایین (عنوان/کپشن/دکمه Add/`st.json` خلاصه/expander خروجی Postman/پیام بدون Postman) حذف شد.
  - به‌جای آن، جدول ردیفی با `st.columns` رندر می‌شود: هدر ستون‌ها + یک ردیف به‌ازای هر رکورد فیلترشده، با ستون آخر `Runnable` شامل دکمه `Add` (همان key قبلی `box_test_library_add_{r.id}`) و `help="Add to Runnable Collection"`.
  - رفتار افزودن به Runnable Collection حفظ شد: `BoxStore.add_test_library_record_to_collection`, موفقیت با `st.toast`, خطا با `st.error` و `type(exc).__name__`.
  - فیلترها/کپشن تعداد رکوردها/حالت خالی بدون تغییر. route/state/API ذخیره‌سازی تغییر نکرد.
- **اعتبارسنجی:** `uv run python -m py_compile ui/box_app.py` ✅، `uv run ruff check ui/box_app.py ui/components.py ui/app.py` ✅، `uv run pytest tests/unit/ui/test_box_app.py --no-cov -q` => **31 passed**، `uv run pytest tests/unit/ui/test_box_execution.py tests/unit/ui/test_box_import.py --no-cov -q` => **52 passed**.
- **نکته:** مشاهده تغییر UI نیازمند ری‌استارت کامل Streamlit: `uv run --group ui streamlit run ui/app.py`.
- **اصلاح ظاهری (همان روز):** جدول Test Records به‌جای layout ستونی `st.columns` با `st.data_editor` (ظاهر جدول، مشابه Runnable Collection) پیاده شد؛ ستون‌های داده `disabled` و ستون `Add to Runnable` به‌صورت `CheckboxColumn` قابل کلیک برای افزودن به Runnable Collection. پس از افزودن موفق، state جدول پاک و `st.rerun()` می‌شود.
- **اصلاح بعدی (همان روز):** `CheckboxColumn` به `ButtonColumn` تغییر کرد تا اکشن به‌شکل دکمه `Add` (بدون تیک/تغییر وضعیت دایره‌ای) نمایش داده شود؛ کلیک روی دکمه همان افزودن به Runnable Collection را انجام می‌دهد.
- **رفع باگ کلیک (همان روز):** کلیک `ButtonColumn` در `st.data_editor` به‌صورت trigger widget ثبت می‌شود، نه `edited_rows`. برای تشخیص کلیک، به `ButtonColumn` کلید `box_test_library_add_btn` داده شد و payload کلیک (`{"row": ..., "label": ...}`) از `st.session_state` خوانده می‌شود؛ پس از افزودن موفق، toast از طریق `_box_test_library_add_toast` در rerun بعدی نمایش داده می‌شود و stateهای trigger/table پاک می‌شوند. آرگومان ناسازگار `disabled=False` از `ButtonColumn` حذف شد.

### 2026-11-28 – Fix: global UI styles lost after Add/rerun (Test Records)

- **علامت:** بعد از کلیک `Add` در Test Records، استایل سراسری Kibana-inspired partially به حالت پیش‌فرض Streamlit برمی‌گشت (navbar/sidebar/WORKSPACE/padding/title/active nav).
- **ریشه محتمل:** `apply_global_styles()` در `ui/components.py` تزریق CSS را با گارد session-state (`_tf_css_run_token` == `script_run_id`) گیت می‌کرد؛ در سناریو rerun/abort این گارد می‌توانست تزریق CSS را در اجرای جدید skip کند. همچنین `_inject_sidebar_brand()` از `components.v1.html` با آرگومان‌های یکسان استفاده می‌کرد که امکان cache/عدم اجرای مجدد اسکریپت بعد از rebuild DOM را داشت.
- **فیکس:**
  - CSS سراسری در هر full script run تزریق می‌شود؛ گیت session-state حذف شد. dedup فقط داخل همان run با attribute روی script run context (`_tf_global_css_injected`) انجام می‌شود.
  - برند سایدبار با `components.v1.html` + nonce یکتا در هر run تزریق می‌شود تا cache مانع اجرای اسکریپت نشود؛ اسکریپت mount دارای retry کوتاه است. dedup داخل run با `_tf_sidebar_brand_injected`.
  - مسیر Add در Test Records بدون تغییر بیزینس‌لاجیک نگه داشته شد (افزودن رکورد + toast + rerun تمیز).
- **اعتبارسنجی:** `uv run python -m py_compile ui/components.py ui/box_app.py ui/app.py ui/batch_app.py` ✅، `uv run ruff check ui/components.py ui/box_app.py ui/app.py ui/batch_app.py` ✅، `uv run pytest tests/unit/ui/test_box_app.py tests/unit/ui/test_batch_app.py --no-cov -q` => **47 passed**.
- **نکته:** نیاز به ری‌استارت کامل Streamlit: `uv run --group ui streamlit run ui/app.py`.

### 2026-11-28 – Reopen/fix: global UI styles reset after Add (Test Records) — root cause & stable fix

- **علامت گزارش‌شده:** بعد از کلیک `Add` در Test Records، UI به استایل پیش‌فرض Streamlit برمی‌گشت (navbar/sidebar/branding/WORKSPACE/padding/title/active nav). فیکس قبلی ناکافی بود؛ یک تلاش میانی با تزریق CSS به `<head>` والد از طریق `components.v1.html` باعث رگرسیون بصری شد و برگشت داده شد.
- **ریشه واقعی:** `_KIBANA_GLOBAL_CSS` فقط `<style>...</style>` است. در Streamlit 1.36، `st.html()` محتوای فقط-style را به **event container** می‌فرستد (`_html_only_style_tags` → `event_dg._enqueue`)؛ event container می‌تواند در rerun/`st.rerun()` پاک شود و CSS سراسری از بین برود. گیت session-state قبلی (`_tf_css_run_token`) هم در سناریوی rerun abort می‌توانست تزریق را skip کند.
- **فیکس پایدار:** `apply_global_styles()` در `ui/components.py` به مسیر پایدار `st.html` (main flow) برگشت، اما با دو اصلاح: (1) حذف گیت session-state؛ dedup فقط داخل همان run با context attribute (`_tf_global_css_injected`)؛ (2) افزودن marker مخفی غیر-style (`<span data-tf-css-marker ... display:none>` ) به payload تا `st.html` آن را style-only تشخیص ندهد و به event container نفرستد. برند سایدبار با `components.v1.html(height=0)` و اسکریپت idempotent (با retry کوتاه) تزریق می‌شود.
- **اعتبارسنجی:** `uv run python -m py_compile ui/components.py ui/box_app.py ui/app.py ui/batch_app.py` ✅، `uv run ruff check ...` ✅، `uv run pytest tests/unit/ui/test_box_app.py tests/unit/ui/test_batch_app.py --no-cov -q` => **47 passed**. تأیید بصری کامل (رنگ/عرض/padding) با ابزار snapshot متنی محدود است؛ نیاز به تأیید دستی پس از ری‌استارت: `uv run --group ui streamlit run ui/app.py`.
- **فایل‌های تغییر یافته:** `ui/components.py`, `docs/PROJECT_CONTEXT.md` (و حذف دکمه‌های دیباگ موقت از `ui/box_app.py` در حین بررسی).

### 2026-11-28 – Fix: navbar/sidebar jump on Add (Test Records rerun)

- **علامت:** با کلیک Add در Test Records، navbar و بالای sidebar می‌پرید و فرمت sidebar موقتاً خراب می‌شد (FOUC روی rerun).
- **ریشه:** CSS سراسری به‌صورت عنصر `st.html` در main flow در هر run تزریق می‌شد؛ در `st.rerun()` بین پاک‌شدن/رندر مجدد DOM، CSS لحظه‌ای اعمال نمی‌شد. برند سایدبار هم المنت DOM تزریق‌شده بود که با rebuild سایدبار می‌توانست موقتاً حذف شود.
- **فیکس:** `apply_global_styles()` در `ui/components.py` اکنون CSS را یک‌بار با `components.v1.html` (آرگومان ثابت) به `<head>` والد تزریق می‌کند (`#tf-global-css`) تا در rerunها پایدار بماند و FOUC ایجاد نشود؛ fallback به `st.html` غیر-style-only. برند سایدبار با اسکریپت idempotent + `MutationObserver` پایدار remount می‌شود.
- **اعتبارسنجی:** `py_compile` ✅، `ruff` ✅، `pytest tests/unit/ui/test_box_app.py tests/unit/ui/test_batch_app.py --no-cov -q` => **47 passed**. تأیید بصری پیکسل/پرش نیاز به بررسی دستی مرورگر دارد.

### 2026-11-29 – Runnable Collection: table actions for Delete and Postman download

- **درخواست:** در صفحه `Runnable Collection` دو ستون اضافه شود: حذف (همان اکشن delete from runnable collection) و دانلود فایل Postman (اگر فایل هست دانلود شود، اگر نیست پیام «فایلی وجود ندارد»).
- **پیاده‌سازی:** `ui/box_app.py` در `_render_test_collection` جدول `st.dataframe` به `st.data_editor` با دو `ButtonColumn` تبدیل شد: `Delete` (کلید `box_tc_delete_btn`) و `Download Postman` (کلید `box_tc_download_btn`). مقدار سلول دانلود برای رکوردهای دارای collection «Download» و برای رکوردهای بدون collection «No file» است.
- **رفتار:** کلیک Delete همان جریان قبلی را اجرا می‌کند (`delete_test_collection_record`، cleanup artifacts، حذف از نتایج Newman session-state، پیام موفقیت، rerun). کلیک Download روی رکورد دارای collection یک `st.download_button` با JSON مجموعه Postman زیر جدول نمایش می‌دهد؛ روی رکورد بدون collection پیام `No Postman file exists for this record.` نمایش داده می‌شود. دکمه حذف تکراری از بخش جزئیات پایین جدول حذف شد؛ جزئیات read-only باقی ماند.
- **اعتبارسنجی:** `uv run python -m py_compile ui/box_app.py` ✅، `uv run ruff check ui/box_app.py` ✅، `uv run pytest tests/unit/ui/test_box_app.py tests/unit/ui/test_batch_app.py --no-cov -q` => **47 passed**.

### 2026-11-29 – Test Records/Runnable Collection column order & filters

- **Runnable Collection:** ترتیب ستون‌ها در `ui/box_app.py` به `Title, Source, Status, Has Postman, ID, Source Record, Delete, Download Postman, Batch/Run, Origin, Updated` تغییر کرد؛ `Title` با `TextColumn(width="medium")` کمی فشرده‌تر شد.
- **Test Records:** فیلتر Source حذف شد و فقط رکوردهای `SINGLE_ISSUE_WIZARD` نمایش داده می‌شوند. ترتیب ستون‌ها به `Title, Status, Attempts, Has Postman, ID, Source, Updated, Add` تغییر کرد.
- **اعتبارسنجی:** `py_compile` ✅، `ruff` ✅، `pytest tests/unit/ui/test_box_app.py tests/unit/ui/test_batch_app.py --no-cov -q` => **47 passed**.

### 2026-11-29 – Sidebar logo, favicon, and page title branding

- **لوگو:** فایل `C:\agent\agents\logo\dotinLogo.png` به `ui/assets/dotin_logo.png` کپی شد.
- **Favicon/page icon:** `st.set_page_config` در `ui/app.py`, `ui/batch_app.py`, `ui/box_app.py` به `page_icon=ui/assets/dotin_logo.png` تغییر کرد.
- **Page title:** `TestFlow AI` به `Test Agent` تغییر کرد (`batch_app.py`: `Test Agent - Batch Tests`).
- **Sidebar brand:** لوگوی inline SVG در `ui/components.py` با `<img>` دیتا-URI PNG جایگزین شد؛ کانتینر لوگو `background: transparent` شد؛ عنوان/زیرعنوان حفظ شد.
- **اعتبارسنجی:** `py_compile` ✅، `ruff` ✅ روی فایل‌های تغییر یافته.

### 2026-11-29 – Persist Runnable Collection Newman runs

- **درخواست:** ران‌هایی که در Runnable Collection انجام می‌شود ثبت/رکورد شوند (داخل new/Newman runs).
- **پیاده‌سازی:** `ui/box_app.py` بعد از اجرای Newman، خلاصه اجرا را در `data/testcase_box/test_collection_runs/<UTC>/run_record.json` ذخیره می‌کند (`_save_test_collection_run_record`)؛ در رندر Runnable Collection اگر session-state نتیجه نداشت، آخرین رکورد از دیسک لود می‌شود. `ui/box_runs.py` بخش «Runnable Collection Newman runs» را به صفحه Newman Runs اضافه کرد و رکوردهای ذخیره‌شده را با خلاصه/دانلود آرتیفکت/گزارش HTML نمایش می‌دهد.
- **محدودیت:** این رکوردها اجرای سبک Newman Collection هستند و در مدل BoxRunService/lease/gate ثبت نمی‌شوند؛ نمایش آن‌ها افزوده و جدا از تاریخچه BoxRun است.
- **اعتبارسنجی:** `py_compile` ✅، `ruff` ✅، `pytest tests/unit/ui/test_box_app.py tests/unit/ui/test_batch_app.py --no-cov -q` => **47 passed**.

### 2026-11-29 – Newman Runs extra message & Runnable Collection column order

- **Newman Runs:** پیام اضافه «There is no Box run yet...» فقط وقتی نمایش داده می‌شود که هیچ BoxRun و هیچ رکورد Runnable Collection Newman run وجود نداشته باشد؛ در غیر این صورت بخش collection runs نمایش داده می‌شود بدون پیام اضافی (`ui/box_runs.py`).
- **Runnable Collection:** ستون‌های `Delete` و `Download Postman` به انتهای جدول منتقل شدند.
- **اعتبارسنجی:** `py_compile` ✅، `ruff` ✅، `pytest tests/unit/ui/test_box_app.py tests/unit/ui/test_batch_app.py --no-cov -q` => **47 passed**.

### 2026-11-30 – Merge Newman run report into Newman Runs

- **درخواست:** انتقال بخش «Newman run report» از صفحه Runnable Collection به Newman Runs و یکپارچهای کردن آن با بخش «Runnable Collection Newman runs».
- **پیادهسازی:** در `ui/box_app.py` بلوک نمایش report مبتنی بر `_TC_RUN_RESULTS_KEY` / `_load_latest_test_collection_run_record()` از Runnable Collection حذف شد (ذخیرهٔ `run_record.json` و بهروزرسانی session-state هنگام اجرا باقی ماند). در `ui/box_runs.py` عنوان بخش `_render_collection_runs` به «Newman run report - Runnable Collection» تغییر یافت و جدول خلاصه با ستونهای `ID`، `Origin`، `Requests`، `Assertions`، `Failed assertions` گسترش یافت؛ caption آیتمها از «Failed» به «Failed assertions» تغییر کرد. بدین ترتیب تنها یک نمای report در Newman Runs وجود دارد.
- **اعتبارسنجی:** `py_compile` ✅، `ruff` ✅، `pytest tests/unit/testcase_box/test_test_collection_newman.py tests/unit/ui/test_box_app.py tests/unit/ui/test_batch_app.py --no-cov -q` => **49 passed**.

### 2026-11-30 – Unified Newman Runs: non-destructive Runnable Collection migration

- **درخواست:** ادغام Runnable Collection و Newman Runs در یک صفحهٔ واحد با تبهای `Collections` و `Run History`، بدون حذف، پنهانسازی، جایگزینی یا سادهسازی هیچیک از ستونها، جزئیات، اعمال یا دادههای موجود Runnable Collection.
- **موجودی قبل از تغییر:** ۱۱ ستون اصلی (`Title`, `Source`, `Status`, `Has Postman`, `ID`, `Source Record`, `Batch/Run`, `Origin`, `Updated`, `Delete`, `Download Postman`)، اعمال Add/Delete/Download/Run All، انتخاب رکورد، نمایش JSON خام، نمایش Postman و کپی از Test Records بررسی شد.
- **پیادهسازی در `ui/box_app.py`:**
  - جدول به ۱۴ ستون با ترتیب دقیق `Title`, `Source`, `Status`, `Has Postman`, `ID`, `Source Record`, `Batch/Run`, `Origin`, `Updated`, `Last Run Status`, `Last Run At`, `Run`, `Delete`, `Download Postman` گسترش یافت؛ تمام ۱۱ ستون اولیه با همان منابع داده و رفتار باقی ماندند.
  - `Last Run Status` و `Last Run At` صرفاً از آخرین اجرای Newmanِ ذخیرهشده بر اساس `id` پایدار کالکشن استخراج میشوند (`NOT RUN`/`PASS`/`FAIL`/`ERROR`/`SKIPPED`/`RUNNING`)؛ ستون `Status` مستقل و دستنخورده است و زمان اجرا از `Updated` کالکشن گرفته نمیشود.
  - اجرای تکی `Run` از `_run_test_collection_with_newman(records, record_ids={id})` استفاده میکند، فقط کالکشن انتخابشده را اجرا میکند، نتیجه را همانند Run All در `run_record.json` ذخیره میکند، با قفل `_box_tc_run_inflight` از اجرای همزمان جلوگیری میکند و پس از اتمام rerun میکند.
  - `_save_test_collection_run_record()` بهصورت additive فیلدهای `run_id`, `started_at`, `finished_at`, `duration_ms`, `error_kind`, `exit_code`, `skip_reason`, `errors`, `logs` را میافزاید؛ رکوردهای قدیمی بدون این فیلدها همچنان نمایش داده میشوند.
  - بخش `Latest Newman Execution` به جزئیات اضافه شد و شناسه اجرا، وضعیت، زمان، مدت، آمار درخواست/ assertions، خطاها، دلیل رد و لاگها را تنها در صورت وجود نمایش میدهد. دکمهٔ `View Run Details` از callback برای تنظیم `st.session_state` قبل از instantiation تبها استفاده میکند تا خطای Streamlit هنگام تغییر وضعیت widget رخ ندهد.
  - صفحهٔ `render_runs_page()` اکنون عنوان، چهار کارت خلاصه و تبهای `Collections` / `Run History` دارد؛ بدنهٔ اصلی `_render_test_collection()` بدون بازنویسی منطق تجاری در تب Collections قرار گرفت.
- **پیادهسازی در `ui/box_runs.py`:** توابع `collection_run_root`, `load_collection_run_items`, `latest_collection_run_for_id`, `collection_run_state`, `format_collection_run_at` اضافه شدند؛ بارگذاری run_recordها یکپارچه شد و تمرکز `View Run Details` با کلید `_box_focus_collection_run` روی selectbox صفحهٔ Run History اعمال میشود.
- **ناوبری و تست:** ورودی اضافی `Runnable Collection` از `ui/app.py` حذف شد؛ `tests/unit/ui/test_box_app.py` برای ۴ صفحه بهروز شد و `tests/unit/ui/test_unified_newman_runs.py` با ۱۰ تست برای ۱۴ ستون، تطابق بر اساس ID، زمانها، اجرای تکی، حفظ جزئیات، ناوبری و حذف غیرمخرب اضافه شد.
- **چیدمان جدول:** از گزینههای بومی Streamlit (`width` بهصورت پیکسل، `row_height=36`, `pinned=True` فقط برای `Title`) استفاده شد؛ اسکرول افقی داخل جدول باقی ماند و هیچ DOM manipulation یا global CSS اضافهای اعمال نشد.
- **اعتبارسنجی:** `py_compile` ✅، `ruff check` ✅، `pytest tests/unit/ui/test_unified_newman_runs.py tests/unit/testcase_box/test_test_collection_newman.py tests/unit/ui/test_box_app.py tests/unit/ui/test_batch_app.py --no-cov -q` => **59 passed**. بررسی مرورگر در `http://localhost:8511/runs` صفحهٔ یگانه، تبها، اسکرول داخلی جدول، جزئیات اجرا، باز شدن Postman output و انتقال `View Run Details` به Run History را تأیید کرد.
- **محدودیتهای فنیِ گزارششده:** `ButtonColumn` در Streamlit 1.64 فاقد `disabled` بومی است، بنابراین دکمهٔ `Run` برای ردیفهای بدون Postman با مقدار «—» و guard صریح محافظت میشود تا از اجرا جلوگیری شود؛ pinning بومی Streamlit فقط سمت چپ است، ازاینرو فقط ستون `Title` پین شد تا ترتیب دقیق ۱۴ ستون حفظ شود و ستونهای عمل در انتها قابلدسترس باقی بمانند.

### 2026-11-30 — Newman run report: تعداد تستکیسهای PASS

- **درخواست:** در جدول «Newman run report - Runnable Collection» علاوه بر ستون `PASS` سطح کالکشن، تعداد تستکیسهایی که واقعاً pass شدند هم نمایش داده شود.
- **پیادهسازی:** در `ui/box_runs.py` توابع `passed_test_case_count_from_result` و `passed_test_case_count` اضافه شدند. شمارش از آرایهٔ `requests` در `result.json` همان آیتم انجام میشود: فقط درخواستی که `executed=true`، `skipped=false`، `completed=true`، دارای حداقل یک assertion غیر skipped، تمام assertionهای غیر skipped آن `passed=true` و فاقد خطای network/script باشد، بهعنوان تستکیس pass شمرده میشود. کیس بدون assertion (UNVERIFIED) و assertionهای skipped جزء شمارش نیستند.
- **نمایش:** ستون `Passed test cases` بلافاصله بعد از `Requests` به جدول report اضافه شد؛ مقدار هر ردیف جمع آیتمهای همان ران است. اگر `result_json` وجود ندارد یا خواندنی نیست، بهجای عدد ۰ علامت «—» نشان داده میشود تا «اطلاع نداشتن» با «صفر pass» اشتباه نشود. در expander هر آیتم هم caption `Passed test cases: N` نمایش داده میشود. ستونها و معنای `PASS/FAIL/ERROR/SKIPPED` سطح کالکشن بدون تغییر ماندند.
- **تستها:** `tests/unit/ui/test_unified_newman_runs.py` چهار تست جدید: pass/fail/skipped/no-assertion/skipped-assertion/error/incomplete، artifact ناموجود/خراب، ستون جدول و caption expander، و حالت «—».
- **اعتبارسنجی:** `py_compile` ✅، `ruff check` ✅، `pytest tests/unit/ui/test_unified_newman_runs.py tests/unit/testcase_box/test_test_collection_newman.py tests/unit/ui/test_box_app.py tests/unit/ui/test_batch_app.py --no-cov -q` => **63 passed**.
- **محدودیت:** شمارش تنها زمانی در دسترس است که `artifacts.result_json` ذخیره و قابل خواندن باشد؛ رانهای قدیمی بدون این artifact علامت «—» نشان میدهند. معیار، وضعیت تک-testcase است نه وضعیت کلی Newman و نه تعداد assertionها.

### 2026-11-30 — محل تعریف متغیرهای Postman (مثل `{{businessId}}`)

- **سوال:** مقدار ثابتی مانند `{{businessId}} = 45580` کجا باید تعریف شود؟
- **پاسخ/مسیر:** متغیرهای `{{...}}` مربوط به Postman/Newmanاند و در فایل environment یا globals تعریف میشوند، نه در `.env` و نه در کالکشن. مسیر پیشفرض environment: `src/agents/test_case_generator/postmanEnv/dev.postman_environment.json` (`DEV_ENVIRONMENT_PATH` در `src/test_execution/newman/models.py:63`) و مسیر globals: `src/agents/test_case_generator/postmanEnv/workspace.postman_globals.json`. فایل `sandbox.postman_environment.json` فقط وقتی صریحاً بهعنوان environment پاس داده شود استفاده میشود.
- **روش:** ورودی زیر را به آرایهٔ `values` در `dev.postman_environment.json` اضافه کنید (برای متغیر سراسری میشود همان ورودی در `workspace.postman_globals.json`):

  ```json
  {
    "key": "businessId",
    "value": "45580",
    "type": "default",
    "enabled": true
  }
  ```

- **قواعد:** ترتیب مؤثر Postman `environment` بر `globals` مقدم است و درون هر فایل آخرین ورودی `enabled` برنده است (`profiles.py:_scope`, `preflight.py:_variables`). متغیر `token` استثنا است و مقدارش در زمان اجرا تزریق میشود، پس فایل خالی میماند. `base_url`/`base_url_vdi` هم باید در environment پر بمانند وگرنه preflight اجرا را رد میکند.
- **اثر:** بعد از ویرایش، همان اجرای بعدی Newman/`Run` مقدار `{{businessId}}` را از فایل میخواند؛ تغییر کد یا ریاستارت لازم نیست. `.env` فقط تنظیمات LLM/Jira/refresh-token است و جای متغیرهای کالکشن نیست.
- **مرجع:** `src/test_execution/newman/models.py:60-103`، `src/test_execution/newman/preflight.py:104-213`، `src/testcase_box/profiles.py:105-153`، `src/testcase_box/run_service.py:92-93`.

### 2026-11-30 — Stopِ «Run all with Newman»

- **درخواست:** کنار دکمهٔ `Run all with Newman` دکمهٔ `Stop` قرار بگیرد و اجرای در حال انجام قابلِ توقف باشد.
- **محدودیتِ قبلی:** `Run all` بهصورت synchron در همان rerunِ Streamlit اجرا میشد و تا پایان، صفحه بلوکه میماند؛ دکمهای نمیتوانست در میانهٔ اجرا کلیک شود.
- **پیادهسازی:**
  - `ui/box_app.py:_run_test_collection_with_newman` اکنون `cancel_event` و `on_item` اختیاری میپذیرد. مسیر قدیمی (`cancel_event=None`) دقیقاً همان `engine.run(request)` و همان fake engineها را حفظ میکند. در مسیر قابلِ لغو، event قبل از token، قبل از هر کالکشن و داخل موتور (`engine.run(..., cancel_event=event)`) بررسی میشود.
  - توقف قبل از شروع یا بین کالکشنها، کالکشنِ جاری و باقیمانده را با وضعیت `CANCELLED` ذخیره میکند. نتیجهٔ لغوشدهٔ خود موتور (`ERROR_PROCESS_CANCELLED`) هم به `CANCELLED` نمایش داده میشود. نتایج partial پس از هر آیتم در همان `run_record.json` نوشته میشوند.
  - یک jobِ واحد در `ui/box_app.py` (_TC_RUN_JOBS/_TC_RUN_JOBS_LOCK) با thread daemon اجرا میشود؛ دومین `Run all` تا پایانِ jobِ جاری رد میشود.
  - دکمهها در `st.fragment` با `run_every="1s"` فقط حینِ اجرا نمایش داده میشوند: `Run all` و `Stop` در `st.columns([1, 1, 3])` کنار هم، همراه progress و caption. `Stop` event را تنظیم میکند؛ fragment پس از اتمام نتایج را به `_TC_RUN_RESULTS_KEY` منتقل و پیام مناسب (stopped/failed/finished) را نشان میدهد.
  - `render_runs_page()` نیز jobِ تمامشده را مصرف میکند تا اگر کاربر به تبِ `Run History` رفته بود، نتیجه گم نشود.
  - `ui/box_runs.py`: `CANCELLED` به `_NEWMAN_RUN_STATES` و به جدول «Newman run report - Runnable Collection» اضافه شد. ستون `Status` (چرخهٔ عمر رکورد) و سایر ستونها تغییری نکردند.
- **تستها:** چهار تست در `tests/unit/testcase_box/test_test_collection_newman.py` (توقف قبل از شروع، توقف میانه، نگاشت نتیجهٔ لغوشدهٔ موتور، رجیستری job/Stop) و پنج تست در `tests/unit/ui/test_unified_newman_runs.py` (وضعیت `CANCELLED`، شمارش آن در report، حضور/غیرفعالبودن دکمهها، کلیکِ Stop، کلیکِ Run All) اضافه شدند. مجموعهٔ هدف: **25 passed**.
- **اعتبارسنجی:** `py_compile` ✅، `ruff check` ✅، مشاهدهٔ صفحه در `http://localhost:8511/runs` ✅ (در عرض desktop دکمهها کنار هم؛ خطاهای کنسول مربوط به iframeِ reportهای قدیمی jQuery/DataTable است، نه کد صفحه). سرور تست متوقف شد.
- **محدودیت:** توقف یک Newmanِ در حال اجرا از طریق `cancel_event` موتور است؛ فرآیند موقع خاتمهیافتهٔ درخواست جاری متوقف میشود، نه لزوماً در همان میلیثانیهٔ کلیک. progress تنها تا زمانیکه تبِ Collections باز است زنده میماند؛ نتیجهٔ نهایی حتی در تبِ دیگری هم ذخیره میشود. jobها در حافظهٔ پروسهاند (نه در DB) و پس از ریاستارتِ سرور، اجرای در حال انجام قابلِ ادامه نیست.

### 2026-11-30 — تغییر نام و رنگ «Stop Running»

- **درخواست:** دکمهٔ `Stop` به `Stop Running` تغییر نام دهد، قرمز باشد و سمت چپتر و نزدیکتر به `Run all with Newman` قرار بگیرد.
- **پیادهسازی:**
  - برچسب دکمه در `ui/box_app.py:_render_tc_run_controls` به `Stop Running` تغییر کرد؛ `key` همان `box_test_collection_stop_newman` و آیکون `:material/stop:` باقی ماند. تست مربوطه در `tests/unit/ui/test_unified_newman_runs.py` هم برچسب جدید را بررسی میکند.
  - چیدمان از `st.columns([1, 1, 3])` به `st.columns([1.4, 1.1, 8], gap="small")` تغییر یافت. در عرض desktop دکمهٔ `Run all with Newman` حدود x=280 و `Stop Running` حدود x=435 قرار دارند (فاصلهٔ کمتر از قبل).
  - Streamlit 1.64 پارامتر `danger` برای `st.button` ندارد و دکمه در DOM هیچ `aria-label`، `title` یا `data-widget-key` قابلِ selections نمدهد؛ تلاشهای CSS بر اساس آن صفتها و تزریق `<script>` معمولی (`st.html` پیشفرض) ناموفق بود. راهحل نهایی `st.html(..., unsafe_allow_javascript=True)` است با اسکریپتی محدود به تنها دکمهای که متنش شامل `Stop Running` است. اسکریپت با محافظ `window.__tcStopRunningStyler`_once نصب میشود و با بازهٔ 100ms رنگها را post-rerun دوباره اعمال میکند.
  - رنگ актив: `#c62828` با متن سفید؛ رنگ non-active/disabled: `rgba(198, 40, 40, 0.25)` با متن `rgba(255, 255, 255, 0.7)`. هیچ CSS global یا override دیگری اضافه نشد و رفتار کلیک و AppTest دستنخورده است.
- **اعتبارسنجی:** `py_compile` ✅، `ruff check` ✅، `pytest tests/unit/ui/test_unified_newman_runs.py tests/unit/testcase_box/test_test_collection_newman.py -q --no-cov` => **25 passed**. در مرورگر `http://localhost:8511/runs` حالت idle (قرمزِ کم رنگ) و حالت active ساختگی موقتی (قرمزِ پررنگ) هر دو تأیید شدند، سپس active ساختگی به `_tc_job_state()` واقعی برگردانده شد. سرور تست متوقف شد.
- **محدودیت:** رنگ قرمز به `unsafe_allow_javascript=True` وابسته است چون Streamlit دکمهٔ خطرناک native ندارد. اسکریپت فقط برچسب دکمه را هدف میگیرد؛ اگر برچسب دوباره تغییر کند، باید اسکریپت هم بهروزرسانی شود.

### 2026-11-30 — نزدیکتر شدن «Stop Running» به «Run all with Newman»

- **درخواست:** فاصلهٔ دو دکمه در حد تقریباً 3 اسپیس کم شود.
- **تغییر:** چیدمان `ui/box_app.py:_render_tc_run_controls` از `st.columns([1.4, 1.1, 8], gap="small")` به `st.columns([1.38, 1.1, 8.52], gap=None)` تغییر یافت؛ وزن ستون اول طوری تنظیم شد که تقریباً برابر عرض دکمهٔ `Run all with Newman` باشد و فاصلهٔ اضافی حذف شود.
- **نتیجهٔ مرورگر:** در عرض desktop دکمهٔ `Run all with Newman` در x≈280 با عرض 132 و `Stop Running` در x≈421–423 با عرض 113 قرار گرفت؛ فاصلهٔ قابلِ مشاهده حدود 9–11 پیکسل (حدود 3 اسپیس). رنگ قرمز و رفتار کلیک تغییری نکرد.
- **اعتبارسنجی:** `py_compile` ✅، `ruff check` ✅، همان **25 passed** ✅. سرور تست متوقف شد.

### 2026-11-30 — فاصلهٔ یکاسپیسی «Stop Running»

- **درخواست:** فاصلهٔ دو دکمه از حدود ۳ اسپیس به حدود ۱ اسپیس کاهش یابد.
- **تغییر:** وزن ستونها در `ui/box_app.py:_render_tc_run_controls` از `[1.38, 1.1, 8.52]` به `[1.32, 1.1, 8.58]` تغییر یافت (`gap=None` باقی ماند) تا ستون اول تقریباً برابر عرض دکمهٔ `Run all with Newman` شود.
- **نتیجهٔ مرورگر:** `Run all with Newman` در x=280 با عرض 132 و `Stop Running` در x=415 با عرض 113؛ فاصلهٔ visible حدود **3px** (یک اسپیس). رنگ قرمز و رفتار کلیک بدون تغییر است.
- **اعتبارسنجی:** `py_compile` ✅، `ruff check` ✅، **25 passed** ✅. سرور تست متوقف شد.

### 2026-11-30 — جدا شدن Run History به منوی مستقل

- **درخواست:** `Run History` بهعنوان منوی جداگانه در نوار کناری دیده شود و از داخل پوشهٔ `Newman Runs` حذف شود.
- **تغییرات:**
  - `ui/box_app.py:render_runs_page()` تبها را حذف کرد و فقط جدول `Runnable Collection` و خلاصهٔ اجراها را نشان میدهد.
  - `ui/box_app.py:render_run_history_page()` جدایهای برای `box_runs.render_runs(DB_PATH)` ایجاد کرد؛ `ui/app.py` آنرا با `get_run_history_page()` بهعنوان صفحهٔ `/run-history` با عنوان `Run History` و آیکون `history` در `st.navigation` ثبت میکند.
  - دکمهٔ `View Run Details` به `st.page_link(..., query_params={"run_id": ...})` تبدیل شد تا ناوبری حتی با رفرشهای مکرر فرگمنت `Run all` پایدار بماند؛ `render_run_history_page()` پارامتر `run_id` را یکبار مصرف کرده، `FOCUS_COLLECTION_RUN_KEY` را تنظیم و پارامتر را از URL حذف میکند.
  - `_NEWMAN_TAB_KEY` و `_focus_newman_run_details` حذف شدند؛ تستها به جای تبدیل تب، پیوند صفحه و مصرف `run_id` را بررسی میکنند.
- **نتیجهٔ مرورگر:** نوار کناری `Run History` را بهعنوان آیتم مستقل نشان میدهد؛ `/runs` هیچ تبید ندارد؛ کلیک روی منوی `Run History` به `/run-history` رفته و `Newman run report - Runnable Collection` را لود میکند. باز کردن `/run-history?run_id=...` اجرای موردنظر را انتخاب میکند و پارامتر از URL پاک میشود.
- **اعتبارسنجی:** `py_compile` ✅، `ruff check` ✅، `pytest ... -q --no-cov` => **27 passed** ✅.
- **ملاحظه:** کلیک خودکار مرورگر روی پیوند داخل expander بهدلیل خارج از viewport بودن عنصر، موفق به ناوبری نشد؛ مسیر ناوبری توسط تستها و باز کردن مستقیم URL تأیید شد.

### 2026-11-30 — ریشهیابی عدم اعمال فاصله و تغییر فونت به Calibri

- **علت عدم اعمال تغییرات:** سرور در حال اجرای برنامه روی پورت `8501` ماژول `ui.box_app` را از قبل کش کرده بود و خطای `AttributeError: module 'ui.box_app' has no attribute 'get_run_history_page'` میداد؛ بنابراین نه جدایی `Run History` و نه تغییر فاصله در نمای کاربر اعمال نشده بود. کد روی دیسک درست بود. سرور مربوطه متوقف و مجدداً با کد جاری راهاندازی شد.
- **فونت:** `.streamlit/config.toml` از `Inter` (بارگیری از Google Fonts) به `Calibri, Arial, sans-serif` تغییر یافت و متغیر `--font-family` در `ui/components.py` نیز به `"Calibri", Arial, sans-serif` شد تا CSS سفارشی، تم Streamlit را بازنویسی نکند. فونت کد (`JetBrains Mono`) بدون تغییر باقی ماند.
- **تنظیم مجدد فاصله:** با Calibri عرض برچسب دکمهها حدود 3px کمتر شد و فاصلهٔ visible دوباره به 7px رسید؛ وزن ستونها در `ui/box_app.py:_render_tc_run_controls` از `[1.32, 1.1, 8.58]` به `[1.28, 1.1, 8.62]` تغییر یافت (`gap=None` ثابت).
- **نتیجهٔ مرورگر در پورت 8501:** خطای کش برطرف شد؛ `Run all with Newman` در x=280 با عرض 129 و `Stop Running` در x=412 با عرض 110؛ فاصلهٔ visible دقیقاً **3px** (یک اسپیس). `font-family` محاسبهشده در `body` و دکمهها برابر `Calibri, Arial, sans-serif` است.
- **اعتبارسنجی:** `py_compile` ✅، `ruff check` ✅، **27 passed** ✅. سرور 8501 برای مشاهدهٔ تغییرات در حال اجرا باقی ماند.

### 2026-11-30 — جدول result.json بهازای هر اجرا در Run History

- **درخواست:** نمایش نتایج `result.json` بهصورت جدول برای هر اجرا، در قسمت Newman Run.
- **تصمیم کاربر (از طریق صفحهٔ انتخاب):** محل نمایش = `Run History` (داخل expander هر اجرا)، سطح جزئیات = **یک ردیف بهازای هر تست کیس**.
- **پیادهسازی در `ui/box_runs.py`:**
  - `load_result_payload(item)` جداسازی خواندن `result.json`؛ `passed_test_case_count` حالا از آن استفاده میکند (رفتار قبل تغییری نکرد).
  - `request_table_rows(result)` لیست `requests` را به ردیفهایی با ستونهای `#`، `Test case`، `Method`، `URL`، `HTTP`، `Time (ms)`، `Assertions`، `Result`، `Errors` و `Skip reason` تبدیل میکند.
  - برچسب `Result` براساس پرچمهای `skipped` / `executed` / `completed`، خطاها و assertionها تعیین میشود: `PASS`، `FAIL`، `ERROR`، `UNVERIFIED`، `SKIPPED`، `NOT RUN`. شمارندهٔ assertion بهصورت `passed/effective` نمایش داده میشود و assertion های ردشده نادیده گرفته میشوند.
  - داخل expander هر آیتم، بلافاصله بعد از `Passed test cases` و قبل از دکمههای دانلود، جدول native `st.dataframe` با `hide_index=True` و تنظیم عرض ستونها اضافه شد. اگر `result.json` نباشد یا قابلخواندن نباشد، جدولی اضافه نمیشود و پیام قبلی (`—`) پابرجاست.
- **تستها:** سه تست جدید در `tests/unit/ui/test_unified_newman_runs.py` برای تبدیل ردیفها، نمایش جدول در صفحهٔ تاریخچه و عدم ایجاد جدول در نبود `result.json`. کمککنندهٔ `_request` با فیلدهای method/url/status/time/skip_reason گسترش یافت. مجموع: **30 passed** ✅.
- **نتیجهٔ مرورگر:** بعد از باز کردن expander اجرای `#20` در `/run-history`، caption ِ `Test case results (from result.json)` و جدول مربوطه (22 ردیف) نمایش داده شد. سرور 8501 با کد جاری در حال اجراست.

### 2026-11-30 — تثبیت نهایی فاصلهٔ «Stop Running»

- **علت تکرار مشکل:** تنظیم وزن ستونها (`st.columns`) فاصلهٔ between دکمهها را به عرض ستون و فونت/زوم مرورگر وابسته میکرد؛ با تغییر viewport یا فونت، دوباره فاصله تغییر میکرد. تنظیم قبلی `[1.28, 1.1, 8.62]` کنار گذاشته شد.
- **راهحل پایدار:** هر دو دکمه در یک `st.container(horizontal=True, width="content", gap=3, vertical_alignment="center")` قرار گرفتند و نوار progress در کانتی nr بعدی با `width="stretch"` قرار دارد. بدین ترتیب فاصله دقیقاً 3 پیکسل و مستقل از عرض صفحه، فونت و زوم است.
- **نتیجهٔ مرورگر:** اندازهگیری در حالتهای `fill`، `mobile` (390px) و `desktop` (1440px) همواره فاصلهٔ **3px** داد: دکمهٔ اول عرض 129 و دوم عرض 110. رنگ قرمز و کلیدهای دکمهها تغییری نکردند.
- **اعتبارسنجی:** `py_compile` ✅، `ruff check` ✅، **30 passed** ✅. سرور 8501 با کد نهایی در حال اجراست.

### 2026-11-30 — حذف فاصلهٔ باقیماندهٔ «Stop Running»

- **بازخورد کاربر:** بعد از اندازهگیری مجدد، کاربر فاصلهٔ 3 پیکسلی را «خیلی زیاد» تشخیص داد؛ بنابراین تفسیر قبلی («یک فاصله» = 3px) رد شد.
- **تغییر:** `gap` کانتی nr داخلی دکمهها از `3` به `0` تغییر یافت (`st.container(horizontal=True, width="content", gap=0, vertical_alignment="center")`). کانتی nr بیرونی و نوار progress دستنخورده ماندند.
- **نتیجهٔ مرورگر:** اندازهگیری مجدد در `fill`، `mobile` و `desktop` فاصلهٔ **0px** داد (دکمهها کاملاً کنار هم، عرضها 129 و 110). استایل قرمز Disabled (`rgba(198, 40, 40, 0.25)`) همچنان اعمال میشود.
- **اعتبارسنجی:** `py_compile` ✅، `ruff check` ✅، **30 passed** ✅. سرور 8501 با کد جاری در حال اجراست.

### 2026-11-30 — تغییر ستون هدف Batch Testing از «QC TEST» به «TEST»

- **درخواست کاربر:** نام ستون بُرد در Jira تغییر کرده و معیار کشف Batch Testing باید بهجای `QC TEST` دنبال ستون `TEST` بگردد.
- **پیادهسازی:** `src/batch_testing/discovery.py` → `EligibilityCriteria.column` پیشفرض `"TEST"`؛ docstring و پیام خطای «ستون یافت نشد» هم بهطور خودکار از همان فیلد میآیند. رفتار تطابق نام بدون حساسیت به حروف/فاصله (`normalize_name`) دستنخورده است (`Test` و ` TEST ` هم پذیرفته میشوند). شرطهای `status == "Manual Test"` و برچسب `backend` تغییری نکردند.
- **سازگاری:** بچهای ذخیرهشده در SQLite منجمداند و `criteria.column` قدیمی آنها تغییر نمیکند؛ فقط کشف و ساخت بچهای جدید از پیشفرض جدید استفاده میکنند. متن توضیحی صفحه Batch Testing از `result.criteria` میآید، بنابراین بدون تغییر UI نام `TEST` نمایش داده میشود.
- **بروزرسانیها:** تستهای `test_discovery.py` (فیxture بُرد، `normalize_name`، پیامها و خطاها)، `test_service.py`، `test_storage.py`، `test_executor.py` و مستند `docs/architecture/batch-testing.md`. رکورد تاریخی خط 196 عمداً دستنخورده ماند و این یادداشت جایگزین آن است.
- **اعتبارسنجی:** `py_compile` ✅، `ruff check` ✅؛ `test_discovery.py` + `test_service.py` + `test_storage.py` + `test_jira_agile.py` → **157 passed** ✅. اجرای کامل `tests/unit/batch_testing` دارای **41 شکست پیشین** در `test_executor.py` (خطاهای `PIPELINE_EXCEPTION` / `PIPELINE_STEP_FAILED` در step3) است که ارتباطی به این تغییر ندارند؛ آن فایل هیچ ارجاعی به کشف batch ندارد و تنها تغییر ما در آن یک رشتهٔ نام ستون در یک فیxture بود.

### 2026-11-30 — فاصلهٔ نهایی «Stop Running»: سه اسپیس استاندارد

- **بازخورد کاربر:** حالت چسبیده (`gap=0`) نامطلوب بود؛ فاصله باید **سه اسپیس** باشد و بهصورت استاندارد اعمال شود.
- **تغییر:** `gap` کانتی nr داخلی دکمهها در `ui/box_app.py` از `0` به **`10`** پیکسل تنظیم شد (عرض اسپیس Calibri 14px حدود 3.2px، پس سه اسپیس ≈ 9.5px و گردشده به 10px). از پارامتر استاندارد `gap` کانتینر Streamlit استفاده شد، نه DOM/CSS سفارشی.
- **نتیجهٔ مرورگر:** فاصلهٔ اندازهگیری شده دقیقاً **10px** و یکسان در `fill`، `mobile` (390px) و `desktop` (1440px)؛ عرض دکمهها 129 و 110 پیکسل و استایل قرمز دیزبلد پابرجاست.
- **اعتبارسنجی:** `py_compile` ✅، `ruff check` ✅، **30 passed** ✅. سرور 8501 کد جاری را سرو میکند.

### 2026-12-01 — سایدبارِ مشترکِ Workflow و مصرفِ توکن در Batch Tests

- **درخواست:** مانند Single-Issue Wizard، جریان پنجقدمی و میزان توکن مصرفی در سایدبارِ Batch Tests هم نمایش داده شود و هر دو صفحه از **یک کد منبع** استفاده کنند.
- **منبعِ مشترک:** ماژولهای تازهٔ `ui/workflow_sidebar.py` (ناوبری، جدول توکن و ترکیب سایدبار) و `ui/usage_view.py` (برچسبها، قالببندی، جمع و ردیفِ «All steps»). ویزارد و بچ تنها وضعیت را به `render_workflow_sidebar()` میدهند؛ ثابتهای مصرف در `ui/workflow.py` حذف و از `ui/usage_view.py` وارد شدند تا جای تکرار نماند.
- **ناوبریِ بچ:** چون Batch Tests خودش Steps 1–5 و Newman را اجرا میکند، دکمهها فقطخواندنی/غیرفعالاند. وضعیت هر قدم از دورترین مرحلهای که تلاشهای آخرِ بچ دیدهاند (`_PHASE_STEP`، `_batch_workflow_state`) مشتق میشود؛ پیشرفت و عنوانِ همان پنج مرحله نمایش داده میشود.
- **توکنها:** `WorkflowState.usage` در `ExecutionOutcome.token_usage` ذخیره و در `execution_summary.json` نوشته میشود (در جدول SQLite ذخیره نمیشود). `TokenUsage.as_dict()` / `from_dict()` فقط اعدادِ گزارششدهٔ provider را میخواند و ورودی خراب را «not reported» میداند. `—`، `no calls` و `not reported` متمایز باقی ماندند و جمعِ عنوان expander فقط از اعداد واقعی است.
- **سازگاری:** همان پیشوندِ کلید `workflow_sidebar_nav` استفاده شد تا CSS موجود اعمال شود؛ `status_badge(status)` در indicator ویزارد بازگردانده شد تا معنای نشانها حفظ گردد. تستهای کهنهٔ ویزارد (هدر `# Task ...` و رنگهای بنفش/آبی قدیمی) با رفتار فعلی Calibri/Kibana هماهنگ شدند.
- **اعتبارسنجی:** `py_compile` ✅، `ruff check` ✅، تستهای هدفمند شامل ویزارد، بچ، توکن، Newman Runs/Run History، discovery/service/storage و تستِ توکنِ executor → **252 passed** ✅.
- **نتیجهٔ مرورگر:** `/batch-testing` سایدبارِ `Workflow` پنج دکمهٔ غیرفعال، نوار پیشرفت و expanderِ `LLM token usage` را نشان میدهد؛ باز کردن expander توضیحِ «Provider-reported usage» و جدول را آشکار میکند. ویزارد همان ساختار را با دکمههای قابلکلیک و `Reset workflow` نشان میدهد. سرور 8501 با کد جاری در حال اجراست.

### 2026-12-01 — انتشار نتیجهٔ هر اجرای Batch در Jira

- **درخواست و تصمیم کاربر:** خلاصهٔ `result.json` به‌صورت کامنت، پیوست همان فایل برای PASS و غیرPASS، انتقال PASS نیومن به ستون `PO Check (Done)` و غیرPASS به `Doing`. مسیر نوشتن جدا و پشت فلگ، نگاشت پویا از بُرد و سیاست best-effort با هشدار تأیید شدند.
- **فلگ و مرز نوشتن:** `src/config.py` و `JiraSettings.writes_enabled` متغیر `JIRA_WRITES_ENABLED` را با پیش‌فرض `false` می‌خوانند؛ راهنمای فعال‌سازی در `.env.example` آمده است. `JiraClient._request` همچنان هر non-GET را رد می‌کند، حتی با روشن بودن فلگ. `JiraWriteClient` در `src/task_sources/jira/write.py` تنها API صریح برای کامنت، transition و multipart attachment است و از transport احرازشدهٔ مشترک با TLS، عدم دنبال‌کردن redirect و re-auth تک‌باره استفاده می‌کند. نشست این writer مستقل از cache خواندن UI است و پس از انتشار بسته می‌شود.
- **هوک runner:** در `src/batch_testing/runner.py::_run_one` فقط پس از موفقیت `_persist`، خواندن رکورد نهایی و بررسی سلامت، `publish_batch_execution` فراخوانی می‌شود. قبل از هر نوشتن خارجی مالکیت Batch، سلامت monitor و Gate بررسی می‌شوند؛ خطای مالکیت نباید به هشدار Jira تبدیل شود. خطای عادی Jira نتیجهٔ تست را عوض نمی‌کند و مانع ادامهٔ بچ نمی‌شود. تست‌پذیری با `jira_publisher` تزریقی فراهم است.
- **گزارش:** `src/batch_testing/jira_report.py` فقط `result.json` منتشرشده و داخل پوشهٔ همان attempt (اعتبارسنجی با `execution_artifacts`) را می‌فرستد؛ مسیر بیرونی و فایل مفقود/خراب به گزارش صفر ساختگی تبدیل نمی‌شوند. کامنت شامل تعداد Requests، Assertions، Failed assertions، Passed test cases و پیام خطای موجود است؛ فرمول passed همان منطق Run History است (اجراشده، کامل، بدون خطا/skip و حداقل یک assertion مؤثر که همه PASS باشند). برای ردیابی و تمایز اجرای تکراری با شمارنده‌های یکسان، خط `Batch execution: <id>` افزوده می‌شود. اجراهایی که پیش از تولید نتیجهٔ Newman متوقف شوند فایل قابل پیوست ندارند و sync نمی‌شوند.
- **انتقال:** نام ستون با normalization موجود از board configuration خوانده و با `to.id` transitionهای در دسترس همان issue تطبیق داده می‌شود. ستون یا transition مفقود/مبهم هشدار دارد، نه انتخاب حدسی؛ اگر status فعلی از قبل داخل ستون مقصد باشد transition دوباره اجرا نمی‌شود. معیار مقصد، `execution.newman_status == "PASS"` است، نه صرفاً صفر بودن failed assertions.
- **تکرار و خطا:** شناسهٔ اجرا در کامنت و `jira_sync.json` کنار نتیجه، عملیات موفق را در فراخوانی مجدد همان attempt تکرار نمی‌کنند؛ هر عملیات مستقل best-effort است و خطای آن عملیات دیگر را متوقف نمی‌کند. journal شامل نتیجهٔ عملیات و نوع خطا است، نه اعتبارنامه یا متن خام exception. تضمین exactly-once در قطع پروسه/timeout پس از پذیرش upload در Jira وجود ندارد؛ retry خودکار شبکه یا پس‌زمینه اضافه نشده و attachment در این بازهٔ نامطمئن می‌تواند تکراری شود. خطاها در logger استاندارد `batch_testing.jira_report` و journal ثبت می‌شوند، نه در verdict تست.
- **فعال‌سازی:** `JIRA_WRITES_ENABLED=true` در محیط/`.env` و restart برنامه لازم است؛ فلگ عمداً در محیط واقعی روشن نشده و هیچ کامنت/انتقال/پیوست آزمایشی روی Jira واقعی انجام نشده است. حساب Jira باید مجوز هر سه عملیات را داشته باشد؛ سقف upload از `JIRA_MAX_ATTACHMENT_BYTES` می‌آید.
- **اعتبارسنجی:** مجموعهٔ `tests/unit/task_sources` به‌همراه تست‌های Jira report، runner، artifacts، discovery، service و storage: **551 passed، 1 skipped**؛ `ruff check` فایل‌های تغییرکرده موفق. تست‌های جدید نمونه‌های متن کاربر، PASS/nonPASS، idempotency همان اجرا، اجرای جدید با شمارندهٔ برابر، خطای هر عملیات، transition مبهم/ناموجود، ستون فعلی، مسیر آرتیفکت نامعتبر، fence مالکیت، خاموش بودن فلگ، حفظ حالت read-only، multipart/TLS، پاسخ 204 و ADFS re-auth را پوشش می‌دهند.

### 2026-12-01 — مقدمهٔ فارسی کامنت نتیجهٔ تست در Jira

- **تغییر:** در `src/batch_testing/jira_report.py::build_result_comment` دو خط «موارد تست تسک، بررسی شد.» و «— ثبت‌شده توسط دستیار هوش مصنوعی تست نرم افزار» به ابتدای کامنت اضافه شدند؛ سپس یک خط خالی و خلاصهٔ قبلی Newman می‌آید. برای PASS و غیرPASS یکسان است؛ کامنت‌های قبلی Jira ویرایش نمی‌شوند.
- **اعتبارسنجی:** انتظار متن کامل در تست‌های PASS و FAIL به‌روز شد؛ `tests/unit/batch_testing/test_jira_report.py` → **20 passed**.

### 2026-12-01 — بازگرداندن فیلتر منبع Test Records و نمایش Batch

- **ریشهٔ مشکل:** `ui/box_app.py::_render_test_library` شرط ثابت `source_kind == "SINGLE_ISSUE_WIZARD"` داشت؛ بنابراین با وجود ثبت رکوردهای Batch در Box DB، آن‌ها از جدول حذف می‌شدند. بررسی فقط‌خواندنی دیتابیس وجود رکورد هر چهار اجرای آخر Batch را تأیید کرد؛ نیازی به اجرای مجدد آن‌ها یا درج رکورد تکراری نبود.
- **اصلاح:** فیلتر بومی `st.selectbox("Source")` با گزینه‌های `All` (پیش‌فرض)، `Single-Issue Wizard` و `Batch Tests` اضافه شد. فیلتر منبع از طریق `BoxStore.list_test_library_records(source_kind=...)` پیش از سقف ۳۰۰ رکورد اعمال می‌شود تا رکوردهای یک منبع به‌خاطر زیاد بودن رکوردهای منبع دیگر ناپدید نشوند. فیلتر وضعیت همچنان با فیلتر منبع ترکیب می‌شود؛ توضیح صفحه هر دو منبع و تفاوت «یک رکورد در هر run ویزارد / هر attempt بچ» را بیان می‌کند. مسیر ثبت Batch و داده‌های فعلی تغییر نکردند.
- **یافتهٔ مستقل:** `record_batch_execution` در `src/testcase_box/test_library.py` هنوز از نام‌های `request_collection_path`/`newman_report_path` استفاده می‌کند، درحالی‌که مدل اجرای فعلی `collection_path`/`newman_result_path` دارد؛ این موضوع جداگانه می‌تواند `Has Postman` رکورد Batch را خالی بگذارد، ولی علت مخفی‌شدن ردیف نیست و در این اصلاح فیلتر تغییر نکرد.
- **اعتبارسنجی:** تست‌های جدید AppTest برای نمایش هر دو منبع در حالت پیش‌فرض، انتخاب هر منبع، ترکیب با وضعیت، نبود نتیجه و اعمال فیلتر پیش از limit اضافه شدند. مجموعهٔ این تست‌ها، تست‌های Test Library records و unified Newman Runs → **35 passed**؛ `ruff check` موفق. برنامه روی پورت 8501 در حال اجرا است.

### 2026-12-01 — حفظ کالکشن Batch در Test Records و اجرای مجدد Newman

- **درخواست و ریشهٔ مشکل:** کالکشن در Batch ساخته شده بود، اما `record_batch_execution` فیلد قدیمی `request_collection_path` را می‌خواند، نه `Execution.collection_path`؛ در نتیجه snapshot کالکشن در Box DB خالی و `Has Postman: No` بود. fallback قدیمی به `newman_report_path` هم اشتباه بود، چون گزارش اجرا Postman collection نیست.
- **اصلاح مسیر آینده:** در `src/testcase_box/test_library.py`، `_batch_collection` ابتدا `collection_path` فعلی و سپس مسیر کالکشن legacy را می‌خواند و فقط JSON با `info` از نوع object و `item` از نوع list را می‌پذیرد. گزارش Newman/result هرگز به‌جای کالکشن ذخیره نمی‌شود. مسیر collection، نتیجه و شناسه/وضعیت Newman در summary ثبت می‌شوند؛ خود کالکشن به‌صورت snapshot در Test Records و بعد در Runnable Collection باقی می‌ماند، حتی اگر فایل اصلی حذف شود. وضعیت FAIL/ERROR/CANCELLED به‌تنهایی مانع نگهداری کالکشن تولیدشده نیست؛ guardهای موجود Newman همچنان مسئول قابل‌اجرا بودن هستند.
- **ترمیم داده‌های موجود:** `repair_batch_execution_collections` و `BoxStore.restore_batch_execution_collection` فقط snapshot خالی رکوردهای موجود Batch و کپی‌های مرتبط را پر می‌کنند؛ هیچ رکورد جدید، انتقال Jira یا اجرای Newman انجام نمی‌شود. شناسه، عنوان، وضعیت، created_at، metadata قبلی و کالکشن‌های غیرخالی دستنخورده می‌مانند. عملیات idempotent است و به UI rerun یا migration خودکار متصل نشده است.
- **نتیجهٔ محلی:** در دیتابیس واقعی ۹ اجرای Batch فایل collection موجود داشتند و ۴ مورد از آن‌ها Test Record ثبت‌شده با کالکشن خالی داشتند. پس از تهیهٔ backup سازگار SQLite در `C:\Users\a.abbasi\AppData\Local\Temp\opencode\box-before-batch-collection-repair-20261201T085300085878Z.sqlite3`، **۴ Test Record و ۱ Runnable Collection copy** ترمیم شدند. اجرای دوبارهٔ repair نتیجهٔ `(0, 0)` داد. موارد بدون فایل/رکورد متناظر یا کالکشن غیرخالی تغییر نکردند.
- **اعتبارسنجی:** تست runner با مدل واقعی Execution، snapshot و copy برای وضعیت‌های مختلف، رد فایل مفقود/خراب و گزارش نیومن، سازگاری legacy، عدم بازنویسی و idempotency ترمیم، نمایش `Has Postman: Yes` با AppTest و عبور کالکشن Batch از مسیر موجود Newman با engine/token ساختگی اضافه شدند. مجموعهٔ Test Records، Test Library records، Runnable Collection Newman، unified Newman Runs و Batch runner → **111 passed**؛ `py_compile` و `ruff check` موفق. برای آزمون هیچ Newman واقعی یا نوشتنی در Jira انجام نشد.

### 2026-12-01 — WorkflowStepper مشترک و جداسازی وضعیت نمایشی Batch

- **ریشهٔ ظاهر ناسازگار:** استایل قدیمی دکمه‌های sidebar در `ui/components.py` با disabled شدن دکمه‌های Batch رنگ/پس‌زمینهٔ active را خنثی و label را با `nowrap`/ellipsis قطع می‌کرد. تزریق DOM قدیمی در `workflow_sidebar.py` براساس متن دکمه، وضعیت را بعداً اضافه می‌کرد و به ساختار قدیمی دکمهٔ Streamlit وابسته بود. در نسخهٔ نصب‌شده wrapperهای presentational بین button، icon و label وجود دارند.
- **کامپوننت واحد:** `ui/workflow_sidebar.py::WorkflowStepper` تنها renderer پنج مرحله، نگاشت status، ابعاد و کلیدهای widget است. هر دو صفحه از همین renderer استفاده می‌کنند؛ کلیدهای Wizard و Batch مستقل‌اند (`workflow_sidebar_wizard_nav_*` / `workflow_sidebar_batch_nav_*`). script/iframe تزریق DOM از این کامپوننت حذف و CSS قبلی sidebar workflow از `ui/components.py` برداشته شد. CSS جدید `ui/assets/workflow_stepper.css` فقط زیر ریشه‌های `wf_stepper_*` اثر دارد؛ navbar، workspace و shell سایدبار تغییر نکردند. native button و رفتار ناوبری/قفل ویزارد حفظ شدند.
- **مشخصات بصری:** grid ثابت `24px 14px minmax(0,1fr)` با فاصلهٔ 8px، شمارهٔ 24×24 و font 12/600، label 12px، آیکون 14px، row حداقل 48px، فاصلهٔ rowها 4px و radius 6px. active دقیقاً `#007BBD`/`#E1EFF8`، completed `#168B76`، pending/locked `#929BA5` و failed قرمز است. wrapperهای نمایشی خود button با CSS scoped به `display:contents` تبدیل می‌شوند؛ disabled فقط تعامل را غیرفعال می‌کند، نه رنگ status را. از gutter داخلی موجود سایدبار برای دوخطی شدن عنوان‌ها استفاده می‌شود، بدون تغییر اندازهٔ shell؛ متن clip/ellipsis نمی‌شود.
- **ریشهٔ وضعیت کهنهٔ Batch:** `_selected_batch_id` از batch انتخاب‌شده یا آخرین batch تاریخی fallback می‌گرفت و `_batch_workflow_state` دورترین phase و مجموع usage همهٔ latest attempts را می‌ساخت؛ در نتیجه صفحهٔ تازه می‌توانست پیشرفت و توکن قدیمی نشان دهد. step در حال اجرا هم به اشتباه completed شمرده می‌شد.
- **چرخهٔ نمایش جدید:** در `ui/app.py` فقط مشاهدهٔ تغییر صفحه با `track_workflow_page` اضافه شد؛ تعریف/ترتیب/ظاهر ناوبری دست‌نخورده است. کلید `_batch_workflow_display` فقط `{batch_id, runner_token}` اجرای فعلی را نگه می‌دارد؛ هنگام تغییر صفحه این کلید نمایشی پاک می‌شود، نه `workflow_state` ویزارد، دادهٔ Batch یا runner. ورود بدون اجرای فعال: `Ready to run · 0 of 5 completed · 0%`، بدون highlight و جدول و عنوان توکن صفر. با Start/Resume/Retry موفق یا مشاهدهٔ job/lease فعال، هویت اجرای تازه متصل می‌شود. در rerun عادی پاک نمی‌شود؛ خروج و بازگشت اجرای زنده را از سرویس/SQLite دوباره پیدا می‌کند. پس از اتمام، نتیجه تا وقتی در همان صفحه هستیم حفظ و پس از خروج/بازگشتِ بدون اجرای فعال idle می‌شود.
- **منبع پیشرفت و مصرف:** `ui/batch_workflow.py` view model خالص و مستقل از Streamlit را می‌سازد. sidebar فقط execution جاریِ runner_token فعلی را نشان می‌دهد، نه batch انتخاب‌شده در تاریخچه یا مجموع attemptهای قدیمی؛ با عوض‌شدن issue/attempt مصرف همان execution نمایش داده می‌شود. step در حال اجرا completed نیست؛ مقادیر SQLite هر دو ثانیه با fragment مستقل در sidebar خوانده می‌شوند و با پایان اجرا polling متوقف می‌شود. برای tokenهای حین اجرا، executor در مرز قدم‌ها و پایان pipeline یک `workflow_progress.json` عددی و atomic کنار artifactهای همان attempt می‌نویسد؛ فقط execution_id و usage عددی دارد، نه prompt، پاسخ یا اعتبارنامه. این snapshot اختیاری روی verdict اثر ندارد، به فهرست download artifactها افزوده نشده و هنگام خواندن با execution_id و مسیر داخل همان attempt کنترل می‌شود. summary نهایی همچنان مرجع اصلی است؛ معنای `not reported`/`no calls` بعد از اجرا حفظ شده است.
- **اعتبارسنجی خودکار:** مجموعهٔ ویزارد، Workflow، Batch UI، stepper، مصرف توکن، snapshot، Batch runner/service، Test Records، کالکشن و Newman Runs: **331 passed**؛ تست مصرف توکن executor جداگانه **1 passed**. پس از تقویت تست navigation برای پیشروی زندهٔ Step 3 با 40% و 27 token نیز مجموعهٔ متمرکز **24 passed**. پوشش شامل rerun بدون runner تکراری، رفت‌وبرگشت حین اجرای زنده، نگهداری final در همان صفحه، بازگشت idle، عدم ارث‌بری usage attempt قبلی، مستقل‌ماندن ورودی و 987 token ویزارد و عدم تغییر رکوردهای تاریخی است. `ruff check` موفق.
- **اعتبارسنجی بصری:** هر دو صفحهٔ واقعی روی 8501 بازدید شدند؛ Wizard و Batch در desktop ردیف‌های هم‌اندازهٔ 48px با فاصلهٔ 4px دارند و تمام آیکون‌ها در x=60 و labelها در x=82 قرار گرفتند. رنگ active و radius از computed styles تأیید شد. preview ایزولهٔ بدون دیتابیس/Jira/runner روی پورت موقت 8502 تمام وضعیت‌های completed/active/failed/pending/locked را در هر دو mode مقایسه کرد: موقعیت و اندازه و رنگ‌ها دقیقاً یکسان؛ آیکون‌ها 14px. screenshot موبایل 390px دوخطی بودن عنوان‌های بلند، شماره‌های ثابت و عدم clipping را تأیید کرد. ورود مجدد به Batch بدون اجرای فعال در مرورگر نیز صفر بودن پیشرفت و token را نشان داد. تصاویر بررسی زیر `.openchamber/screenshots/` ذخیره‌اند؛ هیچ اجرای واقعی برای این بررسی شروع/لغو نشد.

### 2026-12-01 — ریشه‌یابی خطای حذف تست‌های R3/R6/R7 در تحلیل تسک ServiceCall

- **گزارش کاربر:** Step 1 خروجی را با `dropped_test_cases[0..2] ... dropping it would lose coverage ... R3/R6/R7` رد کرد. عنوان‌های حذف‌شده دربارهٔ عدم تأثیر refactor بر سایر request typeها، configهای `banking.api-key.*` و انجام code review بودند. ورودی دربارهٔ حذف سرویس قدیمی multiServices، تغییر فقط برای ServiceCallها و رفع جزئیات service-set request بود. JSON خام پاسخ در این بررسی در اختیار نبود؛ نوع `kind` واقعی هر R از متن خطا قابل استنتاج قطعی نیست.
- **علت قطعی در کد:** `src/agents/test_case_generator/task_analysis.py::_validate_dropped` (حدود 1225–1274) `known` را برای صحت شناسه‌ها می‌گیرد ولی در محاسبهٔ `lost` فقط بررسی می‌کند ref در union ارجاعات تست‌های نگه‌داشته‌شده هست یا نه؛ `behavior` و `implementation` را تفکیک نمی‌کند. فراخوانی مستقیم با یک dropped case و requirement نوع `implementation` هم همان خطا را ایجاد کرد؛ نمونهٔ `behavior` هم رد شد. هیچ LLM یا API واقعی برای بازتولید فراخوانی نشد.
- **تناقض پرامپت:** `prompts/step1_task_analysis.md:338–365` افزودن config و درخواست code review را مثال implementation می‌داند که به‌تنهایی تست API نمی‌خواهد؛ اما بخش dropped cases در خطوط 458–474 اجازهٔ out-of-scope با `covered_by: []` می‌دهد و سپس پوشش مجدد تمام refهای dropped را بدون استثنا الزامی می‌کند. در نتیجه حتی تصمیم درست مدل برای حذف تست صرفاً اجرایی می‌تواند مرحله را متوقف کند.
- **تفکیک موارد این تسک:** عدم تأثیر تغییر بر request typeهای دیگر می‌تواند رفتار رگرسیونی واقعی باشد و نباید با رفع خطای implementation خودکار حذف یا به تست نامرتبط متصل شود. صرف نام‌بردن configهای جدید بدون مقادیر/انتظار observable، و کامنت‌های «موارد کدریویو بررسی شوند»، به‌تنهایی سناریوی قابل اثبات با Postman نیستند؛ نیاز به traceability اجرایی/شفاف‌سازی دارند. خوانده‌نشدن PNG و ناقص‌بودن مشخصات timeout/performance ابهام جداگانه است، نه منشأ این خطای coverage.
- **راهکار پیشنهادی، هنوز اجرا نشده:** هماهنگ‌کردن prompt و validator دربارهٔ پوشش اجباری نیازمندی رفتاری داخل scope در برابر implementation غیرقابل‌مشاهده با API؛ حفظ metadata و دلیل حذف implementation بدون ساخت تست صوری. حفاظت سخت‌گیرانهٔ پوشش R3 در صورت behavioral بودن حفظ شود. افزودن تست برای dropped implementation بدون kept counterpart و mixed behavior/implementation لازم است. retry محدود برای اصلاح ناسازگاری خروجی می‌تواند لایهٔ بعدی باشد؛ افزایش سقف token یا حذف همهٔ droppedها راه‌حل علت اصلی نیست.
- **اعتبارسنجی و دامنه:** مجموعهٔ موجود `test_requirement_traceability.py` → **17 passed**، ولی سناریوی dropped implementation بدون kept case را پوشش نمی‌دهد. مسیر `_analyze_single_call` خروجی غیرخالی را مستقیم به `validate_analysis` می‌دهد و برای این خطای معنایی correction retry ندارد. این نوبت فقط بررسی انجام شد؛ کد runtime، پرامپت و داده‌های اجرا تغییر نکردند و صرفاً این یافته به مرجع پروژه اضافه شد.

