# CampusFest Growth Center — RISA Growth APM Assignment

**Candidate:** Sharif Hossain Sarkar  
**Selected challenge:** A — Attendee Growth  
**Planning city:** Bengaluru, India  
**Historical baseline:** CampusFest 2025 (fictional), 15 Jan–20 Apr 2025  
**Plan layer:** CampusFest 2027 (simulation)

## 1. Submission contents

| Deliverable | Location | Notes |
|---|---|---|
| Three-slide strategy PDF | `outputs/CampusFest_Growth_Strategy.pdf` | Exactly 3 slides; name appears on slide 1 |
| Editable presentation source | `CampusFest_Growth_Strategy.pptx` | Built with PptxGenJS; rebuild with `node build_deck.js` |
| Growth Center app | `app.py`, `static/` | Python standard-library server, SQLite persistence, responsive web UI |
| Cleaned baseline | `data/attendee_2025_clean.json` | Derived from the attendee workbook; immutable in normal app workflows |
| Sponsor associations | `data/sponsor_activations.json` | Only 3 rows from the Sponsor Dataset's Sponsor activations sheet |
| Ingestion audit | `data/ingestion_summary.json` | Clean row counts, duplicate counts and data caveats |
| Automated tests | `tests/test_growth_center.py`, `tests/test_refinements.py` | 24 tests covering reconciliation, as-of snapshots, live recalculation, per-day capacity, zero-attendee safety, analyst answers and write confirmation |
| This README | `README.md` | Assumptions, calculations, research, setup, verification and limitations |

The app is a local, persistent demo rather than a hosted production deployment. No cloud URL is claimed. Run it locally using the instructions in §11.

## 2. City choice and research

**Why Bengaluru:** The city offers a substantial higher-education catchment and an established metro network, making a campus-led festival acquisition model practical. The AISHE-derived district figures available in a Bengaluru higher-education prospectus show **1,530 higher-education institutions and approximately 0.8 million enrolments** (AISHE 2023–24 data cited in that document). Bengaluru's Phase 2A/2B metro expansion is a 58.19 km corridor; the Government of India's July 2026 Rajya Sabha annex reported 72.75% physical progress as of June 2026. That is an expansion under construction, not a claim that the whole corridor is already operational.

I do **not** claim Bengaluru has the largest number of engineering, design or management colleges in India: the source documents reviewed do not establish that comparative ranking. A dense campus-club, student-community and creator ecosystem is a go-to-market hypothesis to validate through partner mapping and pilot response rates.

Research links (checked 27 Nov 2026):

1. [Bengaluru higher-education segment and AISHE 2023–24 source note](https://nsearchives.nseindia.com/corporate/Registration_29092025062424_ProjectScholarspaceConsolidatedDRHP.pdf) — prospectus table reports 0.8m district higher-ed enrolment and 1,530 HEIs.
2. [Ministry of Education / PIB: AISHE 2022–23 and 2023–24 reports released, 8 July 2026](https://www.pib.gov.in/PressReleasePage.aspx?PRID=2282525&lang=2&reg=48) — describes AISHE as the national survey collecting enrolment and institutional information.
3. [Rajya Sabha Unstarred Question 68 annex, answer date 20 July 2026](https://www.sansad.in/getFile/annex/271/AU68_EWIkT1.pdf?source=pqars) — Phase 2A/2B length 58.19 km and progress snapshot as of June 2026.
4. [Gemini API: function calling](https://ai.google.dev/gemini-api/docs/function-calling) and [Gemini API getting started](https://ai.google.dev/gemini-api/docs/get-started) — API and tool-calling implementation reference.

## 3. Data provenance and cleaning

### 3.1 Source files and scope

- `Attendee Dataset.xlsx` is the primary source. All relevant attendee sheets were ingested: Read me, Field guide, Event, Targets, Campaigns, Daily Marketing, People, Interest and Engagement, Registrations, Registration History and Check-ins.
- `Sponsor Dataset.xlsx` is **not** used for attendee funnel calculations. Only the `Sponsor activations` sheet is loaded, with three campaign links, because the assignment explicitly allows these as an associated note.
- The baseline JSON is created by `ingest.py`; the app seeds SQLite from the cleaned snapshot. Baseline source records are not edited by plan or task workflows. All modifications belong to the separate `plan_campaigns`, `tasks`, `thresholds`, scenario and decision-log tables.

### 3.2 Cleaning rules applied

1. Exact repeated rows are removed by the stable event/activity identifier. Repeated records with different IDs are not silently treated as duplicates.
2. Registration status is the latest **full-state** row per `registration_id`, ordered by `effective_at` (latest version wins).
3. Actual attendance is a **unique `person_id`** where Check-ins has `result = admitted` and `verification = verified`, and People has `person_type = external`.
4. Internal, staff and test people, denied and pending check-ins, and unverified check-ins are excluded. Multiple valid check-ins for one person count once.
5. A valid admitted external check-in with no `registration_id` is reported as a walk-in / unattributed attendee, not a campaign registration conversion.
6. Marketing spend is net of debits and credits. Negative rows are valid credits, not data errors.
7. `reported_reach` and impressions are anonymous platform counts. They are labeled **platform-reported reach (non-unique)** and never added to a unique-person reach claim.
8. Campaign attendance attribution is first touch: `People.first_campaign_id`. Last-touch and registration-campaign attribution are possible alternative lenses but are not used in this model.
9. Opt-outs are counted from the source event value `opted_out` (229 people), not from a guessed alternate label.

### 3.3 Reconciliation against prompt's control totals

All requested control totals were reproduced exactly from the uploaded workbook after cleaning.

| Measure | Recomputed value | Prompt check |
|---|---:|---|
| Net marketing spend | ₹274,000 | Match |
| Registrations | 2,840 | Match |
| Latest confirmed | 2,540 | Match |
| Latest cancelled | 183 | Match |
| Latest waitlisted | 88 | Match |
| Latest interested | 29 | Match |
| Unique verified external attendees | 2,050 | Match |
| First-touch campaign-attributed attendees | 1,925 | Match |
| Separate walk-ins / unattributed | 125 | Match |
| Unique opt-outs | 229 | Match |
| Duplicate daily-marketing rows removed | 2 | Match |

Deduplication removed **26 rows** in total: 2 from Daily Marketing, 4 from Registration History and 20 from Check-ins. Cleaned table row counts: Event 1; Targets 2; Campaigns 7; Daily Marketing 481; People 3,685; Interactions 11,650; Registrations 2,840; Registration History 5,907; Check-ins 3,370.

A useful instrumentation discrepancy is preserved rather than hidden: unique people with an Interaction `registration_start` event total **3,075**, while the sum of the platform/day-level Daily Marketing `registration_starts` column is **5,548**. Those are different measurement units and should not be forced into one people funnel. Organic Search likewise has 290 registrations but 265 unique people with a registration-start interaction. The app surfaces this coverage warning.

### 3.4 Historical campaign scorecard

CPA uses net campaign spend divided by unique first-touch-attributed verified external attendees. Show-up is attendees ÷ registrations; rates are rounded for display.

| First-touch campaign | Net spend | Registrations | Attended | Cost / attendee | Reg. → attend |
|---|---:|---:|---:|---:|---:|
| Campus Ambassadors | ₹42,000 | 520 | 390 | ₹108 | 75% |
| College Partnerships | ₹31,000 | 450 | 385 | ₹81 | 86% |
| Community Groups | ₹16,000 | 200 | 165 | ₹97 | 83% |
| Creator Partners | ₹59,000 | 350 | 175 | ₹337 | 50% |
| Organic Search | ₹14,000 | 290 | 195 | ₹72 | 67% |
| Paid Social | ₹93,000 | 680 | 340 | ₹274 | 50% |
| Student Referrals | ₹19,000 | 350 | 275 | ₹69 | 79% |

The main growth diagnosis is not “buy more reach.” Paid Social and Creator Partners had 50% registration-to-attendance in 2025; College Partnerships and Student Referrals had 86% and 79%, at much lower CPA. Paid Social also recorded 117 opt-outs (12.2% of its first-touch identified cohort). The 2026 plan therefore improves confirmation and attendance quality while moving incremental budget towards efficient, high-show-up channels.

## 4. Sources vs assumptions

The app's Budget Allocator labels model inputs as SOURCED or ASSUMPTION. The table below is the fuller audit view.

| Input | Value | Tag | Source / rationale |
|---|---:|---|---|
| 2025 campaign spend, registrations, attendees, show-up and opt-outs | From cleaned source | SOURCED | Attendee workbook, after stated cleaning rules |
| Historical target v1 | 3,200 identified / 2,800 registrations / 1,800 unique external visitors / ₹240k | SOURCED | Targets sheet, effective 15 Jan 2025 |
| Historical target v2 (active historical version) | 3,600 identified / 3,200 registrations / 2,200 unique external visitors / ₹300k | SOURCED | Targets sheet, effective 15 Mar 2025 |
| Bengaluru higher-ed context | 1,530 HEIs / 0.8m enrolments | SOURCED (external) | AISHE 2023–24 statistics reported in linked prospectus |
| Bengaluru metro expansion context | 58.19 km Phase 2A/2B; 72.75% physical progress snapshot (Jun 2026) | SOURCED (external) | Government of India Rajya Sabha annex; corridor was under construction |
| Addressable college-club pool | 80 institutions × 300 = 24,000 | ASSUMPTION | Targetable partner shortlist, not all students in Bengaluru |
| Campus ambassador pool | 120 ambassadors × 150 peer connections = 18,000 | ASSUMPTION | Recruitment and peer-network estimate |
| Referral pool | 2,500 eligible registrants × 2 friends = 5,000 | ASSUMPTION | Reachable referral invitation pool |
| Creator-followed students | 60 creators × 1,500 gross followers × 50% overlap discount = 45,000 | ASSUMPTION | Gross audience and cross-follow overlap estimate |
| High-intent search pool | 20,000 | ASSUMPTION | Addressable annual search audience proxy |
| Interest/community groups | 150 groups × 200 = 30,000 | ASSUMPTION | Candidate group roster estimate |
| Paid lookalike audience | 250,000 platform audience | ASSUMPTION | Platform-targetable audience; not unique people |
| Portfolio overlap reserve | 8% | ASSUMPTION | Protects against duplicate cross-channel people |
| Paid Social / Creator planned show-up | 60% each | ASSUMPTION | Step-up from 2025's 50%; to be validated with cohorts |
| Marginal acquisition penalty | +30% CPA above 150% of 2025 channel spend | ASSUMPTION | Diminishing returns guardrail, not observed source fact |
| Event capacity | 1,800 admitted per day; peak-day share of unique attendees computed from 2025 check-ins (1,430 of 2,050 = 69.8%) | ASSUMPTION (capacity) / SOURCED (day split) | Venue constraint to confirm with venue contract |
| Confirmed RSVP guardrail | Secondary check: daily capacity ÷ peak-day share ÷ (1 − 10% no-show buffer) | ASSUMPTION | Shown beside the per-day load check |

Audience pool sizes overlap and are not summed as a unique Bengaluru student population. In particular, the paid-social pool is a platform audience, not identified students.

## 5. Quantitative model — CampusFest 2027

### 5.1 Forecast mechanics

The plan forecasts campaign-attributed verified attendees. Walk-ins are not added to a channel forecast because their acquisition source and cost are unknown.

For campaign *i*:

- Historical CPA: `historic_CPA_i = 2025 net spend_i / 2025 first-touch verified attendees_i`.
- Efficient spend band: `first_band_i = min(plan_budget_i, 1.5 × 2025 spend_i) / historic_CPA_i`.
- Diminishing-return band: `marginal_band_i = max(0, plan_budget_i − 1.5 × 2025 spend_i) / (1.30 × historic_CPA_i)`.
- Show-up adjustment: multiply both bands by `planned_showup_i / 2025_showup_i`. Paid Social and Creator Partners use 60%; other channels retain their 2025 show-up rate.
- Pre-overlap attendance: `attendees_pre_i = (first_band_i + marginal_band_i) × showup_adjustment_i`.
- Net campaign-attributed attendees: `attendees_net_i = attendees_pre_i × (1 − 8%)`.
- Forecast registrations: `attendees_pre_i / planned_showup_i`.
- Forecast confirmations: forecast registrations × each channel's observed 2025 confirmation / registration rate.
- Funnel inversions use 2025 person-linked conversion ratios to estimate identified people, sessions and platform-reported reach. The last metric stays explicitly non-unique.

This is an assumption-led planning model, not a causal response curve. It holds historic channel efficiency constant in the first spend band, then penalizes marginal spend. Channel mix, show-up and overlap assumptions can be changed in the allocator / scenario API.

### 5.2 Base case

Base allocations total ₹300,000:

| Campaign | 2027 base budget |
|---|---:|
| Campus Ambassadors | ₹45,000 |
| Paid Social | ₹55,000 |
| Creator Partners | ₹35,000 |
| College Partnerships | ₹65,000 |
| Student Referrals | ₹45,000 |
| Organic Search | ₹25,000 |
| Community Groups | ₹30,000 |
| **Total** | **₹300,000** |

The live model returns:

| Funnel stage | Base forecast |
|---|---:|
| Platform-reported reach (non-unique) | 751,026 |
| Landing sessions | 31,994 |
| Identified people | 4,316 |
| Unique registration-start people (modeled) | 3,876 |
| Registrations | 3,664 |
| Confirmed | 3,333 |
| Campaign-attributed verified attendees, after overlap reserve | **2,543** |

The base case needs about **1,861 admitted per day** (2,543 attributed + about 125 walk-ins, times the 69.8% peak-day share), roughly 3% above the 1,800 per-day assumption, so it sits at the limit rather than safely inside it. Modeled cost per campaign-attributed attendee is about **₹118**. No 2027 actual event or attendee rows are seeded; actual fields start at zero and can be entered in Execution.

### 5.3 Stretch case

Stretch allocations total ₹415,000: Ambassadors ₹65k; Paid Social ₹75k; Creator Partners ₹60k; College Partnerships ₹80k; Referrals ₹70k; Organic Search ₹30k; Community Groups ₹35k.

| Funnel stage | Stretch forecast |
|---|---:|
| Platform-reported reach (non-unique) | 1,004,260 |
| Landing sessions | 42,102 |
| Identified people | 5,750 |
| Unique registration-start people (modeled) | 5,160 |
| Registrations | 4,850 |
| Confirmed | **4,401** |
| Campaign-attributed verified attendees, after overlap reserve | **3,347** |

The stretch scenario needs about **2,422 admitted per day**, roughly 35% above the 1,800 per-day assumption, and its 4,401 projected confirmations exceed the confirmation guardrail. It is not an operationally safe target until the team adds timed entry / capacity or secures a larger venue. The earlier "3,600 total" framing overstated headroom because 35% of attendees came on both days (725 of 2,050). This conflict is surfaced in the app and on slide 1.

### 5.4 Sensitivity and swing variables

One-variable-at-a-time sensitivity from the ₹300k base case:

| Variable | Downside case | Base | Upside case |
|---|---:|---:|---:|
| End-to-end reach → registration yield (±10%) | 2,289 (−10%) | 2,543 | 2,798 (+10%) |
| Registration → attendance yield (±5 percentage points) | 2,375 | 2,543 | 2,712 |
| Total budget, mix held proportional (±10%) | 2,322 (₹270k) | 2,543 (₹300k) | 2,765 (₹330k) |

Three biggest swing variables:

1. **End-to-end yield:** how many of the landing / identified cohorts actually finish registration. Platform “reach” is not unique people and needs cohort instrumentation.
2. **Show-up rate:** especially Paid Social and Creator Partners. A 50% historical show-up rate wastes acquisition cost unless reminders and confirmation quality change it.
3. **Marginal channel efficiency / budget mix:** shifting spend into partnerships and referrals helps only while their marginal CPA remains below the alternatives. The 30% marginal penalty is a scenario assumption that needs test evidence.

Example allocator scenario: moving ₹30,000 from Paid Social to College Partnerships keeps the budget at ₹300,000 and moves the modeled forecast from 2,543 to **2,686** campaign-attributed attendees (+143). Projected confirmations are 3,458, below the 4,000 RSVP guardrail. This is a model result, not measured incremental uplift.

## 6. Five bets and prioritization

The deck uses ICE: Impact × Confidence × Ease, with each component scored 1–10. The ICE products are ranking aids, not objective probabilities. Contribution estimates are non-overlapping planning allocations; the 8% portfolio haircut is applied once after aggregation.

| Rank | Bet | ICE | Gross incremental attendees | Test budget slice | Owner | Pilot timeline |
|---:|---|---:|---:|---:|---|---|
| 1 | Show-up engine: T−7 / T−2 / event-day confirmation, calendar-add and bring-a-friend | 576 | +103 | ₹12k | Growth Ops / CRM | 2 weeks |
| 2 | College club bundles: group passes, captains and partner codes | 448 | +260 | ₹55k | Partnerships Lead | 3 weeks |
| 3 | Student referral loop: tiered rewards and unique invitation codes | 448 | +210 | ₹35k | Referral Lead | 2–3 weeks |
| 4 | Budget + creator yield: shift marginal spend, performance-price creators | 392 | +205 | ₹15k | Growth Lead + Creator Manager | 2 weeks |
| 5 | Waitlist / cancellation recovery with opt-out-safe nurture | 336 | +62 | ₹3k | Lifecycle Lead | 1 week |

The ₹120k of test-budget slices is **inside** the ₹300k base envelope, not additional spend. The forecast bridge is 1,925 2025 attributed attendees + 840 gross planning uplift = approximately 2,765 pre-overlap; the 8% reserve yields approximately 2,543. Rounded components may differ by one attendee.

### Test design and KPIs

- **Show-up engine:** randomized reminder holdout among eligible, non-opted-out registrants; measure show-up, confirmation-to-attendance, calendar-add and opt-out rate. Test message timing and channel. The sequence suppresses opted-out records before any send.
- **College club bundles:** match 10 partner clubs to 10 holdout clubs; use unique partner codes. Measure verified attendees, CPA, partner activation, registration-to-attendance.
- **Referrals:** test two reward variants with unique invite links; measure verified referral attendees per eligible referrer, CPA and duplicate/fraud rate.
- **Budget / creator yield:** compare matched spend cells and creator affiliate deals paid on verified outcomes. Measure marginal CPA per extra ₹10k, blended CPA and holdout lift. No per-creator metric exists in the baseline.
- **Recovery:** contact eligible cancelled, waitlisted and interested people with a maximum two-touch, opt-in-safe message; exclude all opted-out people. Measure re-registration, verified attendance and opt-out rate.

### Reject / deprioritize

- **Broad paid-reach scale-up:** Paid Social was ₹274 per verified attendee, 50% show-up and 12.2% opt-outs. Fix attendance quality and targeting before scaling exposure.
- **Macro-influencer guaranteed fees:** Creator Partners was ₹337 per verified attendee and 50% show-up; creator-level attribution is absent, so guaranteed lump-sum deals are difficult to evaluate.

**Dependency / overlap note:** reminder messaging requires reliable contact permission and opt-out suppression; college and referral codes need deduplication at registration. These ideas can reach the same student, so the portfolio uses a conservative 8% overlap reserve and must measure unique person IDs across codes.

### Sponsor activation note (association only)

The Sponsor Dataset contains 3 activation links: Beardo → Creator Partners (C03), Mosaic Mobility → College Partnerships (C04), and Maple Devices → Community Groups (C07). These are displayed as associations only. They are not treated as attendance causes, incremental uplift or sponsor ROI.

## 7. Experiment operating thresholds

Thresholds appear on slide 3, are preloaded in `EXPERIMENTS`, and can be edited for campaign diagnostic status under Settings.

| Bet | SCALE | CHANGE | STOP |
|---|---|---|---|
| Show-up engine | Paid / Creator show-up ≥65%, opt-out ≤6%, calendar-add ≥40% | Show-up <60% at T−2 or calendar-add <40%: test shorter copy / timing | Variant opt-out >12% or no lift after 2 cohorts: stop variant; keep service reminders only |
| College bundles | CPA ≤₹100, show-up ≥80%, partner activation ≥70% | CPA ₹101–130 or activation <70%: retrain captains / narrow active clubs | CPA >₹130 for 2 cohorts: stop low-performing partner cells |
| Referral loop | CPA ≤₹90, show-up ≥75% | <0.25 verified referrals per eligible referrer: simplify invite / reward | CPA >₹120 or duplicate / fraud >5%: pause rewards and audit codes |
| Budget + creator yield | Blended CPA ≤₹125 and controlled holdout lift ≥10% | Marginal CPA rises >30% after +50% spend: move next ₹10k to partner / referral cells | Blended CPA >₹200 for 2 review windows: stop scaling and renegotiate |
| Waitlist recovery | ≥10% of 300 eligible records recovered, show-up ≥70%, opt-out ≤4% | Recovery <5% after 2 touches: change value proposition; no extra frequency | Opt-out >5%: stop recovery; suppress opted-out contacts immediately |

The dashboard refreshes campaign CPA, show-up, opt-out, funnel bottleneck, trends, budget and capacity. The analyst can compare campaigns, calculate scenarios and propose tasks. Task / plan writes remain drafts until a user confirms them; confirmation writes to SQLite and records the decision.

## 8. Growth Center architecture and data model

- **Backend:** Python 3.10+ standard library (`http.server`, `sqlite3`, `json`, `urllib`). No external Python packages are required for the local app.
- **Persistence:** SQLite in `growth_center.sqlite3`. The DB is seeded from cleaned JSON; it is durable across reloads / app restarts. The Reset to original data action restores the source baseline and default plan.
- **Frontend:** vanilla JavaScript, HTML and CSS (responsive layout). No build step is required.
- **AI provider:** optional Gemini REST `generateContent` tool calling, with the API key read server-side from the environment. Default model is `gemini-3.8-flash` (GA since 2 Sep 2026 per Google's model documentation); `GEMINI_MODEL` can override it. For `gemini-3.*` models the request omits the deprecated `temperature`, sets `thinkingConfig.thinkingLevel` (`GEMINI_THINKING_LEVEL`: low, medium or high; minimal is not supported), preserves thought signatures, echoes function-call IDs and sends the key in the `x-goog-api-key` header. The request format is unit-tested against a mock server. Without a key, the analyst uses database-backed deterministic tools / local guided answers for the demonstrated workflow; it is not a full general-purpose LLM until an API key is configured.
- **Core tables:** events, targets, campaigns, daily_marketing, people, interactions, registrations, registration_history, checkins, sponsor_activations, plan_campaigns, tasks, decisions_log, chat_sessions, chat_messages, action_drafts, plan_scenarios and thresholds.

### Live calculation and action behavior

- Overview and diagnostics calculate from the current SQLite rows at request time. Budget, target, owner, status and actual changes persist; paused campaign spend is excluded from the forecast.
- The allocator posts slider scenarios to the server and uses the same `forecast_plan()` model; a scenario can be saved or applied. Its spreadsheet-like Model Input Register exposes historic funnel conversions / campaign CPAs as SOURCED and every audience / scaling / overlap / venue parameter as ASSUMPTION.
- Diagnostics apply editable status rules and flag the largest measurable person-linked funnel drop. An upstream instrumentation coverage gap is shown when a downstream count is larger.
- Task creation, edit, completion, deletion and AI-generated task proposals are persisted. AI proposals enter `action_drafts` first; the user can Confirm, Edit or Cancel. Confirmed plan changes / tasks are written and logged.
- AI tools include `get_funnel`, `get_campaign_metrics`, `compare_campaigns`, `get_targets_and_budget`, `get_trend`, `find_bottlenecks`, `get_status_distribution`, `list_tasks`, `project_outcome`, `run_budget_scenario`, `data_availability`, plus draft-only `propose_task` and `propose_plan_change`.
- The AI system instructions require evidence vs assumption separation, table / field and date-window disclosure, non-causal language, non-unique reach caveats, live DB calculations and explicit refusal where data is missing. The UI includes the tool trace.

### Unanswerable questions and missing fields

The current attendee source does not contain college / institution, demographic, attendee-origin city, per-creator ID / payout, ticket revenue, experiment randomization / holdout assignment, no-show reasons, or walk-in acquisition cost. The data-availability tool returns the missing field, nearest proxy and collection recommendation instead of inventing an answer. The dataset ends on 20 Apr 2025, so there are no observed CampusFest 2026 campaign outcomes.

## 9. Guided end-to-end demo

Open the app and click **Run demo** in the embedded AI panel. The six prompts demonstrate:

1. Identify underperforming campaigns (Paid Social / Creator Partners) with live CPA and show-up metrics.
2. Diagnose whether the issue is reach, registration or show-up.
3. Model ₹30k from Paid Social to College Partnerships, with revised forecast and capacity.
4. Generate three task drafts; confirm them to see tasks appear in Execution and decisions logged.
5. Edit the Paid Social budget in Execution; refresh Overview / Diagnostics and ask the analyst again to see the model change.
6. Ask which colleges attendees came from; the analyst says the schema cannot answer and recommends adding `college_id`.

A further deterministic calculation prompt is: “What is the cost per verified attendee for Student Referrals?” Expected response: ₹19,000 ÷ 275 = **₹69.09**, displayed as ₹69.

The demo's seeded task due dates are in March 2027, assuming an April 2027 event (the plan layer was re-dated from 2026 because 27 Nov 2026 had already passed the earlier dates). They remain illustrative simulation fixtures; update the event date and deadlines before real use.

## 10. Automated verification

Run `python -m unittest discover -s tests -v` from the project directory. The suite contains **24 passing tests** (9 original + 15 refinement tests). The 9 original tests:

1. Pipeline reproduces prompt control totals and per-channel CPA / attendance values.
2. Deduplication counts are stable (2 daily, 4 history, 20 check-in duplicate rows).
3. Campaign budget edits change forecast and budget total.
4. Pausing a campaign removes its budget and reduces forecast.
5. AI write action creates a draft only; no task row appears before confirmation.
6. Confirming the draft writes a task.
7. An AI draft can be edited before confirmation.
8. Missing college data is not invented.
9. Monthly attendance trend is person-deduplicated and monthly spend sums to the net spend total.
The 12 refinement tests cover: as-of snapshot without future-status leakage (1 Mar 2025 = 935 confirmed / 96 interested); unchanged full-range totals; zero-attendee safety across analyst and endpoints; paused campaigns showing Stop; per-day capacity using the check-in day split; the ₹30k scenario reference (2,686); scenario latency; unfamiliar analyst questions answered from data (most registrations, total spend, multi-campaign comparison, month-bounded registrations, arbitrary move scenarios); "manages" not misread as a demographic question; changed data changing the answer (Paid Social CPA ₹274 to ₹547 when spend doubles); the college refusal; and seed tasks dated in the future.
The test suite runs against temporary SQLite databases, not the submitted demo DB.

## 11. Setup and operation

### Requirements

- Python 3.10 or newer.
- A modern web browser.
- Optional: Gemini API key to enable LLM tool calling. No API key is bundled.

### Run on Windows

Double-click `run.bat`, or from PowerShell:

```powershell
cd CampusFest_Growth_Center
python app.py
```

Then open <http://127.0.0.1:8000>.

### Run on macOS / Linux

```bash
cd CampusFest_Growth_Center
./run.sh
```

Then open <http://127.0.0.1:8000>.

### Enable a free LLM (recommended, no payment needed)

The analyst's tool-calling path works with any OpenAI-compatible endpoint. Free options (limits change; check each console):

1. **Groq** (no credit card): create a key at https://console.groq.com/keys, then set `LLM_API_KEY=<key>` (defaults: `LLM_BASE_URL=https://api.groq.com/openai/v1`, `LLM_MODEL=llama-3.3-70b-versatile`).
2. **OpenRouter** or **Cerebras**: set `LLM_BASE_URL` to `https://openrouter.ai/api/v1` or `https://api.cerebras.ai/v1`, pick a free model that supports tool calling, and set `LLM_API_KEY`.
3. **Google AI Studio**: new projects start on a free tier, but Google lists `gemini-3.8-flash` with per-token pricing ($0.75 input / $3.75 output per 1M tokens introductory through 31 Dec 2026, then $1.50 / $7.50). Whether it is included in the free tier for your key must be checked on your AI Studio rate-limit page; if not, use a free-tier model listed there via `GEMINI_MODEL`, or use Groq.

Put values in a `.env` file next to `app.py` (see `.env.example`; the app reads it on start) or export them as environment variables. `GET /api/health` shows which provider is active. If the LLM call fails or rate-limits, the app falls back to the local data-grounded analyst for that turn. Free-tier models are smaller, so keep tool results short (the app truncates them) and re-test the 20-question evaluation after switching models. The provider path is unit-tested against a mock server; it has not been run against a live free API from the build environment.

### Enable Gemini (optional)

Set the key in the server environment before starting the process. Do not put it in `static/`, source control or browser code.

```bash
# macOS / Linux
export GEMINI_API_KEY="YOUR_KEY"
export GEMINI_MODEL="gemini-3.8-flash"
python app.py
```

```powershell
# Windows PowerShell
$env:GEMINI_API_KEY="YOUR_KEY"
$env:GEMINI_MODEL="gemini-3.8-flash"
python app.py
```

Without `GEMINI_API_KEY`, all dashboard, forecast, scenario and task features still work. The local analyst is database-grounded and now covers rankings, totals, multi-campaign comparisons, owner questions, month-bounded registrations and arbitrary budget-move scenarios, but it is still keyword-driven; configure a key to activate the broader LLM tool-calling path. The Gemini model name has not been verified against a live key. Check it in your Google AI Studio project before a live demo.

### Reseed / reset

Use **Reset baseline** in the app to clear plan edits, tasks, scenarios, decisions and chats and restore the original seeded attendee baseline / default 2027 plan. To re-ingest source workbooks after replacing them, run:

```bash
python ingest.py --attendee "../Attendee Dataset.xlsx" --sponsor "../Sponsor Dataset.xlsx"
```

Then restart the app. This overwrites the derived JSON snapshots; it does not edit the uploaded Excel files.

## 12. Known limitations and next improvements

1. This is a local submission and has not been deployed to Vercel / a public URL. Hosting would require choosing an account, setting an appropriate access policy, configuring server secrets and provisioning durable hosted storage.
2. No Gemini or other LLM key was used in this build. The LLM integrations are unit-tested against mock servers but not run against a live key; without it, the app runs its deterministic, live-data-backed local analyst for the guided demo and common queries.
3. CampusFest is fictional and 2027 actuals are simulated / blank. No 2027 actual outcome is claimed.
4. Campus-level, city-of-origin, demographics, revenue, no-show reasons, per-creator and causal holdout fields are absent from the uploaded data.
5. First-touch attribution can under-credit later touches; last-touch or registration-campaign models should be compared once those events are instrumented.
6. The 30% marginal CPA penalty, 60% Paid Social / Creator show-up, 8% overlap reserve, audience pool sizes and capacity are planning assumptions. They require pilot evidence, vendor quotes and a confirmed venue contract.
7. Platform-reported reach / impressions are not unique persons. Person-level and platform-level registration-start counts do not reconcile by design because they represent different instrumentation units.
8. Task dates reflect an illustrative April 2027 event. Refresh event dates before operational use.
9. The AI trace is a local implementation log, not a third-party audit or security control. The demo is not production-hardened for authentication, multi-tenant access, PII encryption, abuse prevention or regulatory compliance.

## 13. Final requirement checklist

- [x] Exactly three-slide PDF strategy deck; candidate name on slide 1.
- [x] Bengaluru city rationale with explicit sourced facts and assumption labels.
- [x] Cleaned 2025 attendee baseline reproduces control totals.
- [x] Audience sizing and source-vs-assumption labels.
- [x] Base / stretch funnel model, budget, cost, sensitivities and capacity warning.
- [x] Five ranked bets with ICE scores, contribution estimates, costs, owners, tests and KPIs.
- [x] Two rejected / deprioritized ideas and overlap / dependency note.
- [x] Scale / change / stop thresholds.
- [x] Persistent local dashboard, diagnostics, budget allocator, execution board, threshold editor and AI panel.
- [x] Live calculation layer and scenario editing; baseline / plan separation and reset.
- [x] AI data tools, missing-field response, evidence traces and confirm-before-write drafts.
- [x] README, setup instructions and 24 automated tests.
- [ ] Publicly deployed demo URL (not deployed; local app is runnable).
- [ ] Live Gemini LLM provider validation (API key not supplied; deterministic local analyst works without it).

---

**Implementation tools:** Python standard library + SQLite, HTML/CSS/vanilla JavaScript, PptxGenJS, LibreOffice PDF export. No paid template or hosted service has been used in this local build.


## 14. Post-review refinements (27 Nov 2026)

- **As-of fix:** registration history is now cut off at the selected end date, so earlier snapshots no longer see later statuses.
- **Robustness:** campaigns with zero verified attendees no longer crash any endpoint or analyst answer; undefined ratios display as n/a.
- **Diagnostics:** paused campaigns show Stop.
- **Capacity:** per-day load check using the 2025 peak-day share (base about 1,861/day, stretch about 2,422/day against 1,800).
- **Performance:** baseline calculation is cached and invalidated on database change (scenario call about 0.03s after warm-up, from 2.85s).
- **Analyst:** broader data-grounded intents, word-boundary topic detection, data-derived trace summaries.
- **Safety:** plan-update validation (non-negative budgets, status enum), optional `ADMIN_TOKEN` on `/api/reset`, no raw error text returned to clients.
- **Dates:** plan layer, seed tasks and deck re-dated to CampusFest 2027.
- **Deck:** slide 1 capacity box now uses the per-day logic; the metro-expansion line was removed from the slide (the source remains listed above as context only).

- **Free LLM option:** added an OpenAI-compatible provider (Groq, OpenRouter, Cerebras) and a `.env` loader so the analyst can run without a paid key.

**Not yet done:** public deployment; a live-key run of the 20-question evaluation; reconciliation of the five bets to model lines (slide 2); a no-improvement floor scenario; per-bet risk and dashboard/AI columns on slide 3; per-visitor sessions and rate limiting; minimum font size 9pt across the deck.

## 15. Deploying on Vercel

The app is a stdlib HTTP server, so `api/index.py` wraps its handler in a WSGI app and `vercel.json` rewrites every route to it. Vercel's filesystem is read-only except `/tmp`, so on cold start the database is copied from `seed/growth_center_seed.sqlite3` into `/tmp` (rebuild the seed with `python make_seed.py`).

Steps: push the repo to GitHub, import it at vercel.com (Framework Preset: Other, no build command), add `GEMINI_API_KEY` (and optionally `GEMINI_MODEL`, `GEMINI_THINKING_LEVEL`) under Settings > Environment Variables, deploy, then open `/api/health`.

**Known limitation:** `/tmp` is per serverless instance and is cleared when the instance is recycled, so task and plan edits persist only while an instance stays warm and may reset between visits or be invisible across instances. For durable state, move the plan tables to an external database (for example Neon or Turso) or host on a platform with a persistent disk.
