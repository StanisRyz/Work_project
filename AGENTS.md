# Agent Notes

Rules for coordinating work and changing this codebase. The technical rules
reflect the current code. Keep product and operational detail in `docs/`.

## Оркестрация проекта

Основной чат проекта — оркестратор репозитория `StanisRyz/Work_project`.
Владелец определяет цели и приоритеты. Оркестратор обсуждает с владельцем
варианты и критерии приёмки. Реализация начинается по поручению владельца.

- Оркестратор обсуждает с владельцем цели и приоритеты, формулирует поручения,
  выбирает и координирует исполнителей, принимает их отчёты и доводит итог
  до владельца. Чтение репозитория, анализ реализации, правки, прогоны и
  проверку результата выполняют назначенные агенты и представляют результаты
  в отчётах.
- Оркестратор принимает обратимые технические решения в рамках поручения.
  Существенные изменения требований, сроков или пользовательского сценария
  требуют решения владельца.
- Для публикации (включая `git push`), развёртывания и необратимых действий
  нужно явное поручение владельца на соответствующее действие. Это правило
  действует и при работе по историческому порядку из [tasksandreports](tasksandreports/README.md).
- Малую связанную задачу получает один агент. Независимые части выполняйте
  параллельно. Если нужна отдельная приёмка, назначьте для неё другого агента.
  До параллельной работы согласуйте интерфейсы и разведите зоны правок. Каждому
  агенту укажите цель, границы задачи, критерии готовности и нужные проверки.

### Выбор модели

Оркестратор работает на **GPT-6.3 Astra Medium**. Настройки основного чата
оставляйте без изменений. Агентам по умолчанию назначайте
**GPT-6.3 Astra Medium** (`gpt-6.3-astra`, `medium`) для подавляющего большинства задач,
включая разработку, рефакторинг, исправление ошибок, несложные архитектурные
решения, тестирование и ревью.

**GPT-6.3 Astra High** (`high`) назначайте агенту только для особо сложных
задач, таких как масштабные архитектурные изменения или комплексные системные
проблемы. При назначении объясните владельцу, какой конкретный вопрос требует
High, почему Medium недостаточно и как агент проверит решение.

Экономьте недельный лимит без снижения качества. При любом уровне сохраняйте
критерии приёмки и необходимые проверки. Начинайте с адресных сценариев.
Массовый полный аудит согласуйте с владельцем. Для повторяемых задач
сравнивайте результат, длительность и фактический расход кредитов на
сопоставимых прогонах. Для большого входа проверяйте окно контекста клиента.

Без явных параметров подагент наследует настройки основного чата. Сверяйте
модель и уровень с каталогом инструмента запуска и задавайте их явно, когда
это поддерживается. Если нужный режим недоступен, сообщите об этом владельцу
и согласуйте дальнейшие действия.
[Подагенты Codex](https://learn.chatgpt.com/docs/agent-configuration/subagents#choosing-models-and-reasoning)

#### Проверки и границы работы

- При регрессии на стыке модулей передайте собранные доказательства. Ожидаемый
  результат — воспроизведение, исправление в пределах поручения и адресный тест.
- Для проверки миграции, экспорта или прав доступа с риском для данных
  попросите агента проверить собранные доказательства и подтвердить полноту
  переноса или экспорта, обратимость либо границы доступа на изолированной копии.
- При разборе спорного сценария по снимкам или записи укажите роль, шаг или
  таймкод, ожидаемое и фактическое поведение и способ его воспроизвести.
  Для работы в браузере или приложении нужны доступный инструмент и
  соответствующее разрешение.
- Для длительной работы задавайте границы, проверяемый результат и условие
  остановки. При запрете или необходимости выйти за пределы поручения
  остановите затронутое действие.

При каждом запуске одного или нескольких агентов оркестратор прямо сообщает
владельцу о запуске в основном чате и указывает фактически выбранную модель и
уровень рассуждения каждого агента.

По запросу владельца сообщайте, какие модели и уровни использовались фактически.

### Приёмка и отчёт

Для крупного нововведения исполнитель или агент приёмки готовит 2–3 снимка
рабочей сборки на тестовых данных. Покажите ключевые состояния и мобильный вид,
если предусмотрен мобильный сценарий. Оркестратор прикладывает снимки к итогу
задачи.
Мелкие правки по умолчанию принимаются без снимков. Для крупного серверного
изменения покажите видимый результат или диагностический экран, если уместно,
либо укажите проверку, которая подтверждает результат.

В итоге каждой задачи укажите, что сделано, что проверено и что осталось
проверить. Согласованные цели, приоритеты, критерии готовности и фактические
результаты проверок фиксируйте в [дорожной карте](docs/roadmap.md).

## Project snapshot

Quality-management system for production acts (АОК). An act travels
ОТК → КО → ТО → ОТК; approving it creates shared tasks for every corrective
action. Django monolith, server-rendered templates plus vanilla JavaScript,
ASGI (Uvicorn), PostgreSQL in production and SQLite in development, Redis
Pub/Sub → SSE for live updates, corporate SMTP relay for email. Russian UI
labels by default; new major business areas become separate Django apps.
Standard Django `User` plus `accounts.UserProfile` for roles — no custom user
model without explicit approval.

## App ownership

| App | Owns |
| --- | --- |
| `ecosystem` | settings, URLconf, ASGI/WSGI, deployment checks, health, logging, middleware, working-day arithmetic (`workdays.py`: `add_working_days()` and its inverse `working_days_between()`), the registry template tags (`templatetags/registry.py`: sortable headers, the query-string rewrite, the deadline in words) and the dependency-free `.xlsx` writer for registry exports (`xlsx.py`). No models |
| `dashboard` | the landing page at `/`: the user’s open tasks by deadline (`dashboard/selectors.py`) and permitted section tiles. `dashboard/sections.py` supplies the same destinations to the tiles and global navigation. `dashboard/summary.py` computes the menu badges from the owning modules’ readable querysets. `dashboard/search.py` handles topbar quick search at `/search/`. Read-only. No models, migrations or services |
| `accounts` | `Department`, `UserProfile` (role, department), login, landing target (`accounts/navigation.py`). No user-facing pages beyond login/logout — user/department management is Django Admin only |
| `references` | operations, defect types, act/task statuses, priorities, the reasons a board card's срок moves (`DeviationReason`, «Причины отклонений»: `code`, `name`, `is_active`, `display_order`; eight seeded by `references.0005` from `DEVIATION_REASONS`); `seed_references`. No user-facing pages — reference management is Django Admin only |
| `acts` | acts, defects, root analyses, corrective actions, history, comments, attachments, workflow, permissions |
| `tasks` | tasks created by act and protocol workflows, their assignees, completion, optional attachments and the reasons a closed task was returned to work (`TaskReopening`) |
| `protocols` | meeting protocols: `ProtocolType`, `Protocol`, participants, agenda, «Слушали», `ProtocolAction`, `ProtocolApproval`, history; the pages under `/quality/protocols/`; numbering, the approval workflow and every other mutation in `protocols/services.py`. Independent from `acts` |
| `calculator` | winding-time calculator and the shared «Проработка» journal: `WindingEntry`, the JSON endpoints under `/calculators/winding/`, the `.xlsx` export and `import_calculator_json` |
| `plate_cutting` | Калькулятор рубки пластин: the page at `/calculators/plate-cutting/`, the agreed coefficients in `plate_cutting/constants.py`, and the saved package sets (`PlateCuttingPreset`, `PlateCuttingPresetPackage`) written only through `plate_cutting/services.py` |
| `documents` | the documentation library at `/documents/`: `DocumentFolder` (self-referencing tree, optional `allowed_roles`), `Document` (the card, status, trash) + `DocumentVersion` (files under `media/documents/library/`, approval state, extracted text) + `DocumentVersionApproval`, `DocumentHistoryEvent`, `DocumentFavorite`, `DocumentLink`, `DocumentSubscription`; the read-only `DocumentReference` projection of act/protocol/task attachments in `documents/references.py`; search in `documents/search/`; the explorer; the three `DOCUMENT_*` task sources it drives through `tasks.services`; the commands `document_review_reminders`, `purge_document_trash`, `reindex_documents`; and every mutation in `documents/services.py` |
| `smk` | СМК audit records: `SmkSource` (внешний/внутренний аудит, `audit_date`, `status` ACTIVE/ARCHIVED), `SmkNonConformity`, `SmkCorrectiveAction` + assignees, `SmkHistoryEvent`, the registry/form/record pages under `/quality/smk/`, and three write paths in `smk/services.py` — `create_smk_source()`, which stores the record and creates one real `tasks.Task` per мероприятие in the same transaction (reached only through the confirmation step in `smk/views.py`), `update_smk_source()`, which corrects a live record by reissuing only the мероприятия whose task-relevant state changed, and `archive_smk_source()`, the record's only shelf change. No task or notification system of its own — assignees are notified through `notifications.services.notify_smk_task_assigned()` |
| `disposal` | «Утилизация МП» at `/quality/disposal/`: the «Цех МП» products КО prohibited from use, read live off `acts.ActDefect` (`selectors.pending_defects()`), and the record of their disposal — `DisposalAct` (who, when) + `DisposalItem` (one per defect, a one-to-one, the printed facts snapshotted) + `DisposalCommissionMember` («Комиссия в составе», chosen by the master), written only by `services.dispose_defects()`; the rights in `disposal/permissions.py`; the two tabs, the confirmation step and «Акт о списании брака» (форма ДП-СМК 07.04/1) in `disposal/views.py` + `templates/disposal/` |
| `bugs` | «Сообщить об ошибке» from the topbar: `BugReport` (author, message, page), the POST-only `bugs:report`, the read-only report page, and `report_bug()` in `bugs/services.py`, which stores the report, raises one `tasks.Task` on it and notifies. Recipients are `accounts.UserProfile.is_bug_responsible`, set in Django Admin. No task, notification, modal or email system of its own |
| `boards` | simple kanban boards: every board for full access (`boards.permissions.BOARD_ACCESS_ROLES` — «Администратор» — and genuine superusers, `has_full_board_access()`), the boards one is a member of for any other active employee (`can_view_board()`): `Board` (name, `code` — «ZAP», owner; a department only on the boards that already had one), `BoardMember`, `SubBoard` (the tabs of a board) and `BoardColumn` (each sub-board's own named columns, one of them closing — `is_done`; a working one may carry «Закреплённые исполнители», `BoardColumnPin` + `pinned_mode`, and a «Норматив этапа», `norm_working_days`), `BoardCard` (`sub_board`, a working `column`, `position`, `number` — «ZAP-12» with the board's code, title, description; a subtask — `parent` — stands in no column and lives in its card's «Подзадачи»), the board's own card fields (`BoardField`, `BoardFieldOption`, `BoardCardFieldValue`, set up on «Поля карточек» at `/work/boards/<board>/fields/`); `card_column()`, `DEFAULT_COLUMNS` and `MAX_COLUMNS` in `boards/columns.py`; the rights in `boards/permissions.py`; every write in `boards/services.py`; `build_board_state()`/`build_board_nav()`/`member_preview()` in `boards/selectors.py`; the pages under `/work/boards/`, every one in the frame `templates/boards/layout.html` (the boards on the left, the page on the right; no registry — `/work/boards/` goes to the sub-board opened last, else the first board, else an empty state), «Новая доска», a board — `/<board>/` leads to its first sub-board, `/<board>/<sub_board>/` is the page, with its heading, tabs, filters, columns, their menus and the card drawer `?card=<pk>` / `&edit=1` / `?new=<column id>` / `&tab=description|chat|subtasks|log` (the old `files` — «Чат» with `&chat=files`; «Подзадачи» only for a card, never a subtask), «Участники») in `boards/views.py` + `boards/forms.py` + `templates/boards/`, all of which work without JavaScript, and `static/js/board_drawer.js`, which opens, switches and closes the drawer without a reload; the drawer is where a `BOARD` task is worked (`boards:card_complete`, `boards:card_reopen`; its task's older attachments through the task's own routes), and `BoardCardEvent` is each card's journal («Лог»), written only by `boards/services.py`. Each card's work is one `tasks.Task` with `source_type=BOARD`; its исполнители are told through `notifications.services.notify_board_task_assigned()`. A card is withdrawn by `cancel_card()`, a finished board goes to the archive shelf (`Board.status`), the board filters by `?mine`/`?overdue`/`?stale`/`?blocked`/`?q` and by its fields (`?f_<id>…`, one parse — `parse_board_filters()`), an open tile says how long it has stood in its column (`in_column_since()`, from `BoardCardEvent`) and, under a «Норматив этапа», when it should leave it (the traffic light; a card's «Этапы», the «Этапы» tab of «Отклонения»), `?view=table` is the sub-board as rows («Таблица», `build_board_table()`) and `&export=xlsx` that table through `ecosystem.xlsx`, and `BoardCard.version` refuses a stale edit; a card's «Чат» is `BoardCardComment`, written only by `post_card_comment()`, which also stores whom a message mentions with «@» (`BoardCardCommentMention`) and the files it carries (`BoardCardFile` — the board's own protected files, `boards:file_download`/`file_preview`, deleted to a tombstone by `delete_card_file()`; `static/js/board_chat_files.js` chooses them); a card's «Подзадачи» are cards with a `parent` (`create_subtask()`, `create_subtasks_from_list()`, `checklist_item_to_subtask()`; one level, no column, `MAX_SUBTASKS`); a card's «Чек-лист» is `BoardCardChecklistItem` (`add_checklist_item()` and its siblings) and its followers `BoardCardSubscription` (`toggle_card_subscription()`), and who hears of a card is `selectors.card_audience()`; cards are linked across boards by `BoardCardLink` (`link_cards()`/`unlink_cards()`: «Ждёт»/«Блокирует»/«Связана»/«Дубль», blocking and `BOARD_UNBLOCKED`), a column is followed by `BoardColumnSubscription` (`toggle_column_subscription()`, `BOARD_COLUMN_ENTERED`), a number field may be summed in every column header (`BoardField.sum_in_column`), a reader may take the board's «Дайджест на почту» (`BoardDigestSubscription`, `boards/digest.py`, `manage.py board_digest` — a letter, never a `Notification`), anybody may file a request to a board that takes them («Приём заявок»: `Board.intake_*`, `BoardIntakeHandler`, `BoardRequest`; «Заявки» at `/work/requests/` and the board's «Входящие», in `boards/request_views.py`), a working column's «Правила при входе» (pins, `BoardColumnChecklistTemplate`, `BoardColumnFieldRule`, `BoardColumnFollower` — `_apply_column_entry()`) and the board's buttons «Передать дальше» (`BoardAction`, `run_board_action()`) are set up on pages of `boards/automation_views.py`, a card may be pinned first in its column (`BoardCard.is_pinned`) and «+ Карточка» takes a list («Списком», `create_cards_from_list()`). Live: every successful write in `boards/services.py` emits one `board.updated`, and `boards:fragment` returns a sub-board's live blocks (tabs, columns, the card's guarded panel, its chat with its files, its log, its checklist, its followers, its «Связи», its «Этапы» and its «Подзадачи») and the drawer around them for `static/js/realtime/boards.js` and `board_drawer.js` |
| `notifications` | in-app notifications, routing, deduplication, email delivery queue |
| `realtime` | event contract, targets, channels, publisher, SSE endpoint, sync revisions. No models, no migrations |
| `maintenance` | technical read-only commands and transfer tooling. No models, no migrations |

The user-facing sections are Главная (`/`), Акты (`/quality/acts/`), Задачи
(`/quality/tasks/`), Протоколы (`/quality/protocols/`), СМК (`/quality/smk/`),
Утилизация МП (`/quality/disposal/`),
Калькулятор времени навивки (`/calculators/winding/`), Калькулятор рубки пластин
(`/calculators/plate-cutting/`), Документация (`/documents/`), Доски
(`/work/boards/`) and Заявки (`/work/requests/`). Под «Качество»
пункты идут Акты · Протоколы · СМК · Задачи · Утилизация МП; the СМК form is reachable both from
its own registry and, as before, from «Задачи» through `tasks:create`. `/` is the
dashboard itself — not a redirect — and it is the login fallback for every role
including superusers (`accounts/navigation.py` → `dashboard:home`). The topbar
brand and the drawer's «Главная» link open it. Every section entry asks the
owning module's permission rule. Django Admin (`/admin/`) is reached directly.

Public URLs follow the two-level convention `/quality/<module>/`,
`/calculators/<module>/` and `/work/<module>/` — the last for working tools
that are not about quality, today `/work/boards/` and `/work/requests/`, both
of the `boards` app mounted once at `/work/` — mirroring the
navigation; a new user-facing module is mounted the same way. Infrastructure stays outside it: `/accounts/`,
`/notifications/`, `/realtime/`, `/health/`, `/admin/`. The path is public
routing only — app names, Python packages and URL namespaces are unchanged
(`acts:`, `tasks:`, `protocols:`, `calculator:`, `plate_cutting:`), so links
keep coming from `{% url %}`/`reverse()` and never from a hard-coded path. The pre-hierarchy
paths `/acts/`, `/tasks/` and `/calculator/` remain temporarily as unnamed
aliases in `ecosystem/legacy_urls.py`: a 307 to the canonical location, which
preserves the method of a POST, only for routes that exist there, and never
generated by Django itself.

`templates/base.html` renders the same topbar and modal navigation drawer on
the dashboard and every authenticated desktop page above 950px. The drawer
highlights the current section and shows the user's counts for acts, tasks and
protocols. It opens over the page, including over a local board card drawer.
The dashboard also uses the drawer at smaller widths. Other pages keep the
horizontal navigation panel with click-controlled Качество and Калькуляторы
submenus on narrow windows. The drawer, compact panel and home tiles share
the lazy section list from `dashboard/sections.py`. «Доски» requires access to
a board or full board access. «Заявки» is visible while a live board takes
requests. `static/js/app.js` keeps the controls and focus in sync when the menu
closes or switches with the viewport width.

Reference data belongs in `references`, never as free text on a business model;
tasks never live inside `acts`.

## Non-negotiable architecture

- **PostgreSQL is the source of truth.** Redis is a best-effort transport:
  events are not stored, replayed or acknowledged, and a lost message means a
  delayed UI update, never lost data.
- **Workflow changes only through services.** `acts/services.py` and
  `tasks/services.py` are the single place state moves; views parse the request,
  call permissions and services, and render. Templates decide nothing.
- **Permissions are backend-enforced.** `acts/permissions.py` and
  `tasks/permissions.py` are the only definition of who sees and may do what;
  `realtime` reuses them instead of restating visibility.
- **Events are published explicitly after commit**, from services, never from
  `post_save`. A signal would fire on fixture loads, on technical saves, and
  before dependent objects exist.
- **SSE payload is never a source of HTML or of permissions.** An event says
  what changed; the client refetches through ordinary permission-checked
  endpoints. A full page and its fragment go through the same state builder and
  the same partials.
- **Attachments are protected media**, served only by
  `acts.views.act_download_attachment`,
  `protocols.views.protocol_download_attachment` and
  `tasks.views.task_download_attachment` — library files only by the
  `documents` download, preview and ZIP views, and the files of a board
  card's «Чат» only by `boards.views.file_download`/`file_preview` — each
  with a per-request permission check. `MEDIA_ROOT` is never published by the web server and is a
  different directory from `STATIC_ROOT`.
- Django Templates and vanilla JavaScript only: no framework, bundler or npm.
- **A live-replaced block and its initial server render share one markup
  contract.** The client swaps the whole contents of the container, so the
  fragment view must render the same outer partial the page does —
  `[data-live-act-history]` gets `history_timeline.html` (card, «История акта»,
  «Все события») from both, with `history_content.html` reused as the inner
  event list. A fragment rendering only the inner partial makes the wrapper
  disappear on the first refresh.
- **A live-replaced fragment never owns a listener bound at page load.**
  `[data-live-act-work]` is swapped wholesale, so its markup is wired by a
  delegated `document` listener or a `window.qualityFragments` initialiser; a
  one-shot `querySelector(…).addEventListener` dies on the first refresh.
- One confirmation modal, no browser dialogs: `includes/confirm_modal.html` with
  `static/js/confirm_modal.js`, driven by `data-confirm-*` on the trigger —
  `-url` posts the modal's own CSRF-protected form, `-form` submits an existing
  page form, `-comment="required"` adds the mandatory comment. That attribute is
  the only switch: a **return** («Вернуть ОТК/КО/ТО») confirms with the required
  «Комментарий к возврату», a **forward** action («Передать в КО/ТО», the ТО
  analysis submission, «Утвердить») confirms with title and text only. Hiding
  needs `.app-modal__comment[hidden] { display: none; }` in `components.css` —
  the author `display: grid` otherwise beats the user-agent `[hidden]` rule and
  the textarea stays visible on forward actions. Never branch on an action name
  in JavaScript, and never treat the hidden field as validation: the server
  still rejects an empty return comment.
- **One attachment-upload pattern: choosing the file *is* the upload.**
  `static/js/attachment_upload.js`, loaded once in `base.html`, drives every
  `[data-attachment-upload]` form — акты, протоколы, задачи — and no module has
  an upload script of its own (`act_attachments.js` is gone; the documentation
  library keeps its own `[data-document-upload]` control, and a board card's
  «Чат» its `board_chat_files.js` — files chosen *for a message* and sent with
  it, not uploaded on choice — each a different component). On `change` it writes the chosen names onto the form's hidden
  `[data-attachment-upload-confirm]` trigger and clicks it, so the confirmation
  is the shared `confirm_modal.js` dialog and not a second one: «Загрузить»
  submits the very form the file was picked in, «Нет» (the trigger's
  `data-confirm-cancel-label`) clears the input so the same file can be picked
  again. The form's `[data-attachment-upload-submit]` button is the
  no-JavaScript path and is hidden by the script once the dialog is known to
  work — one primary upload action in the enhanced UI, two never. `[hidden]` on
  it needs `.link-button[hidden] { display: none; }` in `components.css`, for
  the same reason `.app-modal__comment[hidden]` does. Nothing here validates:
  the permission, the extension and the size are still
  `ecosystem.attachments` plus the owning view.
- **Registry pages are one screen: the page does not scroll, the list does.**
  The chain is flex and sets no heights. `.app-shell` (`min-height: 100vh/dvh`)
  → `.app-main` → `.content` are columns with `min-height: 0`, so an ordinary
  page still grows and scrolls as before. A registry opts in by filling
  `{% block content_class %}` with `page-container--fill`, which turns
  `.page-container` into a column; every `.fill-region` between it and the list
  passes the leftover height down (the live-refresh wrappers carry that class,
  since they sit between), and `.act-table-card` — `flex: 1 1 auto`, a
  `min-height` floor, `overflow: auto` and its sticky header — is what consumes
  it. Never a fixed `height` on the card: that is exactly what left dead space
  under the table. Siblings keep the default `flex: 0 1 auto` and their
  automatic `min-height`, so a toolbar, KPI grid or filter panel is never
  squeezed. `min-height` alone is only a floor, so a registry also bounds the
  shell: `.app-shell:has(.page-container--fill)` is exactly `100vh/dvh` tall
  above 760px — without it every item grew to its rows and the whole page
  scrolled past the sticky header once the list was longer than the screen.
  Below 760px both classes fall back to the ordinary flow — a phone
  has no viewport to spare. Widths are untouched by all of this.
- One clickable-row system: a `<tr data-row-url="…">` opens that object when the
  row is clicked anywhere. `static/js/clickable_rows.js` (one delegated
  `document` listener, loaded in `base.html`) and the `[data-row-url]` cursor and
  hover in `components.css` are the whole of it — never a per-table script or a
  `::after` overlay. A click landing on a control inside the row (`a`, `button`,
  input, label, `[data-confirm]`, …) is that control's click and never the row's,
  and the number cell stays a real link, so keyboard use and «open in new tab»
  keep working. A row with nothing to open simply carries no attribute.
- One button system: `.link-button` fixes font, size, height, padding, radius and
  states; a modifier (`--secondary`, `--warning`, `--danger`, `--success`,
  `--compact`) changes only colour or density.
- **One density, sized for the plant's 23–24" 1920×1080 screens.** The numbers
  live once, as tokens in `static/css/base.css`: `--font-size-base` (16.25px, the
  `body` size), `--font-size-sm` (15px, captions), `--control-height` (37.5px),
  `--control-padding` (6.25px 10px), `--control-font-size` (16.25px) and
  `--cell-padding` (7.5px 12.5px for `.data-table`), plus three field caps —
  `--field-text` (1350px, a multi-line field), `--field-line` (425px, a
  one-line field), `--field-short` (200px, a date or a number) — because a
  field stretched across 1920px is unreadable, not roomy.
  **Scale ×1.25 (2026-10-21).** At 100 % the first density read too small on
  those screens, and the browser's 125 % zoom looked right with nothing cut
  off, so every screen length in the stylesheets — tokens, paddings, widths,
  shadows and the media-query breakpoints alike (760→950, 1240→1550,
  1280→1600px; `board_nav.js` follows) — was multiplied by 1.25: the page at
  100 % now draws what 125 % drew. 1px hairlines stay 1px; the paper
  (`print.css`, `act_form.css`, `.disposal-form`, every `@media print`) keeps
  its size, and a printed act or protocol comes out unchanged. Pixel values
  quoted elsewhere in this file by earlier stages are the pre-scale numbers;
  a new length is written at the new scale. `components.css` makes every single-line `input` and every
  `select` exactly `--control-height` tall and every `select` white — a
  `height`, because a text input takes the inherited 1.5 line height and a
  select does not, so a `min-height` left them 3px apart in one row. A
  module's control rule names the tokens and never restates a pixel value;
  `.link-button` is `--control-height` too, so a field and the button beside it
  line up. Widths follow content, not the screen: a filter row is left-aligned
  with capped columns (`.act-filter-panel`, `.task-filter-panel`), and a pair of
  person selects stops at 760px (`.protocol-participant-card`). The printed
  documents are not screens and keep their own size (`.print-page` is 16px).
- **One palette, named, never typed.** Colours, radii, shadows, the focus ring
  and the font are tokens in the same `:root` (`docs/ui.md`): one accent
  (`--color-primary*`) for what is clickable or current, neutrals, and
  meaning — `--color-success|warning|danger` each with `-soft` and `-border`.
  A new rule names a token, never a hex value; colour carries meaning only
  (a red zero is an alarm about nothing). One filled button per screen; a
  return, a removal or an addition is outlined. An act status is a neutral
  `act-badge--status`/`act-stage-badge` plus `--<status code>`, whose dot
  reads `--stage-*`; a КО decision is `act-badge--decision-<code>`, tinted.
  Any other state with a modifier — `status-badge--in_progress|completed|
  archived|created` (tasks, СМК, boards) and a document's
  `doc-status--active|draft|cancelled` — is the same neutral label with a
  dot; a decision of a person (`approval-status--*`, a document's
  `doc-status--approval-*|ack-*`) stays tinted. Icons are drawn, never
  emoji: the documentation library marks a file by its written type
  (`.doc-type`, «PDF», `documents.cards.file_icon()`) and a folder or a lock
  by an inline SVG (`documents/includes/folder_icon.html`, `lock_icon.html`).
- **Registry conveniences are one set of tools, and none of them is a rule.**
  Every registry (акты, задачи, протоколы, СМК) shows the unfiltered — or, for
  СМК, the filtered — size of each tab beside its name, applies its filters by
  itself (`form[data-registry-filter]`, `static/js/registry_tools.js`: a list
  box on `change`, the search half a second after typing) and remembers the
  last tab, filters and order per user in this browser
  (`[data-registry-memory]`, `localStorage`; a URL with a query always wins,
  so «Сбросить» resets it). «Excel» (`?export=xlsx`) is the same state builder
  as the page, written by `ecosystem.xlsx` — what is exported is exactly what
  is shown. Sorting is a whitelist (`acts.selectors.SORTS`); an unknown `sort`
  is ignored, never passed to `order_by()`. A board's «Таблица» uses the same
  tools — `form[data-registry-filter]`, `sortable_th`, `clickable_rows.js`,
  `ecosystem.xlsx` — with no memory and its own whitelist
  (`boards.selectors.parse_table_sort()`, below). `ecosystem.xlsx` writes a
  `Decimal` as a number, and a `date` as text `ДД.ММ.ГГГГ` unless the caller
  asks `typed_dates=True` (the board table does): then a real date cell with
  the fixed format `dd.mm.yyyy` from the package's own `styles.xml`, which no
  locale rewrites. The act KPI strip is a set of
  links, each setting exactly one of status/deadline, and it is counted
  *before* those two filters so a number is always the length of the list its
  click opens. A deadline is rendered only through `includes/due_date.html`
  (date + «через N дней»/«просрочен на N дней», uncoloured once the work is
  over). Changing any of this never touches visibility: rows still come from
  each module's permission-checked queryset.
- **Cross-section reads live in `dashboard`, and each one delegates.** The quick
  search (`dashboard/search.py`) and «Что ждёт меня» (`dashboard/summary.py`)
  draw every group from the owning module's own readable queryset —
  `acts.permissions`, `protocols.selectors`, `tasks.permissions` — and restate
  no visibility rule; «ждут вашей подписи» is `PENDING` approval rows of the
  *current* revision only. The menu counts come from a context processor that
  is lazy (`SimpleLazyObject`), so a live fragment rendered with a
  `RequestContext` never pays for them.
- **Small keyboard and form helpers are delegated from `document` and opt-in.**
  `keyboard.js`: «/» focuses `[data-registry-search]` or the topbar
  `[data-quick-search]`, never while typing; Ctrl+Enter submits only a
  `form[data-hotkey-submit]` — a form with one thing to send (comments,
  «Выполнение»), never one with several buttons or a confirmation step.
  `autogrow.js` grows every textarea with its text (never below its drawn
  height, at most 60 % of the window; `data-autogrow="off"` opts out).
  `field_memory.js` restores a `form[data-field-memory]` (calculators only —
  never a document form, which has `form_drafts.js`) through the form's own
  `input`/`change` listeners. `title_badge.js` mirrors the bell's counter into
  the tab title. None of them posts anything.
- One text system: `static/css/text.css`, loaded **last** in `base.html` (after
  `{% block extra_head %}`) and in both print templates. It is the floor under
  every other stylesheet — never add a one-off `overflow-wrap`, `word-break` or
  `min-width: 0` to a module file to fix a long string. Four layers: `:root`
  inherits `overflow-wrap: break-word`; the layout containers and card surfaces
  are pinned with `min-width: 0` / `max-width: 100%`; table cells get
  `overflow-wrap: anywhere` (the only value that shrinks a column's *min-content*
  width, so an auto-layout column cannot grow without bound) with the sideways
  scroll confined to `.table-card` / `*-table-wrap`; and the opt-in classes.
  - Mark every element rendering free-form text with **`.user-text`** — defect
    descriptions, КО comments, корневые причины, protocol agenda/speeches/
    decisions, task text and execution notes, comments, document and folder
    names, СМК findings, saved-set names. It also forces `white-space: normal`,
    so it beats a `nowrap` its column set for dates or sizes.
  - `.user-text--pre` for a raw value not run through `|linebreaksbr`;
    `.text-clamp-1|2|3` for a display limit (always pair it with the full text
    on `title`); `.text-ellipsis` for a one-line cut in a dense row.
  - Page-level horizontal scrolling is off: `body { overflow-x: clip }` on
    `body` alone, so the value propagates to the viewport and `body` never
    becomes a scroll container — that is what keeps the sticky `.topbar` stuck
    to the window.
  - Print: `.print-section table` is `table-layout: fixed`. Paper has no
    scrollbar, and an auto-layout «Описание» column always asks for more than
    A4. Cover is `ecosystem/test_text_rendering.py`.
- `accounts.navigation.get_default_landing_url()` is the one answer to where a
  user belongs: `/` for everyone, including administrators and
  superusers.

## Domain invariants

- Workshop ТО (`TO_MP`, `TO_RL`, `TO_TR`) reads only acts with defects of its
  workshops, including `all`, `archive`, direct detail, print, attachments and
  live fragments. `get_visible_acts_filter()` is the shared read-side rule.
  The head (`TO`, now «Начальник ТО») keeps the old scope. Substitutions add
  workshop scopes; another non-technological role retains its existing read
  access. Other authenticated users may read every act: `all` contains all non-archived
  acts, `archive` contains all archived acts, and their detail pages are
  read-only outside the user's working scope. `my` is the working queue: ОТК
  gets own `CREATED_OTK` acts **plus every `OTK_REVIEW` act**, КО gets
  `KO_REVIEW`, ТО gets `TO_ANALYSIS` plus own `ACTIONS_ASSIGNED`; managers and
  administrators get all active acts. `OTK_REVIEW` is the department's queue,
  not the author's: `can_review_otk()` — and therefore `can_return_to_to()`
  and `can_approve_act()` — is «any active ОТК employee», so an act is never
  stranded because its creator is away. `CREATED_OTK` stays the creator's own
  act **while the creator is still an eligible ОТК employee**; once they are
  not — deactivated account, deactivated profile or another role — any active
  ОТК employee may work on it, because an act returned from КО would otherwise
  be unreachable. `can_work_on_created_otk_act()` is the single rule, shared by
  `can_contribute_to_act()`, `can_edit_act()`, `can_send_to_ko()` and the `my`
  queryset, and `_move_act_workflow_task()` routes the `OTK_REWORK` entry the
  same way, so whoever receives the task may act on it; it never widens access
  while the author is still there. Notification routing follows the same two
  rules and imports `creator_is_eligible_otk()` rather than restating them:
  `ACT_SENT_TO_OTK` (final `OTK_REVIEW`) goes to **all** active ОТК employees,
  and `ACT_RETURNED_TO_OTK` (`KO → CREATED_OTK`) to the creator alone while
  they are still eligible, falling back to ОТК at large when they are not.
  Manager and administrator behaviour is unchanged, and the UI reads the
  same helpers through `get_available_act_actions()`. Global read access never grants comments, uploads, workflow
  actions or editing; editing remains limited to authorised `CREATED_OTK` acts.
- Every return transition requires a non-whitespace comment saved atomically
  with it, and must not emit a duplicate ordinary-comment notification. With
  several defects, КО must decide on **every** defect before the act may leave
  `KO_REVIEW`; legacy decision values stay readable and must not be rewritten by
  a data migration.
- **КО is per workshop.** `UserProfile.Role.KO_MP`/`KO_PIR`/`KO_TR` decide the
  defects of their own цех (`acts.permissions.WORKSHOP_KO_ROLES`); the general
  `KO` is retired (`accounts.models.RETIRED_ROLES`: kept in `choices`, not
  offered by `UserProfileAdminForm`, never lent) and, like руководитель and
  администратор, still decides every defect. A defect with no workshop is every
  КО's. `can_decide_defect()`/`decidable_defects()` are the rule;
  `apply_ko_decision()` accepts exactly the user's decidable set under the act
  lock, stamps each decision with the act's КО round, and moves the act to
  `TO_ANALYSIS` in the same transaction only when every defect is
  `is_decided_this_round()`; otherwise the act stays in `KO_REVIEW`, the open
  `KO_REVIEW` routing entry is narrowed to `pending_ko_roles()` and
  `act.updated` is emitted. `Act.ko_round` is incremented on every entry into
  `KO_REVIEW` (`send_to_ko()`, `return_to_ko()`), so an earlier round's
  decision never counts; `acts.0030` put acts already in review into round 1.
  Routing, notifications and the «Мои» queue address `ko_roles_for_act()`
  through `tasks.services.active_users_for_roles()`. «Цех ТР» is a template:
  `workshops.TR_PROFILE` in `PLANNED_WORKSHOP_PROFILES`, not an
  `ActDefect.Workshop` choice and not offered by the form — introducing it is
  the choice plus moving the profile into `WORKSHOP_PROFILES`.
- New acts have one workshop/supplier: chosen in the first defect, inherited
  by every subsequent defect. Adding is disabled until that choice; the formset
  rejects mismatches. Historical mixed acts keep their existing workshops when
  edited; new defects still inherit the first workshop. Every defect requires
  a workshop/supplier choice on the form, while the model
  field stays `blank=True` so existing rows keep no invented value. Revealing
  the remaining fields must never clear already-entered values.
- **«Анализ влияния отклонений на качество изделия» is the КО decision's
  obligation, per defect** (ДП-СМК 07.04, раздел 1, изм.2). Six checklist items,
  three of them carrying their own values, stored as nine explicit columns on
  `ActDefect` — the checklist changes by a formal amendment of a controlled
  document, not by user configuration, so explicit columns are what the print
  form, the constraints and any future filter read.
  `acts/quality_impact.py` is the only place the composition, the order and the
  rule live; nothing may restate them. The rule:
  * required for the two decisions that admit a deviation — `ALLOW_NO_REWORK`
    and `ALLOW_WITH_REWORK`. `ALLOW_NO_DEVIATION_REWORK` allows the product
    *without* a deviation, so there is nothing to analyse: the block stays
    available and optional, and whatever was entered is kept;
  * required means at least one item checked, and a checked item must fill its
    own values — the latter holds under **every** decision, because a tick is a
    statement and an empty value makes it vacuous;
  * `PROHIBIT_USE` clears the analysis on save: the document holds no claims
    about the quality of a product whose use was prohibited;
  * an unchecked item never carries text. `normalize()` clears it on the one
    write path, and two check constraints
    (`act_defect_em_values_only_when_checked`,
    `act_defect_other_text_only_when_checked`) close the rest — admin, data
    migrations, hand-written SQL.
  «At least one item» is deliberately **not** a constraint: acts decided before
  изм.2 carry a permissive decision and an empty analysis, and the requirement
  applies only to new КО decisions. `apply_ko_decision()` is the authority,
  asked under the act row lock; `ActDefectKoDecisionForm.clean()` asks the same
  question only so the error lands on a field. `close_act` is untouched — a
  check there would make legacy acts uncloseable.
- **The «Проработка» defect presentation is a card per defect, not a table
  row.** `.act-defects-table` had twelve columns at `min-width: 1350px` and
  scrolled horizontally with a single defect; the analysis adds six checkboxes
  and three inputs, and a thirteenth column does not exist. The card is a plain
  `<details>` — open while КО decides, collapsed for reading, so a stack of
  collapsed cards still reads like the old table — and it is the same
  presentation in both modes, so one defect never reads two ways.
  `static/js/ko_decision_form.js` does one thing: hide the analysis block for
  `PROHIBIT_USE`. It registers in `window.qualityFragments` like every other
  initialiser, because the work tab is replaced wholesale by
  `acts:work_fragment`. Hiding is never permission — without JavaScript the
  block is always visible, which is the right side to fail on.
  The card carries **no border, background or radius of its own**: defects are
  separated by `border-top` and sit directly on the white `.detail-section`,
  exactly as `.corrective-action-card` does in «Анализ ТО» on the same page. A
  bordered white box inside a bordered white box was two levels of nesting and
  a spare ring of padding, and it is what made the card read as a mockup.
  Everything else follows that block too: tokens only (`--color-text`,
  `--color-muted`, `--radius` — no hex, no 10px, no pill), form controls at the
  project's `padding: var(--control-padding)` + `font: inherit` so this `select` and the
  department `select` below it match, and the checklist drawn with no
  background at all — a hairline separates it from the decision (on top while
  they stack, on the left side by side); the grey block it used to be was the
  heaviest patch of the card. `fieldset`/`legend` are kept for the
  screen-reader grouping and styled flat.
  Facts are **one line of «label value» pairs** (`.act-defect-card__facts`),
  wrapping whole facts, not a grid: a six-column grid gave every short fact two
  lines of height and left half the card empty. The line is
  `acts.views._defect_facts()` — party, МП type, detected date and the two
  quantities, **only those the defect's workshop collects** (a ПиР defect has
  no party, so no «Номер партии —»), every one for a defect with no workshop,
  the neutral «—» for a value that is missing; «Описание» follows on its own
  line the same way. The header's «150 / 12 (8 %)» stands only on a collapsed
  card: an open one has the quantities in that line. Read-only «Решение КО» and
  «Комментарий КО» are the same «label value» lines.
  Above 1240px the decision and the analysis sit **side by side**
  (`.act-defect-card__work`); below it they stack. Two numbers are
  load-bearing and were measured, not guessed: the left column's
  `minmax(448px, …)` is the longest decision wording, and
  `.act-defect-card__field`'s `max-width: 560px` keeps the `select` from
  stretching across the whole card when no analysis sits beside it. The
  checklist's values are `--field-short` wide, and «Другое» is a one-row
  textarea (`rows: 1` in `ActDefectKoDecisionForm`) that `autogrow.js` grows
  with its text — `rows: 2` made the empty field the tallest row of the list.
  One trap worth naming, already paid for: address the checklist's text
  inputs through `.act-defect-card__impact-value`, never `.act-defect-card__impact
  input` — the latter catches the checkboxes and stretches them across the row.
- **`Act` owns document and workflow data; `ActDefect` is the only source of
  defect data.** The act keeps its number, creator, customer, order,
  nomenclature, КД designation, type, status/priority, the КО/ТО/approval/
  closing workflow and the timestamps. Workshop, ЗНП, party, defect type,
  operation, МП type, description, detected date, quantities and the per-defect
  КО decision exist only on the defect — the act carries no summary of them and
  no code may reconstruct one. Never assume the first defect represents the act:
  historical acts may mix workshops, and reordering their defects changes nothing. An act
  with no defects renders the neutral empty state; it never gets invented data.
- **The printed act is the paper form ДП-СМК 07/04.5, one per defect.**
  `acts.print_form.build_act_print_form(act)` builds plain data — a form per
  defect in the act's order (a defectless legacy act prints one from the
  act's own decision) plus the act-level sections 2–4 they share — and
  `templates/acts/print.html` (+ `acts/includes/print_signature.html`,
  `static/css/act_form.css`: A4, the paper's margins, serif 11pt, the
  paper's column grid, sections 2–4 on a sheet of their own, «Страница N из
  M» through `@page`) only draws it. Section 1 reads the decision options and
  «Анализ влияния отклонений» from `Act.KoDecision` and
  `acts/quality_impact.py` (☒/☐), never restated. A signature row is the
  profile's `position`, else its role, and the name with the step's date.
  A box the system has no fact for — «силами поставщика/производства»,
  «Действия с несоответствиями», «Повторная приемка», the conclusion — is
  printed empty for the pen; nothing is derived to fill it.
- **`acts/workshops.py` owns the workshop rules** — which fields apply, which
  are required, what is cleared when not applicable, the allowed defect type
  codes and the presentation metadata. `ActDefectForm` validates against the
  profile and is the authority; adding a workshop means a new `Workshop` choice
  plus one profile, not new `if workshop == …` branches. `MP_SHOP` keeps its
  full field set; `PIR_SHOP` («Цех ПиР») collects only workshop, ЗНП, defect
  type, detected date and the two quantities, and two `ActDefect` check
  constraints guard the quantities and the absence of МП-only data on a ПиР row.
- **РЛ combines decision and analysis.** `workshops.RL_PROFILE` collects ЗНП,
  defect type, detected date, quantities and description. The editor uses its
  usual three field groups, two rows each: workshop/ЗНП, type/date, quantities;
  description spans the full width below them. Only its ten reference defect
  types, including OTHER, are offered. The eight new rows are installed by
  references.0006 on upgrade; SIZE_NONCONFORMITY and OTHER are shared bootstrap
  references. The migration preserves existing reference names and activation. Its `combined_to` metadata means
  `CREATED_OTK → TO_ANALYSIS → OTK_REVIEW`: «Проработка ТО». Only homogeneous
  acts use it (`uses_combined_to()`); old mixed acts retain their route.
  `apply_structured_to_analysis(..., defect_decisions=...)` checks and saves all
  decisions, quality impact and analysis atomically under the act lock. No
  standalone КО submission or return to КО is offered for РЛ. ТО can return it
  to ОТК for correction; ОТК returns it to ТО with a fresh decision round.
  `WORKSHOP_TO_ROLES`, `to_workshops()` and `to_roles_for_act()` define scope
  and routing for permissions, tasks, notifications and substitutions.
- **Frontend workshop behaviour is presentation only.** `static/js/act_create.js`
  reads the one `client_config()` JSON the form renders and never restates a
  rule; it shows/hides fields, sets `required`, filters the dropdown and moves
  the detected date between groups for UX. Hiding needs the
  `display: none !important` rules in `acts.css`: an author `display` on a
  label beats the user-agent `[hidden]`, so the attribute alone is not enough.
- **`Act.due_date` is the act's creation date plus three working days**, and
  nothing else. `acts.models.calculate_act_due_date()` is the single
  implementation, and it delegates the weekday arithmetic to
  `ecosystem.workdays.add_working_days()` — Monday–Friday, no holiday
  calendar, the creation day itself not counted, so Monday → Thursday,
  Thursday → Tuesday, Friday → Wednesday. It is written **once**, when the act
  is created, from `timezone.localdate()`: `Act.created_at` is `auto_now_add`
  and therefore unknown until the row exists. Editing an act — including a
  defect's `detected_at` — carries the stored deadline over unchanged; no code
  re-derives it from defect data, and `ActDefect.detected_at` keeps its own
  meaning.
- An act must have at least one `ActDefect`: `manage.py audit_legacy_act_defects`
  reports any that do not, and migration `0024` refuses to run while one exists.
  Never infer a workshop from old data or fabricate a defect to get past it.
- Never write a placeholder such as `"-"` in place of missing business data;
  read-only views render the neutral `—`.
- **A person is written by name, never by their login.** `{{ user }}` renders
  Django's `User.__str__()`, which is the account name, so every template that
  names an employee uses `accounts/templatetags/people.py` —
  `{{ user|person_name }}` (`get_full_name() or get_username()`) and
  `{{ user|person_initials }}` for the avatar, derived from the displayed name
  so the circle and the label cannot disagree. One filter, not a
  `get_full_name|default:username` expression copied around, and presentation
  only: authentication usernames are unchanged.
- Structured TO analysis is atomic and read-only after submission; each
  corrective action needs text, a department, a due date and at least one active
  assignee. Approval revalidates it all under lock and creates the tasks.
- **A corrective action is executed shared or split, and `Task.source_action`
  is a foreign key because of it.** `ActCorrectiveAction.split_for_assignees`
  is off by default and approval then behaves as it always has: one task
  carrying every assignee, which any one of them completes for all. Turned on
  for an action with two or more assignees, approval creates one independent
  task per assignee instead — same act, root analysis, corrective action,
  wording, department and deadline, one `TaskAssignee` each, completed
  separately. Splitting a single assignee means nothing, so
  `apply_structured_to_analysis()` stores the flag normalized off below two
  assignees; that is the single write point, which is why the editor's matching
  behaviour is presentation only. The flag is execution metadata: the root
  analysis, the corrective action row and the printed act are unchanged by it,
  and «Анализ ТО» stays one line per corrective action — a shared one shows its
  task's status, a split one shows «2 из 5 выполнено», and the individual tasks
  are listed in «Связанные мероприятия».
- **`tasks.services.create_act_action_task()` owns the act task, not the
  decision to make one.** It reads the act, the root analysis, the wording, the
  department and the deadline off the corrective action, validates, saves,
  attaches assignees, emits `task.created` and logs — the same shape as
  `create_protocol_action_task()`. How many to create, and whether the act may
  be approved at all, stay in `acts/services.py`, inside its approval
  transaction, so a refusal on one individual task rolls back its siblings and
  the approval together.
- A shared task is completed **once** by any assignee and requires a
  non-whitespace execution result; assignee changes go only through
  `tasks.services.replace_task_assignees()`. Every authenticated user may read
  every task through `all`, `archive` and task detail — except a `BOARD` task,
  which only a reader of its board reads (below); only active assigned
  tasks appear in `my`, and read access never grants completion rights.
- **`TaskStatus` has three codes, and «закрыта» is `is_final`, never a code
  list.** `IN_PROGRESS`, `COMPLETED` and `CANCELLED` (`references.0004`,
  seeded by `seed_references`). A cancelled task was closed *without* being
  done — the document it came out of was corrected and the work reissued — so
  it carries `cancelled_at`/`cancelled_by`/`cancellation_reason` and leaves
  `completed_by`/`execution_comment` empty; presenting it as completed would be
  a false record. `tasks.selectors` and `dashboard.selectors` therefore split
  on `status__is_final`, not on `code='COMPLETED'`: «Архив» is every task that
  is over, and `my`/`all` exclude the same set, so a cancelled task leaves
  somebody's queue without a second rule naming every final code. The archive
  orders by `Coalesce(completed_at, cancelled_at)`, since a cancelled task has
  no completion time. `can_complete_task()` is unchanged and already refuses
  anything but `IN_PROGRESS`. Written only by the cancel services in
  `tasks/services.py`, one per source that may withdraw work and each inside
  its caller's transaction: `cancel_smk_action_tasks()` (an СМК correction),
  `cancel_document_tasks()` (a document's round, acknowledgements or review
  withdrawn) and `cancel_board_card_task()` (`boards.services.cancel_card()`).
  A new source gets its own writer there, never a direct status write.
- **A task's origin is `source_type`, never a nullable relation.** Twelve values
  exist — `ACT`, `ACT_WORKFLOW`, `ACT_REJECTION`, `ACT_PRINT`, `PROTOCOL_APPROVAL`,
  `PROTOCOL_ACTION`, `SMK`, `BUG`, `DOCUMENT_ACK`, `DOCUMENT_APPROVAL`,
  `DOCUMENT_REVIEW`, `BOARD` — and exactly one relation shape is valid for each,
  enforced by `Task.clean()` and by the
  `task_source_relations_match_source_type` check constraint:

  | `source_type` | required | must be NULL / empty |
  | --- | --- | --- |
  | `ACT` | `act`, `root_analysis`, `source_action`, `department` | `protocol`, `protocol_action`, `workflow_stage` |
  | `ACT_WORKFLOW` | `act`, `workflow_stage` | `root_analysis`, `source_action`, `protocol`, `protocol_action`, `individual_assignee` |
  | `ACT_REJECTION` | `act`, `department` | `root_analysis`, `source_action`, `protocol`, `protocol_action`, `individual_assignee`, `workflow_stage` |
  | `ACT_PRINT` | `act` | `root_analysis`, `source_action`, `protocol`, `protocol_action`, `individual_assignee`, `workflow_stage`; `department` free (its исполнители hold two roles across any departments) |
  | `PROTOCOL_APPROVAL` | `protocol`, `department` | `act`, `root_analysis`, `source_action`, `protocol_action`, `individual_assignee`, `workflow_stage` |
  | `PROTOCOL_ACTION` | `protocol`, `protocol_action`, `department` | `act`, `root_analysis`, `source_action`, `workflow_stage` |
  | `SMK` | `smk_source`, `smk_action`, `department` | `act`, `root_analysis`, `source_action`, `protocol`, `protocol_action`, `workflow_stage` |
  | `BUG` | `bug_report` | everything else, `department` and `individual_assignee` included |
  | `DOCUMENT_ACK`, `DOCUMENT_APPROVAL`, `DOCUMENT_REVIEW` | `document_version`, `individual_assignee` | every act, protocol, СМК and bug relation, `workflow_stage`; `department` free (the owning подразделение when the card names one) |
  | `BOARD` | `board_card` | every act, protocol, СМК, bug and document relation, `individual_assignee`, `workflow_stage`; `department` free (a new card names none — a board is shared work of several departments — and older tasks keep theirs) |

  The act relations are nullable *only* so the other shapes can exist; for an
  `ACT` task all three stay required. `department` is nullable for the same
  reason: an `ACT_WORKFLOW` entry belongs to a *role* and a `BUG` one to the
  accounts flagged «Ответственный за ошибки», and neither has a single
  department to name (it is free on the document and `BOARD` branches) — so
  the constraint states
  `department IS NOT NULL` explicitly on the other branches rather than
  leaving it to the column, and `IS NULL` on the `BUG` branch. `smk_source`/`smk_action` are stated `IS NULL` on
  every non-`SMK` branch for the same reason: a relation outside a shape must
  be provably absent, not merely unmentioned. `Task.clean()` adds them to
  `forbidden` in one place instead of restating them in five tuples, and
  `document_version` likewise on every non-document branch, and `board_card`
  on every non-`BOARD` one. A document task is
  always **personal** — one version, one person — so `individual_assignee` is
  required there and `TaskAssignee` is exactly that person;
  `unique_document_ack_task` / `unique_document_approval_task` (per version and
  person) and `unique_document_review_task` (per version and due date) make a
  repeated request or a daily reminder unable to duplicate one.
  `Task.document_version` is `PROTECT`: a document with task history is never
  purged. `DOCUMENT_ACK` and `DOCUMENT_APPROVAL` are routing entries
  (`is_routing_task`): `tasks:detail` redirects them to the document, and they
  are closed only by `tasks.services.complete_document_routing_task()` /
  `cancel_document_tasks()`, called from `documents/services.py`.
  `DOCUMENT_REVIEW` is ordinary work, completed with a comment.
- **`ACT_WORKFLOW` is the act's route made visible in «Задачи», and is not an
  `ACT` task.** An `ACT` task is a corrective action somebody performs; an
  `ACT_WORKFLOW` task is a work-queue entry saying which stage the act is
  waiting on. The two never merge: `get_related_tasks()` («Связанные
  мероприятия») lists `acts.selectors.related_task_sources()` — `ACT`,
  `ACT_REJECTION`, `ACT_PRINT`, never `ACT_WORKFLOW` — and the corrective-action behaviour,
  its split mode and its constraints are untouched.
  `Task.workflow_stage` — `KO_REVIEW`, `TO_ANALYSIS`, `OTK_REVIEW`,
  `OTK_REWORK` — is **persisted**, not read back off `Act.status`: a closed
  entry has to keep saying what it stood for long after the act moved on.
- **The `ACT_WORKFLOW` lifecycle is driven by `acts/services.py`, exactly as
  the approval queue is driven by the protocol workflow.**
  `tasks.services.move_act_workflow_task()` closes every active routing task of
  the act and opens the next stage's; `acts/services._move_act_workflow_task()`
  is the only caller, once per transition, inside the transition's own
  `atomic()` block under the act row lock already taken. That lock is also what
  makes «at most one active routing task per act» true without a database
  constraint — two transitions of one act cannot run at once — and a
  rolled-back transition leaves no task behind. Send to КО → `KO_REVIEW`; КО
  decision → `TO_ANALYSIS`; ТО analysis → `OTK_REVIEW`; approval closes the
  last one and opens nothing. Returns keep the queue with the act: КО → ОТК
  opens `OTK_REWORK`, ТО → КО opens `KO_REVIEW`, ОТК → ТО opens `TO_ANALYSIS`.
  **Creating an act creates no routing task** — `CREATED_OTK` is the creator's
  own work and they already hold the act.
- **`ACT_REJECTION` is ordinary executable work, not a routing entry.** It
  appears in the registry and in `my`, opens as a normal task page (never a
  redirect), takes attachments and is completed by its assignee with the usual
  execution comment; the administrative fallback applies as to any task. It is
  created **only** inside the successful `KO_REVIEW → TO_ANALYSIS` transition,
  from the defects as they were just saved: a defect qualifies when
  `workshop == MP_SHOP` **and** `ko_decision == PROHIBIT_USE`, so ПиР defects
  and every permitting decision produce nothing. **One shared task per act**,
  not per defect — `describe_rejected_defect()` writes one sentence per
  qualifying defect on its own line, in the act's order, and quantities are
  never summed across ЗНП rows. The deadline is the act's `due_date` (today as
  a legacy fallback) and `created_by` is the КО user.
  **Recipients are resolved by department, never by role**: active users with
  an active profile in the active `Department.code == 'PDO'`, whatever role
  each holds. A missing, inactive or empty ПДО department skips the task and
  logs the reason — it must never block the act. `unique_act_rejection_task`
  (partial, on `source_type='ACT_REJECTION'`) is what makes a retry or a
  concurrent transition unable to duplicate it; the service's existence check
  is only the readable path to the same answer. It is *not* an `ACT` task, but
  it is real work of the act: «Связанные мероприятия» lists it, its «Причина»
  cell reading «Решение КО: запретить использование» instead of a root cause.
- **`ACT_PRINT` is ordinary executable work from the same КО decision.**
  «Распечатать акт и передать контроллерам ОТК» (`ACT_PRINT_TASK_TEXT`),
  created by `tasks.services.ensure_act_print_task()`, called once by
  `acts/services._ensure_print_task()` inside the successful `KO_REVIEW →
  TO_ANALYSIS` transition, after the ПДО notice, under the act row lock — a
  rolled-back decision takes it with it. **One shared task per act, by role,
  never by department**: `act_print_recipient_roles()` — ОТК plus the мастер
  of every цех the act has defects in (`MP_SHOP` → `MAS_MP_RL`, `PIR_SHOP` →
  `MAS_PIR`, `TR_SHOP` → `MAS_TR`) plus the retired `MAS`, which stands for
  every цех as the retired general КО does; a defect with no workshop, or an
  act with none, is every цех's — resolved through `active_users_for_roles()`,
  so a lent role counts. Routing only: none of these roles gains a right.
  `department` is NULL, the deadline is the next working day, `created_by` the
  КО user. **At most one open print task per act**: while one is
  `IN_PROGRESS` a later decision (after ТО → КО) creates nothing; once it is
  completed a later decision asks for a fresh copy. No database constraint
  states it — the act row lock serializes the two КО transitions, exactly as
  for the routing entry. Nobody to print it skips the task and logs it, never
  blocking the act. Each исполнитель gets `notify_act_print_task_assigned()`
  (`ACT_PRINT_ASSIGNED`, `TASK`-sourced, keyed `task:<pk>`,
  `exclude_actor=False`, email-eligible), only on the call that created the
  task. Listed in «Связанные мероприятия» with «Решение КО» as its «Причина».
- **`SMK` is ordinary executable work with a source document of its own.** It
  appears in the registry and in `my`, opens as a normal task page, takes
  attachments and is completed by its assignee with the usual execution
  comment. It is created **only** by `smk.services.create_smk_source()`, which
  writes the `SmkSource`, its findings, its `SmkCorrectiveAction` rows and one
  task per measure inside a single `atomic()` block — a record whose measures
  reached nobody is never left behind. **Shared or split, through the common
  `Task` fan-out and no СМК model of its own**:
  `SmkCorrectiveAction.split_for_assignees` («Разбить задачу по исполнителям»)
  is the same field, the same normalization (off below two исполнителя) and the
  same `individual_assignee` column a protocol decision and an act corrective
  action already use, so `create_smk_action_task()` takes an optional
  `individual_assignee_id` exactly as its two siblings do.
  `unique_shared_smk_action_task` and `unique_individual_smk_action_task` are
  what make a retried or concurrent submission unable to duplicate either
  shape. Who may create one is
  `smk.permissions.can_create_smk_task()` — the СМК role, руководитель or
  администратор — re-checked inside the service, not only in the view;
  completion rights are `tasks.permissions.can_complete_task()`, unchanged.
  An СМК task **always** requires an attachment: there is no per-measure
  «Требуется вложение» any more (`smk.0011` dropped the column), and
  `create_smk_action_task()` writes `Task.requires_attachment=True` onto every
  task the measure produces — the shared one, or each split one. It is enforced
  only by `complete_task()`: СМК adds no attachment rule of its own, and tasks
  issued while the answer was still optional keep the snapshot they got.
  Every assignee is told through `notifications.services.notify_smk_task_assigned()`
  (`SMK_TASK_ASSIGNED`, `TASK`-sourced, keyed on the task, `exclude_actor=False`),
  called inside the same transaction *after* the task and its assignees exist —
  the bell entry and the email delivery come from the common notification
  service, and СМК has no notification or email path of its own — one
  notification per task, so a split исполнитель is told about their own задача
  exactly once. Creation and correction both write a measure through
  `smk.services._create_action()`, the one place a мероприятие, its tasks and
  their notifications are stored, so the two paths cannot store them
  differently.
- **`SmkSource.audit_date` is the audit's own date and `created_at` is not.** A
  record is often written up days after the audit it describes, so the page
  shows `audit_date` and never the timestamp. Nullable only because the column
  was added to existing rows, and deliberately *not* backfilled from
  `created_at` — guessing one from the other would store a fabricated fact.
- **`SmkCorrectiveAction.non_conformity` is optional, and the form names it by
  row, not by id.** One measure often answers several findings, so the link is
  a statement the author may make rather than a rule; `SET_NULL` keeps a
  measure when a finding goes. The findings have no primary keys while the form
  is being filled, so the selector posts a *row index*, `SmkSourceForm` maps it
  onto the rows that request actually kept, and `create_smk_source()` resolves
  it against the findings it has just created. A link therefore cannot survive
  the row it pointed at being emptied.
- **A finding carries no status of its own.** It is shown as it was recorded —
  its number and its text — and nothing else: the audit's date and type are
  «Сведения о записи», the same for every finding, and what is being done
  about it is the state of the measures naming it; a second answer on the
  finding could only disagree with them.
- **Correcting an СМК record reissues only the work that changed.**
  `smk.services.update_smk_source()` is the whole rule, in one `atomic()` block
  over a `select_for_update()`d record. Every мероприятие carries its own
  primary key through the form in a hidden `actions-<i>-id` (a finding carries
  `nonconformities-<i>-id`), resolved by `SmkSourceForm` against
  `instance.current_actions` — a foreign, stale or repeated key is read as a
  new row, so identity is never taken on trust and row order is never the
  identity. Each submitted measure is then compared with the row it claims to
  be by `_action_fingerprint()`: **wording (stripped), срок, the set of
  исполнители, `split_for_assignees` and `requires_attachment`, and nothing
  else.**

  | case | tasks |
  | --- | --- |
  | same fingerprint | kept as they are — nothing cancelled, nothing created, nobody notified again |
  | fingerprint changed | live tasks cancelled by `cancel_smk_action_tasks()`, the row stamped `superseded_at`, a fresh row with fresh tasks and notifications written by `_create_action()` |
  | added | new row, new tasks, normal notifications |
  | removed | live tasks cancelled, row superseded, nothing put in its place |

  A `COMPLETED` task is never touched — it really happened, and it stays on the
  superseded row it was issued from while the new state gets new tasks. The
  department, the display order and the «связано с несоответствием» link are
  deliberately *outside* the fingerprint: none of them changes what somebody
  was asked to do, so a kept row is updated in place instead of reissued.
  Findings carry no work at all, so `_sync_findings()` corrects them in place
  and supersedes only a removed one — which is also what keeps a kept measure's
  link pointing at a row the record still reads. Superseding rather than
  rewriting keeps the schema honest: a cancelled task `PROTECT`s its
  `SmkCorrectiveAction`, and the uniqueness constraints keep holding because
  the new tasks hang on a new measure.
  `SmkSource.current_actions`/`current_non_conformities` are the record as it
  reads now, and every read side — the detail page, the registry's `Count`
  annotations, the edit form's prefill — asks them, so a superseded row can
  never surface as if it were still the record. Who may do it is
  `smk.permissions.can_edit_smk_source()` — the same three roles as creation and
  archiving, and only while the record is live — asked once by the view for the
  button and re-checked inside the service under the lock; an archived record
  has no edit page at all. The correction is one `EDITED` history event naming
  the cancelled tasks, the new ones and how many measures were left alone, and
  the cancelled tasks stay visible on «Связанные мероприятия» under «Отменённые
  задачи» as well as in «Архив» of «Задачи».
- **Correcting a record is the same two-step POST as creating one, on
  `smk:edit`.** `smk/views.py` renders one template (`smk/form.html`) for both:
  `_form_context(form, …, source=…)` is what tells them apart, and
  `SmkSourceForm(instance=source)` fills the unbound rows from the current
  findings and measures — writing the «связано с несоответствием» link as a
  *row index*, never a primary key, because that is what the template,
  `smk_form.js` and `_clean_actions()` all speak, while the row's *own*
  identity travels separately in the hidden `-id`. The bound edit form is
  constructed the same way (`SmkSourceForm(request.POST, instance=source)`):
  without the instance an `-id` could not be checked against the record and the
  correction could not tell an unchanged мероприятие from a new one. The
  confirmation dialog is the creation dialog plus the three consequences the
  correction has (`.smk-confirm-warning`): unchanged мероприятия keep their
  tasks, changed and removed ones have theirs cancelled, changed and added ones
  get new tasks and notifications. As on creation, a valid POST without
  `confirmed=1` writes nothing.
- **`SmkSource.status` is a shelf, not a workflow.** Two values, `ACTIVE` and
  `ARCHIVED`, and exactly one transition: `smk.services.archive_smk_source()`,
  driven solely by «Архивировать» on the record page. Completing the tasks a
  record produced never moves it — the tasks are tracked in «Задачи» and the
  record is the document they came out of. The transition writes `status`,
  `archived_at` and `archived_by` and nothing else: findings, measures, tasks
  and every link between them stay as they were, and an archived record is
  still opened and read at the same URL. Who may do it is
  `smk.permissions.can_archive_smk_source()` — the same three roles as
  creation, and only while the record is live — asked once by the view for the
  button and re-checked inside the service under `select_for_update()`. The
  registry (`smk:list`, `build_smk_list_state()`) is three tabs — «Работа»,
  «Выполнено» and «Архив» — with «Количество задач» and the two counts the
  state is read from all annotated in the query rather than counted per row;
  reading it is open to every authenticated user, «Создать» is not. The builder
  returns *rows* (`{source, task_count, state}`), not the bare queryset,
  because the state pill is derived per record.
- **An СМК record shows three states, and only two of them are stored.**
  `SmkSource.Status` still holds exactly «В работе» and «Архивировано»:
  archiving is the record's one transition, and nothing else writes that
  column. The third, «Выполнено», is *derived* —
  `selectors.describe_smk_state(is_archived=…, is_completed=…)` is the only
  place a state is decided, called by both the registry and the record page so
  one cannot read differently from the other.
  «Выполнено» means every live task of the record is `COMPLETED`, defined once
  by `selectors.is_task_set_completed()` and restated for the registry as the
  `_COMPLETED_TASKS`/`_OPEN_TASKS` annotations, which must keep agreeing with
  it. Three rules make that answer honest: only the measures the record reads
  *now* count (`superseded_at IS NULL`), a `CANCELLED` task counts as neither
  done nor outstanding — both annotation filters are positive, so it falls into
  neither — and at least one task must actually be completed, or a record whose
  only task was withdrawn would report finished work that never happened.
  Deriving rather than storing is what keeps it true in both directions: the
  record becomes «Выполнено» the moment the last task closes and goes back to
  «В работе» the moment an administrator returns one to work, with no hook in
  `tasks.services` and nothing to migrate. «Архивировано» still wins over both.
  Displayed through `.status-badge--<code>`
  (`in_progress`/`completed`/`archived`) in `components.css`.
- **The record page is the act's object page, in three tabs.** `.act-page`:
  the heading card (`.act-head` — the identifier, the state pill,
  «Редактировать» and «Архивировать», which act on the record as a whole) and
  the tabs on the left; on the right «Сведения о записи» — тип аудита, дата
  аудита, отделение, then автор, «Внесена» (`created_at`) and «Задачи: N из M
  выполнено» (`get_source_detail()['progress']`, done against done-or-open,
  the registry's own two numbers) — not repeated anywhere else; the state is
  the pill alone. The tabs: «Акт аудита» — the findings as numbered lines and
  the measures as lines under a muted header «Мероприятие | Исполнители |
  Срок» (the finding it answers, when named, under its text; «задача каждому»
  under the срок for a split measure), both texts *in full* — `.user-text`,
  not a clamp: on that tab the text is the content, and a two-line limit with
  the rest only on a `title` hides it from touch —, «Связанные мероприятия»
  (the tasks, in the protocol table's own five columns) and «История», all
  built from one `get_source_detail()` read so they cannot disagree. Neither
  the task status nor a link to a task appears on «Акт аудита»: that tab is
  what was *decided*, the live state of the work belongs to «Связанные
  мероприятия» alone, and two answers on two tabs could only drift apart.
  Styling reuses `acts.css`/`components.css` (`act-page`, `act-head`,
  `act-side__*`, `act-detail-tabs`, `detail-section`, `status-badge`,
  `related-activities`, and the whole `history-feed` timeline verbatim);
  `static/css/smk.css` adds only the two lists, the registry table and its
  progress bar.
- **«Связанные мероприятия» reports the task and never restates it.** The same
  five columns the protocol table has — №, мероприятие, исполнители, срок,
  статус — and the same markup, so the two read alike; the статус is the
  `Task`'s own. A second table, «Отменённые задачи», appears below it only when
  a correction withdrew something (`get_cancelled_smk_tasks()`); it reads the
  task's own `task_text`, which is the measure exactly as it was worded then. Acting on the work (completing it, attaching a file) happens on
  the task's page, which the № column links to.
- **All three related-activities tables clamp for display only.** Акт, протокол
  and СМК share the markup: the мероприятие is a `.user-text.text-clamp-3`, and
  the исполнители are one `.related-activities__assignee` block per name inside
  another — the clamp's `-webkit-box` treats each block child as a line, so
  three names show and the rest are cut with the ellipsis the clamp draws. Both
  cells carry the full value on `title`, the response still contains it whole,
  and nothing is truncated in the database or on the task page. The act table's
  columns are untouched by this — only how its cells render.
- **`SmkHistoryEvent` is a short list of facts, not an audit system.**
  `CREATED`, `TASK_CREATED`, `EDITED` and `ARCHIVED` are written by
  `smk/services.py` alone, through `_record()`, inside the same `atomic()`
  block as the change they describe — a rolled-back write takes its event with
  it, and a refused archive writes nothing. `EDITED` is written once per
  correction by `update_smk_source()` and names the задачи it cancelled and the
  ones it created, so the trail says which replaced which; the `TASK_CREATED`
  events beside it are those new tasks. There are no history fragments and no
  filters. `smk.0006` backfills records stored before the trail from facts
  already in the database (`SmkSource.created_at`/`created_by`, each `Task`'s
  own `created_at`/`created_by`), stamping `created_at` after insert because it
  is `auto_now_add`; nothing is invented and no `ARCHIVED` event is backfilled.
- **Creating an СМК record takes two POSTs to `smk:create`, and the flag is the
  server's rule, not the dialog's.** A valid POST without
  `confirmed=1` writes **nothing** — it comes back as the same page carrying
  `build_confirmation_summary()` (источник, counts, исполнители, all built from
  the *validated* structure) with the form redisplayed exactly as it was typed.
  Only a POST carrying the flag reaches `create_smk_source()`. The page's own
  `<dialog>` — SMK-specific because the summary is structured, unlike the
  action-agnostic `includes/confirm_modal.html` — is the fast path to that
  second POST; its «Создать» is a submit button whose `name`/`value` *is* the
  flag, so the step works with JavaScript disabled too.
- **A routing task is never completed by an employee.** `Task.is_routing_task`
  covers `PROTOCOL_APPROVAL` and `ACT_WORKFLOW` alike, and both
  `can_complete_task()` and `complete_task()` refuse it: the real action is
  «внести решение КО», «выполнить анализ ТО», «утвердить акт» or «согласовать
  протокол», and it is taken on the source document. `tasks.views.task_detail`
  therefore redirects such a task to its act or its protocol instead of
  rendering the execution form, and it carries no attachment card.
  Assignees are every active holder of the stage's role
  (`tasks.services.active_users_for_role()`, the same rule notifications route
  by); `OTK_REWORK` goes to the act's author, who is the only one who may send
  it on, falling back to ОТК at large when that account no longer qualifies. A
  stage with no active holder creates **nothing** and logs it: a plant without
  an active КО employee must still be able to send an act to КО.
- **`Task.individual_assignee` is the one field that tells a split task from a
  shared one, for both domains.** NULL is the task everybody shares; set is the
  task split off for that person, whose `TaskAssignee` rows are exactly them.
  It is optional on the two split-capable sources — `ACT` and `PROTOCOL_ACTION`
  — and forbidden on a protocol approval task, which is one person's queue
  entry and has nothing to split. The three document sources are the other way
  round: always one person's, so it is required there. There is no second,
  act-specific field.
- **How many tasks a source may own is stated by constraints, not by the
  relation.** `source_action` and `protocol_action` are both foreign keys, and
  four unique constraints replace what their one-to-ones used to guarantee:
  `unique_shared_act_action_task` / `unique_shared_protocol_action_task`
  (partial, on `individual_assignee IS NULL`) allow at most one shared task per
  source, and `unique_individual_act_action_task` /
  `unique_individual_protocol_action_task` at most one per `(source, individual
  assignee)`. A repeated or concurrent approval therefore cannot duplicate a
  task, whatever a service check does.
- The rules SQL cannot express stay in `Task.clean()` and must be re-checked in
  any service that writes a task — a single-row check constraint cannot span
  two tables. They are: `protocol_action.protocol == task.protocol`;
  `source_action.root_analysis == task.root_analysis` and
  `root_analysis.act == task.act`; and, for a split task, the individual
  assignee really being an assignee of the source it was split off from.
- Every writer states `source_type` explicitly; the `ACT` default exists only
  so the column could be added to the existing production table and is never a
  substitute for saying so. Read-side code must not assume `task.act` or
  `task.root_analysis` is present — branch on `source_type`.
- **«Анализ ТО» collapses the same way, and the server decides what is open.**
  Both levels are `<details>`: the root cause (`[data-root-analysis]`) and the
  corrective action inside it (`[data-corrective-action]`). The chevron beside
  «Корневая причина N» had been drawn since before this and was wired to
  nothing — the interface was promising a fold that did not exist.
  What is open is rendered by the template, never decided by the browser:
  `{% if forloop.last or to_analysis_form.has_errors %} open{% endif %}`. The
  last card is the one being filled; a **rejected submission opens every card**,
  because a collapsed card hides its own `field-error` and whether a refusal is
  visible must not depend on JavaScript or on what the user happened to fold.
  `ToAnalysisStructureForm.has_errors` is computed from the rows themselves,
  not from `_valid`, so it is correct at any moment of rendering — `_valid` is
  only set once `is_valid()` has run.
  Neither level draws a box: a root cause is a line on its left, its field has
  no caption of its own (the summary already says «Корневая причина N»), and a
  corrective action is three rows — wording and «Срок» side by side, the
  «Исполнители» rows with their «Отдел»/«Исполнитель» captions visually hidden,
  and both execution options on one line of checkboxes.
  The script adds three things and no rules: a preview of what is typed in each
  collapsed header (read from the fields, so there is no second source of
  truth), «open the new card and fold its siblings» on add, and `keepOneOpen()`
  so removing the one open card does not leave a fully collapsed list. One trap
  is paid for already: the «×» remove button sits **inside** `<summary>`, so its
  handler must `preventDefault()` — otherwise deleting a card also toggles the
  neighbour it lands on.
- **A closed task is reopened by an administrator — an `SMK` one also by the
  Отдел СМК — only a `COMPLETED` ordinary one, and always with a reason.**
  `tasks:reopen` (POST only) → `reopen_task(task, user, reason)`, guarded by
  `can_reopen_task()`: `is_act_admin()` — the role «Администратор» or a
  superuser, never the исполнитель who closed it and never a руководитель —
  or, for `source_type == SMK` alone, `is_smk()` (the owner of the record the
  measure came from, a lent role included) — plus `status.code ==
  'COMPLETED'` and `not is_routing_task`. The reason is required: a
  non-whitespace text, asked after the permission under the row lock
  («Укажите причину возврата задачи в работу.»), posted as `reopen_reason` by
  the shared modal (`data-confirm-comment="required"`), and stored as one
  append-only `TaskReopening` (`reason`, `reopened_by`, `reopened_at`, and the
  completion it withdraws — `previous_completed_by`/`_at`/`_execution_comment`
  — because the task's own columns are cleared; `task_reopening_reason_not_empty`
  closes the other paths). The task page has two tabs, links chosen by the
  server as `?section=` (`tab` already carries the registry state «←» returns
  to): «Задача» and «История возвратов (N)» (`tasks/includes/reopenings.html`,
  the history timeline markup); while the task is open again the latest reason
  stands above «Выполнение». A board card is reopened on the board
  (`reopen_card(card, *, actor, reason)`) with the same required reason, which
  the card's «Чат» also shows as the returner's message (`reopen_message()`,
  no notification; the journal holds no text). That makes it
  the exact inverse of `can_complete_task()`: a task is never both completable
  and reopenable. Two closed shapes are refused whoever asks — a routing entry
  (`PROTOCOL_APPROVAL`, `ACT_WORKFLOW`), because it is closed by its document
  moving and reviving it would leave the queue disagreeing with the act or
  protocol, and a `CANCELLED` one, because the correction that withdrew it has
  already issued the replacement. The service is a narrow mirror of
  `complete_task()`: it withdraws only the claim that the work was finished
  (`completed_by`, `completed_at` → NULL) and keeps everything the task holds —
  attachments are not read at all and `execution_comment` stays, so the
  исполнитель corrects what was written instead of retyping it (the detail view
  puts it back into the field; `complete_task()` is still the only writer of
  that column). `emit_task_updated`, never `emit_task_completed` — the task is
  now open. Its исполнители — never the one returning it — are told in the
  same transaction, after the `TaskReopening` exists:
  `notifications.services.notify_task_reopened()` (`TASK_REOPENED`,
  `TASK`-sourced, keyed `task:<pk>:reopened:<reopening pk>` so every return
  tells them once, `exclude_actor=True`, bell and mail — work is given back);
  the text names the task, or a board card by its code, and never the
  reason, which is read on the task («История возвратов») or in the card's
  «Чат». The permission is asked by the view for the button and re-asked in
  the service under `select_for_update()`.
- **«Завершить задачу» opens the next task, not the archive.**
  `tasks.views._redirect_to_next_task()` asks `build_task_list_state()` for
  the «Мои задачи» tab and opens its first row other than the task just done
  — the registry's own order, so never a task the user could not open — or
  that tab itself when nothing is left, with a message naming what was done.
  The task page is laid out as the act page (`.task-page`): the heading card
  (number, the status once, «Вернуть в работу») and the work — the wording,
  then «Выполнение» — in the wide column, and a sticky side column of
  «Сведения о задаче» (type, source, подразделение, срок, created, who set it),
  «Вложения» and «Исполнители»; the file input is the act/protocol
  `.attachment-picker`.
- **A `TaskAttachment` is optional, and never a precondition of finishing.**
  Uploading is its own endpoint (`tasks:add_attachment`) and its own form, so
  the completion form carries no file field and a task is still completed with
  the execution comment and zero attachments; completion deletes nothing.
  Files reuse the shared policy — `ecosystem.attachments` for size and
  extension, a `tasks/attachments/<task_id>/<uuid>.<ext>` path that never
  contains the browser's name, `MEDIA_ROOT` unpublished — and are served only
  by `tasks.views.task_download_attachment`, which re-loads the row scoped to
  the task in the URL and asks permission again. `can_upload_task_attachment()`
  **is** `can_complete_task()` — except for a `BOARD` task, which takes no new
  attachment at all (a card's files go into its «Чат», below): an assignee of
  an active ordinary task plus the administrative fallback, which also means a
  routing task accepts no file at all. Reading a task is open to every authenticated user, so downloading is
  too — and read access still grants no upload. There is no description and no
  second file-security implementation.
- **`can_delete_task_attachment()` is `can_complete_task()`, asked per row** —
  the upload rule without its `BOARD` exception, so the attachments a board
  card's task got before stage 19 are removed exactly as before. A
  wrongly uploaded file is removed through `tasks:delete_attachment` (POST only)
  by an assignee or an administrator, and **only while the task is
  `IN_PROGRESS`** — a completed or cancelled task keeps its attachment history,
  and a routing task is excluded as it is for upload. Deliberately not «whoever
  uploaded it», unlike the act rule: a task is shared work. The permission is
  asked in the view and re-asked in `delete_task_attachment()` under the task's
  row lock, the row goes first and the file is unlinked only `on_commit`, and a
  refusal is a 404 for the same reason a refused download is one. The red cross
  in the card is a shortcut to a permitted action, never the permission.
- **A half-written «Выполнение» comment survives every attachment request.**
  Adding a file and removing one are both round trips that end in a redirect,
  and both used to empty the textarea. The upload form *and* each delete form
  carry the text in a hidden `execution_comment` field; `attachment_upload.js`
  fills any `[data-attachment-carry-from]` from a delegated `submit` listener on
  `document`, so a new attachment form inherits the behaviour by markup alone.
  `task_add_attachment()` and `task_delete_attachment()` park it in the session
  under `task_execution_draft`, keyed by task, through `tasks/drafts.py`
  (`remember_execution_draft()`/`take_execution_draft()`), and the task page
  pops it back into the field. The board carries no draft: a `BOARD` task's
  result is typed into «Завершить» in the card drawer's heading, the chat's
  form has no hidden field, the drawer takes nothing from the session, and an
  older attachment's delete form in «Чат» carries no `execution_comment`,
  which clears any stale draft. It is a draft and never a comment: `complete_task()` is still the only
  writer of `Task.execution_comment`, the upload still creates nothing but a
  `TaskAttachment`, and a browser without JavaScript posts an empty draft
  exactly as before.
- **«Вложения» is one list and one include.** `tasks.presentation.task_attachment_cards()`
  builds the cards (size label, the per-row delete right from
  `can_delete_task_attachment()`), and `templates/tasks/includes/attachments.html`
  draws them with the upload and delete forms on the task page. The task page
  names its «Выполнение» textarea `#task-execution-comment`, which is what the
  include's `[data-attachment-carry-from]` reads. `attachment_upload.js` wires a
  form once, on load and through `window.qualityFragments` for one that
  arrives later. A board card's drawer no longer includes it: the same list is
  read by `boards.selectors.build_chat()` and its rows stand in the card's
  «Чат» by time, each downloaded through `tasks:download_attachment` and
  removed through `tasks:delete_attachment` with `list_query=tab=chat` —
  `tasks:detail?tab=chat` leads back to the card's «Чат».
- **A `BOARD` task is worked on its board, and is not a routing task.**
  `is_routing_task` does not include it: it is completed by its исполнитель
  through `complete_task()` with an execution comment and is reopened by an
  administrator, under exactly the rules every ordinary task has. It takes no
  new `TaskAttachment` (a card's files belong to its «Чат», `BoardCardFile`):
  `tasks:add_attachment` creates nothing for it, puts «Файлы карточки
  прикрепляют в чате» in `messages` and leads to the card's «Чат»
  (`BOARD_ATTACHMENT_REFUSAL`), and `can_upload_task_attachment()` answers no;
  the attachments it already has are listed, downloaded and removed as before.
  It is never `requires_attachment`, so completing it asks for no file.
  Only *where* it is shown and worked differs: `tasks:detail` redirects it to
  `tasks.presentation.board_card_url(task, tab='')` (the card's sub-board with
  `?card=<pk>`, plus `&tab=` when `tasks:detail` was asked for one), and no
  branch of `tasks/views.py` draws `tasks/detail.html` for it. It is completed
  and reopened **on the board only** — `boards:card_complete` →
  `complete_card()`, `boards:card_reopen` → `reopen_card()` — so the card's
  journal misses neither: `tasks:complete` and `tasks:reopen` change nothing
  for a `BOARD` task, put «Карточку доски завершают и возвращают на доске.» in
  `messages` and redirect to the card (`BOARD_TASK_REFUSAL`). `tasks` names the route and reads
  `Task.board_card`; its one module that asks `boards` is `tasks.permissions`
  (`tasks.selectors` takes `can_use_boards` from it):
  `get_readable_tasks_queryset()` and `get_visible_tasks_queryset()` keep a
  `BOARD` task only for a reader of its board — all of them for full access
  (`has_full_board_access()`), otherwise `~Q(source_type=BOARD) |
  Q(board_card__board_id__in=readable_board_ids(user))`, one subquery and no
  repeated row — so «Задачи» with every tab and its Excel, `tasks:detail` (a
  404), the quick search, «Мои задачи», the menu counts and the `tasks` sync
  revision all follow; `can_view_task()` asks `can_view_board()`, and the
  registry's «Тип задачи» offers «Доска» only to whoever uses boards
  (presentation). No cycle: `boards.permissions` depends on `accounts`,
  `acts.permissions` and its own models only.
- **An «Исполнители» row is avatar · name · подразделение, sized by class.**
  `.task-detail-assignee-avatar` never shrinks, `.task-detail-assignee-name`
  takes what is left (`flex: 1 1 auto` **and** `min-width: 0` — without the
  second a flex item refuses to go below its content and pushes the row wide),
  and `.task-detail-assignee-role` gives its width up last, truncating with the
  full text on its `title`. That pill is `inline-block`, not `inline-flex`:
  `text-overflow` has no effect on a flex container. The expanded list is
  positioned against `.task-detail-assignee-toggle-row` — a full-width grid
  item of the card — not against the 28px `<details>`, which is what used to
  clamp it to a narrow strip with a sideways scrollbar; `left: 0; right: 0`
  with `overflow-x: hidden` and a capped `max-height` is the whole rule.
- **`requires_attachment` is a source-domain answer that `Task` snapshots.**
  `ProtocolAction.requires_attachment` and `ActCorrectiveAction.requires_attachment`
  (both `BooleanField(default=False)`) are the author's/ТО's choice — СМК has no
  such choice, its tasks always require a file (see above) — stored on the draft row so it survives a
  protocol returned for revision and a ТО analysis returned from ОТК, and
  editable right up until the real task exists. Unlike `split_for_assignees` it
  is stored exactly as answered — a required file means the same for one
  исполнитель as for five, so nothing normalizes it. When the task is created,
  `create_protocol_action_task()` and `create_act_action_task()` copy it once
  into `Task.requires_attachment` (`create_smk_action_task()` writes `True`);
  that copy is authoritative and is never read
  back through the relation, so editing the source row afterwards cannot change
  a live or completed task. Shared execution gives the one task the
  requirement, satisfied by any single attachment on it; split execution gives
  *every* generated task the same requirement, and each исполнитель satisfies
  it on their own task — a colleague's separate task never counts.
  `PROTOCOL_APPROVAL`, `ACT_WORKFLOW` and `ACT_REJECTION` are never given the
  flag. **The rule is enforced in `complete_task()` and nowhere else**: after
  the routing, permission and execution-comment checks and before the task
  becomes COMPLETED, a task with `requires_attachment` and zero
  `TaskAttachment` rows is refused with «Для выполнения этой задачи необходимо
  добавить вложение.» (logged as `missing_required_attachment`). The task page
  only announces the requirement beside «Вложения» — the file input is never
  HTML-required and the button is never hidden or disabled, because uploading
  and completing are deliberately separate requests. The approved, read-only
  «Анализ ТО» table and the printed act deliberately show nothing about it: it
  controls the generated task, not how the document reads.
- **`PROTOCOL_APPROVAL` is never completed through the normal task workflow.**
  `can_complete_task()` and `complete_task()` both refuse it: agreeing to a
  protocol is its own decision, and closing it with an execution comment would
  silently approve a document. Such tasks are closed only by the protocol
  approval workflow, through the dedicated services listed below.
- Schema changes to `Task` migrate the existing production table in place:
  add first, classify existing rows in a separate data migration, relax
  nullability, then add constraints. Never delete, recreate or renumber task
  rows.
- **One migration generates tasks, and only because the acts already in flight
  had no way to acquire them.** `tasks.0013` recomputes `Act.due_date` for
  **active** acts (`CREATED_OTK`, `KO_REVIEW`, `TO_ANALYSIS`, `OTK_REVIEW`)
  from their own `created_at` plus three working days, and creates the one
  `ACT_WORKFLOW` entry their current stage implies. Archived acts are history
  and are never rewritten; `CREATED_OTK` gets no task; an act that already has
  an active routing task, or a stage whose role has no eligible user, is
  skipped, so a second run changes nothing. It emits no notification and no
  realtime event — a migration is not a workflow transition — touches no
  corrective-action or protocol task, and reads only historical models through
  `apps.get_model`. This is the exception, not a licence: normal work still
  never generates tasks from existing rows in a migration.
- `Act.number` is a **business identifier, never the identity**. The user types
  a suffix of up to `ACT_NUMBER_SUFFIX_LENGTH` (5) arbitrary characters and
  `acts.models.format_act_number()` builds `АОК-{year}-{zero-padded suffix}` on
  the server from `timezone.localdate().year`. It has no uniqueness constraint:
  two acts may share a number, and `Act.pk` stays the only unique key for
  relations, URLs and rows. There is no automatic numbering and no counter
  table — do not reintroduce either. Editing keeps the existing number
  (including a legacy one) unless the user changes the field, and no migration
  rewrites historical numbers.
- `ActHistoryEvent` is the business audit trail, append-only from the normal UI.
  Comments are manual notes and never replace history. Do not add an `AuditLog`
  model — logs are diagnostics and may be rotated away.
- Notifications are created in the same transaction as their business event,
  deduplicated per recipient by a stable source key, and routed in one place:
  `notifications/services.py`. Never create a `Notification` from a view, a
  template, a model signal or JavaScript.
- **A notification's origin is `source_type`, never a nullable relation.** Six
  values exist — `ACT`, `PROTOCOL`, `TASK`, `BUG`, `DOCUMENT`, `REQUEST` — and exactly one relation
  shape is valid for each, enforced by `Notification.clean()` and by the
  `notification_source_relations_match_source_type` check constraint:

  | `source_type` | required | must be NULL |
  | --- | --- | --- |
  | `ACT` | `related_act` | `related_protocol`, `related_task`, `related_bug_report`, `related_document`, `related_board_request` |
  | `PROTOCOL` | `related_protocol` | `related_act`, `related_task`, `related_bug_report`, `related_document`, `related_board_request` |
  | `TASK` | `related_task` | `related_act`, `related_protocol`, `related_bug_report`, `related_document`, `related_board_request` |
  | `BUG` | `related_bug_report` | `related_act`, `related_protocol`, `related_task`, `related_document`, `related_board_request` |
  | `DOCUMENT` | `related_document` | `related_act`, `related_protocol`, `related_task`, `related_bug_report`, `related_board_request` |
  | `REQUEST` | `related_board_request` | `related_act`, `related_protocol`, `related_task`, `related_bug_report`, `related_document` |

  `related_act` keeps its name and its meaning; it is nullable *only* so the
  other shapes can exist. `create_notifications()` takes exactly one of
  `act=`/`protocol=`/`task=`/`bug_report=`/`document=`/`board_request=` and derives
  `source_type` from it, so the type and the stored relation can never
  disagree. `get_notification_url()` resolves by source type through named
  routes — `acts:detail`, `protocols:detail`, `tasks:detail`, `bugs:detail`,
  `documents:document_detail`, `boards:request_detail` — from the stored foreign key id passed
  positionally (every such route takes one integer, whatever it calls it),
  never a hard-coded path. A document task's notification is
  `DOCUMENT`-sourced, not `TASK`-sourced: the page to open is the document,
  where the answer is given (`notify_document_task()`, keyed on the task, one
  per task, `exclude_actor=False`). A board request's notification is
  `REQUEST`-sourced for the same reason: its author may not read the board,
  so the page to open is the request's own (`boards:request_detail`), never
  the board or the card's task; `0016` added `related_board_request` with
  nothing to classify, `0017` swapped the constraint for the one with the
  `REQUEST` branch. A new source type is one entry in each of
  `SOURCE_FIELDS`, `SOURCE_ROUTES`, `_resolve_source()`, `_event_text()` and
  `describe_notification_source()` — never a conditional spread through the
  model, the services and the templates.
  Schema changes migrate the existing production table in place: add fields,
  classify existing rows as `ACT` in a data migration, relax nullability, then
  add the constraint. Never recreate notifications or their `NotificationDelivery`
  rows — read state, `read_at`, deduplication keys and delivery state are live
  production data.
- **Protocol notifications are one per business fact.**
  `notify_protocol_approval_required()` (one per `ProtocolApproval`, keyed on
  its pk, so a new revision notifies again), `notify_protocol_returned()` and
  `notify_protocol_approved()` (the author, keyed on protocol + revision) are
  `PROTOCOL`-sourced; `notify_protocol_task_assigned()` is `TASK`-sourced and
  links to the task. Each is called inside the workflow transaction that
  already holds the `Protocol` lock, and only *after* the row it describes
  exists, so a rollback leaves no notification claiming a return, an archive or
  a task that never happened. A **`PROTOCOL_APPROVAL` task creates no
  assignment notification** — the approver already has the approval-required
  one, and `notify_protocol_task_assigned()` refuses any task that is not
  `PROTOCOL_ACTION`. `notify_protocol_approved()` uses `exclude_actor=False` on
  purpose: a protocol nobody had to approve is archived by its own author.
- **The email matrix is a fixed list of business facts, not "every
  notification".** `EMAIL_ELIGIBLE_EVENTS` in `notifications/services.py` is the
  single authority for which events also leave the application by mail:

  | source | email | in-app only |
  | --- | --- | --- |
  | act | `ACT_SENT_TO_KO`, `ACT_SENT_TO_TO`, `ACT_SENT_TO_OTK`, `ACT_RETURNED_TO_OTK`, `ACT_RETURNED_TO_KO`, `ACT_RETURNED_TO_TO`, `ACTION_ASSIGNED`, `ACT_APPROVED` | `COMMENT_ADDED` |
  | protocol | `PROTOCOL_APPROVAL_REQUIRED`, `PROTOCOL_RETURNED_FOR_REVISION`, `PROTOCOL_APPROVED` | — |
  | task | `PROTOCOL_TASK_ASSIGNED`, `ACT_REJECTION_ASSIGNED`, `ACT_PRINT_ASSIGNED`, `TASK_REOPENED`, `SMK_TASK_ASSIGNED`, `BOARD_TASK_ASSIGNED`, `BOARD_CARD_MENTION`, `BOARD_DUE_SOON`, `BOARD_OVERDUE`, `BOARD_UNBLOCKED`, `BOARD_COLUMN_ENTERED` | `BOARD_TASK_CANCELLED`, `BOARD_CARD_COMMENT`, `BOARD_CARD_COMPLETED`, `BOARD_SUBTASKS_DONE`, `BOARD_DUE_CHANGED` (a card withdrawn, a message in its «Обсуждение», a followed card done, «все подзадачи выполнены», «срок перенесён» — nothing new is asked of anybody) |
  | request | `BOARD_REQUEST_NEW`, `BOARD_REQUEST_ACCEPTED`, `BOARD_REQUEST_REJECTED`, `BOARD_REQUEST_DUPLICATE`, `BOARD_REQUEST_DONE` | — |
  | bug | `BUG_REPORTED` | — |
  | document | `DOCUMENT_ACK_REQUIRED`, `DOCUMENT_APPROVAL_REQUIRED`, `DOCUMENT_REVIEW_DUE`, `DOCUMENT_VERSION_RETURNED` | `DOCUMENT_UPDATED` (a subscriber's «новая версия» — information asked for, not a duty) |

  `COMMENT_ADDED` stays out on purpose: comments are frequent, carry no
  required action of their own and would turn the mailbox into noise.
  `BOARD_CARD_MENTION` is in for the opposite reason: «@Имя Фамилия» in a
  card's «Чат» is a colleague asking *this* person to look, often somebody
  not watching the board — a request, like an assignment. An ordinary
  message and `BOARD_CARD_COMPLETED` (a followed card done) stay in the bell.
  `BOARD_DUE_SOON` («Завтра срок карточки ZAP-12») and `BOARD_OVERDUE`
  («Карточка ZAP-12 просрочена») are in because they are the daily
  command's whole point: a срок is the commitment a card makes, and the
  people who own it are often away from the board — the mail is what
  reaches them before (and once after) the date; each is sent once per срок,
  so the mailbox carries at most two letters per deadline. `BOARD_DUE_CHANGED`
  stays in the bell: the move was made by a colleague, usually in agreement,
  and asks nothing of anybody. `BOARD_UNBLOCKED` («Карточку ZAP-12 можно
  начинать: СНБ-14 выполнена») is in because the people it reaches were held
  up by somebody else's work — often on another board they do not watch —
  and the letter is the signal to start; `BOARD_COLUMN_ENTERED` («Карточка
  ZAP-12 вошла в колонку …») because its reader asked for exactly this
  («🔔 Сообщать о новых карточках») and is often not on the board today.
  Both board messages open the card on «Чат»: `get_notification_url()` adds
  `?tab=chat` for them (`EVENT_URL_QUERIES`), and `tasks:detail?tab=chat`
  leads there.
  All five request events are mailed: `BOARD_REQUEST_NEW` is work arriving
  for the board's handlers, who used to get it by phone, and the other four
  are the only answer its author — usually not on the board at all — ever
  gets. Each names «Заявка №N» and the board, never the request's title (a
  card's notifications name its code, never its title — the same rule) and
  never a refusal's reason (on the request's page).
  `ACT_APPROVED` is informational — its required action is «дополнительных
  действий не требуется», and the link still opens the act.
- **One renderer serves every source.** `_send_email()` builds a
  single normalized context through `notifications.services` —
  `describe_notification_source()`, `get_required_action()`,
  `get_notification_url(absolute=True)`, `get_notification_open_label()` — and
  never dereferences `related_act`. One SMTP worker, one template pair
  (`notifications/email/notification.{txt,html}`), no per-domain copy. A task
  email names «Задача №<pk>» plus what it came from («Брак по акту …»,
  «Протокол …», «СМК №…»), its due date and whether an attachment is required;
  the stored source codes (`ACT_REJECTION`, `PROTOCOL_ACTION`, `SMK`) are never
  user-facing text.
- **Routing tasks never produce a second email.** `ACT_WORKFLOW` and
  `PROTOCOL_APPROVAL` rows create no notification at all — the act transition
  and `PROTOCOL_APPROVAL_REQUIRED` already tell the same person the same thing.
  A document task produces exactly one notification, the document one — never
  an additional «задача назначена».
- **«Сообщить об ошибке» is a topbar button, one service and no JavaScript.**
  The bug icon in `includes/header.html` is an ordinary `[data-confirm]`
  trigger of the shared confirmation modal with
  `data-confirm-comment="required"`, so the description arrives at
  `bugs:report` as `comment` in the modal's own CSRF-protected POST — there is
  no bug-specific script, dialog or endpoint-shaped form anywhere. `?next=` is
  the page the button was pressed on; `bugs.views._safe_next()` validates it
  with `url_has_allowed_host_and_scheme()` before redirecting back *and* before
  storing it as the report's `page_url`, because a button present on every page
  is exactly where an open redirect would hurt. The reporter is always
  `request.user`. `bugs.services.report_bug()` is the only writer: one
  `atomic()` block over the `BugReport` and the notifications, so neither is
  left without the other.
- **A bug report raises one real task, so it cannot be read once and forgotten.**
  `report_bug()` stores the `BugReport`, calls
  `tasks.services.create_bug_report_task()` and notifies — all in one
  `atomic()` block, so a report that reached nobody's queue is a state that
  never exists. The task is **shared, never split**: one bug is one piece of
  work, and whoever fixes it closes it for the rest — `create_bug_report_task()`
  takes no `individual_assignee`, and `unique_bug_report_task` makes a second
  task for the same report impossible. It is an ordinary work item from there
  on — «Мои задачи», an execution comment, `complete_task()` — and the only one
  with **no `department`**, because its assignees are chosen by a flag and may
  sit in any number of them. `describe_task_source()` names it «Сообщение об
  ошибке №N» and links to `bugs:detail`. **One notification, not two**: the
  task and the `BUG_REPORTED` notification are the same fact, so no
  task-assignment notification is created for it. Nobody marked responsible
  means no task at all — there is nobody to raise it on, and `_save_new_task()`
  refuses an assignee-less task anyway.
- **Who answers for bugs is `UserProfile.is_bug_responsible`, not a role.**
  An individual flag, ticked in `UserProfileAdmin` (a `list_editable` column
  plus two bulk actions) and read live by
  `bugs.permissions.get_bug_responsible_users()`, so a change in Admin takes
  effect on the next report with nothing to restart. Never key bug routing on
  `UserProfile.Role`, and never hard-code a recipient list: the people who
  handle bugs are chosen individually and may hold any role. Nobody marked is
  not an error — the report is still stored, and Admin is where that gap is
  noticed. Reading a report is its author, anybody responsible, and
  руководитель/администратор (`can_view_bug_report()`), because the
  notification links there and every recipient must be able to open it.
  Likewise a corrective action sends `ACTION_ASSIGNED` and *not* an additional
  generic "вам назначена задача". One meaningful email per assignment event.
  Email is driven by intentional `Notification` events, never by a generic
  "task created" signal.
- **`ACT_REJECTION` notifies ПДО once.** `ensure_act_rejection_task()` calls
  `notify_act_rejection_task_assigned()` only on the one invocation that really
  creates the task, so its two idempotency guards (the existence check and
  `unique_act_rejection_task`) also guarantee exactly one notification per
  assigned ПДО employee. It is `TASK`-sourced, keyed on `task:<pk>`, uses
  `exclude_actor=False` — a КО employee may work in ПДО and must still get
  their own work item — and is email-eligible.
- **`send_welcome_email <username|ALL>` is an administrative command, not a
  business event.** It mails initial onboarding credentials (login = password =
  username) through the same configured backend, creates no `Notification` and
  no `NotificationDelivery`, and refuses to run while
  `EMAIL_NOTIFICATIONS_ENABLED=false`. It sends only after
  `user.check_password(user.username)` confirms the initial password is still
  in force — a changed password is skipped, never guessed — and `ALL` sends one
  personalized message per active user, never a shared BCC. Failures are
  reported through `sanitize_error()`; passwords, bodies and SMTP credentials
  never reach stdout or the log.
- **SMTP stays provider-independent.** `EMAIL_BACKEND`, `EMAIL_HOST`,
  `EMAIL_PORT`, `EMAIL_USE_TLS`/`EMAIL_USE_SSL`, `EMAIL_HOST_USER`,
  `EMAIL_HOST_PASSWORD`, `DEFAULT_FROM_EMAIL`, `EMAIL_TIMEOUT` and the queue
  settings come from the environment alone. Never hard-code a provider's host
  or credentials in settings or code; production picks its relay through
  `.env`. `ecosystem/checks.py` validates the *structure* of that configuration
  when email is enabled and never opens an SMTP connection during startup or a
  readiness check — connectivity is an explicit operational smoke test.
- **`notification.created` carries identifiers only** — recipient, actor,
  `source_type`, the nullable act/protocol/task/bug report/document/board request ids and the event type — and
  never protocol text, a return comment, a task description, a name or an
  address.
- **The protocol lifecycle is `DRAFT → APPROVAL → REVISION → ARCHIVED`, and
  every transition lives in `protocols/services.py` under the protocol row
  lock.** Submission is author-only and opens a *new* revision with a full
  fresh round; an author never approves their own protocol
  (`collect_required_approvers()` subtracts them, as a participant and as a
  decision assignee alike); a return needs a reason, cancels the rest of the
  round and makes the document editable again; the last approval archives it
  in the same transaction. `ARCHIVED` is terminal — not editable, not
  deletable. Numbering stays per `ProtocolType`, smallest free number,
  released by deleting a draft and never by archiving.
- **A protocol decision is not asked for its department.**
  `ProtocolAction.department` is derived by `ProtocolDraftForm` from the
  department chosen next to the decision's *first assignee* — already validated
  against that employee's profile — and it is what becomes `Task.department`
  when the protocol archives. The column stays on the model; only the duplicate
  question was removed, because two selectors for one fact could disagree.
- **Protocol tasks are ordinary tasks with a protocol source.** Archiving
  creates `PROTOCOL_ACTION` tasks from the decisions, and
  `describe_task_source()` links each one back to the protocol. A
  `PROTOCOL_APPROVAL` task is a work-queue entry only: it carries no decision,
  is never a second assignment, redirects from the task page to the protocol,
  and is closed by the approval decision rather than by «Завершить». Act task
  behaviour is untouched.
- **A decision is executed shared or split, and `Task.protocol_action` is a
  foreign key because of it.** `ProtocolAction.split_for_assignees` is off by
  default and archiving then behaves as it always has: one task carrying every
  assignee, which any one of them completes for all. Turned on for a decision
  with two or more assignees, archiving creates one independent task per
  assignee instead — same wording, department, deadline, protocol,
  `protocol_action` and author, one `TaskAssignee` each, completed separately.
  `Task.individual_assignee` is the only thing that tells the two apart: NULL
  for the shared task, the person for a split one. Splitting a single assignee
  means nothing, so `_apply_actions()` stores the flag normalized off below two
  assignees — the single write point, which is why the editor's matching
  behaviour is presentation only.
- **How many tasks a decision may own is stated by constraints, not by the
  relation.** `unique_shared_protocol_action_task` (partial, on
  `individual_assignee IS NULL`) allows at most one shared task per decision —
  what the dropped one-to-one used to guarantee — and
  `unique_individual_protocol_action_task` at most one per `(decision,
  individual assignee)`. A repeated or concurrent finalization therefore cannot
  duplicate a task, whatever a service check does. The two rules SQL cannot
  express stay in `Task.clean()` and `create_protocol_action_task()`: the
  individual must really be an assignee of that decision, and a split task's
  assignee list must be exactly that one person.
- **The split flag changes execution and nothing else.** Required approvers are
  still `participants requiring approval ∪ every ProtocolAction assignee −
  author`, so five assignees mean five signatures either way and no extra
  `ProtocolApproval` row exists because execution was split. The decision stays
  one `ProtocolAction`, one card on the protocol page and one row in the
  printable form and the PDF, however many tasks it produced; only the sections
  that deliberately list *real generated tasks* show them separately.
- **The protocol page is the act's object page, and its document an
  accordion of `<details>` sections.** `.act-page`: the heading card
  (`.act-head` — identity, status dot, date, author, revision, «Печать»,
  «PDF», «На основе», «Удалить», and under a hairline the three steps of
  `describe_protocol_workflow()` as the act's horizontal `.act-route`), the
  work on the left, and a right-hand column one window high — the current
  approval round as a card (`approval_panel.html`, «Согласовано: N из M», the
  two decisions, one line per согласующий) and «Обсуждение» (the act's
  `.act-chat`; the form posts its `tab` and `protocols:add_comment` comes
  back to it), beside every tab; the third tab is «Вложения», the files only.
  The sections are Участники, Повестка, Слушали and Задачи, each with a
  count in its header, and inside them lines on hairlines (`.protocol-line`),
  never a box in a box: a person is name · подразделение · flags, a question
  and a decision are numbered by CSS, a speech is the speaker beside the
  text, the editor's rows are «подразделение | сотрудник | ☐ | ×», and a
  decision is laid out as a corrective action of «Анализ ТО» — the СМК form
  uses the same rows. Native `<details>` on purpose: collapsing needs no
  JavaScript, survives a live fragment replacement and stays keyboard
  accessible. Sections open by default, because a `required` field the browser
  cannot focus blocks submission silently; `protocol_editor.js` re-opens a
  section on its field's `invalid` event as the safety net, keeps the count
  badges in step, and suppresses the summary toggle when the header's add
  button is clicked. The editor keeps every existing hook — `[data-block]`,
  `[data-row-list]`, `[data-row-template]`, the `*-TOTAL_FORMS` names — so the
  restructuring changed markup only, never the form contract or a rule.
- **The editor never clears a selection the author did not clear.** The
  department selector next to a person filters the employee list, but
  `syncPair()` — the shared `static/js/employee_picker.js`, loaded once in
  `base.html` and used by the protocol editor, the СМК form and the board
  forms alike (each page keeps only its own rule of whom a pair hides,
  `excludeUsers`) — leaves an already stored employee
  visible, enabled and selected however badly it matches — an employee moved
  to another department after the draft was saved, or a department since
  deactivated and therefore absent from the directory
  (`accounts.directory.get_employee_directory()`, the one builder of the
  «подразделения + сотрудники» options every such form renders through
  `templates/includes/department_options.html`/`employee_options.html`). The row
  raises `[data-pair-warning]` instead, and changing or removing the person is
  the author's own explicit action. This covers both `[data-employee-pair]`
  blocks — участники and the исполнители of a protocol decision — because a
  redraw that empties a row is a save that silently deletes that participant.
- **The official document has one description.**
  `selectors.build_protocol_document()` returns plain data — header,
  participants, agenda, «Слушали», decisions, generated tasks, the approval
  block with dates and the final state, history — and both targets render it:
  `templates/protocols/print.html` (act print styling) and `protocols/pdf.py`
  (ReportLab). Neither restates a business rule, and the page and the file
  cannot drift apart. Both lay it out as the plant's paper protocol —
  «Протокол», date and «№ N / тип» on one line, Присутствовали, Повестка,
  Слушали, Решили, signature lines and «Подготовил» — flowing serif text on
  white, no cards, badges, borders or workflow controls. The approval block
  prints «Согласовано: ДД.ММ.ГГГГ» beside a participant whose
  `ProtocolApproval` is `APPROVED`, and a blank signature line for everyone
  else — in **both** targets, the printable page and the PDF, from the same
  `is_approved` / `decided_at` fields, because an already-signed document must
  not ask for that signature again.
  `pdf.approval_mark()` is the single wording of that marker and
  reads the stored `decided_at` — never a recomputed date — and a pending,
  returned or cancelled row gets no marker although it carries a date of its
  own. No new field: `selectors.build_protocol_document()` simply publishes
  `status`/`is_approved` alongside `decided_at`. The red line of «Повестка»,
  «Слушали» and «Решили» is `pdf.BODY_FIRST_LINE_INDENT` (30 pt) and its CSS
  counterpart in `print.css` (40 px); numbered items move `leftIndent` and
  `bulletIndent` together, so «1.» stays with its text.
  ReportLab is deliberately pure Python — the application is deployed on
  Windows too — and Cyrillic needs a real TTF, resolved from
  `PROTOCOL_PDF_FONT_PATH` or the usual Times/Liberation/DejaVu locations,
  serif preferred. A missing renderer or font is a 503 with a readable message
  and a production `manage.py check` error (`ecosystem.E028`), never a broken
  file.
- **Protocol realtime reuses the act architecture, not a second one.** Five
  event types (`protocol.created`, `protocol.updated`, `protocol.deleted`,
  `protocol.status_changed`, `protocol.approval_changed`) are emitted from
  `protocols/services.py` inside the workflow transaction; recipients come from
  `realtime.recipients.protocol_targets()`, which follows `can_view_protocol`
  («любой аутентифицированный») rather than inventing a rule. **An event
  describes committed observable state:** a submission that requires nobody and
  archives itself in the same transaction is one `DRAFT → ARCHIVED` event, never
  a pair naming an `APPROVAL` no reader could see, and a save that stored
  nothing new emits nothing. `/realtime/sync/` carries a `protocols` revision
  built from three aggregates — protocol totals, the status mix and the approval
  rows — because approving one position leaves the protocol row untouched. The
  approval and decision tasks the workflow creates keep emitting their own
  `task.*` events from `tasks/services.py`; that behaviour is unchanged.
- **A protocol's collaboration is its own two tables, not the act's.**
  `ProtocolComment` and `ProtocolAttachment` are real foreign keys to
  `Protocol` — no `GenericForeignKey`, no shared table with `ActComment` /
  `ActAttachment` — and files live under `protocols/attachments/<protocol_id>/
  <uuid>.<ext>`, a UUID path that never contains the name the browser sent.
  Every file is served by `protocols:download_attachment`, which re-loads the
  row scoped to the protocol in the URL and asks `can_view_protocol` again; a
  denial and a missing file are the same 404. `protocols/services.py` owns both
  mutations, in protocol → attachment lock order, and writes the file before
  the row so a failed insert leaves no orphan.
- **Contributing stops at the archive; reading never does.**
  `can_contribute_to_protocol()` is «any authenticated user, unless the
  protocol is `ARCHIVED`» — deliberately wider than `can_edit_protocol()`,
  because commenting is not editing, and deliberately *not* the act's
  department-and-step rule, which the protocol workflow has no counterpart for.
  An archived protocol accepts no comment and no upload and allows no deletion,
  administrator included, but keeps handing out the files it already has.
  Deleting an attachment is the uploader's or an administrator's.
- **A return for revision writes the reason three times, on purpose.**
  `ProtocolApproval.return_comment` is the decision, `ProtocolHistoryEvent` is
  the workflow record, and a `ProtocolComment` created in the same transaction
  is the message the author has to answer. That comment records no
  `COMMENT_ADDED` history event — `RETURNED_FOR_REVISION` already *is* that
  event — and produces no notification, because the approver's return
  notification already exists. A rolled-back return leaves no comment.
  Protocol comments never notify at all: the protocol notification set is the
  approval one.
- **«Связанные мероприятия» is real work only.**
  `get_related_protocol_tasks()` returns `source_type=PROTOCOL_ACTION` through
  `get_readable_tasks_queryset()`, so task access stays centralized;
  `PROTOCOL_APPROVAL` rows are filtered out because a signing-round queue entry
  is not a related activity. A decision split for its assignees appears as the
  several independent tasks it became, one row and one id each — this is the
  one place that deliberately shows generated tasks rather than the decision,
  and the protocol page, the printable form and the PDF still render it as the
  single `ProtocolAction` it is.
- **Калькулятор рубки пластин calculates in the browser and stores inputs
  only.** The seventeen length bands and the `0.95 s` hole coefficient live only
  in `plate_cutting/constants.py`; the view renders them into the `<select>` of
  `templates/plate_cutting/page.html`, and `static/js/plate_cutting.js` reads a
  coefficient off the selected option instead of carrying a copy. One package is
  `range_seconds × plates + 0.95 × holes`, converted to hours (`/ 3600`) only
  afterwards and rounded to two decimals for display alone; `calculatePackage()`
  is the single implementation, and the visible result, the breakdown popup and
  «Итого» all render from what it returns. There is no journal and no Redis
  channel here.
- **A saved package set is inputs and order, never a result.**
  `PlateCuttingPreset` (name, unique normalized `search_name`, `set_quantity`,
  author, timestamps) owns
  an ordered `PlateCuttingPresetPackage` list (`range_value`, `plate_count`,
  `hole_count`, `display_order`); `range_value` is the `<select>` identifier of a
  band from `constants.PLATE_LENGTH_RANGES`, validated against those constants,
  so there is no second cutting-time table. Seconds, hours, totals and the
  expanded formula text are never persisted — a loaded set is rebuilt from the
  page's own package `<template>` and recalculated by the current formula, which
  is what keeps old sets valid when a constant changes. `plate_cutting/services.py`
  is the only write layer. Logical names are trimmed and case-insensitive through
  the unique `search_name`: an ordinary save conflicts without writing,
  overwrite replaces packages and quantity on the locked row, and save-as-new
  creates the first free `_01`, `_02`, … suffix under the database constraint.
  All writes and deletion are transactional.
- **Preset management has one permission rule.**
  `plate_cutting.permissions.can_manage_plate_cutting_presets()` allows active
  PDO/Admin profiles and genuine Django superusers. Everyone authenticated may
  search/load; only managers may create, overwrite, copy or delete, and both the
  JSON endpoints and UI use that helper.
- **Confirmation and set quantity are calculator state.** A new package is
  editable and must be confirmed locally before saving; a loaded package starts
  confirmed, and editing it requires the pencil action. `set_quantity` is
  enabled only while every package is confirmed and is persisted with the
  preset. Package inputs always describe one set: `single_set_total` is the sum
  of base package times, while every displayed package time and the grand total
  are multiplied by `set_quantity` only when all packages are confirmed.
- **Loading a set is confirmed before it overwrites anything.** `applyPreset()`
  replaces every package unconditionally, so the load handler asks
  `confirmReplace()` first: an untouched calculator (one package, no plates,
  the default zero holes) loads in one click, and anything else opens the
  page's own `[data-replace-modal]` `<dialog>` — «Отмена» puts the picker back
  with its list and query intact, never a browser `confirm()`.
- **`plate_count` and `hole_count` are bounded on all three sides.**
  `models.MAX_PLATE_COUNT` / `MAX_HOLE_COUNT` (1 000 000 each) are the single
  source of the limit: `services._integer()` enforces it, the view hands it to
  the `max=` attribute of both `<input type="number">`, and two
  `CheckConstraint`s keep it at the database level beside the existing
  `plate_cutting_preset_package_plates_positive`. Both fields stay
  `PositiveIntegerField`, i.e. PostgreSQL `integer`: an unbounded value does not
  fail validation there, it aborts the whole `INSERT` — and SQLite stores it
  silently, so the defect would only ever appear in production. `_integer()`
  converts with `int()` inside `try/except` rather than pre-checking
  `str.isdigit()`, which accepts strings `int()` refuses (`'--5'`, `'²'`); every
  malformed value is a 400 with the modal's message, never a 500.

- **The calculator was integrated from `StanisRyz/calculate` at commit
  `d32eae0e5d7b66bdd41214cc7ba9601534c4f254`** and this repository is now the
  source of truth for it. `static/js/calculator/rules.js` and
  `calculation.js` are the ported formulas: coefficients, caps, the 0,25
  rounding step, the calibration branch and the hoop-geometry rules must not
  be changed as a side effect of any other work. A deliberate formula change
  bumps `CALCULATION_VERSION` in `calculator/models.py`, which is stamped on
  every new entry so historical rows stay distinguishable.
- Calculator entries live in the ordinary `default` database — no second
  database, no separate connection, no JSON file, no File System Access API.
  «Проработка» is one shared journal for every authenticated user;
  `created_by`/`updated_by` are auditing only and grant nothing.
- **`UserProfile.Role.PDO` («ПДО») is a first-class role**, selectable in Admin
  beside ОТК, КО, ТО, Руководитель and Администратор, and it owns «Проработка»
  together with Администратор.
  `calculator/permissions.py::can_manage_workup()` is the **single** authority
  on journal mutation — **`PDO` OR `ADMIN` on an active profile, OR a genuine
  `is_superuser` fallback**, the same administrative fallback
  `acts.permissions.is_act_admin()` already applies — and every mutation path
  reuses it: the JSON endpoints (`entry_create`, `entry_manual_create`,
  production confirm/unlock, `entry_delete`, all through
  `@workup_manager_required` → JSON 403) and
  `WindingEntryAdmin.has_change_permission` / `has_delete_permission`,
  which also require the corresponding Django Admin permission. Create and
  recalculate entries in the calculator. Admin offers a link to it, permits
  editing production fields and supports single and bulk deletion.
  `WindingEntryAdmin.has_add_permission` always returns false. ОТК, КО, ТО, MAS and
  Руководитель stay read-only, and no view, template or script restates the
  rule. It never keys on `department.code`, a username or `is_staff`. The
  department «Планово-диспетчерская служба» (`PDO`, seeded idempotently by
  `accounts.0003`) is organisational only and grants nothing; it is also listed
  in `MIGRATION_SEEDED_ROWS` so a fresh transfer target is still «empty».
- **`UserProfile.Role.MAS` (`mas`, «Мастер производства») is a first-class
  ordinary operational role.** Its active organisational department
  «Мастера производства» (`MAS`) is seeded idempotently by `accounts.0005`, but
  department and role remain separate concepts and no permission checks the
  department code. MAS reads all authenticated-user Act and task registries but
  has no Act working scope, creation, mutation, workflow, manager or administrator
  authority; creates and manages own protocols through the ordinary author and
  assigned-approver rules; completes assigned ordinary tasks but never a
  `PROTOCOL_APPROVAL` task through `complete_task()`; calculates winding and
  reads/searches/exports «Проработка» without mutating it; and has ordinary
  authenticated-user Plate Cutting preset Save/Search/Load. MAS has no Django
  Admin privilege.
- **A `Department` is organisational reference data and never a right.** The
  only place any code reads one is `tasks.services`' ПДО lookup
  (`userprofile__department__code == 'PDO'`, for the brak notice); everything
  else asks the role. New units are therefore a plain idempotent
  `get_or_create` data migration and nothing more — `accounts.0008` adds ОПР
  (`OPR`), ОЗК (`OZK`), Лаборатория (`LAB`), Склад (`SKL`) and ФЭО (`FEO`)
  that way, reversing to a noop because a unit may already carry profiles.
  Every seeded code must also be listed in `MIGRATION_SEEDED_ROWS`, or a fresh
  transfer target stops counting as «empty». Membership is an Admin decision;
  there are no department pages.
- **`UserProfile.Role.SMK` (`smk`, «СМК») is a first-class role, read through
  `acts.permissions.is_smk()` like every other.** It grants exactly two things:
  creating an СМК record and the tasks it produces, correcting a live one
  (`smk.permissions.can_create_smk_task()`/`can_edit_smk_source()`, which also admit руководитель and
  администратор), and archiving one
  (`smk.permissions.can_archive_smk_source()`, the same three roles), plus
  returning a completed `SMK` task to work (`tasks.permissions.can_reopen_task()`,
  СМК alone beside the administrator). It changes no act, protocol, calculator or admin right, and
  no check keys on the department. The department «Отдел СМК» (`SMK`, seeded
  idempotently by `accounts.0007` and listed in `MIGRATION_SEEDED_ROWS`) is
  organisational only. Руководитель and администратор are shown a task-type
  step at `tasks:create`; an СМК user, having one kind, is redirected straight
  to the form.
- **A role can be lent for a period, and only ever added.**
  `accounts.RoleSubstitution` («Замещения», Django Admin only) gives a user a
  second role from `date_from` to `date_to` inclusive — a technologist covering
  a designer's vacation is ТО *and* КО until the end date, then just ТО again,
  with nothing to undo. `accounts/roles.py` is the one answer to «which roles
  does this user hold today»: `get_user_roles()`/`has_role()`/`has_any_role()`
  in Python and `role_holders_q()` as a filter, used by every `is_*()` helper in
  `acts.permissions`, by `calculator`/`plate_cutting`/`documents` permissions
  and by the role-routed querysets (`tasks.services.active_users_for_role()`,
  the notification routing). Never compare `profile.role` in a permission
  again — `get_user_role()` is the profile's own role for display only. A user
  may hold several roles, so a rule written as `if is_otk … if is_ko …` must
  OR them (see `can_contribute_to_act()`, `get_visible_acts_queryset()`),
  never return on the first match. «Администратор» is never lent
  (`role_substitution_never_admin`), the person replaced loses nothing, an
  inactive account or profile holds no role at all, and personal tasks never
  move — only the open `ACT_WORKFLOW` entries of the lent role's stage gain the
  substitute when a substitution in force today is saved
  (`tasks.services.add_substitute_to_open_act_workflow_tasks()`). The act
  history stores the grounds with the event (`ActHistoryEvent.substitution_note`,
  «замещает Иванова И. И.»), and the profile menu shows «ТО, замещает КО до
  10.10» through `people.role_summary`.
- **`OPR`, `OZK`, `LAB`, `SKL`, `FEO` are roles that grant nothing.** «Отдел
  продаж», «Отдел закупок», «Лаборатория», «Склад» and «ФЭО» exist so an
  employee can be labelled with the department they work in; not one
  permission module has a branch for them. An employee holding one reads what
  any authenticated user reads — «Все акты», «Архив», протоколы, СМК, задачи —
  and completes the tasks assigned to them, which `can_complete_task()` already
  allows on the strength of `TaskAssignee` and never on a role. Adding a right
  to one of them means adding it to an existing rule in the module that owns
  it (a `frozenset` such as `DOCUMENT_MANAGER_ROLES`, a `MANAGING_ROLES`, an
  `is_*()` helper) — never a new permission model, a new access layer or a
  role check written outside `*/permissions.py`. The one right any of them
  holds so far is `OPR` creating a board, by being listed in
  `boards.permissions.BOARD_CREATOR_ROLES` — and it does not apply yet, because
  creating needs full board access, today the administrator's alone
  (`BOARD_ACCESS_ROLES`); as a board member any of them works on that board. The same-named `Department`
  rows (`accounts.0008`) are separate organisational metadata; no check keys on
  a department code except the ПДО lookup in `tasks/services.py`.
- **Reading the journal stays open to every authenticated user**: the calculator
  page, calculations, the entry list, the `d/D-b` search, reload and the
  `.xlsx` export. The template's `can_manage_workup` flag is presentation
  metadata deciding which controls exist — the manual-add row, the production
  inputs, `✓`, `✎`, the trash — and never a permission; the JS must not restate
  the rule. A read-only user's calculation renders its result normally and
  **never** posts to the create endpoint, so it persists nothing and reports
  no error.
- `ВН, с/мм` in the journal and in the export is the stored
  `WindingEntry.standard_coefficient`, displayed; there is no new field and no
  recalculation. Deletion is a hard delete of one primary key
  (`POST /calculator/entries/<pk>/delete/`) with no archive, trash or history,
  confirmed by the calculator's own `<dialog>` — it reuses `.app-modal` and the
  `.link-button` modifiers but not the global modal, which navigates on submit
  instead of awaiting a `fetch()`. The row leaves the table only after the
  server confirms.
- **A journal row's identity is its Django primary key; a *calculation case's*
  identity is `calculation_signature`.** They are not the same thing and no
  UUID is wanted. The signature is `d | D | b | δ | normalized calibration`,
  built only by `calculator.models.build_calculation_signature()` from
  validated numbers — never from the visible `d/D-b` name, never from anything
  the browser sends as a key. Calibration off, missing and `0` are one
  non-calibrated state. `case_key` is now just the normalized name, is not
  unique, and exists for search and legacy data.
- `source` decides whether the signature binds. `CALCULATOR` rows are unique
  per signature through a **partial** unique constraint
  (`calculator_unique_calculator_case`), so concurrent identical calculations
  converge on one row and an existing case is a normal answer, not an error;
  `MANUAL` rows are exempt on purpose and may repeat without limit. Never
  promote that constraint to an unconditional one. `create_entry()` and
  `create_manual_entry()` in `calculator/services.py` are the two doors, and
  manual rows reuse the same ported calculation engine — there is no second
  formula for the journal.
- The «1С» field accepts a number or a small arithmetic expression and is
  parsed by the hand-written evaluator in `calculator/expressions.py` (mirrored
  for preview in `static/js/calculator/oneC.js`). `eval()`, `exec()` and
  `new Function()` are never acceptable here. **The invariant is that
  `one_c_expression` is arithmetic in seconds and `one_c_hours` is the
  server-derived `seconds / 3600`**; the column, the cell after ✓ and the
  export are all hours. The expression is kept so ✎ can hand it back for
  editing, and the stored number is always the server's, never the preview's.
  `employee_name` is typed text, unrelated to `User`; `created_by`/`updated_by`
  stay auditing only.
- `actual_unit_time_hours` is server-derived as
  `actual_batch_time_hours / batch_quantity` in `calculator/services.py`.
  A browser-supplied value is ignored. The `.xlsx` export is built by
  `calculator/export.py` from **every** database row, confirmed or not, never
  from the tab's local state: confirmation is a production state, not an
  export gate. A missing value is written as an empty cell — never `None`,
  `null`, a stand-in `0` or an empty `<v>`.
- **A kind of protocol is a `ProtocolType` row, never code.** Two are seeded —
  «Качество» (`QUALITY`, `protocols.0002`) and «Web-система» (`WEB_SYSTEM`,
  `protocols.0007`) — and a further kind is one more idempotent
  `update_or_create` data migration keyed on `code`, reversible only while no
  protocol uses it. Nothing branches on the kind: `protocol_create` renders one
  card per active row in `display_order`, numbering, approval, rendering and
  printing are identical, and every page reads `protocol.protocol_type.name`.
  The `*_PROTOCOL_TYPE_CODE` constants in `protocols/models.py` are stable
  identifiers for tests and fixtures, not switches — do not add a branch on one.
- **«На основе» is `create_protocol()` plus two copies, nothing more.**
  `protocols.services.create_protocol_based_on()` creates a draft of the same
  (still active) type for the requesting user and copies the participants —
  each with a *fresh* snapshot and their «требует согласования», usable
  accounts only — and the повестка. «Слушали», decisions, approvals, comments
  and files describe what happened at the old meeting and are never copied.
  POST-only (`protocols:create_based_on`), confirmed through the shared modal;
  the `CREATED` event names the source.
- **Protocol numbers are per type and reusable.** Each `ProtocolType` owns its
  own series, so «Качество №1» and «Web-система №1» coexist. Deleting a
  draft frees its number, and the next protocol of that type takes the
  **smallest free positive number**, never `max + 1`: with `1, 2, 4, 5` taken
  the answer is `3`. Allocation happens only in
  `protocols.services.create_protocol()`, inside one transaction that row-locks
  the `ProtocolType` first; `unique_protocol_number_per_type` is the final
  guarantee, not the allocator. Never allocate from a signal, a form or a
  `save()` override.
- Every protocol mutation goes through `protocols/services.py`.
  `create_protocol()` is atomic by contract: the number, the `Protocol`, the
  author's `ProtocolParticipant` and the `CREATED` history event exist together
  or not at all. Participant snapshots (`display_name`, `position`,
  `department_name`) are frozen when the participant is added and never follow
  the profile afterwards; `Protocol.author` is the only authority on authorship
  — do not add an `is_author` flag. A `ProtocolSpeech` speaker is a
  `ProtocolParticipant` of the same protocol, checked in the model and in the
  service. Draft deletion is author-only and `DRAFT`-only.
- **The whole draft is one save.** `/quality/protocols/` holds the registry
  («В работе» = `DRAFT`/`APPROVAL`/`REVISION`, «Архив» = `ARCHIVED`), the type
  selection page (built from active `ProtocolType` rows — never a hard-coded
  kind) and one editor page. «Сохранить черновик» posts participants, повестка,
  «Слушали» and the task drafts together: `ProtocolDraftForm` parses and
  validates them, then `save_protocol_draft()` re-reads and row-locks the
  `Protocol`, re-checks status and permission *after* the lock, and writes every
  block in one `transaction.atomic()`. There is no autosave and no per-block
  endpoint; a refusal anywhere persists nothing from that submission. One
  successful save that actually changes stored content adds exactly one `EDITED`
  event — never one per field. «Changes stored content» is decided by
  `_document_snapshot()`, which covers every persisted column of a decision,
  `split_for_assignees` and `requires_attachment` included: a submission that
  moves nothing but an execution flag is still an edit and takes the ordinary
  `updated_at` / `EDITED` / realtime path.
- **A participant who stays keeps their snapshot.** The save reconciles
  participant rows by user: an existing row is updated in place (and re-freezes
  `department_name` only when its department really changed), a removed row is
  deleted, and only a new or re-added user gets a fresh snapshot. Rebuilding
  every row on every save would silently refresh names the archive must keep.
  Speeches are rewritten before the participants they `PROTECT`, and a speech
  whose speaker is no longer among the submitted participants is a form error,
  not an `IntegrityError`.
- Editing rights live in `protocols/permissions.py`: reading is open to every
  authenticated user, and `can_edit_protocol()` answers author-or-Admin for the
  statuses in `EDITABLE_STATUSES` — `DRAFT` and `REVISION`, so a protocol
  returned for revision is edited by exactly the same people as a draft, while
  `APPROVAL` and `ARCHIVED` are read-only. Deletion stays stricter: only the
  author, only a `DRAFT`, confirmed through the application modal.
- **`ProtocolAction` is not `tasks.Task`.** It is the decision as recorded
  inside the protocol — text, department, due date, assignees. The editor's
  «Задачи» block writes `ProtocolAction`/`ProtocolActionAssignee` only; its
  assignees need not be participants, and a protocol may contain none. `Task`
  can now point at a `Protocol` and at a `ProtocolAction` (see the task source
  types above); the real `PROTOCOL_ACTION` task is created only when the
  protocol is archived, by the finalization rule below.
- **The protocol approval state machine.** `DRAFT`/`REVISION` →
  (`send_protocol_for_approval`) → `APPROVAL` → (`approve_protocol`, last one)
  → `ARCHIVED`, or `APPROVAL` → (`return_protocol_for_revision`) → `REVISION`.
  `ARCHIVED` is terminal. Submission is **author-only** — an Admin may edit an
  allowed state but never sends someone else's document — while approving and
  returning belong to whoever holds a `PENDING` approval on the *current*
  revision.
- **Required approvers = participants with `requires_approval` ∪ every
  `ProtocolAction` assignee − the author.** One formula, one function:
  `protocols.services.collect_required_approvers()`. Users are deduplicated
  across all reasons and all actions, and `ProtocolApproval` keeps
  `required_as_participant` / `required_as_action_assignee` so a historical
  revision still says *why* someone had to sign. The author never gets an
  approval row even when assigned to a protocol task — excluded from approving,
  never from doing. `validate_protocol_for_approval()` re-reads the persisted
  protocol first (author participant, an agenda item, a speech, speakers who
  belong to it, complete actions with a usable assignee, approvers who are
  still active and have a resolvable department) and refuses with a
  `ProtocolWorkflowError` rather than writing anything partial.
- **A revision is a whole new round.** Every submission increments
  `Protocol.revision` (first submission: `0 → 1`) and creates entirely new
  `ProtocolApproval` rows and approval tasks from the *current* content.
  Approvals and tasks from earlier revisions are never deleted, never reused
  and never count towards the new round: someone who approved revision 1 signs
  revision 2 again. History is `SENT_FOR_APPROVAL` on the first submission and
  `RESENT_FOR_APPROVAL` afterwards; every workflow event carries the revision
  it belongs to, and the return comment is preserved in
  `RETURNED_FOR_REVISION`. Do not add field-by-field audit events.
- **Approval deadlines are `+2` working days**, Saturday and Sunday being the
  only non-working days — Thursday → Monday, Friday/Saturday/Sunday → Tuesday.
  It lives once, in `ecosystem.workdays.add_working_days()`; there is
  deliberately no holiday calendar, and no caller re-derives `weekday()`
  arithmetic.
- **Lock order is `Protocol.select_for_update()` first**, then approvals, then
  tasks — in every transition, without exception. Each service re-reads the
  authoritative status, actor and content *after* the lock, so stale tabs,
  double clicks and two approvers pressing at once serialize instead of racing:
  only one request can ever observe that it closed the last pending approval.
- **Approval-task lifecycle is driven only by the protocol workflow.** Tasks
  are written through `tasks.services.create_protocol_approval_task()`,
  `create_protocol_action_task()`, `complete_protocol_approval_task()` and
  `cancel_protocol_approval_task()` — never from a view, a model or a signal,
  and never directly from `protocols/services.py`. An approver's task is closed
  as `COMPLETED` with them as `completed_by` and no execution comment; the
  cancelled ones of a returned round are closed with `completed_by` left NULL,
  because nobody is going to pretend those people approved. `complete_task()`
  is unchanged and still refuses `PROTOCOL_APPROVAL`.
- **Finalization is atomic and lock-bound.** `_finalize_protocol()` is internal:
  it takes no lock of its own and may only be called while the caller already
  holds the `Protocol` lock inside the workflow transaction. It confirms no
  current-revision approval is still pending, archives the protocol, records
  `ARCHIVED`, creates exactly one `PROTOCOL_ACTION` task per `ProtocolAction`
  (text, department, due date and assignees copied from the action,
  `created_by` = the protocol author, status `IN_PROGRESS`) and records
  `TASKS_CREATED` when it created any. The *author* is also the actor of the
  `PROTOCOL_TASK_ASSIGNED` notification, deliberately not `actor`: `actor` here
  is whoever happened to approve last, and naming them would tell the
  исполнитель the work came from a colleague who merely signed the document.
  The notification's «Инициатор» is the only place a person reads who put a
  task on them, so it must say the same thing `created_by` does.
  `notify_protocol_approved()` in the same function keeps `actor` — *that*
  fact really is the last approver's. Any failure rolls the whole transition
  back — the protocol does not stay archived, the final approval is not
  half-committed, and no partial set of tasks survives. The `protocol_action`
  one-to-one is the database-level guarantee against a duplicate task; the
  service turns it into a controlled refusal rather than relying on the
  `IntegrityError`. A protocol nobody must approve is finalized by the
  submission itself, in that same transaction, so it never parks in `APPROVAL`.
- **The workflow endpoints are thin and POST-only.** Three routes exist —
  `protocols:send_for_approval`, `protocols:approve`, `protocols:return_for_revision`
  — one per transition, each a wrapper around `send_protocol_for_approval()`,
  `approve_protocol()` and `return_protocol_for_revision()`. A GET on any of
  them redirects to the protocol and mutates nothing; a `ProtocolWorkflowError`
  is rendered back on the protocol page. `protocols/permissions.py` only decides
  what is *rendered* — `can_send_protocol_for_approval()` for the author's
  «Отправить на согласование», `can_decide_protocol_approval()` for the two
  approver buttons — and the services stay authoritative under the row lock.
  Never restate a state-machine rule in a view, a template or JavaScript.
- **Submission posts the editor form itself.** «Отправить на согласование» posts
  the *same* fields as «Сохранить черновик» to the submission endpoint, and the
  view runs `ProtocolDraftForm` → `save_protocol_draft()` → `send_protocol_for_approval()`
  in that order, so what goes for approval is exactly what was on screen. An
  invalid form submits nothing; a draft that saves but is refused by
  `validate_protocol_for_approval()` leaves the protocol editable with the error
  shown. Do not merge the two calls, and do not add an autosave.
- **The approval UI reads through the selectors.** `get_approval_progress()`,
  `get_current_approval_rows()` and `get_approval_revision_groups()` are what the
  panel and the by-revision history render; templates never rebuild an approval
  query. Everything shown comes from `ProtocolApproval` snapshots and the stored
  `required_as_*` flags, never from the profile as it stands today, and a
  previous revision stays visible without being presented as the live round.
  The editor's «согласует как исполнитель задачи» hint is derived in
  `protocol_editor.js` for presentation only: it never writes `requires_approval`,
  which stays the author's own manual value, and `collect_required_approvers()`
  remains the only authority on who must sign.
- **An approval task always opens the protocol.** `PROTOCOL_APPROVAL` is a
  work-queue entry, so `tasks:detail` redirects it to `protocols:detail` and the
  ordinary completion UI is never rendered for it — matching `can_complete_task()`
  and `complete_task()`, which already refuse it. `PROTOCOL_ACTION` stays a
  normal task with the normal detail and completion flow, minus the act-only
  sections. Act-only blocks branch on `source_type`, never on a relation being
  non-NULL.
- **Task source presentation lives in `tasks/presentation.py`.** `describe_task_source()`
  builds the label and the `reverse()`d link («Качество №7» → the protocol, an
  act number → the act), and `describe_task_state()` answers with the
  `ProtocolApproval` decision for an approval queue entry — a task closed because
  someone else returned the protocol is `COMPLETED` as a queue row and must never
  be shown as approved. `build_task_list_state()` returns those as `rows`, so the
  full page and the live fragment stay identical. The registry's «Тип задачи»
  filter is `source_type`; the task's own workflow status is a separate column,
  and the two are never conflated again. Never hard-code a public URL in a
  template.

### Утилизация МП (`disposal`)

- **What waits is derived, never stored.** `selectors.pending_defects()` is
  every `ActDefect` with `workshop == MP_SHOP` and `ko_decision ==
  PROHIBIT_USE` — the two facts `ACT_REJECTION` reads — decided in the act's
  current КО round (`ko_round` equal to the act's), on an act not in
  `CREATED_OTK`, `KO_REVIEW` or `CANCELLED` (`NOT_DECIDED_STATUSES`: an act
  back in front of КО waits for its new decision), and with no
  `disposal_item` yet. Nothing is written when КО decides and nothing is
  migrated: a decision changed before disposal simply changes the list.
- **Disposal is one write and a document.** `services.dispose_defects(ids, *,
  actor)` — one `atomic()` block: the right asked inside it, the selected
  defects locked (`select_for_update()`, no act lock, so it never meets an act
  transition in the opposite order), re-read through `pending_defects()`, a
  selection with any defect no longer waiting refused whole
  (`STALE_SELECTION`), then one `DisposalAct` and one `DisposalItem` per
  defect. `DisposalItem.defect` is a one-to-one `PROTECT`: a product is
  disposed of once, and an `IntegrityError` from a concurrent double is the
  same refusal. An item snapshots what the signed paper says (act number and
  date, product, order, ЗНП, party, МП type, defect type, quantity), because an act
  sent back to rework and edited later must not rewrite a signed disposal —
  the one place defect facts are copied, on purpose; everywhere else
  `ActDefect` stays their only source. «Комиссия в составе» is `member_ids`:
  at least one active employee (`COMMISSION_REQUIRED` otherwise), blanks and
  repeats collapsed, anybody else dropped, each stored as a
  `DisposalCommissionMember` with the position (the profile's, else its
  role) and the name of the day, in the order chosen
  (`unique_disposal_commission_member`). No history event, notification or
  realtime event: the page is not live.
- **Who.** `permissions.can_view_disposal()` — every signed-in employee;
  `can_dispose()` — `DISPOSAL_ROLES` («Мастер МП и РЛ», the retired «Мастер
  производства») through `accounts.roles`, or `is_act_admin()`. The tick
  boxes, «Выбрать все» and «Утилизировать» are drawn only for `can_dispose`
  (presentation); `disposal:confirm` asks it before the method (403) and the
  service asks it again.
- **Two POSTs, like an СМК record.** «Утилизировать» posts the ticked
  `defect` ids to `disposal:confirm`; without `confirmed=1` it writes nothing
  and draws `templates/disposal/print.html` — «Акт о списании брака» (форма
  ДП-СМК 07.04/1) of exactly the ticked МП still waiting, whose «Комиссия в
  составе» is a list of «Подразделение | Сотрудник» rows (`member`, the
  shared `employee_picker.js`, `disposal/includes/member_row.html`) starting
  with the master; «+ Добавить члена комиссии» is a submit button
  (`add_member_row`) that draws one more row without JavaScript, writing
  nothing. Only the confirmed POST writes and opens `disposal:print` to print
  it; a refusal (nobody in the commission, a stale selection) comes back as
  the same page with the selection kept (400). The same template draws a
  recorded disposal from its snapshots at `disposal:print` (read by
  everyone): «№ N от ДД.ММ.ГГГГ», each member's «должность, ФИО» with a line
  to sign on, the fixed wording and the table п/п · акт о несоответствии ·
  дата составления акта · наименование детали · кол-во · примечание (заказ,
  ЗНП, партия, тип МП, вид дефекта). A GET on `confirm` goes back to the
  list. `static/js/disposal.js` only ticks all and counts; without
  JavaScript the boxes post as they are.
- **The page** (`disposal:list`, `?tab=pending|done`, `page-container--fill`,
  the registry toolbar and table card): «Ожидают утилизации» — act (a link),
  date of the КО decision, product, order, ЗНП, party, МП type, defect type,
  quantity and the tick box on the right; «Утилизировано» — the disposal (its
  print form, the whole row), date, who, then the snapshot. Each tab's count
  beside its name. In the sidebar after «Задачи» (`active_page ==
  'disposal'`).

### Boards (`boards`)

- **A card is a `BoardCard` plus exactly one `tasks.Task`.** The card holds what
  only the board needs — its sub-board, its working column, `position`, its
  `number`, title, description — and
  the task (`source_type=BOARD`, `Task.board_card`, `unique_board_card_task`) is
  the work: исполнители, срок, status, completion. `create_card()` writes both
  in one `atomic()` block through `tasks.services.create_board_card_task()`;
  `Task.task_text` is `compose_task_text(title, description)` and nothing else,
  and `Task.department` is empty — a board is shared work of people from any
  department, so the `BOARD` shape leaves it free (tasks issued before keep
  theirs). A `BOARD` task is shared, never split,
  and never `requires_attachment`. It shows in «Задачи» like any task; tasks of
  other sources never reach a board.
- **A board is sub-boards, a sub-board is its own columns.** `SubBoard`
  (board `PROTECT`, name ≤ 100 unique on the board, `position`, `created_by`)
  is a tab: members, owner, archive, rights, locks and events stay on the
  `Board`. `BoardColumn` (sub-board `PROTECT`, name ≤ 60, `position`,
  `is_done`) is one of that tab's columns, named by the owner, at most
  `MAX_COLUMNS` (15) of them; `unique_done_column_per_sub_board` leaves at most
  one closing column and the services create it with the sub-board and never
  delete it, so there is exactly one, always the last. `create_board()` gives
  every board «Основная» with `DEFAULT_COLUMNS` («Сделать», «В работе», «На
  проверке», «Готово»), and so does `create_sub_board()`; `boards.0006` did the
  same for every board that existed, mapping the old `stage` onto those columns
  and keeping `position` (its reverse — and `0008`'s — restores `stage` from
  the column's place: first → `TODO`, second → `IN_PROGRESS`, the rest →
  `REVIEW`). `BoardCard.board` stays and is always `sub_board.board`;
  `BoardCard.column` (`SET_NULL`) only ever names a *working* column of its own
  sub-board — `clean()` and the services check both.
- **A card is named «ZAP-12»: the board's code and the card's number.**
  `Board.code` is two to six letters (Latin or Cyrillic) and digits, stored
  upper case by `services.clean_board_code()` — the one normaliser, Python's
  `str.upper()`, which folds Cyrillic where SQLite's `UPPER()` would not — so
  the plain `unique_board_code` is uniqueness whatever the case. «Новая доска»
  asks for it beside the name (`BoardForm.code`; a refusal —
  `BoardCodeError` — lands on the field), and the board's «⋯» changes it
  (`change_board_code()`: `can_manage_board()` under the board lock, never an
  archived board, the same code stores and publishes nothing, a new one bumps
  the sub-boards' `updated_at` for the sync revision and publishes one
  `board.updated(structure_changed)`; `boards:change_code`, the right before
  the method). `BoardCard.number` is given by `create_card()` under the board
  lock as the board's largest plus one (`_next_number()`) and never reused —
  a cancelled card keeps its number and no card is deleted;
  `unique_board_card_number` is the database's word. Moving a card between
  sub-boards keeps it. `BoardCard.code` (a property) is
  `f'{board.code}-{number}'`; listings attach the board they hold, so it costs
  no query per tile. Shown on the tile (instead of the task's number, which
  moves to its `title`), as «Карточка ZAP-12» in the drawer's heading — a link
  to `boards:detail?card=` that `board_drawer.js` copies on a plain click
  (async clipboard or the selection fallback, the message in
  `[data-board-message]`, never a dialog; without JavaScript an ordinary link)
  beside «задача №N» — in the «Создание» entry of «Лог», in the board
  notifications' texts and context, and in «Задачи»' «Источник» as «Доска
  «X» · ZAP-12». Found by it: the board's `q` (`selectors.card_search_q()`:
  the title, «ZAP-12» in any case, a bare number «12»/«№12», or a live text
  field's value — `tasks.selectors.board_field_value_filter()`), the
  registry's «Источник» search and the topbar search
  (`tasks.selectors.board_card_code_filter()`, the one parse of «<code>-<n>»,
  upper-cased and compared exactly) — always inside the caller's own readable
  queryset, so a card of a board one is not on is never found by its code.
  `boards.0011`–`0013` added both nullable, gave every board `D<pk>` and its
  cards 1, 2, 3, … by `created_at`, `pk`, then made them required and unique;
  `0012`'s reverse empties them again.
- **«Закреплённые исполнители» are a working column's, and act on arrival.**
  `BoardColumn.pinned_assignees` (through `BoardColumnPin`, column `CASCADE`,
  user `PROTECT`, `unique_board_column_pin`) and `pinned_mode` — `ADD` (the
  default: put them beside the card's исполнители) or `REPLACE` (put them in
  their place). A card **created** in the column or **moved** into it — a
  drag, «Переместить в…» or from another sub-board — gets them, inside that
  same transaction, as the first of the column's «Правила при входе»
  (`services._apply_column_entry()`, below) →
  `tasks.services.replace_task_assignees()`: only active members of the board
  count, a `REPLACE` that would leave nobody (every pinned person gone)
  changes nothing, and a result equal to the current people writes nothing.
  A change is one `EDITED` journal entry with `fields=['assignees']` and
  `details.by_column` (the column's name then) — «Исполнители по колонке
  «Запуск в работу»» — and `BOARD_TASK_ASSIGNED` to the people added
  (`exclude_actor`); on a move it also raises `BoardCard.version`, so an edit
  form drawn before cannot silently put the old people back. `create_card()`
  applies them before it notifies, so the card's final исполнители are told
  once and a person replaced before the card existed is not told at all. A
  reorder within the column, a drop in place and the cards already standing
  in a column when its pins change are untouched. `set_column_pins()` is the
  manager's (`can_manage_board()`, one board lock, never an archived board,
  never the closing column, only active members, an empty list unpins; no
  change, no event; otherwise one `board.updated(structure_changed)`), posted
  by the column's «⋯» («Закреплённые исполнители»: the members as tick boxes,
  the mode, an ordinary form to `boards:column_pins`, the right before the
  method); the header shows up to `PIN_PREVIEW_LIMIT` (3) avatars and «+N».
  `remove_board_member()` drops the person's pins in every column of the
  board in its own transaction.
- **«Правила при входе» are a working column's, and act exactly where the
  pins act.** Three more rules beside the pins, each its own table:
  `BoardColumnChecklistTemplate` («Шаблон чек-листа»: column `CASCADE`, text
  ≤ 200, `position`, at most `MAX_TEMPLATE_ITEMS` (20)),
  `BoardColumnFieldRule` («Значения полей»: column `CASCADE`, field
  `PROTECT`, the raw `value` a card form would send, `overwrite`;
  `unique_board_column_field_rule`) and `BoardColumnFollower`
  («Подписчики»: column `CASCADE`, user `PROTECT`,
  `unique_board_column_follower` — following the *card*, not
  `BoardColumnSubscription`'s «🔔» on the column). One function does all
  four: `services._apply_column_entry(card, task, column, actor, *, board,
  current_ids)`, inside the transaction of `create_card()` (through
  `_place_new_card()`, so `accept_request()` and «Списком» too),
  `move_card()` and `run_board_action()` (both through `_move_locked()`) —
  never for a reorder within a column or a drop in place, never for a
  subtask (it stands in no column, so `create_subtask()` never calls it),
  never for an edit. In order: the pins (`_pin_target()`); the field values
  (`_apply_field_rules()`, shared with the actions: each parsed by the card's
  own `_parse_value()`, an archived field or one of another board skipped, a
  value no longer parsing — an option archived since — skipped and logged,
  a value the card already holds left unless `overwrite`); the template
  (`_apply_checklist_template()`: at the end of the card's «Чек-лист», a line
  the card holds whatever the case not repeated, what does not fit under
  `MAX_CHECKLIST_ITEMS` left out and counted); the followers
  (`_apply_column_followers()`: active readers of the board only, those not
  following yet). Whatever they did is **one** `EDITED` entry with
  `details.by_column`/`by_column_id`, `fields` (`assignees`, `custom` with
  `custom_fields`), `checklist_added`, `checklist_skipped`, `followers_added`
  — numbers, never a text — worded «Правила колонки «X»: исполнители, Цех,
  чек-лист +3, подписчики +1» (pins alone keep «Исполнители по колонке «X»»);
  nothing done, nothing written. A changed исполнитель or field value raises
  `BoardCard.version` on a move. No event of their own: the change's one
  `board.updated`. **Set up** on the column's page
  `/work/boards/<board>/columns/<column>/rules/` (`boards:column_rules`,
  `boards/automation_views.py`, `templates/boards/column_rules.html`, in the
  boards' frame; read by every reader of the board, a 404 for the closing
  column): the pins (the same `boards:column_pins` with `back=rules` — the
  column's «⋯» keeps its pins form and links «⚙ Правила при входе»), the
  template (`add_template_item()`, `move_template_item()`,
  `delete_template_item()` — a repeated line refused), the field values (one
  form, `set_column_field_rules()`: an empty value removes a field's rule, a
  refused value lands beside its field) and the followers
  (`set_column_followers()`). Each is `can_manage_board()` under one board
  lock (`_rules_column()`: never an archived board, never the closing
  column), the right before the method, a GET changes nothing; a change
  saves the column's `updated_at` and publishes one
  `board.updated(structure_changed)`, the same settings nothing. A field or an
  option a rule (a column's or an action's) sets is not deleted and a field's
  kind not changed (`_refuse_ruled_field()`, the `delete_option()` check):
  remove it from the rules first. `remove_board_member()` drops the person's
  column follows (and their place among the actions' people). The column
  header shows «⚙» (a link to the page) while it has any rule — the pins
  included, `has_rules`, annotated on the columns' own query.
- **«Передать дальше» is a board's `BoardAction`.** `board` `PROTECT`, `name`
  ≤ 40 (unique among the live ones whatever the case), `position`,
  `target_column` (`PROTECT`: a working column of any sub-board of this
  board — `_board_working_column()`), `assignee_mode` `KEEP`/`ADD`/`REPLACE`
  (`board_action_assignee_mode_known`) with `BoardActionAssignee` (active
  members; required for `ADD`/`REPLACE`, none kept for `KEEP`),
  `BoardActionFieldRule` (the column rule's shape, `BoardFieldRule`
  abstract), `comment_required`, `message_template` ≤ 300 («{код}»,
  «{колонка}»), `is_archived`, `created_by`. At most `MAX_ACTIONS` (8) live
  per board; archived, never deleted. `create_action()`/`update_action()`
  (an archived one too)/`move_action()`/`archive_action(archived=…)`: the
  manager's, one board lock, the sub-boards' `updated_at` touched and one
  `structure_changed` each, the same settings nothing. A column an action
  leads to — archived actions included — is not deleted, nor its sub-board
  (`_refuse_action_target()`: «На эту колонку ведут действия доски: «…»»).
  **Pressed** through `run_board_action(card, action, *, actor,
  comment='')`, one transaction under board → card → task: whoever works on
  the board, an open card that is no subtask, a live action of this board
  not leading where the card stands, a comment when `comment_required`; then
  (1) the move — `_move_locked()`, `move_card()`'s own body with the
  column's «Правила при входе», a `MOVED` entry carrying `action_id` and
  `action` (its name then; «Перенос: «A» → «B» — действие «X»»); (2) the
  people by the mode (`REPLACE` whose people are all gone changes nothing)
  through `replace_task_assignees()`; (3) the field values
  (`_apply_field_rules()`) — (2) and (3) one `EDITED` entry «По действию
  «X»: …»; (4) the message `action_message()` (the template filled in, the
  comment under it) as the presser's `BoardCardComment`, with the ordinary
  `BOARD_CARD_COMMENT`. Everybody the card gained is told once
  (`BOARD_TASK_ASSIGNED`), the column's followers hear it entered
  (`_notify_column_entered()`); one `board.updated(card_moved)`; any
  refusal or error rolls all of it back. **The buttons** stand in the card
  panel's heading before «Завершить» (`card.actions`, one query only for
  whoever may press them, `ACTION_BUTTONS_SHOWN` (3) and the rest under «Ещё
  ▾»): each a shared-modal trigger — «Передать ZAP-12 в «…»?», with the
  required comment posted as `comment` when the action asks for one — to
  `boards:card_action` (working on the board before the method, a GET back
  to the card). **Set up** on «Действия» `/work/boards/<board>/actions/`
  (`boards:actions`, linked from the board's «⋯» for the manager; read by
  every reader; `?new=1`, `?edit=<id>`, ← →, «В архив»/«Вернуть»; ordinary
  forms, a refused one back with what was typed). Not done on purpose:
  rules «когда → то» on any event, an action to another board, schedules.
- **«📌 Закрепить» is `BoardCard.is_pinned`.** `set_card_pinned(card, *,
  actor, pinned)`: whoever works on the board, an open card that is no
  subtask, never an archived board; pinned — the end of the pinned ones,
  unpinned — the start of the others; the same state nothing; no journal
  entry and no version step (a placement, like a reorder), one
  `board.updated(card_updated)`. The pinned cards stand first in a working
  column, in their own `position` order (`build_board_state()`, «Таблица»);
  `move_card()` places a card only within its own group
  (`_place_index()`: a `before_card_id` of the other group is the edge of
  its own) and a card that **leaves** its column is unpinned. The tile says
  «📌» and carries `data-card-pinned`, which `board_dnd.js` reads to keep a
  pinned tile among the pinned of its own column. «📌 Закрепить» /
  «Открепить» is an ordinary POST form on «Описание»'s tools
  (`boards:card_pin`, the right before the method).
- **«Списком» in «+ Карточка» is `create_cards_from_list()`.** One card per
  non-empty line, in order, each `create_card()`'s own body
  (`_place_new_card()`: the column's entry rules, its followers told), the
  presser the исполнитель, one срок for all — a card's task always has one
  (`Task.due_date` is not null), so the form (`CardListForm`) offers today +
  `LIST_DUE_WORKING_DAYS` (5) working days and it may be changed. All or
  nothing: no line, a line over `TITLE_MAX_LENGTH`, more than
  `MAX_LIST_CARDS` (30) refuse the whole list before anything is written;
  one `board.updated(card_created)`. A `<details>` under the new card's form
  (`boards:card_create_list`), a refusal back on the panel with the lines.
- **An unsent message of «Чат» waits in the browser.** The chat's form
  carries `data-draft-key="<user>:board-chat:<card>"` and
  `data-draft-mode="silent"`: `form_drafts.js` writes it on every keystroke
  and puts it back without a notice when the card's drawer is drawn again
  (on a page load, or through its `window.qualityFragments` initialiser in a
  drawer opened without one), drops it once the next page shows the message
  went through, keeps it after a refusal; nothing reaches the server.
- **The closing column is derived, never stored, and it is configurable.**
  `boards/columns.py` holds `card_column(card, task, columns)` — the
  sub-board's closing column exactly when the task is `COMPLETED`, no column
  when it is `CANCELLED`, otherwise `card.column`, or the first working column
  when that is NULL (deleted while the card was closed) — plus
  `DEFAULT_COLUMNS` and `MAX_COLUMNS`; it describes no columns any more.
  Completing the task from its own page and an administrator's
  `reopen_task()` therefore move the card with no hook in `tasks.services`, and
  a reopened card returns to the column and place it kept (or to the first
  working column if its own is gone). Its name is the owner's: «Готово» is
  only the default.
- **`boards/services.py` is the only writer**, each function one `atomic()`
  block locking `Board` → card → task (no `select_related()` on a lock) and
  re-checking the right and the state after the locks; refusals are
  `BoardError`. `update_card()` and `move_card()` refuse a card whose task is
  `is_final`. Positions are spaced by `POSITION_STEP` (1024) and a column is
  renumbered under the board lock only when no gap is left. The task side is
  `create_board_card_task()`, `update_board_card_task()` (an `IN_PROGRESS`
  `BOARD` task only, `updated_at` listed) and the existing
  `replace_task_assignees()`; `complete_card()` is `complete_task()` and does
  not touch `column`. `create_card(sub_board, column=…)` takes a working
  column of that very sub-board (`None` is its first); `move_card(card,
  column=…)` a working column of **any sub-board of the card's own board**
  (`_board_working_column()`): the closing column is refused — it is reached
  by completing — and so is a column deleted meanwhile or of another board. A
  column of another sub-board moves the card there — `sub_board`, `column`
  and `position` (the end, unless `before_card_id` names a card of that
  column), the number unchanged — and its `MOVED` entry adds
  `from_sub_board`/`to_sub_board` (ids and names then): «Перенос: «Основная /
  Сделать» → «Цех ПиР / В работе»». The drawer's «Переместить в…» offers
  every working column of the board in `<optgroup>`s by sub-board, this one
  first (`build_board_state()['move_choices']`), and a success goes to the
  card's new sub-board with the drawer open; a drag only ever reaches its own
  sub-board's columns, but the route and `MoveCardForm` do not tell the two
  sources apart. Moving a card to another *board* does not exist. Every
  исполнитель is an active member, and a member who is the исполнитель of an
  open card, or the owner, cannot be removed.
- **The structure is the manager's, one board lock each.**
  `create_sub_board()` (last, with the default columns), `rename_sub_board()`,
  `move_sub_board(direction='left'|'right')` and `delete_sub_board()`;
  `create_column()` (a working one, just before the closing one),
  `rename_column()` (the closing one too), `move_column()` (working columns
  among themselves; the closing one stays last) and `delete_column()` — all
  `can_manage_board()` (the owner while an active employee, or an
  administrator; never a member, never an archived board), all locking the
  `Board` and nothing else, positions renumbered 1, 2, 3, … with their
  `updated_at`. Names are trimmed and required; a sub-board's is unique on its
  board whatever the case. Deleting a sub-board needs it empty — no card at
  all, a cancelled or completed one included (`BoardCard.sub_board` is
  `PROTECT`, and a card is a record) — and never the last one. Deleting a
  column needs a working column with no open card standing in it (task
  `IN_PROGRESS`; the first working column also holds the cards whose column is
  NULL) and another working column left; the closed cards that named it keep
  their record with `column` NULL. A refusal is a `BoardError`; each success
  publishes one `board.updated(structure_changed)`, and a rename to the same
  name publishes nothing.
- **`boards/permissions.py` is the whole rule: full access or membership.**
  `BOARD_ACCESS_ROLES` (today `{ADMIN}`) is *full* access, a temporary
  admission for the pilot, widened by adding roles: `has_full_board_access()`
  is a genuine superuser or a holder of one of those roles through
  `accounts.roles`, `full_board_access_q(prefix)` the same as a filter on users
  (the caller adds `active_employee_q()` and `.distinct()`). Full access reads
  every board and creates boards within `BOARD_CREATOR_ROLES`. Anybody else
  reads a board by being an active member of it. `can_view_board()` is that
  union, archived boards included, and every other right — `_keeps_board()`
  (so `can_manage_board()`/`can_restore_board()`), `can_cancel_card()`,
  `can_work_on_board()` (so `can_comment_card()`) — starts with it.
  `can_use_boards()` only says whether the section is shown — full access or a
  member of at least one board, one `EXISTS` kept on the user object for the
  request, since the menu asks it on every page. `readable_board_ids(user)` /
  `readable_boards_q(user, field)` are `can_view_board()` as a filter (no
  condition at all for full access) and serve the left panel, the `BOARD`
  tasks and the `boards` sync revision. The constant is read at call time, so the
  board tests run with full access widened to every role
  (`boards/tests/helpers.WidenedBoardAccess`) while
  `boards/tests/test_access.py` keeps the real one. **Any active employee may
  be a member and an исполнитель**: `BoardForm`/`AddMembersForm` offer
  `active_employee_q()`, and `create_board()`/`add_board_members()` refuse
  only an inactive account sent by hand. «Новая доска» asks for a name and
  members, nothing else: members are «Подразделение | Сотрудник» rows
  (`boards/includes/member_picker.html`, `[data-employee-picker]`), one
  `members` value per row, blanks and repeats collapsed by `EmployeeRowsField`,
  the creator dropped (they are the owner and a member anyway); «Участники»
  adds through the same rows. Without JavaScript every row offers every
  active employee and «+ Добавить участника» posts the form back with one
  more row (`add_member_row`), writing nothing. Every board route answers 403
  to a non-reader, before the method — JSON for `fragment` and a fetch
  `card_move`. An archived board is
  read-only for everybody — `can_work_on_board()`, `can_manage_board()` and
  `can_cancel_card()` answer False on it, and the one right left is
  `can_restore_board()`. Reading is full access or membership;
  creating is `BOARD_CREATOR_ROLES` (ПДО, Отдел продаж, руководитель,
  администратор, through `accounts.roles`, so a lent role counts) or a genuine
  superuser; managing members is the owner while still an active employee, or
`is_act_admin()`; working on
  cards is an active member or `is_act_admin()`. Finishing a card is
  `can_complete_task()` and nothing of the board's; cancelling one is
  `can_cancel_card()` — its author or the owner (each while an active
  employee) or `is_act_admin()`, never merely an исполнитель, who *completes*.
  `Board.department` grants nothing.
  «An active employee» — an active account with an active profile — is
  `is_active_employee()` for one user and `active_employee_q(prefix)` as a
  filter; the services filter with the latter and never restate it.
- **`build_board_state(board, sub_board, user)` is one read**: the tabs one
  query (none when the view has read them already to find the sub-board —
  `board_tabs()`, passed as `tabs`), the columns of *every* sub-board of the board one query (the
  drawer's «Переместить в…» offers them all) and this sub-board's pins one
  prefetch, the open cards with their tasks and statuses in one query, the
  newest `done_limit` (`DONE_LIMIT`, 50) completed ones in another plus a
  count for «и ещё N», the исполнители in one prefetch each (`TaskAssignee`
  with its user joined — a tile draws no profile), the active members for
  the pin menus only for a manager, and the card `card_id` names in one more —
  whose исполнители are taken from the columns' own prefetch when it is among
  them, so `tasks.permissions.can_complete_task()` (and through it the
  per-file delete right of the task's older attachments) answers from those
  rows instead of asking the database again; writing in «Чат» is `can_work`, already asked for the
  page (`can_comment_card()` *is* `can_work_on_board()`). Its query count
  grows neither with the cards nor with the columns or tabs. Cards in a
  working column are in `position` order, the closing column newest
  completion first. The panel card is any card of this board (a foreign,
  missing or non-numeric id is no panel, never a 404 — `boards:detail?card=`
  leads to the card's own tab); one standing on another sub-board — moved
  there while this page had it open — carries `moved_to`, and the heading
  says «Карточка перенесена на поддоску «…»» with a link there, the drawer
  staying where it is. A cancelled card is found too, read-only. The
  heading's member avatars and the number behind «+N» are one query
  (`member_preview()` reads the members once and counts them), the page's
  only — the fragment pays for neither. A sub-board page with a card open is
  45 on a board without card fields (`boards/tests/test_journal.py`,
  `PAGE_QUERIES`, a card with messages and files) and 46 on one with them (no
  messages) — one of them the heading's «Дайджест на почту» (this reader's
  subscription), one «Входящие (N)» of the tabs (a count, for whoever works
  on the board), one the menu's lazy «Заявки» (an `EXISTS`, every full page
  pays it), two of them the card's «Подзадачи» (below), at 0, 1 or 20
  subtasks alike (`boards/tests/test_subtasks.py`), one its «Переносы» (the
  moves of its срок with their reasons and authors, however many) —
  the fields with their options and the values of every card on the page,
  the panel's included, are three queries however many there are
  (`boards/tests/test_fields.py`, `FieldQueryCountTests`). «В колонке с» and
  «☑ 2/5» of every tile are subquery annotations of the tasks' own query
  (`in_column_since()`, `checklist_annotations()`), so they add no query
  either. The open card's «Чек-лист» is one query (its items, who ticked
  each joined), its followers one more — the board's readers who are active
  employees (`board_readers_q()`), each marked whether they follow, which is
  also the list «@» offers in «Чат» — the mentions of the messages shown
  one prefetch, and the files of «Чат» one query (every `BoardCardFile` of
  the card, shared out to its messages in Python, which is also «Только
  файлы» and the files of «Лог»); the task's older attachments are the list
  `task_attachment_cards()` read anyway, never read twice. None of them grows
  with items, followers, mentions, messages or files
  (`boards/tests/test_chat_files.py`: 0, 1 and 20 files). «📎 N» of a tile
  is a subquery annotation like «☑ 2/5» (`file_count_annotation()`).
- **The card drawer is where a `BOARD` task is worked — and the only place.**
  Its heading (`boards/includes/panel.html`, fixed while the tab below
  scrolls) is «Карточка ZAP-12» (the copying link above) and «задача №N»,
  the title (`.user-text`), the status («В работе»
  / «Выполнена» / «Отменена») and on the right: «Завершить» — a
  `<details data-board-menu>` holding a required «Результат»
  (`#board-complete-result`, `name="execution_comment"`) in a
  `form[data-hotkey-submit]` posted to `boards:card_complete` →
  `complete_card()` → `complete_task()`, so it works without JavaScript;
  «Вернуть в работу» through the shared modal to `boards:card_reopen` →
  `reopen_card()`; and «×». Reading the board is asked before the method of
  `card_complete`, and who may finish is the task's own rule — a refusal
  re-renders the drawer with «Завершить» open, the text and the message. The
  field starts from the posted text, else `task.execution_comment` (a
  reopened task shows its old result) — never from the session: there is no
  «Выполнение» field and no draft on the board. Every right shown
  (`can_complete`, `can_reopen` — false on an archived board —, the per-row
  delete of an older task attachment) comes from `tasks.permissions`, and
  the per-file delete of «Чат» from `boards.permissions.can_delete_card_file()`,
  carried on the panel card by `build_board_state()`. A completed card shows
  the result and who finished it on «Описание»; a cancelled one shows the
  reason and no action — both are still discussed in «Чат», files included.
  `describe_task_source()` names the board and the card («Доска «X» ·
  ZAP-12») and links to the card, and the registry search finds a task by its
  board's name, its card's code or a live text field's value.
- **`reopen_card()` is the board's «Вернуть в работу».** Board → card → task
  locks, `_refuse_archived()` (an archived board stays as shelved), then
  `tasks.services.reopen_task()` — whose `can_reopen_task()` (an
  administrator, a `COMPLETED` task) is the right — a `REOPENED` journal entry
  naming the working column the card returns to (`card.column`, else the
  first), and one `board.updated(card_reopened)`. `boards:card_reopen` asks
  `can_view_board()` and `can_reopen_task()` *before* the method (a 403
  otherwise — an open task included), answers a GET by going back to the card
  and changing nothing, and a `BoardError` comes back as the drawer with the
  message.
- **The drawer lies over the columns and opens without a reload.**
  `<aside data-board-drawer>` is always in the page — empty and `hidden`
  while no card is open — inside `.board-layout` (`position: relative`):
  `position: absolute`, right, the board area's full height, `width:
  min(640px, 50%)` above 1240px, `calc(100% - 48px)` up to 1240px and the
  whole screen (`position: fixed`) below 760px, with a shadow; the columns
  keep their width and the part left visible is dimmed by a `::after` veil
  with `pointer-events: none`, so dragging, scrolling and the live columns go
  on under it. The left panel no longer collapses for an open card.
  `static/js/board_drawer.js` (board page only, every listener delegated): a
  plain click on a tile fetches `boards:fragment` with the tile's own query
  (`data-board-fragment-base` + `?card=…` and the filter), inserts the
  answer's `drawer_html`, rewrites `[data-board]`'s addresses and
  fingerprints from the answer, marks the tile and `data-current-card`, and
  `history.pushState`s the answer's `page_url`; `popstate` opens (`card`/`new`
  in the address, fetched the same way) or closes without pushing; «×», Esc
  (not while a dialog or a menu is open or a field has the focus — a
  capturing listener) and a plain click on the dimmed board close it and push
  `data-board-close-url`. While the page holds unsaved input
  (`qualityUnsavedGuard.isDirty` or the live client's dirty flag) none of
  that is taken over: the tile, «×» or the board is an ordinary navigation
  and the browser asks. A failed fetch falls back to the tile's own address.
  After every open and close it dispatches `quality:board-drawer`, and the
  filter row's hidden `card`/`tab` (disabled while empty) and «Сбросить»
  follow the open card. Nothing in it is a rule: every address is the
  server's.
- **The drawer has four tabs for a card and three for a subtask, and the tab
  is the drawer's, not a block's.**
  «Описание», «Чат (N)», «Подзадачи (k/n)» (a card only — a subtask has none,
  and `?tab=subtasks` on one is «Описание»), «Лог», chosen by `?tab=` —
  `views.parse_panel_tab()`, unknown → «Описание», and the old `files` (every
  link and notification that still says `tab=files`, `tasks:detail?tab=files`
  included) → «Чат» showing «Только файлы» — and drawn by the server
  as links (`tab` on each, plus the tab's fragment URL in
  `data-board-tab-fragment-url`). All the bodies are always rendered, so the
  tab changes no query and no block: the server writes it as
  `data-board-tab` on the `<aside>`, CSS shows the matching
  `[data-board-tab-body]`, and `board_drawer.js` switches it in place —
  attribute, the active link, `[data-board]`'s page and fragment URLs, and
  `history.replaceState`. The `<aside>` is outside every live block, so no
  replacement can change the tab. «Описание» holds, in this order in the
  markup — which is the order on screen and of the focus, no CSS `order` —
  the description (or the card's form), the card's «Чек-лист» (below), the
  facts (column, исполнители with avatars, срок through
  `includes/due_date.html`, who created it and when, the board's own fields),
  the result or the reason, then «Редактировать» (`&edit=1`, the form on this
  same tab), «Переместить в…» and «Отменить карточку» — one line of
  full-size controls of `--control-height`, the select's label on its
  `aria-label` — and last «Подписчики» (up to `SUBSCRIBER_PREVIEW_LIMIT` (5)
  avatars and «+N»); «Чат» the messages with their files and the form pinned
  below (below); «Лог» the journal. `page_url`, `fragment_url` and every
  redirect name the tab where it matters: a message lands on `tab=chat`. A tile
  clicked while a card is open opens the new card on the tab shown now —
  `board_drawer.js` adds the drawer's `tab` to the tile's own query (nothing
  for «Описание»); without JavaScript a tile opens «Описание».
- **`BoardCardEvent` is a card's journal — «Лог».** `card` (`PROTECT`,
  `related_name='events'`), `actor` (`PROTECT`), `kind` — `CREATED`,
  `EDITED` (`details.fields`: which of title, description, due date,
  assignees, and `custom` with `details.custom_fields` — the board's own
  fields by their names at the time, «Изменено: Номер заявки, Срок изг.»;
  `by_column` when a column's pins changed them), `MOVED`
  (`from_column`/`to_column` with their ids, the names *as they were*, and
  `from_sub_board`/`to_sub_board` when the move crossed sub-boards),
  `COMPLETED`, `REOPENED` (the column it returns to),
  `CANCELLED`, `CHECKLIST` (`details.action` — `added`, `renamed`, `done`,
  `undone`, `deleted` — `item_id` and `done`/`total` after it, «Чек-лист:
  отмечен пункт (3/5)»; `to_subtask` with the subtask's `subtask_id`/`code`,
  «Чек-лист: пункт стал подзадачей ZAP-15 (2/4)»), `SUBTASK` (the parent's
  record of its «Подзадачи»: `action` — `added`, `completed`, `reopened`,
  `cancelled` — `subtask_id` and `code`, «Подзадача ZAP-13 выполнена»,
  written in the transaction of the subtask's own change; a subtask's own
  `CREATED` names its card, `parent_id`/`parent`, «Подзадача ZAP-13 создана в
  карточке ZAP-12», and its `REOPENED` no column) — `details` (identifiers and column and field names only,
  never the card's text, an item's text, a value, a reason or a message) and `created_at`, indexed on `(card,
  created_at)`. Append-only, written by `services._record()` alone, inside the
  transaction of the change: `create_card()`, `update_card()` only when it
  stored something, `move_card()` only across columns (a reorder within one
  and a drop in place are no entry), `complete_card()`, `reopen_card()`,
  `cancel_card()`, every checklist write but a reorder; a refusal writes none and a rollback takes it away.
  `selectors.card_log()` reads it in one query and merges, newest first, the
  task's files from the panel's own attachment list (who added which file and
  when — read, never written twice); `describe_card_event()` words each entry
  without a gendered verb. No message of «Чат» is in it. `boards.0010`
  backfilled cards stored before: `CREATED` from the card's
  `created_by`/`created_at`, `COMPLETED`/`CANCELLED` from the task's
  `completed_*`/`cancelled_*` when both are set — facts only, stamped after
  insert, a re-run adds nothing; its reverse is a noop and `0009`'s drops the
  table.
- **How long a card has stood in its column is read off its journal.**
  «В колонке с» is the latest `CREATED`, `MOVED` or `REOPENED` entry of the
  card's `BoardCardEvent`s — `selectors.in_column_since()`, one correlated
  `Max` subquery annotated on the tasks' own query (`_tasks_with_cards()`),
  never a query per tile — and the card's own `created_at` for a card with no
  entry (none exists after `boards.0010`). A reorder within a column writes
  no entry, so it does not restart the clock; the pins' `EDITED` entry after a
  move is not one of the three. `days_in_column()` is calendar days by
  `timezone.localdate()` — today 0, yesterday 1, weekends counted — so the
  number moves once a day and the columns' fingerprint does not move by
  itself between two refreshes. Only an open card has it: the tile says «в
  колонке сегодня» / «в колонке N дн.» (`.board-tile__age`, the date on
  `title`); a completed or cancelled card says nothing. Nothing is stored for
  it — no field, no migration, no hook.
- **«Норматив этапа» is a working column's norm in working days, and the
  traffic light is the plan it gives.** `BoardColumn.norm_working_days`
  (`boards.0022` renamed it from `stale_after_days`, values kept — a
  calendar threshold read from then on as working days; nullable — NULL is
  no norm — 1 to `NORM_DAYS_MAX` (365), never on the closing column:
  `board_column_norm_days_valid`). `set_column_norm(column, *, actor, days)`
  is the one writer: `can_manage_board()` under one board lock, never an
  archived board, never the closing column, an empty value removes it, the
  same norm stores and publishes nothing, a change saves `updated_at` (the
  structure aggregate of the sync revision) and publishes one
  `board.updated(structure_changed)`. The column's «⋯» menu holds it
  («Норматив этапа: N раб. дн.», an ordinary POST form to
  `boards:column_norm`, the right before the method, a GET changes nothing,
  a refusal a message); the header shows «⏱ N р.д.». **Only the current norm
  is kept** — no history of norms: every plan, past ones included, is read
  against the norm as it is now, and the pages say «по текущему нормативу».
  An open card's **plan** is `selectors.stage_plan(since, norm)` —
  `add_working_days(localdate(«В колонке с»), norm)` — and its **light**
  `stage_light(plan, today)`: red once the plan is past, yellow when it is
  today or the next working day (`working_days_between(today, plan) <= 1`, so
  a plan on Monday is yellow on Friday), green further away; no norm, a
  closed card or the closing column — no light. `apply_stage()` puts `norm`,
  `plan_exit`, `light`, `light_label` («В нормативе» / «Срок этапа подходит»
  / «Просрочен этап»), `is_late` and `stage_deviation` (working days past
  the plan, negative ahead) on each tile of `build_board_state()` and each
  card row of «Таблица» — computed in Python from the annotation already
  read, no query. The tile draws the dot (`.board-light--<colour>`, three
  `--board-light-*` tokens declared beside the option colours) and «план до ДД.ММ»; a red one
  is `board-tile--late` with its age line `board-tile__age--late`. «в колонке
  N дн.» on the tile stays **calendar** days (`days_in_column()`), the norm
  and the plan are working days. All of it is in the columns block, so its
  fingerprint moves with the norm and with the day. **«Просрочен этап»**
  (`?stale=1`, `BoardFilters.stale` — the parameter kept) is exactly the red
  ones: `selectors.stale_condition(columns)`, one `OR` over the working
  columns with a norm, already read by the caller, on the same journal
  subquery — `localdate(since) < late_cutoff(norm, today)`, the first day a
  card may have entered and not be late (a binary search over
  `add_working_days()`, which never decreases); a card whose column is NULL
  is judged by the first working column it stands in. It narrows open work
  only, like `overdue`, and applies wherever the other filters do: the page,
  the fragment, `column_counts()` and a drag's JSON, every address the page
  draws. `ecosystem.workdays` has no holiday calendar, and neither has this.
- **A card's «Этапы» are its path through the columns, read off «Лог».**
  `selectors.stage_stays(events)` turns a card's `CREATED`/`MOVED`/
  `COMPLETED`/`REOPENED`/`CANCELLED` entries (`STAGE_EVENT_KINDS`) into stays
  — `CREATED` in a column opens one, `MOVED` closes it and opens the next
  (the names *as they were*, a move across sub-boards included), `COMPLETED`
  opens a stay in the closing column, `REOPENED` returns to the working
  column it names, `CANCELLED` closes the stay and opens none — and
  `card_stages()` makes the rows: column, entered, plan by the column's
  current norm, exited («в этапе» for the current one), working days in it
  (`working_days_between`), deviation (above zero late) — for the current
  stay only once it is late, before that `remaining`, drawn grey as
  «осталось N р.д.» («план сегодня» at 0), with its light. Read from the very journal list the panel reads
  for «Лог» (`_panel_card()` reads the events once and gives them to
  `card_log(events=…)` too), so it costs **no query**. A subtask, created in
  no column, has none. On «Описание», below «Связи»: the read-only live block
  `[data-live-board-stages]` (`stages.html`, `stages_html`/`stages_revision`
  in the fragment, `data-stages-revision` on `[data-board]`), outside the
  guarded panel — a colleague moving the card, or the day turning, redraws it
  and never raises the conflict banner. «Таблица» and its Excel add «План
  выхода из этапа» (a date) and «Отклонение этапа, р.д.» (a number) after
  «В колонке» — empty for a closed card, a subtask or a column without a
  norm — and `TABLE_SORTS` takes `stage` (by the deviation); a late row is
  `board-table__row--late`.
- **«Отклонения» → «Этапы» is how long the cards stayed in each stage.**
  `?view=stages` on `boards:deviations` («Переносы | Этапы», the same period
  `from`/`to` and `sub`, the same right — `can_view_board()`, a 403 otherwise,
  nothing written): `selectors.build_stage_report(board, date_from=…,
  date_to=…, sub_board=…)` — per working column of the board (or of one
  sub-board), in the board's order: the cards that **left** it in the period
  (moved on, completed or cancelled; subtasks are in no column), their
  average and longest stay in working days, the share within the column's
  current norm (a stay of at most N working days; «—» without a norm) and how
  many open cards are red there now. Three queries whatever the number of
  cards (the columns; the stage entries of the cards that left a column in
  the period, up to its end, so a stay that began earlier is read whole; the
  open cards with «В колонке с»), the rest counted in Python by
  `stage_stays()` — `boards/tests/test_stages.py` holds it at three with and
  without five more cards. `&export=xlsx` is that table through `ecosystem.xlsx`: sub-board,
  column, norm, exits, average (a `Decimal`), maximum, «В нормативе, %»,
  «Сейчас просрочен этап»; the file `<код>-etapy[-<поддоска>]-<date>.xlsx`.
- **«Дайджест на почту» is a letter, not a notification.**
  `BoardDigestSubscription` (board `PROTECT`, `related_name=
  'digest_subscriptions'`; user `PROTECT`; `frequency` `DAILY`/`WEEKLY` —
  `board_digest_frequency_known`; `created_at`; `last_sent_on`;
  `unique_board_digest_subscription`), written by
  `set_digest_subscription(board, *, actor, frequency)` (`''` switches it
  off): any reader of a live board (`permissions.can_subscribe_digest()`),
  under the board lock; personal, so no event and no journal entry;
  `remove_board_member()` drops it with the person's other subscriptions.
  The board's «⋯» holds the form for every reader («Дайджест на почту: не
  присылать / ежедневно / еженедельно», POST to `boards:digest`, the reading
  right before the method, a GET changes nothing). **`manage.py
  board_digest [--date ГГГГ-ММ-ДД]`** → `boards.digest.send_digests()`:
  `DAILY` on every working day, `WEEKLY` on Mondays (`due_frequencies()`),
  one letter per person (`templates/boards/email/digest.{txt,html}`) with a
  section per board they are due and **still read** (a live board,
  `can_view_board()` asked again at send time — a subscription left behind
  on a board one no longer reads sends nothing): open cards past their срок,
  red stages, blocked cards, the moves of a срок in the period with their
  reasons, how many were completed, and links to the board and to «Таблица»
  under the matching filter (absolute, `APP_BASE_URL`); at most
  `SECTION_LIMIT` (30) cards a list, the rest counted. The period is since
  `last_sent_on`, else the previous working day (`DAILY`) or a week
  (`WEEKLY`), up to yesterday. A letter with nothing to say is **not sent**;
  `last_sent_on = today` is written after a send or an empty digest, so a
  second run the same day sends nothing, and left alone after a failure or a
  missing address, so the next run tries again. **Why not a `Notification`**:
  a notification is one business fact addressed to the people it concerns,
  deduplicated per fact, shown in the bell and mailed by the matrix above;
  the digest is a periodic *report* over facts already recorded — the bell
  would gain a «дайджест» entry that nobody's action produced, and every fact
  in it has already notified whom it concerns. It is therefore sent the way
  `send_welcome_email` sends: straight through the configured backend, one
  personalized message per person, refused while
  `EMAIL_NOTIFICATIONS_ENABLED=false` (`DigestDisabled`, a `CommandError`),
  failures scrubbed by `sanitize_error()`, and only counters in the log
  (`board.digest`; per failure `board.digest_failed` with the user id and the
  error type) — no address, subject or body. Scheduled with the other daily
  commands (`docs/operations.md`, «Ежедневные задания»).
- **«Таблица» is the sub-board as rows, and its Excel is the same state.**
  `?view=table` on the sub-board's own address (`sub_board_detail()` →
  `views._render_table()`, `templates/boards/table.html`, the same frame,
  heading, tabs — without their menus — and filter row as the board, whose
  «Доска | Таблица» are two links under the same filter). One read,
  `selectors.build_board_table(board, sub_board, user, filters=…, sort=…,
  cancelled=…, whole_board=…)`: the open cards and **every** completed one (no
  `DONE_LIMIT`), the cancelled under «Отменённые» (`cancelled=1`), the cards
  of every sub-board under «Все поддоски» (`scope=board`, a «Поддоска» column
  right after the code). The board's filters apply as `_filtered()` applies
  them — «Мои», the search, the fields to every row; «Просроченные» and
  «Просрочен этап» describe open work, so under either only open cards remain.
  Columns: code (a real link to `?card=` on the card's own sub-board), title
  (`.user-text.text-clamp-2` with `title`), column (`card_column()`: the
  closing one for a completed card, «Отменена» for a cancelled one),
  исполнители, срок (`includes/due_date.html`), «В колонке», «План выхода
  из этапа», «Отклонение этапа, р.д.» (above), each **live**
  field in order (a list option as its `board-chip--<colour>`), created,
  completed. The order is the board's — sub-board, column, place, the closing
  column newest completion first, the cancelled last — unless `sort` names
  one of `TABLE_SORTS` (`code`, `title`, `column`, `due`, `days`, `stage`,
  `changes`, `created`, `completed`) or `field_<id>` of a live field of this board
  (`parse_table_sort()`; anything else is `''` and draws no arrow): the rows
  are already all read, so they are ordered in Python by those keys alone —
  a list by its option's place, a number as a number, a date as a date, a
  text whatever the case — rows with no value last in both directions, ties
  in the board's order; nothing the address says reaches `order_by()`. A row
  opens its card (`data-row-url`, `clickable_rows.js`). Queries: tabs,
  columns, tasks with cards and statuses, their исполнители, the values —
  none grows with rows, fields or values (`boards/tests/test_table.py`). Not
  live: «Обновлено ЧЧ:ММ» and «Обновить», an ordinary link. Reading the board
  is the right (`can_view_board()`, a 403 otherwise); nothing here writes.
  **Excel** is `&export=xlsx` of the same address — «Excel» in the filter row
  of both views — and the very state the page renders
  (`views._export_table()`, `table_headers()`/`table_cells()`), through
  `xlsx_response(…, typed_dates=True)`: the code, [«Поддоска»], title,
  column, «Статус» («В работе»/«Выполнена»/«Отменена»), исполнители by
  `person_name` joined with commas, срок, «В колонке, дн.» (a number), «План
  выхода из этапа» (a date), «Отклонение этапа, р.д.» (a number), each
  live field (a date, a `Decimal`, a list option's label — «(в архиве)» after
  an archived option —, a text), created and completed as dates; empty is an
  empty cell, never `None` or «—». The file is `<код доски>-<поддоска>-<ГГГГ-ММ-ДД>.xlsx`
  (`views.export_filename_stem()`: Cyrillic spelled in Latin by
  `safe_file_part()`, anything else but letters and digits a «-»;
  `<код>-vse-poddoski` for the whole board), ASCII as every export's.
- **`BOARD_TASK_ASSIGNED` tells the people a card was put on.**
  `notify_board_task_assigned()` is `TASK`-sourced, keyed `task:<pk>` and
  `exclude_actor=True` — putting a card on yourself tells nobody. `create_card()`
  calls it for every исполнитель and `update_card()` for the added ones only,
  inside the card's transaction after the task and its исполнители exist —
  and `move_card()` for the people a column's pins added. One
  notification per assignment, email-eligible, its link `tasks:detail` (→ the
  card); the text names the card («Назначена карточка ZAP-12 на доске
  «<name>»») and the source reads «Доска «<name>» · карточка ZAP-12», never
  the `BOARD` code.
- **Cards are dragged by `static/js/board_dnd.js`, and the browser decides
  nothing.** Loaded on the board page only; Pointer Events (mouse, finger,
  pen — not HTML5 drag and drop, which a touchscreen does not have), every
  listener delegated from `document`, so columns replaced wholesale keep
  working. A mouse drag starts after ~5px (less is the ordinary click on the
  tile's link, and the click that ends a drag is swallowed — only a trusted
  one, so the script's own click on a trigger still gets through); a finger
  needs a ~300 ms press, otherwise the gesture scrolls, and once a card is up
  a non-passive `touchmove` stops the page scrolling under it. The ghost, the
  placeholder, the lit column, edge auto-scroll and Esc are presentation. What
  may move where is the markup the server drew: `[data-card-movable]` with
  `data-card-move-url` on the tile's `<li>` (`can_work` and an open task),
  `[data-column-move]` and `data-column-id` on a working column,
  `[data-column-complete]` on the closing column, and a hidden
  `[data-card-complete-trigger]` only when
  `can_complete_task()` says yes — asked for the whole board in one query by
  `tasks.permissions.completable_task_ids()`, the same rule as a filter. A drop
  in a working column moves the tile at once and posts `column_id` and
  `before_card_id` (the next movable card, or empty for the end); a refusal — a
  column deleted meanwhile among them — or
  a network error puts it back where it was and shows the error in
  `[data-board-message]` (`aria-live`); a drop where it came from posts
  nothing. A drop on the closing column clicks the tile's trigger exactly as
  `attachment_upload.js` clicks its hidden one: the shared modal asks for the
  result (`data-confirm-comment="required"`,
  `data-confirm-comment-name="execution_comment"`) and posts an ordinary form to
  `boards:card_complete`; the dialog's `close` event — fired only by «Отмена»
  or Escape, since a confirm navigates away — puts the tile back. A moved card
  that the drawer is showing is `openCardMoved()`'s: while the live client
  runs (`QualityRealtime.boardLive.isActive`) it does nothing — the move's
  own `board.updated` redraws the drawer, or raises the conflict banner over
  unsaved input; without it, over `qualityUnsavedGuard.isDirty` the message
  asking the user to reload, else `qualityBoardDrawer.refresh()` draws the
  drawer again from the fragment, and only where that script is missing the
  board's own address for that panel (`location.replace()` of
  `data-board-page-url`, never `reload()`: a board drawn in answer to a
  refused POST stands at that POST's URL, and reloading it would post again).
  While a card is in the air, a move awaits the server or the completion modal
  is open, the script holds `data-board-busy` on `[data-board]` and dispatches
  `quality:board-idle` on `document` when it lets go — the live client's one
  signal not to replace the columns under a gesture.
- **`boards:card_move` answers a drag in JSON.** A request carrying
  `X-Requested-With: fetch` — the one header the script sends; `Accept` would
  not do, a browser form POST already accepts `*/*` — gets `200 {"ok": true,
  "column_id", "counts": {column id: number}}` (`selectors.column_counts()`,
  the closing column under its own id), `400 {"ok": false, "error"}` when
  `MoveCardForm` or `move_card()` refuses (a closing column, a column of
  another board or one deleted meanwhile among them — a column of another
  sub-board of the same board is accepted, as «Переместить в…» does, and the
  counts are then the new sub-board's), and
  `403 {"ok": false, "error"}` without the right, still asked before the
  method. Identifiers, counts and the service's sentence only — never
  markup, card text or rights. Without the header the route behaves exactly as
  before; `MoveCardForm.before_card_id` is optional and empty means the end.
- **The board pages work without JavaScript.** `boards/views.py` asks the right
  *before* the HTTP method (a typed-in URL without it is a 403), every mutating
  route is POST only and answers a GET by redirecting to the board, and a
  `BoardError` or an invalid form re-renders the sub-board with the drawer open,
  the bound form and the error beside it — never a 500, never lost input;
  success redirects to the card's own sub-board with `?card=<pk>` (card routes
  stay `/<board>/cards/<card>/…`; creating is `/<board>/<sub_board>/cards/create/`).
  The drawer is chosen by the query string and drawn by the server: `?card=`
  reads, `&edit=1` edits (only while `can_work` and the task is open),
  `?new=<column id>` creates in that working column, `&tab=` picks the tab;
  closing is a link. For
  whoever manages the board the tabs and every column header carry a «⋯» menu
  (`boards/includes/structure_menu.html`: a `<details>` of small POST forms —
  «Переименовать», ← →, «Удалить» through the shared modal with
  `data-confirm-form`; the closing column renames only), «+» beside the tabs
  makes a sub-board and «+ Колонка» after the columns a column; a refusal comes
  back as a message on the sub-board. `static/js/board_menus.js` only closes an
  open menu on a click elsewhere or Esc.
  A closed task's panel is read-only. Tiles are real
  links; `can_work`/`can_manage`/`can_edit_card` decide markup only.
  `static/css/boards.css` is tokens only: one screen (`page-container--fill`),
  every column scrolls down on its own and the row of columns sideways inside
  itself; the drawer lies over the columns (above), and below 760px everything
  else is the ordinary flow.
- **Every board page is one frame, and there is no registry.**
  `templates/boards/layout.html` (as `documents/layout.html` does): on the
  left the boards this user reads — `selectors.build_board_nav(user,
  current_board)`, one query over `readable_boards_q()`, live boards by name
  and «Архив (N)» in a closed `<details>`, the current board highlighted, each
  name `.text-ellipsis` with the full name on `title`, «+» only for
  `can_create_board()` — and on the right the page: a sub-board, «Новая
  доска», «Участники» or the empty state. Both parts scroll on their own
  inside the one-screen chain. The panel is not live. «Свернуть» leaves a
  strip (`static/js/board_nav.js`, `localStorage` in try/catch, a convenience
  only): collapsed by default below 1240px, and an open card changes nothing
  — its drawer takes no width from the columns; without JavaScript it is
  always open. `/work/boards/` (`boards:list`) renders no
  list: it redirects to the sub-board this session opened last (the session's
  `boards_last_sub_board`, written by every sub-board page, never by the
  fragment) while it exists and its board is still read, else to the first
  live board of the panel, else draws the frame with an empty state —
  «Досок пока нет» and «Создать доску» for whoever may create, «Вас пока не
  добавили ни на одну доску» for anybody else. It answers every signed-in
  employee, since it shows nothing they could not see; the menu still offers
  «Доски» only to whoever uses boards, and every board route still answers 403
  to a non-reader.
- **The sub-board page, top to bottom.** The heading (the page's own, not
  live): the name (`.text-ellipsis`), «В архиве», up to
  `MEMBER_PREVIEW_LIMIT` (5) member avatars from `member_preview()` and «+N»
  — a link to «Участники» — «+ Карточка», and the board's «⋯» for every
  reader: «Участники» and «Отклонения» (`boards:deviations`, below); for
  `can_manage` also «Переименовать» (`rename_board()`), «Код доски»,
  «Поля карточек», «В архив», for `can_restore` «Вернуть из архива»;
  `?sub=` brings each redirect back to the tab. Then the tabs, then the filter row (one compact
  `form[data-registry-filter]`, `boards/includes/filters.html` — shared with
  «Таблица» — opening with «Доска | Таблица» and «Excel», «Сбросить» only
  while a filter is set), then
  the columns with the card drawer over them, which take the rest of the screen:
  `.board-page` is a column whose rows do not shrink and whose
  `.board-layout` has a zero basis — an `auto` basis was the panel's full
  height, and the overflow was shared with the rows above, which drew the
  filter row under the tabs when a long card was opened at 1536×864.
- **`rename_board()` is the board's own name**: `can_manage_board()` under the
  board lock, never an archived board, trimmed, required, at most 200; the
  same name stores and publishes nothing, a new one publishes one
  `board.updated(structure_changed)`. `boards:rename` asks the right before
  the method.
- **A board's live blocks are rendered once and shared with the fragment.**
  `_board_context()` builds the context for the page *and* for
  `boards:fragment` (GET, JSON, no-store, `realtime_login_required`, the right
  of the page, per sub-board — `/<board>/<sub_board>/fragment/`, a 404 once
  that sub-board is deleted — the same `card`/`edit`/`new`/`tab`);
  `_board_blocks()` renders each block with its `content_revision()`, and the
  page prints that very markup inside its own containers:
  `[data-live-board-tabs]` (`tabs.html`), `[data-live-board-columns]`
  (`columns.html`, `.board-structure`), the guarded panel in **three
  containers with one fingerprint** — `[data-live-board-panel]` (the
  drawer's heading, `panel.html`), `[data-live-board-card]` (the description
  or the card's form, `card.html`) and `[data-live-board-facts]` (the facts,
  the result or reason and the tools, `facts.html`; both `display: contents`
  in «Описание»'s pane) — `panel_revision` over all three,
  `[data-live-board-comments]` (`comments.html`: the messages with their
  files and «Только файлы»), `[data-live-board-log]` (`log.html`),
  `[data-live-board-checklist]` (`checklist.html`, on «Описание» between the
  description and the facts) and `[data-live-board-followers]`
  (`followers.html`, «Подписчики», below the tools). The blocks are rendered by `views._render_block()` — the
  context plus `request`, `user` and the CSRF token, **without** the context
  processors (a `RequestContext` per block ran the bell's two queries seven
  times); only the page around them is rendered with them. The fragment adds `chat_count`/`files_count` (beside «Чат» and «Только
  файлы»), `chat_mode`, `drawer_html`
  (`drawer.html`: the drawer around those blocks, with the tab strip and the
  chat's form), and `panel`, `card_id`, `task_id`, `tab`, `page_url`,
  `fragment_url`, `reset_url` — what `board_drawer.js` opens a card with. The
  filter row stands between the tabs and the columns and is in no block. The
  tabs and the columns are read-only and replaced wholesale whenever their
  fingerprint moved — a card, or a tab or a column created, renamed, moved or
  deleted — **never while `[data-board]` carries `data-board-busy` or one of
  their menus is open**: the refresh is deferred and refetched once on
  `quality:board-idle` or when the menu closes (a capturing `toggle`
  listener), never applied stale. The guarded panel holds forms and is
  guarded like the act work tab: unchanged fingerprint → nothing; changed and
  clean → the three containers replaced; changed with unsaved input in any
  → the conflict banner, typed text kept. «Чат» and
  «Лог» are read-only and replaced whenever their own fingerprint moved («Чат
  (N)» set with its block); no message and no journal entry is in the guarded
  panel, so neither moves `panel_revision` or raises the banner, and the
  chat's form is in no block, so a message being typed is never redrawn. The
  card's «Чек-лист» is the same kind of block (buttons and links only):
  replaced whenever `checklist_revision` moved — a tick never raises the
  banner over an edit — except while one item's «Изменить» form
  (`[data-checklist-edit]`) is in it, which defers it like a menu.
  «Подписчики» are read-only and replaced whenever `followers_revision`
  moved, outside the guarded panel, so a new follower — the colleague a
  message mentions follows the card — never raises the banner over a result
  being typed. A
  page whose panel holds input that is not stored — a bound form after a
  refusal, a refused result — says `data-panel-holds-input="true"` and takes
  its panel fingerprint from a clean render, exactly as the protocol page
  does. The fragment URL and the banner's reload address are built by the
  server from the drawer actually shown (`data-board-fragment-url`,
  `data-board-page-url`), never from the address bar; `realtime/boards.js`
  reads them, and the fingerprints, off `[data-board]` on every request,
  finds the drawer's blocks anew each time, drops an answer fetched for an
  address the page no longer shows and fetches again, and on
  `quality:board-drawer` resets its dirty flag and refreshes. A tile carries
  `data-task-id` and the heading its task's id, so a `task.*` event refetches
  only a board that shows that task. A card moved to another sub-board is a
  `board.updated(card_moved)` of the board, so the readers of both sub-boards
  refetch: it leaves the old one's columns and appears in the new one's, and
  an old page holding it open redraws its heading with «Карточка перенесена
  на поддоску «…»» and a link — the guarded rule as ever (clean → replaced,
  unsaved input → the banner), the drawer never navigating by itself.
- **A board's own card fields («Поля карточек») are the board's, shared by
  its sub-boards.** `BoardField` (board `PROTECT`, `related_name='fields'`,
  name ≤ 60, `kind` `TEXT`/`NUMBER`/`DATE`/`SELECT`, `position`,
  `show_on_tile`, `is_archived`), `BoardFieldOption` (a list's choice: field
  `CASCADE`, label ≤ 60, `color` from the closed `BoardFieldColor` — gray,
  blue, green, yellow, orange, red, purple, teal, a check constraint —
  `position`, `is_archived`) and `BoardCardFieldValue` (card `CASCADE` —
  cards are never deleted —, field and option `PROTECT`; `value_text` ≤ 500,
  `value_number` `Decimal(18, 4)`, `value_date`, `option`):
  `unique_board_card_field_value` per card and field, and
  `board_card_field_value_exactly_one` — exactly one value column filled, a
  text never `''`. An empty value is **no row**. Which column a kind fills is
  `KIND_COLUMNS`, checked by `clean()` and the services. At most
  `services.MAX_FIELDS` (20) live fields per board and `MAX_OPTIONS` (30)
  live options per field; a field's name is unique on its board, archived
  ones included, compared by `casefold()` as sub-board names are; option
  labels likewise within their field. **What a value names is archived,
  never deleted**: `delete_field()`/`delete_option()` refuse one with
  values (the `PROTECT` is the database's word), `update_field()` refuses to
  change the kind of a field with values (a list turned into another kind
  while unused loses its options), and an archived field or option is
  offered nowhere and drawn on no tile but keeps its values, which
  «Описание» shows marked «(в архиве)». The setup is
  `create_field()` (a list with its `(label, colour)` options in one call —
  options for another kind are refused), `update_field()` (name,
  `show_on_tile`, kind), `move_field()`, `archive_field()`/`restore_field()`
  (within the limit), `delete_field()`, and `create_option()`,
  `update_option()`, `move_option()`, `archive_option()`/`restore_option()`,
  `delete_option()`: the manager's (`can_manage_board()`, one board lock,
  never an archived board, «Поля карточек настраивает владелец доски или
  администратор.»), each success one `board.updated(structure_changed)` and
  the sub-boards' `updated_at` touched for the sync revision, the same
  values again — or archiving what is archived — nothing. **Values** come
  through `create_card(field_values=…)`/`update_card(field_values=…)`
  (`{field id: raw value}`; `None` touches no field, a field left out is
  left as it is): `_clean_field_values()` refuses a field of another board
  (or one deleted meanwhile), skips an archived one whatever was sent, and
  parses by kind — text trimmed, ≤ 500; a number with a comma or a point,
  spaces between groups allowed, no exponent, at most 14 digits before the
  comma and 4 after; an ISO date; a live option of this very field, or the
  archived one the card already holds sent back unchanged — and a refusal is
  `FieldValueError` (a `BoardError` naming the field, with `field_id`, so
  the form puts it beside that input) before anything is written. A change
  of values is part of the edit: the same version step, the same
  `card_updated`, the same `EDITED` entry (`custom`/`custom_fields`); an edit
  that changes no value stores nothing. **The page**
  (`boards:fields`, `templates/boards/fields.html`, in `boards/layout.html`)
  lists the fields in order — name, «В архиве», kind, «на плитке», how many
  cards hold a value — and a list's options as chips; every reader of the
  board reads it, whoever manages it gets ← →, «В архив»/«Вернуть»,
  «Удалить» (unused only, the shared modal), «Изменить» (name, kind while
  unused, «Показывать на плитке», and each option's label, colour, ← →,
  archive, delete, «+ Вариант») and «+ Поле» (name, kind, option rows —
  `option_label`/`option_color`, «+ Вариант» posting the form back with one
  more row without JavaScript, `static/js/board_fields.js` cloning the row
  `<template>` with it). Every route asks `can_manage_board()` before the
  method, a GET changes nothing, a refusal is a message on the page; the
  board's «⋯» links there for a manager. **Display** reads
  `selectors.board_fields()` (one query, the options one prefetch) and
  `card_field_rows()` (the values of every card on the page, the panel's
  too, one query); `describe_field_value()` words a value — a date
  `ДД.ММ.ГГГГ`, a number by `format_number()` (no trailing zeros, digit
  groups apart by a no-break space, a decimal comma), a list option as its
  chip — and `attach_field_values()` gives each card `field_values` (all it
  holds, in the fields' order, for «Описание») and `tile_values` (the first
  `TILE_FIELD_LIMIT` (4) of those with `show_on_tile` and nothing archived:
  a chip, or «Имя: значение» in `.text-ellipsis` with the whole on
  `title`). `CardForm` adds the live fields after the standard ones
  (`field_<id>`, raw text: a text input, `inputmode="decimal"`,
  `type="date"`, a `FieldOptionSelect` whose options carry
  `board-option--<colour>` and «●» — a native `<option>` holds no markup);
  a refused POST keeps every value typed. The eight colours are token pairs
  declared once at the top of `static/css/boards.css`
  (`--board-color-<code>-bg`/`-text`, with the three `--board-light-*` of the
  traffic light the only hex values there), drawn
  through `.board-chip--<code>`. The columns block carries
  `data-fields-stamp` (`selectors.fields_stamp()`, read off the fields in
  memory), so its fingerprint moves with any setup change as well as with a
  value a tile shows. Filters and search by field are not there yet.
- **A wrong card is cancelled, never deleted.** `cancel_card()` locks board →
  card → task, asks `can_cancel_card()` after the locks and calls
  `tasks.services.cancel_board_card_task()`: a `BOARD` task in `IN_PROGRESS`
  only, a non-blank reason required, `CANCELLED` with
  `cancelled_at`/`cancelled_by`/`cancellation_reason`, `completed_by` and
  `execution_comment` untouched, `updated_at` listed, `emit_task_updated`. The
  card leaves every column (`card_column()` already says so), its panel by
  `?card=` reads the reason, and «Задачи» puts the task in «Архив» by
  `is_final`. «Отменить карточку» is the shared modal with the required
  comment posted as `cancellation_reason` to `boards:card_cancel` (the right
  asked before the method). Its исполнители and followers
  (`card_audience(author=False)`) hear of it in the bell only —
  `notify_board_task_cancelled()` (`BOARD_TASK_CANCELLED`, `TASK`-sourced,
  keyed `task:<pk>:cancelled`, `exclude_actor=True`), called inside the
  transaction after the cancellation; the text names the board, the reason
  stays on the card.
- **`Board.status` is a shelf, like `SmkSource.status`.** `ACTIVE`/`ARCHIVED`
  plus `archived_at`/`archived_by`; `archive_board()` (`can_manage_board()`,
  under the board lock) refuses a board with any open card — «Сначала
  завершите или отмените открытые карточки: N» — or any request still `NEW`
  in «Входящие» («Сначала разберите новые заявки…»), so the shelf never hides
  work in progress, and `restore_board()` (`can_restore_board()`) puts it back
  as it was. Every board write refuses an archived board before its right
  (`_refuse_archived()`, «Доска в архиве — изменить её нельзя.»), and every
  board route of a write answers 403 before the method; completing a task is
  the task's own rule and is not a board write. The page stays at its address
  with «В архиве»; the left panel lists it under «Архив (N)». «В архив» /
  «Вернуть из архива» are shared-modal triggers in the board's «⋯» menu of
  the heading, which is not live.
- **The board filters are one parse — and they filter tiles.** A subtask is
  no tile (`_column_tasks()`): «Мои», the search and the fields never bring
  a card to the board because of its subtask. `selectors.parse_board_filters(params,
  fields)` reads `mine=1` (I am an исполнитель), `overdue=1` (an open task
  past its срок), `stale=1` («Просрочен этап» — the red lights, above), `blocked=1`
  («Заблокированные», below), `q` and the field filters into a
  `BoardFilters`, and
  `build_board_state(filters=…)` and `column_counts(sub_board, …, filters)`
  apply them per sub-board — the closing column takes `mine`, `q` and the
  field filters, never `overdue`, `stale` or `blocked` — so the page, its fragment
  and a drag's JSON counts are filtered alike and every count is the filtered
  number. `q` is a substring of the title, the card's code («ZAP-12», a bare
  «12») or the value of a live text field («3-1579»). A **field filter** is one
  parameter family per field of the board, keyed by the field's id: a list
  `f_<id>=<option id>` (several are «or»; `f_<id>=none` is «не задано», the
  cards with no value, alone or beside options), a date `f_<id>_from` /
  `f_<id>_to` (ISO, inclusive), a number `f_<id>_min` / `f_<id>_max`
  (inclusive, read exactly as a card's value — `services._parse_number()`,
  the comma included), a text `f_<id>=<substring>` (whatever the case);
  fields are «and» with each other and with `mine`/`overdue`/`q`. Only a live
  field of *this* board is read (`fields` are `board_fields()`), so an
  unknown id, another board's field, an archived field, an option of another
  field, a date or a number that does not read are **dropped without a word**
  — absent from `query`, filtering nothing, never a 400 or a 500: the filter
  is a convenience of the address, not a rule. An archived *option* of a live
  field still filters (cards keep holding it); the form offers it only while
  it is chosen. Each `FieldFilter.condition()` is an `Exists()` (`~Exists()`
  for «не задано») over `BoardCardFieldValue` inside the tasks' own query, so
  the page costs the same number of queries with 0, 1 or 5 of them
  (`boards/tests/test_field_filters.py`), and `query` writes them in the
  fields' order — `mine`, `overdue`, `stale`, `q`, then each field's parameters, the
  options in their own order — so an address never shifts by itself and
  parsing it gives the same filter back. `_board_context()` reads the fields
  once, for the parse and for the page; a redirect or a drag's answer reads
  them only when the query names an `f_…` (`views._request_filters()`). It
  parses `request.GET` on a POST too, because every
  board URL the page draws carries `filter_query`: tile links, the panel's
  links and form actions, the drag's move URL, the fragment URL and
  `data-board-page-url`, so redirects after a POST land on the same filtered
  board. The form is `form[data-registry-filter]` of `registry_tools.js` under
  the tabs, with no memory; «Мои», «Просроченные», «Просрочен этап» and
  «Заблокированные» are tick boxes in one «Показать» menu
  (`<details data-board-menu data-registry-keep-open>`, «Показать · N» for N
  ticked — `BoardFilters.flag_count`), because four boxes in a row pushed the
  search and «Поля» onto a second line at 1536; «Поля» in it — only while the board has a live
  field — is a `<details data-board-menu data-registry-keep-open>` over the
  columns (`selectors.describe_field_filters()`: a list's tick boxes with
  their colour chips and «не задано», «с»/«по», «от»/«до», a text box); a
  tick or a date applies at once, a number or a text after the pause
  (`data-registry-delayed`), and `registry_tools.js` reopens the panel and
  puts the caret back after the reload; «Применить» is the no-JavaScript
  path. The button reads «Поля · N» for N filtering fields, and under the row
  a chip per filtering field («Приоритет: Высокий, Средний ×», «Срок
  изготовления: по 30.11.2026 ×») whose «×» is the same address without that
  field (`BoardFilters.without_field()`; `board_drawer.js` keeps its `card`/
  `tab` current, as for «Сбросить»). «Сбросить» drops every filter and keeps
  the open card. The panel card is found whatever the filter says. The
  fragment drops a filter of a field archived or deleted meanwhile like any
  other, and the page keeps working. A drag under a
  filter posts the next *visible* card as `before_card_id`; `move_card()`
  places the card before it in the full column.
- **A card is found by a text field's value everywhere it is found by its
  code.** `tasks.selectors.board_field_value_filter(term)`, beside
  `board_card_code_filter()`, is the one rule: an `Exists()` of a
  `BoardCardFieldValue` of a **live** `TEXT` field whose value contains the
  term (whatever the case), on a `BOARD` task — not a number, a date or an
  option (the field filters find those), never an archived field. The board's
  `q` (`card_search_q()`), «Задачи»' «Источник» (`_source_search_filter()`)
  and the topbar search (`dashboard/search.py`) all call it inside their own
  readable queryset, so a card of a board one is not on is never found by a
  value, and none of them costs a query more.
- **`BoardCard.version` stops a silent overwrite.** It grows by one with every
  `update_card()` that stored something, and only then — a move or a
  completion does not touch it. The edit form posts it back as a hidden
  `version`; `update_card(expected_version=…)` compares it under the locks and
  refuses a mismatch with `StaleCardError`, and the view re-renders the edit
  panel with what was typed, the error and «Открыть текущую версию» in a new
  tab. `expected_version=None` (a call that is not a form) skips the check.
- **«Чат» is a record of comments, not a chat engine.** `BoardCardComment`
  (card, author, text — empty only beside a file —, `created_at`; `PROTECT`
  both ways, indexed on `(card, created_at)`) has no edit and no delete, and
  no reactions or «typing»; it may carry files (`BoardCardFile`, below), and
  the people it names with «@» are its `mentions` (below).
  `post_card_comment()` locks board → card, asks
  `can_comment_card()` after the locks — `can_work_on_board()`, so an active
  member or an administrator and never on an archived board, whatever the
  task's state — strips the text, refuses it empty or over
  `COMMENT_MAX_LENGTH` (4000), and in the same transaction notifies the
  card's audience (`selectors.card_audience()`: исполнители, author,
  followers) except the writer and the mentioned
  (`notify_board_card_comment()`: `BOARD_CARD_COMMENT`, `TASK`-sourced, keyed
  `board_comment:<pk>`, bell only, the text naming the board and never the
  message) and publishes `board.updated(comment_added, card_id)`; the log
  carries identifiers only. Reading is reading the board. «Чат» draws the
  messages oldest first (`person_initials`, `person_name`, time, `.user-text`
  through `board_text.with_mentions`) and, for a writer, a `form[data-hotkey-submit]` pinned
  below them, to `boards:card_comment` (right before the method; success →
  `?card=…&tab=chat` with the filter, refusal → the drawer with the text and
  the error). A tile shows the
  count when it is above zero — a subquery annotation of `_board_tasks()`, so
  no query per tile. The panel reads only the newest
  `selectors.COMMENTS_LIMIT` (100) messages — sliced in the query, newest
  first, then reversed — and counts the rest from that same annotation, so a
  long discussion is still one query; «Показать ранние (N)» is the panel's own
  address plus `comments=all` (`all_comments_url`, filter kept), which
  `_board_context()` reads for the page and the fragment alike and carries on
  `data-board-fragment-url`/`data-board-page-url`. The message form carries
  nothing else — no `execution_comment`, no carry — and `card_comment()`
  parks nothing. **The messages are a live block of their own and touch
  nothing else**: `[data-live-board-comments]` (`comments.html`, its own
  `comments_revision`, always replaced) and the form below it, which is in no
  live block; no message is rendered inside the guarded panel, so
  `panel_revision` never moves with a message and a message never raises the
  conflict banner over a result or an edit, and the form is never redrawn, so
  a message being typed survives every refresh. `boards.js` keeps a reader at
  the bottom of the list there and leaves one who scrolled up where they
  were; `board_drawer.js` opens the list at its newest message when «Чат» is
  shown.
- **A card's files are attached to a message of its «Чат» — the board's own
  files, not the task's.** `BoardCardFile` (card and message `PROTECT`,
  `related_name='files'` on both; `uploaded_by`; `file` under
  `boards/files/<card_id>/<uuid>.<ext>` — never the browser's name;
  `original_name`, `size`, `content_type`, `created_at`; `deleted_at`/
  `deleted_by`). Whoever may write in the chat may attach (`can_comment_card()`
  — an open or a closed card alike, never an archived board), at most
  `MAX_FILES_PER_MESSAGE` (10) per message, each checked by the one policy
  (`ecosystem.attachments`: extension and size), with no second copy of it.
  `post_card_comment(files=…)` refuses before writing anything — no row, no
  file — writes the files before their rows, and removes the files it wrote
  if anything after fails; a message is text, files or both, never neither
  («Напишите сообщение или прикрепите файл.»). It is still one
  `comment_added` and one notification per person per message, naming no
  file. `delete_card_file()` — `permissions.can_delete_card_file()`: who
  uploaded it while still an active member, or `is_act_admin()`; never on an
  archived board — locks board → card → file, keeps the row as a tombstone
  (`deleted_at`/`deleted_by`, `file` emptied), removes the file from the disk
  `on_commit`, touches the card's `updated_at` (the `boards` sync revision)
  and publishes one `board.updated(file_deleted)`; deleting twice stores and
  publishes nothing. «Лог» writes nothing about files: it *reads* them —
  «Добавлен файл «X»», a deleted one «(удалён)». Served only by
  `boards:file_download` (`/<board>/cards/<card>/files/<file>/`, an
  attachment) and `boards:file_preview` (`…/preview/`, inline, only `.png`,
  `.jpg`, `.jpeg`, `.webp`, the type from the extension — `PREVIEW_IMAGE_TYPES`
  — never the stored `content_type`, with `nosniff` and
  `Content-Security-Policy: sandbox`): the row is found through the card in
  the address, the right is `can_view_board()`, and a refusal, another card's
  file, a deleted and a missing one are the same 404; the log line carries
  identifiers and the size only. `boards:file_delete` (POST, the reading right
  as a 404 and the delete right as a 403 before the method, a GET changes
  nothing). **In «Чат»** a message's images are thumbnails (the preview,
  bounded height, the full size in a new tab), any other file a row (a badge
  by its type, the name `.text-ellipsis` with `title`, the size, «Скачать»),
  «×» for whoever may delete it through the shared modal, a deleted one grey
  «Файл удалён». The attachments a card's task got before stage 19
  (`TaskAttachment`) stand among the messages by time — «добавлен файл к
  задаче», downloaded through `tasks:download_attachment`, removed by
  `can_delete_task_attachment()` through `tasks:delete_attachment` — nothing
  is copied or migrated. «Все сообщения | Только файлы · N» above the list
  (`&chat=files`, `views.parse_chat_mode()`): both lists are in the comments
  block, the chat section's `data-board-chat-mode` says which is shown, the
  server draws it and `board_drawer.js` switches it in place like a tab;
  «Только файлы» is every live file of the card — the chat's and the
  task's — newest first, who, when and «К сообщению» (the row's anchor, every
  message asked for when it is older than those shown). A tile shows «📎 N»
  (live chat files plus the task's attachments) beside «💬 N». **The form**
  (`multipart/form-data`, `boards:card_comment`): without JavaScript an
  ordinary `input type=file multiple`; `static/js/board_chat_files.js`
  (delegated, a `window.qualityFragments` initialiser, the selection written
  into that same input through `DataTransfer`) adds «📎» picks to the ones
  before, files dropped on «Чат», an image pasted into the text (Ctrl+V of a
  screenshot → `скриншот-ГГГГ-ММ-ДД-ЧЧММСС.png`; a clipboard that also holds
  text is left to the text) and a chip per chosen file with «×» — and
  checks nothing. A refusal comes back with the text and the message plus
  «Выберите файлы заново.» — a browser keeps no file choice across a page.
  The form is in no live block, so chosen files survive every refresh. Files
  of boards are not in the documentation's «Вложения»
  (`documents/references.py`): a later source.
- **A card's «Чек-лист» is a working list, not a record.**
  `BoardCardChecklistItem` (card `PROTECT`, `related_name='checklist'`, text
  ≤ `CHECKLIST_TEXT_MAX_LENGTH` (200), `position`, `is_done` with
  `done_by`/`done_at`, `created_by`/`created_at`), at most
  `MAX_CHECKLIST_ITEMS` (50) per card. `add_checklist_item()`,
  `rename_checklist_item()`, `toggle_checklist_item(done=…)` (the state asked
  for — the checkbox posts it — `None` flips), `move_checklist_item()` (↑ ↓,
  `'up'`/`'down'`) and `delete_checklist_item()` — a real delete, positions
  renumbered 1, 2, 3, … — each one `atomic()` block locking board → card →
  task and asking, after the locks, an archived board (refused first),
  `can_work_on_board()` and an `IN_PROGRESS` task:
  `permissions.can_edit_checklist()` is that rule. Text trimmed, required,
  bounded. The same text, the same tick, a move past the edge store and
  publish nothing; any other write touches the card's `updated_at` (the
  `boards` sync revision), writes one `CHECKLIST` journal entry (none for a
  reorder) and publishes one `board.updated(checklist_changed, card_id)`.
  Completing a card asks nothing of its list (obligatory items do not
  exist). On «Описание», right under the description (the drawer's
  `.board-drawer__pane` is that tab's one scrolling body; the stylesheet
  orders the list after the description text or the card form):
  `[data-live-board-checklist]` (`checklist.html`, «Чек-лист 2/5», items
  struck through when done with who and when on `title`, ↑ ↓ «Изменить» «×»
  for whoever may change it), `checklist_html`/`checklist_revision` in the
  fragment, outside the guarded panel; «Добавить пункт» below it is in no
  block. Every control is an ordinary POST form to `boards:checklist_add` /
  `_rename` / `_toggle` / `_move` / `_delete` (the right before the method,
  a GET changes nothing, a refusal of add or rename comes back with the text
  and the message, the others as a message); «Изменить» is
  `&edit_item=<id>` — the page's and the fragment's addresses keep it — and
  «×» the shared modal (`data-confirm-form`). `static/js/board_checklist.js`
  posts the checkbox through `fetch` (`X-Requested-With: fetch`; JSON
  `{"ok", "item_id", "is_done", "done", "total"}`, 400/403 `{"ok": false,
  "error"}`), ticks at once and puts the tick back with the server's
  sentence in `[data-board-message]` on a refusal. The tile shows «☑ 2/5»
  (green when complete) and «Таблица» and its Excel a «Чек-лист» column
  («2/5», empty without items) after «В колонке».
- **«Подзадачи» are cards inside a card — one level.** A subtask is a real
  `BoardCard` with `parent` (self, `PROTECT`, `related_name='subtasks'`): its
  own number from the board's one series (`_next_number()` — «ZAP-12» the
  card, «ZAP-13» its subtask, «ZAP-14» the next card), its исполнители,
  срок, description, «Чат» with files, «Чек-лист», «Лог», followers and its
  own `BOARD` task in «Задачи». It stands on its card's sub-board
  (`sub_board` follows the card's, a cross-sub-board `move_card()` of the
  card moves its subtasks in the same transaction), in **no column**
  (`board_subtask_no_column`: `parent IS NULL OR column IS NULL`), and
  `position` is its place in the card's list. **One level**: a subtask has no
  subtasks — `BoardCard.clean()` (also: not itself, not a card that has
  subtasks, the parent's board and sub-board) and the services say it; a
  check constraint cannot read another row, so the database does not. At
  most `models.MAX_SUBTASKS` (50) per card, cancelled ones included, refused
  for the whole request. `boards.0019` added the column and the constraint
  and classified nothing; its reverse drops both.
  **Where they are not — one point each side**: `selectors._column_tasks()`
  (every `BOARD` task but a subtask's) is what the columns, their counts
  (`build_board_state()`, `column_counts()`, a drag's JSON), the board's
  filters — «Мои», the search, the fields, «Просрочен этап» — and «В колонке с»
  start from, and `services._in_column_q()` keeps subtasks out of a column's
  positions, renumbering and «удалить колонку»; `_apply_column_entry()` is
  called only for a card created in or moved into a column, never for a
  subtask. The
  filters describe the **tiles**: a subtask that is «Мои» under a card that
  is not shows nothing on the board — «Мои подзадачи» are «Задачи» →
  «Мои». **Where they are**: «Задачи» (an ordinary `BOARD` task, «Источник»
  «Доска «X» · ZAP-13 · подзадача ZAP-12» — `tasks.permissions` joins
  `board_card__parent`), the registry's and the topbar's search by code and
  by a text field (the cards' own rules), the card's «Подзадачи» and the
  subtask's own drawer `?card=<pk>` (`tasks:detail` leads there).
  **Services**: `create_subtask(parent, *, actor, title, assignees=None,
  due_date=None, description='', field_values=None)` — board → card → task
  locks, never an archived board, `can_add_subtask()` (whoever works on the
  board, an open card that is no subtask); `assignees`/`due_date` are what
  the form sends, and `None` is the card's own (its исполнители still active
  members, its срок) — an empty list is refused as by `create_card()`;
  `create_subtasks_from_list(parent, *, actor, text)` («Добавить списком»:
  one non-empty line — one subtask with the card's people and срок, a long
  line or the limit refuse the whole list, one transaction, one
  `board.updated` for it); `checklist_item_to_subtask(item, *, actor)` («В
  подзадачу»: the item's text, the item deleted, the card's `CHECKLIST`
  `to_subtask` and `SUBTASK` `added` entries in one transaction). They share
  `_new_card()` with `create_card()` — the row, the field values,
  `create_board_card_task()`, `CREATED` — and every subtask's исполнители
  get `BOARD_TASK_ASSIGNED` («Назначена подзадача ZAP-13 карточки ZAP-12 на
  доске «X»», by mail as for a card). Everything else is the card's own
  service and works for a subtask — `update_card()`, `complete_card()`,
  `reopen_card()`, `cancel_card()`, «Чат», files, «Чек-лист» — except
  `move_card()`, which refuses it («Подзадачу не переносят по колонкам»).
  A subtask's change is `board.updated` with **its own** `card_id` and the
  usual codes: the live client refetches its board's fragment on every
  `board.updated` of the board, whatever the card, so the parent's open
  drawer hears of it with no new code. **Closing a card with open subtasks
  is allowed** — they stay in work with their own исполнители — and the
  archive refuses a board while any subtask is open (`_open_card_count()`
  counts every `BOARD` task), as `remove_board_member()` refuses the
  исполнитель of an open subtask. A срок later than the card's is a warning
  («Позже срока карточки ZAP-12: 30.10.2026» beside the date of «+
  Подзадача» and of a subtask's edit form, `static/js/board_subtasks.js`,
  «позже срока карточки» in the list and the facts), never a refusal.
  **«Все подзадачи выполнены»**: when a subtask's closing (completed or
  cancelled) leaves none of the card's subtasks open, at least one of them
  is completed and the card is still `IN_PROGRESS`, its author and
  исполнители — not whoever closed it — get `BOARD_SUBTASKS_DONE`
  (`notify_board_subtasks_done()`: «Все подзадачи карточки ZAP-12
  выполнены», `TASK`-sourced on the card's task, keyed
  `task:<pk>:subtasks_done:<the closing's time>`, so a subtask reopened and
  closed again asks again; bell only). A question — the card is never
  closed by itself. **The panel**: a card's «Подзадачи» tab is the live
  block `[data-live-board-subtasks]` (`subtasks.html`, read-only): «1 из 3
  выполнено» and a `<progress>` (a cancelled subtask counts in neither
  number), the rows — the open ones in their order, then the closed ones —
  each the code (a `[data-board-drawer-link]` that `board_drawer.js` opens
  through the fragment), the title (`.user-text.text-clamp-2` with `title`),
  исполнители as avatars, срок (`includes/due_date.html`), the status and
  `data-task-id`; «Скрыть выполненные» is `&subtasks_done=hide`, drawn by the
  server and kept by every address the page builds. Below it, in no block:
  «+ Подзадача» (`SubtaskForm`, prefix `subtask`: the title, the срок and
  «Исполнители» in a `<details>`, both starting from the card's) and
  «Добавить списком» (a `<details>` with a textarea) — ordinary POST forms
  to `boards:subtask_create`/`subtask_create_list`, the right before the
  method, a GET changes nothing, a refusal comes back on the tab with what
  was typed. «Описание» of a card shows only «Подзадачи: 1 из 3», a link to
  the tab (`[data-live-board-subtask-summary]`); a subtask's heading says
  «Подзадача карточки ZAP-12 · <title>» with a link that opens the card, its
  facts «Карточка» instead of «Колонка» and no «Переместить в…». The list,
  that line and the warning of «Завершить» are **one read-only block in
  three containers with one fingerprint**, `subtasks_revision`
  (`subtasks_html`, `subtask_summary_html`, `subtask_warning_html`,
  `subtask_warning_text`, `subtasks_count` in the fragment), outside the
  guarded panel: the guarded fingerprint is taken from a render without the
  open-subtask warnings (`subtask_fingerprint`), so a subtask completed by a
  colleague moves «Подзадачи» and the tile's «⧉ k/n», never
  `panel_revision`, and never raises the banner over a result being typed;
  the client sets the warning, «Подзадачи (k/n)» and the cancel dialog's
  sentence (`data-confirm-base-text` + the warning) with the block, and a
  `task.*` event of a task in the list refreshes the page. **The warning**
  «Открыто подзадач: 2 (ZAP-13, ZAP-15). Они останутся в работе…» is above
  «Результат» in «Завершить» (links to them), in the dialog of a tile dropped
  on the closing column (`data-confirm-text` from the server: the open
  subtasks' numbers are a `StringAgg` subquery of the tiles' own query,
  `selectors.open_subtask_numbers()`) and in «Отменить карточку» — nothing
  is refused. **The tile** shows «⧉ 1/3» beside «☑» and «📎»
  (`subtask_annotations()`, two subqueries of the tiles' query; green when
  every one is done). **Queries**: the list is two (the subtasks with their
  tasks, cards and statuses; their исполнители), at 0, 1 or 20 subtasks
  alike; «+ Подзадача» offers the members the panel's readers query has
  marked (`is_member`), no query of its own; a subtask's panel names its card
  through the panel's own query (`board_card__parent`, its срок a subquery).
  **«Таблица»** has «Подзадачи» (`subtasks=1`, off by default): each card's
  subtasks right under it — the same states as the cards (the cancelled
  under «Отменённые», only the open under «Просроченные»/«Просрочен этап») —
  indented, with a «Родитель» column after the code, no column and no time
  in one; sorting orders the cards and their subtasks stay under them; one
  query more. Its Excel holds the same rows with «Родитель» (empty for a
  card). **Not done on purpose**: deeper nesting, a subtask in a column,
  «отвязать» or «сделать подзадачей» an existing card, closing the card by
  itself, subtasks on another board, the card's fields summed over its
  subtasks.
- **Who hears of a card is `selectors.card_audience()`.**
  `card_audience(card, task, *, assignees, author, subscribers)`: the
  исполнители, the card's author and its followers, each part optional,
  narrowed to active employees who still read the board
  (`permissions.board_readers_q()` — full access or a membership; a
  superuser without a profile is no employee) — one query, each person
  once. A message notifies all three (minus the writer and the mentioned),
  a cancellation the исполнители and followers, a completion
  (`complete_card()` → `notify_board_card_completed()`:
  `BOARD_CARD_COMPLETED`, «Карточка ZAP-12 выполнена», `TASK`-sourced, keyed
  `task:<pk>:completed:<completed_at>` so a completion after a reopening
  says so again, `exclude_actor=True`, bell only) the followers and the
  author — for a **subtask** its followers only (`author=card.parent_id is
  None`): the people of the card hear «все подзадачи выполнены» once, and a
  «Подзадача … выполнена» each time would only be noise. Following is `BoardCardSubscription` (card, user, `created_at`;
  `unique_board_card_subscription`), written by
  `toggle_card_subscription(card, actor, subscribe=None)`: any reader of a
  live board (`can_follow_card()`), a closed card included; the state asked
  for — the button posts it — or `None` flips; personal, so no event and no
  journal entry. `remove_board_member()` deletes the person's subscriptions
  on the board in its transaction. The panel heading carries «Следить» / «Вы
  следите» (`boards:card_subscribe`, an ordinary POST form, the reading
  right before the method); «Описание» lists «Подписчики».
- **«@» in «Чат» calls a colleague without making them an исполнитель.**
  The chat's form (`form[data-board-mentions]`) carries «Упомянуть» — a
  `<details>` of checkboxes, one per reader of the board but the writer,
  each `mention=<id>`; `static/js/board_mentions.js` (delegated, a
  `window.qualityFragments` initialiser) hides it and reads it as the list
  «@» opens: filtered by what is typed, ↑ ↓ Enter/Tab or a click write
  «@Имя Фамилия» and a hidden `mention`, Esc closes, a name deleted before
  sending drops its `mention`. `post_card_comment(…, mentions=…)` keeps only
  readers who are active employees (`board_readers_q()`), never the writer,
  and drops any other id without a word; it stores `BoardCardCommentMention`
  (comment, user, `unique_board_comment_mention`) and makes each mentioned
  person a follower, in the message's transaction. One notification per
  person per message: the mentioned get `BOARD_CARD_MENTION` («Вас упомянули
  в карточке ZAP-12 на доске «X»», keyed `board_comment:<pk>`, bell and mail,
  the message never repeated) and not `BOARD_CARD_COMMENT`; the writer gets
  nothing. `board_text.with_mentions` escapes the message first and then
  wraps the exact «@Имя Фамилия» of the people really mentioned in
  `.board-mention` (the longest name first) — `<script>` in a message or a
  name stays text — and the mentions are one prefetch for all the messages
  shown.

- **A card's срок moves only with a reason, and the moves are kept.**
  `references.DeviationReason` («Причины отклонений», Django Admin only) is
  the reason list; an inactive one is offered nowhere and still reads in the
  history. `BoardCard.original_due_date` is the срок the card or subtask was
  created with (`_new_card()`), NULL on the cards older than `boards.0020` —
  their first срок is not known and nothing is invented («—»).
  `BoardCardDueChange` (card `PROTECT`, `related_name='due_changes'`,
  `old_due`/`new_due`, `reason` `PROTECT` and nullable, `comment` ≤
  `DUE_COMMENT_MAX_LENGTH` (500), `changed_by`, `changed_at`, indexed on
  `(card, changed_at)`) is append-only, written only by `update_card()`:
  when the срок differs from the stored one it asks `due_reason_id` (an
  active reason; missing or unknown → `DueReasonError`, a `BoardError` the
  view puts on «Причина переноса», before anything is written — the whole
  edit is refused) and an optional `due_comment`, writes one row in the
  edit's transaction and adds `due_reason_id` (never the comment) to the
  `EDITED` entry's `details`. A срок set where there was none needs no
  reason (`reason` NULL; a card's срок is required, so today it never
  happens on a card) and removing one is refused by «Укажите срок» first; a
  reason sent with an unchanged срок is ignored. The card's author,
  исполнители and followers but the editor are told
  (`notify_board_due_changed()`: `BOARD_DUE_CHANGED`, «Срок карточки ZAP-12
  перенесён на 30.10.2026», `TASK`-sourced, keyed `due_change:<pk>`, bell
  only, neither the reason nor the comment in the text). The edit form
  (`CardForm(editing=True)`) carries «Причина переноса» (the active reasons
  in `display_order`) and «Комментарий к переносу» in
  `[data-due-reason]` — always drawn, marked «если меняете срок»;
  `static/js/board_due.js` hides the block while the date equals
  `data-stored-due` (presentation only, never while it holds an error or a
  chosen reason). Display: a tile's «↻N» (`due_change_count`, a subquery
  annotation of `_tasks_with_cards()`, no query per tile; `title` «Срок
  переносили N раза»), on «Описание» «исходный ДД.ММ.ГГГГ» beside a срок that
  moved and «Переносы: перенесён N раза» — a `<details>` with the moves
  oldest first (one query, `select_related` reason and author); «Таблица»
  and its Excel add «Исходный срок», «Переносов» (`TABLE_SORTS` `changes`)
  and «Последняя причина» (`last_due_reason()`, a subquery) after «Срок».
- **`manage.py board_due_reminders` is the daily reminder.**
  `services.send_due_reminders(today=None)`: every `IN_PROGRESS` `BOARD`
  task — cards and subtasks — of an `ACTIVE` board; due today or on
  `add_working_days(today, 1)` → `notify_board_due_soon()` to its
  исполнители (`BOARD_DUE_SOON`, «Завтра срок карточки ZAP-12», «Сегодня…»,
  «В понедельник…» by `notifications.services.due_day_words()`, keyed
  `task:<pk>:due_soon:<срок>`); past its срок → `notify_board_overdue()` to
  its исполнители, author and followers (`BOARD_OVERDUE`, «Карточка ZAP-12
  просрочена», keyed `task:<pk>:overdue:<срок>`). Both through
  `card_audience()`, so only people who still read the board; both
  `actor=None`, bell and mail. Keyed on the срок, so a second run the same
  day creates nothing and a moved срок asks again. It writes notifications
  only — no journal entry, no `board.updated` — and one INFO line
  `board.due_reminders` with the two counts. Scheduled next to
  `document_review_reminders` (`docs/deployment.md`).
- **«Отклонения» is the board's deviation report.** `boards:deviations`
  (`/work/boards/<board>/deviations/`, in `boards/layout.html`, read by
  every reader — `can_view_board()`, a 403 otherwise, nothing written):
  `selectors.build_deviation_report(board, date_from=…, date_to=…,
  sub_board=…)` — the moves **with a reason** of the board's cards and
  subtasks whose `changed_at` falls in the period (by `localdate`; the
  address's `from`/`to`, ISO, default the last `DEVIATION_DEFAULT_DAYS`
  (30) days, an unreadable date the default, a reversed pair swapped) and of
  one sub-board (`sub`) or all. The summary is per reason — moves, the
  summed shift in calendar days (`new_due − old_due`, signed), distinct
  cards — most moves first; the list is every move, newest first: date,
  the card's code (a link to `?card=` on its sub-board) and title, was →
  became, reason, the comment (`.user-text`), who. Query count does not
  grow with the moves. `&export=xlsx` is that list through `ecosystem.xlsx`
  (`typed_dates=True`): date, code, title, sub-board, was, became, shift (a
  number), reason, comment, who; the file `<код>-otkloneniya[-<поддоска>]-<date>.xlsx`.

- **«Связи» are `BoardCardLink`, written by `link_cards()`/`unlink_cards()`
  only.** `from_card`/`to_card` (`PROTECT` both), `kind` — `BLOCKS`
  (`to_card` waits for `from_card`), `RELATES`, `DUPLICATES` (`from_card`
  repeats `to_card`) — `created_by`, `created_at`; check constraints
  `board_card_link_not_self` and `board_card_link_kind_known`, unique
  `(from_card, to_card, kind)` (`unique_board_card_link`). `RELATES` is stored
  once, the smaller id as `from_card`, never a reverse copy. Links cross
  boards. `link_cards(card, *, actor, other_code, kind)` reads the other card
  by its code through `tasks.selectors.board_card_code_filter()` (the one
  parser) **among the boards `actor` reads** — a card of an unreadable board
  and a code nobody answers to are one refusal, «Карточка не найдена»
  (`LINK_NOT_FOUND`); `kind` is one of `services.LINK_CHOICES`, read from the
  card's side — «Ждёт» (`WAITS`, stored as the other card's `BLOCKS`),
  «Блокирует», «Связана с», «Дублирует». Both boards are locked in id order,
  then both cards; the right is `permissions.can_link_card()`
  (`can_work_on_board()` of the card's board, so never an archived one) and
  `can_view_board()` of the other's, after the locks. Refused: a card with
  itself, the same link twice, and a `BLOCKS` against one the other way (two
  cards never wait for each other). Subtasks may be linked. Removing is
  `can_unlink_cards()` — working on one card's board and reading the other's,
  from either side. Each write is one `LINKED`/`UNLINKED` entry in **both**
  cards' journals (`details`: `link`, `direction` `out`/`in`, `other_id`,
  `other_code` — never the title), both cards' `updated_at` (the `boards`
  sync revision), and one `board.updated(card_updated)` per board with that
  board's own card id (one event when both cards share a board).
- **A card is blocked while an incoming `BLOCKS` comes from an open card.**
  `selectors.open_blockers_q()` is the one statement of it («from_card's task
  `IN_PROGRESS`»), asked by the tile, the filter, the panel and the service.
  `complete_card()` and `cancel_card()` call `_after_blocker_closed()` inside
  their transaction, after the task closed: every open card it blocked that
  now waits for no open card tells its исполнители — `card_audience(…,
  author=False, subscribers=False)`, readers of its board, never whoever
  closed the blocker — `notify_board_unblocked()` (`BOARD_UNBLOCKED`,
  `TASK`-sourced, keyed `task:<pk>:unblocked:<blocker pk>:<closed at>`, bell
  and mail). The text carries the blocker's code only for a recipient who
  reads its board: the service splits the recipients, and the others read
  «карточка другой доски». `create_notifications(context=…)` is how the code
  and the state («выполнена»/«отменена») reach `_board_event_text()`; the
  context is stored in the title and message and never moves the required
  action. `reopen_card()` blocks them again silently. Complete, cancel and
  reopen also publish `board.updated(card_updated)` to every *other* board
  holding a card it blocks (`_announce_blocked()`), since that tile changed;
  the sync revision of those boards does not move (no row of theirs
  changed), so a lost event there waits for the next one or a reload.
- **Where blocking shows.** A tile: «⛔ ждёт СНБ-14 +1» —
  `selectors.blocker_annotations(user)`, two subqueries of the tiles' own
  query (how many open blockers; the first one's code on a board `user`
  reads, else «карточку другой доски»). «Заблокированные» (`blocked=1`):
  `blocked_condition()`, one `Exists()`, open work only. «Таблица»/Excel:
  «Ждёт» — `blocker_codes_annotation(user)`, the readable open blockers'
  codes, one subquery. «Описание»: «Связи», `selectors.card_links()` — one
  query, the other card's readability annotated (`readable_boards_q()`),
  grouped «Ждёт»/«Блокирует»/«Связана»/«Дубль»: code (a link), title,
  status, the board if foreign; an unreadable card is «карточка другой
  доски» with no code, title or link, in «Лог» too (`card_log(user=…)`, one
  more query only when the journal has link entries and the reader lacks
  full access). The list is the read-only live block
  `[data-live-board-links]` (`links.html`, `links_html`/`links_revision`,
  outside the guarded panel); «+ Связь» (`boards:card_link`) is a form below
  it in no block, and «×» posts to `boards:card_unlink`. Both routes ask the
  right before the method; a refusal comes back as the drawer with the code,
  the kind and the message.
- **«🔔 Сообщать о новых карточках» is `BoardColumnSubscription`.** Column
  (`CASCADE`), user (`PROTECT`), `created_at`,
  `unique_board_column_subscription`. `toggle_column_subscription(column, *,
  actor, subscribe=None)` — any reader (`can_follow_column()`), a working or
  the closing column, never on an archived board; personal: no event, no
  journal entry. `remove_board_member()` drops the person's column
  subscriptions with their card subscriptions and pins. A card **entering** a
  column — `create_card()` in it, `move_card()` into it (the drag, «Переместить
  в…» and a move from another sub-board are all that one service), or
  `complete_card()` for the closing column — calls `_notify_column_entered()`
  in its transaction: the column's subscribers who read the board, minus the
  people the same action already tells (the new card's исполнители, the
  people a move's pins added, the completion's audience) and minus the actor
  → `notify_board_column_entered()` (`BOARD_COLUMN_ENTERED`, `TASK`-sourced,
  keyed `task:<pk>:column:<column pk>:<time>`, bell and mail, the column's
  name in the text as it is now). A reorder within a column, a subtask and a
  reopening enter nothing. The column's «⋯» is drawn for every reader
  (`can_follow_column` in the state); for a non-manager it holds only that
  item. `boards:column_follow` asks `can_view_board()` before the method.
- **«Сумма в колонке» is `BoardField.sum_in_column`.** A number field only
  (`board_field_sum_only_number`), at most `services.MAX_SUMMED_FIELDS` (2)
  live ones per board — `create_field(sum_in_column=…)` and
  `update_field(sum_in_column=…)` refuse more, and archiving a field turns
  its sum off (it comes back without one). A change is the field's ordinary
  `structure_changed`. `selectors.column_sums()` is **one aggregate per
  sub-board** (`BoardCardFieldValue` grouped by the stored column and the
  task's state) over exactly what the columns show under the filters — the
  open cards drawn, and for the closing column every completed card the
  filters keep (its count, not only the `DONE_LIMIT` drawn) — and no query at
  all while no field is summed; a card whose column was deleted sums in the
  first working column. The header reads «Σ Кол-во: 1 250 · Сумма: 3 400 000»
  (`format_number()`) under the column's title, nothing for an empty column.
  «Таблица» adds a `<tfoot>` «Итого» summing every live number field over
  the cards (not the subtask rows), and its Excel a last row «Итого».
- **«Приём заявок» is a board's, and its manager's.** `Board.intake_enabled`,
  `intake_column` (a working column of any sub-board; `intake_sub_board`
  follows it; both NULL — and a column deleted since — is
  `services.intake_target()`: the first working column of the first
  sub-board), `intake_due_days` (0 to `INTAKE_DUE_DAYS_MAX` (365) working
  days for the срок of a request that asks no date, NULL none —
  `board_intake_due_days_valid`), `intake_hint` (≤ 500); `BoardField.in_request_form`
  and `required_in_request` (`board_field_required_in_form`: required only
  in the form); `BoardIntakeHandler` (board `CASCADE`, user `PROTECT`,
  `unique_board_intake_handler`) — the members told of a new request, none
  ticked: the owner (`intake_recipients()`: handlers who are still active
  members, else the owner while an active employee). `update_intake()` is
  the one writer: `can_manage_board()` under the board lock, never an
  archived board, the column through `_board_working_column()`, handlers
  only active members, fields only live ones of this board; the same
  settings again store and publish nothing, a change touches the
  sub-boards' `updated_at` and publishes one `board.updated(structure_changed)`.
  `remove_board_member()` drops the person's handler row. The page is
  `boards:intake` (`/work/boards/<board>/intake/`, in the frame, the right
  before the method, an ordinary POST form, `IntakeForm`: on/off, the column
  in `<optgroup>`s by sub-board, the срок, the hint, the handlers as tick
  boxes, per live field «нет / в форме / обязательно»); the board's «⋯»
  links there for a manager.
- **A request is `BoardRequest`, a record.** Board and author `PROTECT`,
  `title` (≤ `REQUEST_TITLE_MAX_LENGTH`, 200), `description` (≤ 4000),
  `desired_date`, `field_values` (`{str(field id): value}` — the card's own
  parse, `_parse_value()`, kept as JSON a card form would send back: a text,
  a number as a plain decimal string, a date ISO, an option's id), `status`
  `NEW`/`ACCEPTED`/`REJECTED`/`DUPLICATE`/`WITHDRAWN`, `card` (the card made
  of it, `PROTECT`, `unique_board_request_card`), `duplicate_of` (`PROTECT`),
  `decision_comment`, `decided_by`, `decided_at`, `created_at`, `updated_at`.
  The database keeps the shapes: `board_request_status_known`,
  `board_request_card_only_when_accepted`,
  `board_request_duplicate_only_when_duplicate`,
  `board_request_decision_matches_status` (`NEW` carries no decision, every
  other status who and when) and `board_request_rejection_has_reason`. Never
  deleted; «Заявка №N» is its pk. Written by `boards/services.py` alone:
  `submit_request()` — any active employee, a member of the board or not, to
  a live board with intake on (`permissions.can_submit_request()`, asked
  under the board lock; off — «Эта доска сейчас не принимает заявки.»,
  archived — «…в архиве…»); the fields of the form only, each through the
  card's parse, a required one empty a `FieldValueError` naming it, any
  other key ignored; `BOARD_REQUEST_NEW` to `intake_recipients()`.
  `withdraw_request()` — the author, while `NEW`, on any board. The
  decisions — `accept_request()`, `reject_request()`, `mark_duplicate()` —
  lock board → request, refuse an archived board, ask
  `can_decide_request()` (= `can_work_on_board()`) after the lock and refuse
  a request no longer `NEW` («Заявку уже разобрали.», a withdrawn one «Автор
  отозвал заявку.»); every successful write publishes one
  `board.updated(request_changed)`. **«Принять»** is `create_card()`'s own
  body (`_place_new_card()` — the pins, `BOARD_TASK_ASSIGNED`, the column's
  followers) in the decision's transaction: the column (default
  `intake_target()`), the исполнители, the срок (default
  `request_default_due()`: the desired date, else `intake_due_days` working
  days from today), the title and description (default the request's, both
  may be corrected) and the request's field values that still apply
  (`_request_values_for_card()`: a field archived or deleted since, an option
  archived since, is left out rather than refusing the card); its `CREATED`
  entry carries `request_id` («Карточка ZAP-15 создана из заявки №7 в
  колонке …»), and its «Чат» opens with one message in the accepting
  member's name, «Заявка от <автор>: <описание или название>»
  (`first_request_message()`, written directly — no `BOARD_CARD_COMMENT`: the
  card's people were just told of the card), so the request's words stay
  as they were whatever the card's description becomes. **«Отклонить»**
  needs a reason (≤ 4000), kept for the author. **«Дубль»** names a card of
  **this** board by its code (`board_card_code_filter()`; another board's or
  nobody's — «Карточка с таким кодом не найдена на этой доске.»).
  `complete_card()` tells the author of the request a card was made of
  (`_tell_requests_done()` → `BOARD_REQUEST_DONE`, keyed on the completion's
  time). `archive_board()` refuses a board while a request is `NEW`. No file
  belongs to a request: it is attached in the card's «Чат» after
  acceptance, where its author writes only as a member.
- **Who sees a request.** Its page, `boards:request_detail`
  (`/work/requests/item/<pk>/`): its author and the board's readers
  (`can_view_request()`), anybody else a 404 — and whoever reads the board's
  «Входящие» is redirected there. The author sees the request, its fields
  (`selectors.describe_request_values()`, worded as on a card) and what
  became of it as a **projection** (`selectors.request_rows()`): the card's
  code, the column it stands in (`card_column()` from its task's status —
  the closing one once done, none once cancelled) and «В работе /
  Выполнена / Отменена», a link only for a reader of the board — never its
  people, its chat or anything else of the board; a refusal with its
  reason; a duplicate with the card's code. «Заявки» (`boards:requests`,
  `/work/requests/`, outside the boards' frame, every signed-in employee):
  «Подать заявку» — the live boards that take requests
  (`selectors.intake_boards()`), each to its form `boards:request_create`
  (`/work/requests/<board>/new/`: the board's name and hint, the title,
  the details, the desired date and the fields of its form, a required one
  «*»; a board that takes none is a 404) — and «Мои заявки»
  (`build_my_requests()`: every request of the user with its projection,
  «Отозвать» on a new one through the shared modal). Both pages cost the
  same number of queries with one request or many
  (`boards/tests/test_requests.py`).
- **«Входящие» is the board's queue.** `boards:inbox`
  (`/work/boards/<board>/inbox/`, in the frame): `can_read_inbox()` — whoever
  works on the board and full access, a 403 otherwise; the new requests
  oldest first (№, title, author, the author's department, desired date,
  when) and those decided in the last `INBOX_DECIDED_DAYS` (30) days with
  what became of them (`build_inbox()`, a fixed number of queries). A row
  opens `boards:inbox_request` — the same request block the author reads
  (`includes/request_summary.html`) and, while new, «Принять»
  (`AcceptRequestForm`, prefix `accept`, starting from the intake's column,
  its handlers, the default срок and the request's text), «Отметить дублем»
  (`DuplicateRequestForm`) and «Отклонить» (the shared modal with the
  required reason posted as `comment`) — each its own POST route
  (`boards:request_accept`/`request_reject`/`request_duplicate`), the right
  before the method, a GET back to the request, a refusal on the same page
  with what was typed; «Принять» leads to the new card's «Чат».
  **«Входящие (N)»** stands at the end of the board's tabs — the live tabs
  block (`tabs.html`), not the heading, which is not live — for whoever
  works on the board while it takes requests or has some waiting
  (`show_inbox`, `inbox_count` from `selectors.new_request_count()`, one
  query of theirs in the page and the fragment); a request filed or decided
  moves it through `request_changed` without a reload.

### Documentation library (`documents`)

- **The models.** `DocumentFolder` (`name`, `parent` → `self`, `code`,
  `is_system`, `allowed_roles`, `created_by`, timestamps); `Document` — the
  logical document and its **card**: `name`, `designation`, `status`
  (`DRAFT`/`ACTIVE`/`CANCELLED`), `effective_date`, `review_date`,
  `owner_department`, `responsible`, the cancellation trio and the trash pair
  `deleted_at`/`deleted_by`; `DocumentVersion` — one uploaded file, with
  `number`, `is_current`, `comment`, `revision_label` («изм.»),
  `text_content`, `approval_status`/`approval_comment` and the uploader's
  `ack_roles`/`ack_department_ids`; `DocumentVersionApproval`,
  `DocumentHistoryEvent`, `DocumentFavorite`, `DocumentLink` (a document cited
  by exactly one act *or* protocol) and `DocumentSubscription` (a user on
  exactly one document *or* folder). Every one of them is written only by
  `documents/services.py`.
- **«Документация» is not a row.** It is the browse root, and it holds exactly
  two branches: «Корпоративные документы» (a system folder, `code='corporate'`)
  and «Вложения» (generated, no rows at all). Nothing else may be created at
  the root — `create_folder()` refuses `parent=None`. The initial folders
  («Инструкции», «Служебные записки», «Нормативные документы», «Обучение»,
  «Шаблоны») live inside «Корпоративные документы» and are created by
  `ensure_default_folders()`, which matches on `code` and is therefore
  idempotent.
- **Storage is its own tree.** `media/documents/library/<folder_id>/<uuid>.<ext>`,
  untouched by and untouching `acts/attachments/`, `protocols/attachments/` and
  task attachments. The stored path carries no user text (moving a document
  never moves its file — the path is an opaque key); files are served only
  through the documents views, never from a media URL.
- **Reading is open, a folder may be closed, managing is a flag.**
  `documents/permissions.py` is the whole rule. `can_view_documents()` is every
  signed-in employee — «Документация» is in everybody's navigation and on the
  dashboard. `DocumentFolder.allowed_roles` closes a folder to all but those
  roles; the restriction **inherits downwards** (`can_view_folder()` walks the
  ancestors) and a document is readable exactly when its folder is.
  `visible_folder_ids()` is the listing-side twin — the tree, the folder table,
  search, «Недавние», favourites, acknowledgement recipients and the link
  picker all filter by it, so a closed folder never leaks through a side door;
  a closed folder and its documents answer 404, not 403. Roles are read
  through `accounts.roles`, so a lent role opens a folder like the profile's
  own. `can_manage_documents()` is the administrator, a genuine superuser, or
  `UserProfile.is_document_responsible` («Ответственный за документацию»,
  ticked in `UserProfileAdmin` — a `list_editable` column plus two bulk
  actions); a manager sees every folder, so a folder can never be closed to
  the people who keep it. Never write a bare `is_superuser` or role check in a
  view or a template.
- **The server enforces it.** Every management endpoint checks the permission
  *before* the HTTP method, so a typed-in URL answers 403 rather than 405.
  Hiding a button is presentation only.
- **Uploads go through `documents/validators.py`:** blocked executable suffixes
  first, then an allowlist, then 25 MB. Own policy, not
  `ecosystem/attachments.py` — an act attachment and a library document are
  different things and must not drift into one set.

#### Versions, approval and acknowledgement (corporate documents only)

- **`Document` holds no file**; `DocumentVersion` does, one row per upload.
  `document.current_version` is the accessor; a listing adds
  `Document.current_version_prefetch()` or pays one query per row.
- **Append-only.** `add_document_version()` allocates the next number under
  `select_for_update()` on the document and inserts a row with its own UUID
  path — it never overwrites, renames or deletes a stored file. A partial
  unique constraint (`documents_version_single_current`) is the database's
  word on «exactly one current version»; `(document, number)` is unique too.
  **«Что изменилось» is required from v2 on** (the service refuses a blank
  comment) — a revision nobody can review is not a revision.
  `restore_document_version()` only moves `is_current`, and refuses a version
  that was on approval or returned from it — it was never in force.
- **Approval is a round on the version, the protocol's shape at the size of
  one file.** Uploaded with approvers, a version is `PENDING` and **not
  current**: the document keeps reading as its previous version. Each approver
  gets a `DocumentVersionApproval` row and a personal `DOCUMENT_APPROVAL` task
  (+2 working days) and a `DOCUMENT_APPROVAL_REQUIRED` notification; the
  uploader is excluded from their own round. `approve_version()` under the
  document lock records one decision; the **last** one makes the version
  current in the same transaction and puts it in force. `return_version()`
  needs a reason, cancels the rest of the round and their tasks, leaves the
  version a readable non-current `RETURNED` row and notifies the uploader
  (`DOCUMENT_VERSION_RETURNED`). One pending version per document at a time.
  The first version of a new document is always current at once — approval is
  for a revision of a document already in force. `can_decide_version()` is
  «holds a `PENDING` row»; a manager does not sign for somebody else.
- **In force → `_put_version_in_force()`**, called for every version that
  becomes current (upload without a round, the last approval): the open
  `DOCUMENT_ACK` tasks of the version it replaced are cancelled (confirming an
  outdated text is worthless; what was read stays read), the uploader's
  «ознакомить» is issued, and subscribers are notified.
- **Acknowledgement is a personal routing task on the version in force.**
  Chosen at upload (`ack_roles`/`ack_department_ids`, stored on the version
  so a version on approval is acknowledged only once it comes into force) or
  later by «Разослать на ознакомление» (`request_acknowledgement()`).
  Recipients are active employees holding one of the roles (`role_holders_q`)
  or working in one of the departments, minus the requester and the uploader,
  minus anyone the folder is closed to; one `DOCUMENT_ACK` task each (+5
  working days, `unique_document_ack_task`), so a repeated request asks nobody
  twice. «Ознакомлен» (`acknowledge_document()`) completes the reader's own
  task; the side panel lists who has and who has not.
- **Review is ordinary work.** `create_review_tasks()` — run daily by
  `manage.py document_review_reminders` — gives the `responsible` of every
  `ACTIVE` document whose `review_date` is within 30 days one `DOCUMENT_REVIEW`
  task on the current version, due on that date
  (`unique_document_review_task`), completed like any task with a comment.
  Moving the review date is what asks for the next one.
- **Cancelling keeps the document.** `update_document_card()` is the one
  card writer: one `CARD_UPDATED` event naming the changed fields and a
  `STATUS_CHANGED` one for the status. `CANCELLED` needs a reason, is stamped
  `cancelled_at/by`, withdraws the open tasks and any round in flight, and the
  document stays listed and readable — acts and protocols decided under it
  still cite it.
- **`DocumentHistoryEvent`** is a short list of actions, a user, a timestamp
  and a sentence — not an audit framework. `document` is `SET_NULL` and the
  name is snapshotted, so a purge survives the document it records.
  `_record_history()` swallows and logs write failures.
- **Preview is `documents/preview.py`'s decision.** `INLINE_TYPES` maps an
  extension to the content type it may be served inline as; anything absent
  has no preview and the page says so. The preview views derive the type from
  that map (never from the stored `content_type`), send `nosniff` and
  `Content-Security-Policy: sandbox; frame-ancestors 'self'`, and are the only
  views with `@xframe_options_sameorigin`: the project-wide
  `X-Frame-Options: DENY` is what used to leave the viewer empty. No HTML and
  no SVG are ever inline, and no external viewer or JS library is loaded.
- **Text search reads what upload extracted.** `documents/text_extraction.py`
  reads PDF (pypdf, pure Python — Windows too), `.docx`/`.xlsx`/`.pptx` (the
  XML in the zip) and plain text once, at store time, into
  `DocumentVersion.text_content` (capped); an unreadable file simply gets no
  text and a logged `documents.text_extraction_failed`. Search matches the
  text of the **current** version only. `manage.py reindex_documents` fills
  versions uploaded before the column existed.

#### «Корзина», moving and links

- **«Удалить» is «В корзину».** `trash_documents()` sets `deleted_at`,
  withdraws the document's open tasks and approval round, and records
  `TRASHED`. `Document.objects` is `LiveDocumentManager` and hides the trash
  everywhere; `Document.all_objects` (also the base manager, so a version or a
  task still reaches its document) is what the trash page, restore and purge
  use. A trashed document is readable by managers only. `restore_document()`
  puts it back in its folder. `purge_document()` — by hand from the trash, or
  `manage.py purge_document_trash` after `TRASH_RETENTION_DAYS` (30) — deletes
  the rows and then, `on_commit`, the files, and **refuses a document tasks
  were issued on**: those tasks are records and `Task.document_version` is
  `PROTECT`. Such a document stays in the trash for good.
- **Folder deletion refuses non-empty folders** — documents at any depth,
  subfolders, *and* documents of the folder sitting in the trash (restoring
  one puts it back there). Only «Корпоративные документы» is structural
  (`is_structural_folder()`); the shipped folders are content, and `is_system`
  grants no protection. Never branch on `is_system` in a template or a view.
- **Moving is `move_documents()`**, one `MOVED` event per document; the folder
  table's selection bar, a row dragged onto a folder (tree or table) and the
  document page's «Перенести в папку…» all post to `documents:bulk`.
  `documents:bulk` also answers «Скачать ZIP» — reading, open to whoever may
  read the files — with the current versions in a temporary-file archive. The
  selection is re-read and filtered by `can_view_document()`; move and trash
  are management.
- **«Где используется» is `DocumentLink`, owned by Documentation.** The act's
  «Вложения» tab and the protocol's «Вложения» tab render
  `templates/documents/includes/linked_documents.html` («Нормативные
  документы») from `documents.selectors.build_document_links_for()`; adding
  and removing go through `documents:link_create`/`link_delete` →
  `link_document()`/`unlink_document()`, allowed to whoever may contribute to
  that act (`can_contribute_to_act`) or protocol
  (`can_contribute_to_protocol`). The document page lists the acts and
  protocols citing it, the acts filtered by the reader's act visibility.
- **Subscriptions** (`toggle_subscription()`) are private rows on a document or
  a folder; `subscribers_of()` is the document's own subscribers plus those of
  every folder above it who may still read it. They hear `DOCUMENT_UPDATED`
  (bell only, no email) when a document appears in the folder or a new
  version comes into force.

#### Corporate documents vs system attachments

- **System attachments** («Вложения» → Акты / Протоколы / Задачи) are act,
  protocol and task files shown through `documents/references.py`. **They have
  no versions, no card and no history, and never will**: the file belongs to
  the record that owns it. `DocumentReference` is a **frozen dataclass, not a
  table**, built per request from `ActAttachment` / `ProtocolAttachment` /
  `TaskAttachment`; never add a mirror table.
- **Never re-implement another module's rules.** One `AttachmentSource`
  subclass per module answers four questions — readable records, record label,
  record link, download rule — and each delegates to the owning app. A record
  invisible there is invisible here in the same request.
- **The «Вложения» page is one flat table** (`AttachmentSource.listing()`),
  filtered by раздел, period, file type and a term, newest first, with an
  image thumbnail served inline by `documents:system_preview` under the same
  two checks as the download; the per-module and per-record pages remain for
  links that point at them.
- **System attachments are immutable from Documentation, for everybody.**
  `can_modify_system_attachments()` returns False unconditionally. Upload-,
  delete- and rename-shaped URLs under `system/` are registered onto
  `system_readonly`, which answers 403 on GET and POST alike.

#### The explorer

- **One layout for every page**: `templates/documents/layout.html` — the
  folder tree on the left (`build_folder_tree()`: visible folders only, the
  top level and the path to the current folder unfolded, a count per folder,
  🔐 on a closed one, every row a drop target), the page on the right, inside
  the one-screen chain (`page-container--fill`), so the tree and the main
  column scroll on their own. `static/css/documents.css` is written in the
  project's density tokens.
- **The library home** is this person's: «Ждут моего согласования», «Ждут
  моего ознакомления», «Скоро пересмотр» (a manager sees all, anybody else the
  documents they are responsible for), «Избранное», «Недавно обновлённые», and
  for a manager the storage line. An empty block is not drawn.
- **The folder table** is one `table-layout: fixed` table of subfolders and
  documents — name, обозначение, статус, версия, изменён, владелец, «⋯» — with
  GET filters (`q`, `status`, `type`) and `sortable_th` sorting, so a filtered
  view is a link. A `<td>` keeps `display: table-cell`; any flex row goes on an
  inner element. Uploading is the «Загрузить файлы» panel (a `<details>`, so
  it works without JavaScript) with a drop zone and an optional «Ознакомить
  сотрудников»; files dropped anywhere on the page land in it. The selection
  bar belongs to `form="doc-bulk-form"`; the script reads that form's target
  through `getAttribute('action')`, because its buttons are *named* «action».
- **The document page** has no tabs: the viewer on the left, a column of
  `<details>` on the right — Карточка, Версии (with «Загрузить новую
  версию»), Согласование, Ознакомление, Где используется, История. Exactly one
  «Скачать» in the header (the current version; each version downloads from
  its row), «Ссылка» (copied with the async clipboard, or the selection-copy
  fallback on plain HTTP — never a browser dialog), ☆ and 🔔. Banners say what
  this person has to do: «Ознакомлен», «Согласовать»/«Вернуть» (the shared
  modal with the required comment). `?version=` selects the revision on
  screen; an unknown value falls back to the current one.
- **One list for every file**: `templates/documents/includes/doc_list.html`
  renders `DocumentCard`s in «Избранное», «Недавно обновлённые» and the search
  results; its only branch is `is_readonly`. `documents/cards.py` builds the
  card (`corporate_card()`, `reference_card()`), including the designation,
  status and — for a search — the highlighted `snippet`.
- Django's `{# … #}` is **single-line only**. Use `{% comment %}` for anything
  longer.

#### Search (`documents/search/`)

- **A package, in dependency order:** `types.py` → `services.py` (what
  matches) → `selectors.py` (what the page renders); import from
  `documents.search`.
- **One search over both halves.** Corporate documents match on name,
  designation, any version's filename, folder name and the current version's
  text, inside `visible_folder_ids()`; `build_snippet()` returns the escaped
  fragment around the first hit with every occurrence in `<mark>`. System
  attachments match on the filename or the owning record
  (`record_search_filter()`). Filters: folder (with its subtree), status, file
  type, period — folder and status describe corporate documents and therefore
  narrow the attachments away; type and period apply to both.
- The search runs unscoped once and is narrowed in Python for the chips.
  Search grants nothing: every hit is a subset of what the same user could
  reach by clicking.

## Security and permissions

- Never rely on a template check, a username, or a URL not being guessed: the
  `/quality/acts/clear-all/` route is not registered unless `ENABLE_DEMO_RESET` is on,
  and production forces it off. Notification pages and POST actions always
  scope objects to `request.user`.
- The SSE endpoint and `/realtime/sync/` derive identity from the session only:
  no query string, path or body may influence the subscription. Technical
  endpoints use `realtime.auth.realtime_login_required` (a JSON 401), not the
  HTML `login_required` redirect.
- Secrets — `SECRET_KEY`, `DB_PASSWORD`, `EMAIL_HOST_PASSWORD`, the Redis URL —
  come only from the environment and never appear in an error message, a check
  message, the browser config or a log line.
- Upload validation checks size and extension — one policy in
  `ecosystem/attachments.py`, imported by acts and protocols alike, never a
  second copy. Act attachment deletion is limited to the uploader, a manager or
  an administrator; task attachment deletion is limited to an assignee or an
  administrator **and to a task still `IN_PROGRESS`**; the protocol rule is its
  own, below. Every one of them is re-checked server-side under a row lock — a
  hidden button is never the permission.
- An inactive `UserProfile` grants no application role; only Django's genuine
  `is_superuser` fallback remains independent of the profile.
- **A `UserProfile` may be absent, and reading one is always guarded.** The row
  is deletable in Admin on its own while the `User` behind it is held by
  `PROTECT` from `ProtocolActionAssignee`, so `user.userprofile` can raise
  `RelatedObjectDoesNotExist`. Reach it through
  `getattr(user, 'userprofile', None)` — the guard belongs on `userprofile`
  itself, never only on the attribute after it — and treat a missing profile as
  an empty department and no role. A page must degrade to a blank department,
  never to a 500.
- **Password change is Django's, wrapped only in where it lands.**
  `accounts.AppPasswordChangeView` subclasses `auth_views.PasswordChangeView`
  and keeps `PasswordChangeForm`, `set_password()` and the `form_valid()` call
  to `update_session_auth_hash()` that keeps the user signed in — never a
  hand-rolled check, hash or session rewrite. Ours is only `get_success_url()`,
  which returns to the page the dialog was opened on after validating `next`
  against the host exactly as the login and bug-report flows do. The topbar
  dialog posts plain `old_password` / `new_password1` / `new_password2` inputs
  so no view has to put a bound form in its context; the profile-menu item is a
  real link to `accounts/password_change.html`, which is both the
  no-JavaScript path and where a rejected form shows its field errors. No
  password value ever reaches a URL, a data attribute or a log line.
- `AUTH_PASSWORD_VALIDATORS` is intentionally empty: this is an internal system
  whose accounts an administrator creates in Django Admin, and a password may
  equal the surname it belongs to. Only *strength* validation is off — hashing,
  `set_password()`, the authentication backend, sessions and CSRF are unchanged,
  passwords are still stored hashed and never logged. Do not re-add a validator
  or work around the policy inside a single Admin form.
- Business models are read-only diagnostics in Django Admin. Workflow state is
  changed only through application services.
- Browser tab coordination is isolated by an opaque per-session epoch. That
  client-visible identifier coordinates tabs only and never authorizes server access.

## Transactions and locking

- Every critical act transition — and the POST branch of act editing — opens
  `transaction.atomic()`, re-loads and row-locks the act via
  `lock_act_for_update()`, and only then re-checks permission and status. Always
  act on the returned locked instance; call sites must reassign it.
- Lock order is fixed everywhere: act → its defects / root analyses /
  corrective actions → tasks → history and notification records. Lock queries
  avoid `select_related()` so a joined `SELECT … FOR UPDATE` does not lock
  shared reference rows.
- A second parallel or outdated request fails with a controlled
  `ActWorkflowError` / `TaskWorkflowError` — never an unhandled `IntegrityError`
  or a 500 — and creates no duplicate history events, tasks, assignees,
  notifications or deliveries.
- Any service changing a saved `Task`'s visible state must list `updated_at` in
  `save(update_fields=[…])`: Django skips an `auto_now` field that is not listed,
  leaving the sync revision derived from it stale. Fix the explicit call, never
  paper over it with a signal.
- Attachment rows and history change atomically in act → attachment lock order;
  duplicate deletion is idempotent, while file cleanup remains explicit and
  best-effort because storage is not transactional with PostgreSQL.

## Redis and SSE rules

- Business code must not import a Redis client: only `realtime/backends.py`,
  `realtime/transport.py`, `realtime/sse.py` and the diagnostic command may, and
  they import it lazily so `REALTIME_ENABLED=false` needs no Redis at all.
- Publication always goes through `publish_after_commit()`; a transport failure
  happens after commit and must never break a saved business operation.
- New event types go only into `RealtimeEventType`, with stable string values,
  and need contract, target and integration tests. Do not add one type per act
  status — transitions use `act.status_changed`. Payloads carry identifiers and
  safe metadata only: never user text, email addresses, file names, permissions
  or whole models.
- Targets are computed server-side from the existing notification routing and
  never travel in a payload. Channel names come only from a validated
  `RealtimeTarget`, and Redis publishes only to kinds a client can subscribe to —
  today `user:<id>`; `act:<id>` needs the authorised subscription first.
- «Проработка» mutations emit invalidation-style events (`workup.created`,
  `workup.updated`, `workup.deleted`) from `calculator/services.py`, never from
  signals, and only when a row actually changed — a deduplicated `get_or_create`
  hit emits nothing. The audience is every active account, because every
  authenticated user may read the journal. The client refetches the rows through
  the ordinary `calculator:entry_list` GET and hands them to the calculator
  controller; realtime never renders the table or carries journal values.
- Boards emit one event type, `board.updated` (`board_id`, `card_id` or null,
  `change` from the closed `realtime.events.BOARD_CHANGES`: `card_created`,
  `card_updated`, `card_moved`, `card_completed`, `card_reopened`, `card_cancelled`,
  `members_changed`, `board_archived`, `board_restored`, `comment_added` (a
  message, with its files if it has any), `file_deleted` (a file of «Чат»
  deleted, `delete_card_file()`),
  `checklist_changed` (a card's «Чек-лист» item added, renamed, ticked,
  moved or deleted; no subscription is an event — following is personal),
  `structure_changed` — a sub-board or a column created, renamed, moved or
  deleted, a column's pins or «Норматив этапа» set, the board's code changed, its card
  fields or their options set up, its «Приём заявок» set up —,
  `request_changed` — a request filed, withdrawn, accepted (with the new
  card's id: no `card_created` beside it), rejected or marked a duplicate),
  through
  `emit_board_updated()` from `boards/services.py` alone — inside the write's
  `atomic()` block, once per successful write that stored something. A refusal,
  a rollback, an edit that changes nothing and a drop where the card already
  stood (`move_card()` detects it and writes nothing) publish nothing, and so
  does a file deleted twice. Two writes touch two boards and publish on each,
  `card_updated` with that board's own card: a link made or removed
  (`link_cards()`/`unlink_cards()`, one event when both cards share a board),
  and a blocker completed, cancelled or reopened (its own board's
  `card_completed`/`card_cancelled`/`card_reopened`, plus `card_updated` on
  every other board holding a card it blocks). A board
  task changed elsewhere — an older attachment of it removed — is its own
  `task.*` and never a `board.updated` (completing and reopening go through
  the board's routes, `card_completed`/`card_reopened`). The audience is
  `board_targets(board)`: every active account with full access
  (`boards.permissions.full_board_access_q()`, a superuser without a profile
  kept, as in `_every_reader_targets()`) plus the active members of *that*
  board, one query, because `can_view_board` is exactly that.
  `/realtime/sync/` carries, for a user who uses boards, a
  `boards` revision from six aggregates over the boards they read
  (`readable_boards_q()`: everything for full access, a member's own boards) — cards (count, max
  `updated_at`), `BOARD` tasks (count, max `updated_at`, status mix),
  memberships (count, max `added_at`), «Обсуждение» messages (count, max
  `created_at`) and the structure (sub-boards and columns: count and max
  `updated_at` of each, one query through the columns; a change of the card
  fields and of a board's code touches the sub-boards' `updated_at` instead of
  costing an aggregate of its own) and the requests filed to them (count,
  max `updated_at`) — the safety net for a lost
  `board.updated`. The card journal needs no aggregate of its own: every
  entry is written with a card or task row whose `updated_at` already moves;
  nor do the files of «Чат»: one added comes with its message, one deleted
  touches the card's `updated_at`; nor do subtasks: each is a card with a
  `BOARD` task, already counted. A subtask's change is a `board.updated` with
  its own `card_id` and the same codes — no new code: the client refetches its
  board on any `board.updated` of the board, and the card's «Подзадачи» block
  carries its own fingerprint. For anybody else the
  key is there but constant and costs no query. The left panel and the
  members page are not live.
- A live refresh never replaces a form holding unsaved input: only read-only
  blocks are swapped, and a dirty form gets the conflict banner with the typed
  text intact — **but only when the block really changed.** A guarded block
  (`[data-live-act-work]`, `[data-live-protocol-content]`,
  `[data-live-board-panel]`) carries
  `realtime.fragments.content_revision()` on the page and in its fragment, and
  the client leaves an unchanged one alone: a reconnect, a recovery sync or a
  global token moving is not a conflict. Dirtiness counts only gestures inside
  the guarded block, a page re-rendered from a bound form starts dirty, and
  workflow buttons are disabled only when the status moved. Long forms carry
  `[data-unsaved-guard]` (`static/js/unsaved_guard.js`), the browser's own
  leave-page prompt — the one browser dialog the application modal cannot
  replace, since nothing else can hold a navigation back. The act form, the
  protocol editor and the СМК form also carry `[data-draft-key]`
  (`<user id>:<kind>:<pk|new>`): `static/js/form_drafts.js` copies them into
  `localStorage` and offers «Восстановить черновик» when the form is opened
  again. That is local recovery, **not** an autosave — nothing reaches the
  server, the «no autosave» rule for protocols still holds — and a draft is
  dropped once the page after a submission shows it went through. The protocol page follows the act page exactly: `protocols.js`
  guards the content block, and `protocol_editor.js` is a repeatable
  initialiser registered with `qualityFragments` so replaced markup re-binds
  through the same code — no business rule moved into the browser. Recovery has one owner per authenticated session — every periodic request is gated
  on the leader tab when tabs are coordinated.

## Logging

- Log identifiers, status codes, counts, `duration_ms` and `outcome` through
  `ecosystem.logging_utils.log_event()` — never user text, customer/party data,
  usernames, email addresses, message subjects or bodies, attachment names or
  paths, serialized events, Redis channel names, or any secret.
- Keep volume bounded: no heartbeat, no fast successful sync, no fragment fetch
  at INFO; repeating successes stay on DEBUG or are aggregated. Standard Python
  `logging` only, no third-party logging framework.

## Change workflow

- Keep changes small and reversible; do not add backend complexity before it is
  needed. Seed commands stay idempotent; demo accounts require
  `APP_ENV=development` and explicit confirmation.
- Production startup must pass `manage.py check` and
  `manage.py check_production_readiness` before Uvicorn starts.
- **Never edit an existing migration.** Add a new one, applying cleanly from
  zero on both SQLite and PostgreSQL.
- New reference values go into `seed_references` in the same change, so a fresh
  installation gets them; `check_fresh_bootstrap` reads required act statuses
  from `acts.models.ACT_STATUS_CODES` — extend the constant, not a second list.
- Preserve existing workflow and permission tests when behaviour changes; the
  PostgreSQL-only concurrency tests must never be weakened to get a green run.
- React, WebSocket/Django Channels, Celery, a bundler, event storage or replay,
  and any other major component are added **only by a separate architectural
  decision**.
- Update the matching `docs/` document in the same change as the behaviour it
  describes. Documentation states the current state; stage history belongs in
  Git, and stage markers are allowed only under `docs/archive/`.

## Validation commands

```powershell
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test
python manage.py check_documentation
```

For deployment-facing changes also run the read-only `check_logging`,
`check_realtime_transport`, `check_fresh_bootstrap` and
`check_production_readiness`.

## Documentation map

| Need | Read |
| --- | --- |
| Agreed goals, priorities, and acceptance results | [docs/roadmap.md](docs/roadmap.md) |
| Roles, visibility, statuses, tasks, notifications | [docs/domain.md](docs/domain.md) |
| Layers, dependencies, sources of truth | [docs/architecture.md](docs/architecture.md) |
| Event contract, SSE, sync, tabs | [docs/realtime.md](docs/realtime.md) |
| Local setup, tests, diagnostics | [docs/development.md](docs/development.md) |
| Production, PostgreSQL bootstrap, proxy, Redis, SMTP | [docs/deployment.md](docs/deployment.md) |
| Logging, incidents, health, email worker | [docs/operations.md](docs/operations.md) |
| Backup and restore | [docs/backup_restore.md](docs/backup_restore.md) |
| Full map, including the archive | [docs/index.md](docs/index.md) |

Exact dependency versions live in `requirements.txt`; the environment variable
list lives in `.env.example` and `ecosystem/settings.py`.
