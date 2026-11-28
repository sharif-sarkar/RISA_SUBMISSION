from __future__ import annotations
import json, os, re, shutil, sqlite3, threading, urllib.request, urllib.error
from collections import Counter, defaultdict
from datetime import datetime, date, timedelta
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs

ROOT = Path(__file__).resolve().parent
DATA = ROOT / 'data'
STATIC = ROOT / 'static'
DOTENV_REPORT = []
def _load_dotenv():
    f = ROOT / '.env'
    DOTENV_REPORT.append('looking for ' + str(f) + (' (found)' if f.exists() else ' (NOT FOUND)'))
    if f.exists():
        for line in f.read_text(encoding='utf-8-sig').splitlines():
            line = line.strip()
            if line.startswith('export '): line = line[7:].strip()
            if line and not line.startswith('#') and '=' in line:
                k, v = line.split('=', 1)
                k = k.strip(); v = v.strip().split(' #')[0].strip().strip('"').strip("'")
                if k.endswith('KEY') or k.startswith('LLM'):
                    DOTENV_REPORT.append(f'{k}: ' + ('EMPTY in .env' if not v else ('ignored, shell already has it' if os.environ.get(k) else f'loaded ({len(v)} chars)')))
                if v and not os.environ.get(k): os.environ[k] = v
_load_dotenv()
_default_db = '/tmp/growth_center.sqlite3' if os.environ.get('VERCEL') else ROOT / 'growth_center.sqlite3'
DB_PATH = Path(os.environ.get('CAMPUSFEST_DB') or _default_db)
HOST = os.environ.get('HOST', '0.0.0.0' if os.environ.get('PORT') else '127.0.0.1')  # hosted platforms set PORT and need 0.0.0.0
PORT = int(os.environ.get('PORT', '8000'))
GEMINI_API_KEY = os.environ.get('GEMINI_API_KEY', '').strip()
GEMINI_MODEL = os.environ.get('GEMINI_MODEL', 'gemini-3.8-flash').strip()
GEMINI_BASE_URL = os.environ.get('GEMINI_BASE_URL', 'https://generativelanguage.googleapis.com/v1beta').rstrip('/')
GEMINI_THINKING = os.environ.get('GEMINI_THINKING_LEVEL', 'medium').strip().lower()

BASE_ALLOC = {
    'C01': 45000, 'C02': 55000, 'C03': 35000, 'C04': 65000,
    'C05': 45000, 'C06': 25000, 'C07': 30000,
}
STRETCH_ALLOC = {
    'C01': 65000, 'C02': 75000, 'C03': 60000, 'C04': 80000,
    'C05': 70000, 'C06': 30000, 'C07': 35000,
}

DEFAULT_THRESHOLDS = {
    'scale_cpa_max': 120,
    'scale_showup_min': 0.75,
    'watch_cpa_max': 160,
    'watch_showup_min': 0.65,
    'fix_showup_below': 0.60,
    'stop_optout_above': 0.15,
    'showup_scale': 0.65,
    'showup_change': 0.60,
    'college_cpa_scale': 100,
    'college_cpa_stop': 130,
    'referral_cpa_scale': 90,
    'referral_cpa_stop': 120,
    'reallocation_cpa_scale': 125,
    'reallocation_cpa_stop': 200,
    'recovery_scale_rate': 0.10,
    'recovery_change_rate': 0.05,
    'recovery_optout_stop': 0.05,
}

EXPERIMENTS = [
    {
        'id': 'EXP01', 'rank': 1, 'ice': 576, 'incremental_attendees': 103, 'budget_inr': 12000, 'name': 'Show-up engine', 'hypothesis': 'A T-7 / T-2 / event-day reminder sequence plus calendar-add lifts Paid Social and Creator show-up from 50% to at least 65%.',
        'kpi': 'Paid Social + Creator attendance / registrations', 'current': '50% / 50%',
        'scale': '>=65% show-up and opt-out <=6%', 'change': '<60% at T-2 confirmation or calendar-add <40%',
        'stop': 'Opt-out >12% or no lift after two cohorts', 'owner': 'CRM / Growth Ops',
    },
    {
        'id': 'EXP02', 'rank': 2, 'ice': 448, 'incremental_attendees': 260, 'budget_inr': 55000, 'name': 'College club bundles', 'hypothesis': 'Club-led group passes compound distribution and preserve high show-up.',
        'kpi': 'College Partnerships cost per verified attendee; show-up', 'current': '₹81; 86%',
        'scale': 'CPA <=₹100 and show-up >=80%', 'change': 'CPA ₹101-130 or partner activation <70%',
        'stop': 'CPA >₹130 for two cohorts', 'owner': 'Partnerships Lead',
    },
    {
        'id': 'EXP03', 'rank': 3, 'ice': 448, 'incremental_attendees': 210, 'budget_inr': 35000, 'name': 'Student referral loop', 'hypothesis': 'Tiered team passes activate trusted peer networks at low acquisition cost.',
        'kpi': 'Student Referrals CPA; show-up', 'current': '₹69; 79%',
        'scale': 'CPA <=₹90 and show-up >=75%', 'change': 'Fewer than 0.25 verified referrals per eligible referrer',
        'stop': 'CPA >₹120 or suspected duplicate/fraud rate >5%', 'owner': 'Referral Lead',
    },
    {
        'id': 'EXP04', 'rank': 4, 'ice': 392, 'incremental_attendees': 205, 'budget_inr': 15000, 'name': 'Budget & creator yield', 'hypothesis': 'Shift spend from weak-show-up paid/creator cohorts into partnerships and referrals; pay creators on verified outcomes.',
        'kpi': 'Blended cost per verified attendee; incremental attendees per ₹10k', 'current': '₹142 attributed blended CPA',
        'scale': 'Blended CPA <=₹125 and controlled lift >=10%', 'change': 'Marginal CPA rises >30% after +50% spend',
        'stop': 'CPA >₹200 for two review windows', 'owner': 'Growth Lead',
    },
    {
        'id': 'EXP05', 'rank': 5, 'ice': 336, 'incremental_attendees': 62, 'budget_inr': 3000, 'name': 'Waitlist & cancellation recovery', 'hypothesis': 'A frequency-capped recovery sequence can convert the 300 cancelled / waitlisted / interested records without contacting opt-outs.',
        'kpi': 'Re-registrations from eligible status cohorts; opt-out rate', 'current': '300 eligible records; recovery not captured',
        'scale': 'Recovery >=10% and opt-out <=4%', 'change': 'Recovery <5% after two touches',
        'stop': 'Opt-out >5%; suppress immediately', 'owner': 'Lifecycle Lead',
    },
]

SCHEMA = r'''
PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS events (
  event_name TEXT, history_start TEXT, history_end TEXT, event_starts_at TEXT,
  event_ends_at TEXT, timezone TEXT, currency TEXT, fictional INTEGER
);
CREATE TABLE IF NOT EXISTS targets (
  effective_at TEXT PRIMARY KEY, identified_external_people_goal INTEGER,
  registration_goal INTEGER, unique_external_visitors_goal INTEGER,
  marketing_budget_inr REAL, target_version TEXT
);
CREATE TABLE IF NOT EXISTS campaigns (
  campaign_id TEXT PRIMARY KEY, campaign_name TEXT, channel TEXT, target_audience TEXT,
  objective TEXT, owner_name TEXT, created_at TEXT, planned_start_at TEXT,
  planned_end_at TEXT, owner_id TEXT
);
CREATE TABLE IF NOT EXISTS daily_marketing (
  activity_id TEXT PRIMARY KEY, campaign_id TEXT, campaign_name TEXT, owner_name TEXT,
  activity_date TEXT, impressions REAL, clicks REAL, reported_reach REAL,
  landing_page_sessions REAL, registration_starts REAL, marketing_spend_inr REAL,
  platform TEXT, owner_id TEXT
);
CREATE TABLE IF NOT EXISTS people (
  person_id TEXT PRIMARY KEY, person_name TEXT, person_type TEXT, first_seen_at TEXT,
  first_touch_source TEXT, first_campaign_name TEXT, owner_name TEXT,
  first_campaign_id TEXT, owner_id TEXT
);
CREATE TABLE IF NOT EXISTS interactions (
  interaction_id TEXT PRIMARY KEY, person_id TEXT, person_name TEXT, campaign_name TEXT,
  owner_name TEXT, occurred_at TEXT, event_type TEXT, detail TEXT, campaign_id TEXT, owner_id TEXT
);
CREATE TABLE IF NOT EXISTS registrations (
  registration_id TEXT PRIMARY KEY, person_id TEXT, person_name TEXT, campaign_name TEXT,
  owner_name TEXT, registered_at TEXT, campaign_id TEXT, owner_id TEXT
);
CREATE TABLE IF NOT EXISTS registration_history (
  history_id TEXT PRIMARY KEY, registration_id TEXT, person_id TEXT, person_name TEXT,
  campaign_name TEXT, owner_name TEXT, effective_at TEXT, status TEXT,
  campaign_id TEXT, owner_id TEXT
);
CREATE TABLE IF NOT EXISTS checkins (
  event_id TEXT PRIMARY KEY, person_id TEXT, person_name TEXT, campaign_name TEXT,
  owner_name TEXT, occurred_at TEXT, result TEXT, verification TEXT, source TEXT,
  registration_id TEXT, campaign_id TEXT, owner_id TEXT
);
CREATE TABLE IF NOT EXISTS sponsor_activations (
  activation_id TEXT PRIMARY KEY, brand_name TEXT, opportunity_name TEXT,
  attendee_campaign_name TEXT, activation_note TEXT, linked_at TEXT,
  brand_id TEXT, opportunity_id TEXT, attendee_campaign_id TEXT
);
CREATE TABLE IF NOT EXISTS plan_campaigns (
  campaign_id TEXT PRIMARY KEY, campaign_name TEXT, owner_name TEXT, owner_id TEXT,
  status TEXT, budget REAL, target_attendees REAL, actual_registrations REAL DEFAULT 0,
  actual_attendees REAL DEFAULT 0, actual_spend REAL DEFAULT 0, notes TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS tasks (
  task_id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, campaign_id TEXT,
  owner TEXT, due_date TEXT, status TEXT DEFAULT 'Not started', priority TEXT DEFAULT 'Medium',
  source TEXT DEFAULT 'manual', created_by TEXT DEFAULT 'user', description TEXT DEFAULT '',
  created_at TEXT
);
CREATE TABLE IF NOT EXISTS decisions_log (
  decision_id INTEGER PRIMARY KEY AUTOINCREMENT, decision TEXT, campaign_id TEXT,
  reason TEXT, before_json TEXT, after_json TEXT, created_at TEXT
);
CREATE TABLE IF NOT EXISTS chat_sessions (
  session_id TEXT PRIMARY KEY, title TEXT, created_at TEXT, updated_at TEXT
);
CREATE TABLE IF NOT EXISTS chat_messages (
  message_id INTEGER PRIMARY KEY AUTOINCREMENT, session_id TEXT, role TEXT,
  content TEXT, trace_json TEXT, created_at TEXT
);
CREATE TABLE IF NOT EXISTS action_drafts (
  draft_id INTEGER PRIMARY KEY AUTOINCREMENT, session_id TEXT, draft_type TEXT,
  payload_json TEXT, rationale TEXT, status TEXT DEFAULT 'pending_confirmation', created_at TEXT
);
CREATE TABLE IF NOT EXISTS plan_scenarios (
  scenario_id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, budgets_json TEXT,
  output_json TEXT, created_at TEXT
);
CREATE TABLE IF NOT EXISTS thresholds (
  threshold_key TEXT PRIMARY KEY, threshold_value REAL
);
'''

TABLES = {
    'events': ['event_name','history_start','history_end','event_starts_at','event_ends_at','timezone','currency','fictional'],
    'targets': ['effective_at','identified_external_people_goal','registration_goal','unique_external_visitors_goal','marketing_budget_inr','target_version'],
    'campaigns': ['campaign_name','channel','target_audience','objective','owner_name','created_at','planned_start_at','planned_end_at','campaign_id','owner_id'],
    'daily_marketing': ['campaign_name','owner_name','activity_date','impressions','clicks','reported_reach','landing_page_sessions','registration_starts','marketing_spend_inr','platform','activity_id','campaign_id','owner_id'],
    'people': ['person_name','person_type','first_seen_at','first_touch_source','first_campaign_name','owner_name','person_id','first_campaign_id','owner_id'],
    'interactions': ['person_name','campaign_name','owner_name','occurred_at','event_type','detail','interaction_id','person_id','campaign_id','owner_id'],
    'registrations': ['person_name','campaign_name','owner_name','registered_at','registration_id','person_id','campaign_id','owner_id'],
    'registration_history': ['person_name','campaign_name','owner_name','effective_at','status','history_id','registration_id','person_id','campaign_id','owner_id'],
    'checkins': ['person_name','campaign_name','owner_name','occurred_at','result','verification','source','event_id','person_id','registration_id','campaign_id','owner_id'],
    'sponsor_activations': ['brand_name','opportunity_name','attendee_campaign_name','activation_note','linked_at','activation_id','brand_id','opportunity_id','attendee_campaign_id'],
}


def now_iso():
    return datetime.now().isoformat(timespec='seconds')

def connect(path: Path | str | None = None):
    if path is None:
        path = DB_PATH
    conn = sqlite3.connect(str(path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute('PRAGMA foreign_keys=ON')
    return conn

def _insert_dicts(conn, table, rows):
    if not rows:
        return
    columns = TABLES[table]
    sql = f"INSERT INTO {table} ({','.join(columns)}) VALUES ({','.join('?' for _ in columns)})"
    values = []
    for row in rows:
        values.append(tuple(int(row.get(c)) if c == 'fictional' and isinstance(row.get(c), bool) else row.get(c) for c in columns))
    conn.executemany(sql, values)

def load_json(path):
    return json.loads(path.read_text(encoding='utf-8'))

def clean_seed(conn):
    data = load_json(DATA / 'attendee_2025_clean.json')
    sponsors = load_json(DATA / 'sponsor_activations.json')
    for table in TABLES:
        conn.execute(f'DELETE FROM {table}')
    for table in TABLES:
        _insert_dicts(conn, table, data.get(table, []) if table != 'sponsor_activations' else sponsors)
    conn.execute('DELETE FROM plan_campaigns')
    conn.execute('DELETE FROM tasks')
    conn.execute('DELETE FROM decisions_log')
    conn.execute('DELETE FROM action_drafts')
    conn.execute('DELETE FROM plan_scenarios')
    conn.execute('DELETE FROM chat_messages')
    conn.execute('DELETE FROM chat_sessions')
    conn.execute('DELETE FROM thresholds')
    for key, value in DEFAULT_THRESHOLDS.items():
        conn.execute('INSERT INTO thresholds(threshold_key,threshold_value) VALUES(?,?)', (key, value))
    campaign_rows = conn.execute('SELECT campaign_id,campaign_name,owner_name,owner_id FROM campaigns ORDER BY campaign_id').fetchall()
    # Seed plan targets from the base budget distribution. Target attendees are filled from the same live model.
    for r in campaign_rows:
        cid = r['campaign_id']
        conn.execute('''INSERT INTO plan_campaigns(campaign_id,campaign_name,owner_name,owner_id,status,budget,target_attendees,actual_registrations,actual_attendees,actual_spend,notes)
                        VALUES(?,?,?,?,?,?,?,?,?,?,?)''',
                     (cid, r['campaign_name'], r['owner_name'], r['owner_id'], 'Active', BASE_ALLOC[cid], 0, 0, 0, 0, 'CampusFest 2027 editable plan layer'))
    conn.commit()
    # Fill per-campaign base target after baseline metrics are queryable.
    fc = forecast_plan(conn, {r['campaign_id']: BASE_ALLOC[r['campaign_id']] for r in campaign_rows})
    for item in fc['campaigns']:
        conn.execute('UPDATE plan_campaigns SET target_attendees=? WHERE campaign_id=?', (item['attendees_net'], item['campaign_id']))
    _seed_tasks(conn)
    conn.commit()

def _seed_tasks(conn):
    rows = [
        ('Build T-7 / T-2 / event-day reminder sequence', 'C02', 'Arjun Verma', '2027-03-08', 'In progress', 'High', 'manual', 'Growth Ops', 'Add calendar, WhatsApp/email confirmation, opt-out suppression and holdout tagging.'),
        ('Sign 20 college club bundle partners', 'C04', 'Meera Iyer', '2027-03-01', 'Not started', 'High', 'manual', 'Partnerships', 'Pilot 10 matched colleges; track registrations and verified attendance by partner code.'),
        ('Launch tiered referral codes and team passes', 'C05', 'Dev Malhotra', '2027-03-05', 'Not started', 'High', 'manual', 'Growth Ops', 'Validate referral identity, deduplicate invitees and cap reward spend.'),
        ('Move creator deals to verified-attendee payout', 'C03', 'Nisha Rao', '2027-03-10', 'Not started', 'Medium', 'manual', 'Growth Lead', 'Require campaign-level links and payout only on verified external check-ins.'),
        ('Create opt-out-safe waitlist recovery cohort', 'C07', 'Nisha Rao', '2027-03-12', 'Not started', 'Medium', 'manual', 'Lifecycle', 'Recover cancelled, waitlisted and interested records; exclude opted-out people.'),
    ]
    conn.executemany('''INSERT INTO tasks(title,campaign_id,owner,due_date,status,priority,source,created_by,description,created_at)
                        VALUES(?,?,?,?,?,?,?,?,?,?)''', [(*r, now_iso()) for r in rows])

def setup_db(path: Path | str | None = None, reset=False):
    if path is None:
        path = DB_PATH
    conn = connect(path)
    conn.executescript(SCHEMA)
    if reset or not conn.execute('SELECT COUNT(*) AS n FROM campaigns').fetchone()['n']:
        clean_seed(conn)
    conn.commit()
    return conn

if os.environ.get('VERCEL'):
    _seed_file = ROOT / 'seed' / 'growth_center_seed.sqlite3'
    if not DB_PATH.exists() and _seed_file.exists():
        DB_PATH.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(_seed_file, DB_PATH)
    setup_db(DB_PATH).close()


def as_date(value):
    if not value:
        return None
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None

def in_range(value, start=None, end=None):
    d = as_date(value)
    if not d:
        return True
    if start and d < as_date(start):
        return False
    if end and d > as_date(end):
        return False
    return True

def row_dicts(conn, table):
    return [dict(r) for r in conn.execute(f'SELECT * FROM {table}').fetchall()]

_BM_CACHE = {}
def baseline_metrics(conn, start=None, end=None, campaign_id=None):
    import copy
    path = conn.execute('PRAGMA database_list').fetchone()[2]
    sig = tuple((os.stat(f).st_mtime_ns, os.stat(f).st_size) if os.path.exists(f) else 0 for f in (path, path + '-wal'))
    key = (path, sig, start, end, campaign_id)
    if key not in _BM_CACHE:
        if len(_BM_CACHE) > 40: _BM_CACHE.clear()
        _BM_CACHE[key] = _baseline_metrics_uncached(conn, start, end, campaign_id)
    return copy.deepcopy(_BM_CACHE[key])

def _baseline_metrics_uncached(conn, start=None, end=None, campaign_id=None):
    campaigns = {r['campaign_id']: dict(r) for r in conn.execute('SELECT * FROM campaigns').fetchall()}
    people = {r['person_id']: dict(r) for r in conn.execute('SELECT person_id,person_type,first_campaign_id,first_seen_at,person_name FROM people').fetchall()}
    # Deduplication has already been applied at ingestion; the primary keys enforce it in SQLite.
    daily = [dict(r) for r in conn.execute('SELECT * FROM daily_marketing').fetchall() if in_range(r['activity_date'], start, end)]
    interactions = [dict(r) for r in conn.execute('SELECT * FROM interactions').fetchall() if in_range(r['occurred_at'], start, end)]
    regs = [dict(r) for r in conn.execute('SELECT * FROM registrations').fetchall() if in_range(r['registered_at'], start, end)]
    history = [dict(r) for r in conn.execute('SELECT * FROM registration_history').fetchall() if (end is None or as_date(r['effective_at']) is None or as_date(r['effective_at']) <= as_date(end))]
    checkins = [dict(r) for r in conn.execute('SELECT * FROM checkins').fetchall() if in_range(r['occurred_at'], start, end)]

    latest = {}
    for h in history:
        rid = h['registration_id']
        key = (h['effective_at'] or '', h['history_id'] or '')
        if rid not in latest or key > latest[rid][0]:
            latest[rid] = (key, h)
    latest_rows = [v[1] for v in latest.values()]
    filtered_reg_ids = {r['registration_id'] for r in regs}
    valid_people = set()
    valid_events = []
    walkin_people = set()
    for ck in checkins:
        person = people.get(ck['person_id'])
        if ck['result'] == 'admitted' and ck['verification'] == 'verified' and person and person['person_type'] == 'external':
            valid_events.append(ck)
            valid_people.add(ck['person_id'])
            if not ck.get('registration_id'):
                walkin_people.add(ck['person_id'])
    # Every admitted person is counted once, then attributed by People.first_campaign_id (first touch).
    attendees_by_campaign = Counter()
    unattributed_attendees = set()
    for pid in valid_people:
        cid = people[pid].get('first_campaign_id')
        if cid in campaigns:
            attendees_by_campaign[cid] += 1
        else:
            unattributed_attendees.add(pid)

    all_campaign_ids = [cid for cid in campaigns if not campaign_id or cid == campaign_id]
    metrics = []
    for cid in all_campaign_ids:
        camp = campaigns[cid]
        dly = [x for x in daily if x['campaign_id'] == cid]
        its = [x for x in interactions if x['campaign_id'] == cid]
        person_ids = {pid for pid, p in people.items() if p['person_type'] == 'external' and p.get('first_campaign_id') == cid and in_range(p.get('first_seen_at'), start, end)}
        regs_c = [r for r in regs if people.get(r['person_id'], {}).get('first_campaign_id') == cid]
        latest_c = [h for h in latest_rows if h['registration_id'] in filtered_reg_ids and people.get(h['person_id'], {}).get('first_campaign_id') == cid]
        statuses = Counter(h['status'] for h in latest_c)
        page_people = {x['person_id'] for x in its if x['event_type'] == 'page_visit' and people.get(x['person_id'], {}).get('first_campaign_id') == cid}
        start_people = {x['person_id'] for x in its if x['event_type'] == 'registration_start' and people.get(x['person_id'], {}).get('first_campaign_id') == cid}
        optouts = {x['person_id'] for x in its if x['event_type'] == 'opted_out' and people.get(x['person_id'], {}).get('first_campaign_id') == cid}
        spend = sum(float(x['marketing_spend_inr'] or 0) for x in dly)
        reach = sum(float(x['reported_reach'] or 0) for x in dly)
        sessions = sum(float(x['landing_page_sessions'] or 0) for x in dly)
        daily_starts = sum(float(x['registration_starts'] or 0) for x in dly)
        regs_n = len({x['registration_id'] for x in regs_c})
        confirmed = statuses['confirmed']
        attended = int(attendees_by_campaign[cid])
        cpa = spend / attended if attended else None
        show = attended / regs_n if regs_n else 0
        confirm_rate = confirmed / regs_n if regs_n else 0
        optout_rate = len(optouts) / len(person_ids) if person_ids else 0
        metrics.append({
            'campaign_id': cid, 'campaign_name': camp['campaign_name'], 'channel': camp['channel'],
            'owner_name': camp['owner_name'], 'objective': camp['objective'],
            'spend': spend, 'platform_reach': reach, 'landing_sessions': sessions,
            'identified_people': len(person_ids), 'page_visitors': len(page_people),
            'registration_starts': len(start_people), 'daily_reported_registration_starts': daily_starts,
            'registrations': regs_n, 'confirmed': confirmed, 'cancelled': statuses['cancelled'],
            'waitlisted': statuses['waitlisted'], 'interested': statuses['interested'],
            'attended': attended, 'cost_per_registration': spend / regs_n if regs_n else None,
            'cost_per_attendee': cpa, 'showup_rate': show, 'confirm_rate': confirm_rate,
            'optouts': len(optouts), 'optout_rate': optout_rate,
            'reach_to_sessions': sessions / reach if reach else 0,
            'sessions_to_identified': len(person_ids) / sessions if sessions else 0,
            'identified_to_start': len(start_people) / len(person_ids) if person_ids else 0,
            'start_to_registration': regs_n / len(start_people) if start_people else 0,
            'registration_to_confirmed': confirm_rate,
            'confirmed_to_attended': attended / confirmed if confirmed else 0,
        })
    # All totals retain the non-unique platform metrics as volumes, not people.
    def sum_field(key):
        return sum(x[key] for x in metrics)
    total_regs = sum(x['registrations'] for x in metrics)
    total_confirmed = sum(x['confirmed'] for x in metrics)
    total_att = sum(x['attended'] for x in metrics)
    status_counts = Counter(h['status'] for h in latest_rows if h['registration_id'] in filtered_reg_ids and (not campaign_id or people.get(h['person_id'], {}).get('first_campaign_id') == campaign_id))
    # Walk-ins are unique people with at least one verified admitted check-in without a registration ID.
    walkin_people_for_filter = set()
    for pid in valid_people:
        if any(x['person_id'] == pid and not x.get('registration_id') for x in valid_events):
            walkin_people_for_filter.add(pid)
    if campaign_id:
        walkin_people_for_filter = {pid for pid in walkin_people_for_filter if people[pid].get('first_campaign_id') == campaign_id}
    unattributed_count = len({pid for pid in valid_people if not people[pid].get('first_campaign_id')}) if not campaign_id else len({pid for pid in valid_people if not people[pid].get('first_campaign_id')})
    total_spend = sum_field('spend')
    total_attended = sum_field('attended')
    total_reach = sum_field('platform_reach')
    total_sessions = sum_field('landing_sessions')
    total_identified = sum_field('identified_people')
    total_page = sum_field('page_visitors')
    total_starts = sum_field('registration_starts')
    total_optouts = sum_field('optouts')
    return {
        'campaigns': metrics,
        'totals': {
            'spend': total_spend, 'platform_reach': total_reach, 'landing_sessions': total_sessions,
            'identified_people': total_identified, 'page_visitors': total_page,
            'registration_starts': total_starts, 'registrations': total_regs,
            'confirmed': total_confirmed, 'cancelled': status_counts['cancelled'],
            'waitlisted': status_counts['waitlisted'], 'interested': status_counts['interested'],
            'attended_attributed': total_attended, 'walkins': len(walkin_people_for_filter),
            'unattributed_attendees': unattributed_count, 'attended_total': total_attended + len(walkin_people_for_filter) if not campaign_id else total_attended,
            'optouts': total_optouts, 'cost_per_registration': total_spend / total_regs if total_regs else None,
            'cost_per_attendee': total_spend / total_attended if total_attended else None,
            'registration_to_attendance': total_attended / total_regs if total_regs else 0,
        },
    }


def peak_day_share(conn):
    rows = conn.execute("SELECT c.person_id, substr(c.occurred_at,1,10) d FROM checkins c JOIN people p ON p.person_id=c.person_id WHERE c.result='admitted' AND c.verification='verified' AND p.person_type='external'").fetchall()
    days = defaultdict(set)
    for r in rows: days[r['d']].add(r['person_id'])
    uniq = set().union(*days.values()) if days else set()
    return (max(len(v) for v in days.values()) / len(uniq)) if uniq else 1.0, {k: len(v) for k, v in sorted(days.items())}, len(uniq)

def forecast_plan(conn, budgets: dict[str, float] | None = None, overlap_haircut=0.08, paid_creator_showup=0.60, reach_to_registration_multiplier=1.0):
    baseline = baseline_metrics(conn)
    metrics = {m['campaign_id']: m for m in baseline['campaigns']}
    plan_rows = {r['campaign_id']: dict(r) for r in conn.execute('SELECT * FROM plan_campaigns').fetchall()}
    budgets = budgets or {cid: float(row['budget']) for cid, row in plan_rows.items()}
    result = []
    for cid, m in metrics.items():
        row_state = plan_rows.get(cid, {})
        budget = max(0.0, float(budgets.get(cid, 0)))
        if row_state.get('status') == 'Paused':
            budget = 0.0
        old_spend = float(m['spend'] or 0)
        old_cpa = float(m['cost_per_attendee'] or 0)
        if old_spend <= 0 or old_cpa <= 0:
            continue
        first_band = min(budget, 1.5 * old_spend) / old_cpa
        marginal_band = max(0.0, budget - 1.5 * old_spend) / (old_cpa * 1.30)
        historic_show = float(m['showup_rate'] or 0)
        new_show = paid_creator_showup if cid in ('C02', 'C03') else historic_show
        uplift = new_show / historic_show if historic_show else 1.0
        raw_att = (first_band + marginal_band) * uplift * reach_to_registration_multiplier
        required_reg = raw_att / new_show if new_show else 0
        reg_per_start = (m['registrations'] / m['registration_starts']) if m['registration_starts'] else 1.0
        start_per_identified = (m['registration_starts'] / m['identified_people']) if m['identified_people'] else 1.0
        identified = required_reg / reg_per_start / start_per_identified if reg_per_start and start_per_identified else 0
        # Invert the historic page/landing-session and landing-session/reach rates.
        page_per_session = m['page_visitors'] / m['landing_sessions'] if m['landing_sessions'] else 0
        sessions_per_reach = m['landing_sessions'] / m['platform_reach'] if m['platform_reach'] else 0
        sessions = identified / page_per_session if page_per_session else 0
        reach = sessions / sessions_per_reach if sessions_per_reach else 0
        confirmed_rate = m['confirm_rate']
        confirmed = required_reg * confirmed_rate
        result.append({
            'campaign_id': cid, 'campaign_name': m['campaign_name'], 'budget': budget,
            'historic_cpa': old_cpa, 'historic_showup': historic_show,
            'planned_showup': new_show, 'first_band_attendees': first_band * uplift * reach_to_registration_multiplier,
            'marginal_attendees': marginal_band * uplift * reach_to_registration_multiplier,
            'attendees_pre_haircut': raw_att, 'attendees_net': raw_att * (1 - overlap_haircut),
            'registrations': required_reg, 'confirmed': confirmed,
            'registration_starts': required_reg / reg_per_start if reg_per_start else 0,
            'identified_people': identified, 'landing_sessions': sessions, 'platform_reach': reach,
            'optout_rate': m['optout_rate'], 'cost_per_attendee_plan': budget / (raw_att * (1-overlap_haircut)) if raw_att else None,
        })
    pre = sum(x['attendees_pre_haircut'] for x in result)
    net = pre * (1 - overlap_haircut)
    budget_total = sum(float(x['budget']) for x in result)
    totals = {key: sum(x[key] for x in result) for key in ['registrations','confirmed','registration_starts','identified_people','landing_sessions','platform_reach','attendees_net','attendees_pre_haircut']}
    hard_capacity = 1800 * 2
    confirmed_cap_with_buffer = hard_capacity / (1 - 0.10)
    over_capacity = max(0.0, totals['confirmed'] - confirmed_cap_with_buffer)
    plan_actuals = {
        'registrations': sum(float(r.get('actual_registrations') or 0) for r in plan_rows.values()),
        'attendees': sum(float(r.get('actual_attendees') or 0) for r in plan_rows.values()),
        'spend': sum(float(r.get('actual_spend') or 0) for r in plan_rows.values()),
    }
    share, per_day, uniq_total = peak_day_share(conn)
    walkins = baseline['totals'].get('walkins', 0)
    peak_load = (net + walkins) * share
    daily_cap = 1800
    cap_extra = {'peak_day_share': share, 'baseline_attendees_per_day': per_day, 'expected_walkins': walkins,
                 'daily_capacity': daily_cap, 'expected_peak_day_load': peak_load,
                 'daily_headroom': daily_cap - peak_load, 'daily_over_pct': max(0.0, peak_load / daily_cap - 1)}
    return {
        'campaigns': result, 'budget': budget_total, 'plan_actuals': plan_actuals, 'attendees_pre_haircut': pre,
        'attendees': net, 'cost_per_attendee': budget_total/net if net else None,
        'overlap_haircut': overlap_haircut, 'reach_to_registration_multiplier': reach_to_registration_multiplier,
        'paid_creator_showup': paid_creator_showup, 'totals': totals,
        'capacity': {'per_day': 1800, 'days': 2, 'hard_attendee_capacity': hard_capacity,
                    'no_show_buffer': 0.10, 'max_confirmed_with_buffer': confirmed_cap_with_buffer,
                    'expected_attendee_headroom': hard_capacity - net, 'confirmed_overage': over_capacity,
                    'warning': bool(over_capacity > 0 or net > hard_capacity or peak_load > daily_cap), **cap_extra},
    }



def sensitivity_analysis(conn, budgets=None, overlap_haircut=0.08):
    """One-variable-at-a-time sensitivity using the same forecast engine."""
    current = budgets or {r['campaign_id']: float(r['budget']) for r in conn.execute('SELECT campaign_id,budget FROM plan_campaigns').fetchall()}
    base = forecast_plan(conn, current, overlap_haircut=overlap_haircut)
    reach_low = forecast_plan(conn, current, overlap_haircut=overlap_haircut, reach_to_registration_multiplier=0.90)['attendees']
    reach_high = forecast_plan(conn, current, overlap_haircut=overlap_haircut, reach_to_registration_multiplier=1.10)['attendees']
    # Hold modeled registrations constant; shift the model-implied overall attendance yield by +/-5 percentage points.
    reg = float(base['totals']['registrations'] or 0)
    implied_rate = (base['attendees_pre_haircut'] / reg) if reg else 0
    attendance_low = max(0, implied_rate - 0.05) * reg * (1 - overlap_haircut)
    attendance_high = min(1, implied_rate + 0.05) * reg * (1 - overlap_haircut)
    low_budget = {cid: float(v) * 0.90 for cid, v in current.items()}
    high_budget = {cid: float(v) * 1.10 for cid, v in current.items()}
    budget_low = forecast_plan(conn, low_budget, overlap_haircut=overlap_haircut)['attendees']
    budget_high = forecast_plan(conn, high_budget, overlap_haircut=overlap_haircut)['attendees']
    return {
        'base_attendees': base['attendees'],
        'registration_to_attendance_rate_before_overlap': implied_rate,
        'rows': [
            {'driver':'End-to-end reach → registration yield','low_assumption':'-10%','base':base['attendees'],'low':reach_low,'high':reach_high,'high_assumption':'+10%'},
            {'driver':'Registration → attendance yield','low_assumption':'-5 percentage points','base':base['attendees'],'low':attendance_low,'high':attendance_high,'high_assumption':'+5 percentage points'},
            {'driver':'Total budget (proportional mix)','low_assumption':'-10% budget','base':base['attendees'],'low':budget_low,'high':budget_high,'high_assumption':'+10% budget'},
        ],
        'method':'One-variable-at-a-time; all other assumptions held constant. The attendance-yield sensitivity applies +/-5pp to the forecast blended registration-to-attendance rate before the overlap reserve.'
    }


def status_for(m, thresholds):
    if m['optout_rate'] > thresholds['stop_optout_above'] or m.get('status') == 'Paused':
        return 'Stop'
    cpa = m['cost_per_attendee'] or 0
    show = m['showup_rate'] or 0
    if cpa <= thresholds['scale_cpa_max'] and show >= thresholds['scale_showup_min']:
        return 'Scale'
    if cpa <= thresholds['watch_cpa_max'] and show >= thresholds['watch_showup_min']:
        return 'Watch'
    return 'Fix'

def get_thresholds(conn):
    rows = conn.execute('SELECT threshold_key,threshold_value FROM thresholds').fetchall()
    values = dict(DEFAULT_THRESHOLDS)
    values.update({r['threshold_key']: float(r['threshold_value']) for r in rows})
    return values

def diagnose(conn, start=None, end=None):
    data = baseline_metrics(conn, start, end)
    t = get_thresholds(conn)
    pstat = {r['campaign_id']: r['status'] for r in conn.execute('SELECT campaign_id,status FROM plan_campaigns').fetchall()}
    out = []
    for m in data['campaigns']:
        # The meaningful, person-linked funnel begins at identified people. Platform reach is not unique.
        funnel = [
            ('Identified → registration start', m['identified_people'], m['registration_starts']),
            ('Registration start → registration', m['registration_starts'], m['registrations']),
            ('Registration → confirmed', m['registrations'], m['confirmed']),
            ('Confirmed → admitted', m['confirmed'], m['attended']),
        ]
        drops = []
        for label, before, after in funnel:
            rate = after / before if before else 0
            if before >= after:
                drops.append((1-rate, label, rate))
            else:
                # If downstream counts exceed an event-instrumented upstream count, surface a coverage caveat.
                drops.append((0, label + ' (upstream event coverage gap)', rate))
        largest = max(drops, key=lambda x: x[0]) if drops else (0,'No measurable drop',0)
        m2 = dict(m)
        m2['plan_status'] = pstat.get(m['campaign_id'])
        m2['status'] = 'Paused' if m2['plan_status'] == 'Paused' else None
        m2['status'] = status_for(m2, t)
        m2['bottleneck'] = largest[1]
        m2['bottleneck_drop'] = largest[0]
        out.append(m2)
    return out


def run_budget_scenario(conn, changes=None, budgets=None, name='Scenario'):
    current = {r['campaign_id']: float(r['budget']) for r in conn.execute('SELECT campaign_id,budget FROM plan_campaigns').fetchall()}
    if budgets:
        current.update({k: float(v) for k,v in budgets.items() if k in current})
    for cid, delta in (changes or {}).items():
        if cid in current:
            current[cid] = max(0, current[cid] + float(delta))
    output = forecast_plan(conn, current)
    output['sensitivity'] = sensitivity_analysis(conn, current)
    baseline_out = forecast_plan(conn, {r['campaign_id']: BASE_ALLOC[r['campaign_id']] for r in conn.execute('SELECT campaign_id FROM campaigns').fetchall()})
    output['change_vs_current'] = output['attendees'] - forecast_plan(conn)['attendees']
    output['change_vs_base'] = output['attendees'] - baseline_out['attendees']
    output['name'] = name
    return output


def get_targets_and_budget(conn):
    targets = [dict(r) for r in conn.execute('SELECT * FROM targets ORDER BY effective_at').fetchall()]
    plan = forecast_plan(conn)
    return {'historical_targets': targets, 'active_historical_target': targets[-1] if targets else None,
            'plan_budget': plan['budget'], 'plan_projection': plan['attendees'], 'plan_cost_per_attendee': plan['cost_per_attendee'],
            'capacity': plan['capacity'],
            'actual_spend_2025_inr': baseline_metrics(conn)['totals']['spend'],
            'definitions': 'marketing_budget_inr and plan_budget are PLANNED budgets. actual_spend_2025_inr is what was actually spent.'}

def get_trend(conn, metric='attended', campaign=None, grain='week'):
    table_map = {'spend': ('daily_marketing','marketing_spend_inr','activity_date'),
                 'reach': ('daily_marketing','reported_reach','activity_date'),
                 'sessions': ('daily_marketing','landing_page_sessions','activity_date'),
                 'attended': ('checkins',None,'occurred_at')}
    if metric not in table_map:
        return {'available': False, 'reason': f'Metric {metric} is not available.'}
    table, field, date_field = table_map[metric]
    rows = [dict(r) for r in conn.execute(f'SELECT * FROM {table}' + (' ORDER BY occurred_at ASC' if metric == 'attended' else ' ORDER BY activity_date ASC')).fetchall()]
    buckets=defaultdict(float)
    if metric == 'attended':
        people={r['person_id']:dict(r) for r in conn.execute('SELECT person_id,person_type,first_campaign_id FROM people').fetchall()}
        seen=set()
        for r in rows:
            p=people.get(r['person_id'])
            if r['result']!='admitted' or r['verification']!='verified' or not p or p['person_type']!='external': continue
            if campaign and p['first_campaign_id']!=campaign: continue
            if r['person_id'] in seen: continue
            seen.add(r['person_id'])
            d=as_date(r[date_field])
            if not d: continue
            key=d.strftime('%Y-%m') if grain=='month' else d.strftime('%Y-W%W')
            buckets[key]+=1
    else:
        for r in rows:
            if campaign and r.get('campaign_id')!=campaign: continue
            d=as_date(r[date_field])
            if not d: continue
            key=d.strftime('%Y-%m') if grain=='month' else d.strftime('%Y-W%W')
            buckets[key]+=float(r.get(field) or 0)
    return {'metric':metric,'grain':grain,'campaign_id':campaign,'series':[{'period':k,'value':v} for k,v in sorted(buckets.items())]}


def data_availability(topic=''):
    normalized = (topic or '').lower()
    known = {
        'college': ('unavailable', 'No college, university, campus, department or institution field exists in People, Registrations, Registration History, Interactions or Check-ins.', 'Nearest proxy: campaign first-touch group (College Partnerships, Campus Ambassadors, etc.).', 'Add a required college_id / institution field at registration and validate it at check-in.'),
        'demographic': ('unavailable', 'No age, gender, course, year-of-study or demographic field is supplied.', 'Nearest proxy: campaign/channel cohort; it is not a demographic substitute.', 'Collect optional, consented demographic fields with a documented purpose and privacy notice.'),
        'city': ('unavailable', 'No attendee city, home location or travel-origin field is supplied.', 'Nearest proxy: the event city is a planning context only; it does not identify attendee origin.', 'Add a voluntary city/pincode field to registration.'),
        'creator': ('partial', 'Creator Partners is a campaign-level aggregate; no per-creator identity or payout data is present.', 'Nearest proxy: Creator Partners campaign CPA and show-up rate.', 'Add creator_id, link_id and verified-attendee attribution to every creator activation.'),
        'revenue': ('unavailable', 'No ticket price, revenue or spend-per-attendee field is supplied.', 'Nearest proxy: marketing cost per verified attendee; it is not revenue or contribution margin.', 'Capture ticket type, paid amount, refund and transaction ID.'),
        'causal': ('unavailable', 'No randomized holdout or experiment assignment field is supplied; campaign associations do not prove causal uplift.', 'Nearest proxy: observational first-touch cohort comparisons.', 'Add experiment_id, treatment/control assignment and exposure timestamps.'),
        'walkin': ('partial', 'Walk-ins can be counted by missing registration_id on verified admitted check-ins, but no walk-in acquisition cost is present.', 'Nearest proxy: 125 unique external walk-in people in the 2025 baseline.', 'Capture walk-in source and optional campaign/referrer at check-in.'),
        'post event': ('unavailable', 'The file ends on 20 April 2025; it cannot support claims about later campaigns or CampusFest 2027 actuals.', 'Nearest proxy: 2025 baseline rates and the editable 2026 plan layer.', 'Instrument 2026 campaign and event records and enter verified actuals.'),
        'no show': ('unavailable', 'No-show reasons or the reason for cancellation are not recorded.', 'Nearest proxy: registration-to-attendance rate by first-touch campaign.', 'Add structured cancellation/no-show reason codes to registration and check-in.'),
    }
    for key, val in known.items():
        if key in normalized or (key == 'post event' and ('2026' in normalized or 'after' in normalized)):
            return {'topic':topic,'availability':val[0],'missing':val[1],'proxy':val[2],'collection':val[3]}
    return {'topic':topic,'availability':'partial','missing':'No dedicated field or direct measurement has been identified for this question from the current source schema.',
            'proxy':'Use campaign-level first-touch metrics only when the question can be expressed at that level.',
            'collection':'Add a structured field or event before relying on this answer.'}


def list_tasks(conn, filters=None):
    filters=filters or {}
    sql='SELECT * FROM tasks WHERE 1=1'; args=[]
    if filters.get('campaign_id'):
        sql+=' AND campaign_id=?'; args.append(filters['campaign_id'])
    if filters.get('status'):
        sql+=' AND status=?'; args.append(filters['status'])
    if filters.get('owner'):
        sql+=' AND owner LIKE ?'; args.append('%'+filters['owner']+'%')
    sql+=' ORDER BY CASE priority WHEN "High" THEN 0 WHEN "Medium" THEN 1 ELSE 2 END, due_date'
    return [dict(r) for r in conn.execute(sql,args).fetchall()]


def run_tool(conn, name, args):
    args = args or {}
    if name == 'get_funnel':
        d=baseline_metrics(conn, args.get('start_date'), args.get('end_date'), args.get('campaign_id'))
        return {'filters':args,'attribution':'People.first_campaign_id (first touch)','date_range':{'start':args.get('start_date') or '2025-01-15','end':args.get('end_date') or '2025-04-20'},'totals':d['totals'],'campaigns':d['campaigns']}
    if name == 'get_campaign_metrics':
        campaign = args.get('campaign') or ''
        all_m=baseline_metrics(conn,args.get('start_date'),args.get('end_date'))['campaigns']
        m=next((x for x in all_m if campaign.lower() in x['campaign_name'].lower() or campaign.upper()==x['campaign_id']),None)
        return m or {'available':False,'reason':f'No campaign matched {campaign}.'}
    if name == 'compare_campaigns':
        a=run_tool(conn,'get_campaign_metrics',{'campaign':args.get('a')})
        b=run_tool(conn,'get_campaign_metrics',{'campaign':args.get('b')})
        metric=args.get('metric','cost_per_attendee')
        if not a.get('campaign_id') or not b.get('campaign_id'): return {'available':False,'reason':'Both campaign names must match the source.'}
        return {'metric':metric,'a':a['campaign_name'],'a_value':a.get(metric),'b':b['campaign_name'],'b_value':b.get(metric),'difference':(a.get(metric) or 0)-(b.get(metric) or 0)}
    if name == 'get_targets_and_budget':
        return get_targets_and_budget(conn)
    if name == 'get_trend':
        return get_trend(conn,args.get('metric','attended'),args.get('campaign_id'),args.get('grain','week'))
    if name == 'find_bottlenecks':
        return {'date_range':'2025-01-15 to 2025-04-20','attribution':'first touch: People.first_campaign_id','items':diagnose(conn)}
    if name == 'get_status_distribution':
        statuses=Counter(x['status'] for x in diagnose(conn))
        return dict(statuses)
    if name == 'list_tasks':
        return list_tasks(conn,args)
    if name == 'project_outcome':
        return forecast_plan(conn, args.get('budgets'), float(args.get('overlap_haircut',0.08)), float(args.get('paid_creator_showup',0.60)), float(args.get('reach_to_registration_multiplier',1.0)))
    if name == 'run_budget_scenario':
        return run_budget_scenario(conn,args.get('changes'),args.get('budgets'),args.get('name','AI scenario'))
    if name == 'data_availability':
        return data_availability(args.get('question_topic',''))
    if name == 'propose_task':
        items=args.get('tasks') or [args]
        created=[]
        for item in items:
            payload={k:item.get(k) for k in ['title','campaign_id','owner','due_date','priority','description']}
            payload['status']=item.get('status','Not started')
            payload['source']='ai_suggested'; payload['created_by']='AI Analyst'
            cur=conn.execute('INSERT INTO action_drafts(session_id,draft_type,payload_json,rationale,status,created_at) VALUES(?,?,?,?,?,?)',
                             (args.get('session_id'), 'task', json.dumps(payload,ensure_ascii=False), item.get('rationale','Proposed from live campaign evidence.'), 'pending_confirmation', now_iso()))
            created.append({'draft_id':cur.lastrowid,**payload,'rationale':item.get('rationale','Proposed from live campaign evidence.')})
        conn.commit()
        return {'drafts':created,'execution':'none; user confirmation required'}
    if name == 'propose_plan_change':
        payload={'campaign_id':args.get('campaign_id'),'budget_delta':args.get('budget_delta'),'new_status':args.get('new_status'),'rationale':args.get('rationale','')}
        cur=conn.execute('INSERT INTO action_drafts(session_id,draft_type,payload_json,rationale,status,created_at) VALUES(?,?,?,?,?,?)',
                         (args.get('session_id'),'plan_change',json.dumps(payload,ensure_ascii=False),payload['rationale'],'pending_confirmation',now_iso()))
        conn.commit()
        return {'draft':{'draft_id':cur.lastrowid,**payload},'execution':'none; user confirmation required'}
    return {'available':False,'reason':f'Unknown tool: {name}'}

TOOL_DECLARATIONS = [
 {'name':'get_funnel','description':'Return live funnel counts, campaign metrics and filters from the cleaned 2025 baseline. Reach is non-unique. totals.spend is ACTUAL marketing spend (the answer to how much did we spend), not a budget.','parameters':{'type':'OBJECT','properties':{'start_date':{'type':'STRING'},'end_date':{'type':'STRING'},'campaign_id':{'type':'STRING'}}}},
 {'name':'get_campaign_metrics','description':'Return detailed metrics for one campaign from the baseline, including spend, registrations, status, attendance, CPA and opt-outs.','parameters':{'type':'OBJECT','properties':{'campaign':{'type':'STRING'},'start_date':{'type':'STRING'},'end_date':{'type':'STRING'}},'required':['campaign']}},
 {'name':'compare_campaigns','description':'Compare a numeric campaign metric between two campaigns.','parameters':{'type':'OBJECT','properties':{'metric':{'type':'STRING'},'a':{'type':'STRING'},'b':{'type':'STRING'}},'required':['a','b']}},
 {'name':'get_targets_and_budget','description':'Return both historical target versions, current editable plan budget, projection and capacity. All marketing_budget_inr and budget values are PLANNED budgets, NOT actual spend; actual spend comes from get_funnel totals.spend.','parameters':{'type':'OBJECT','properties':{}}},
 {'name':'get_trend','description':'Return weekly or monthly time series for spend, reach, sessions or admitted attendees.','parameters':{'type':'OBJECT','properties':{'metric':{'type':'STRING'},'campaign_id':{'type':'STRING'},'grain':{'type':'STRING'}}}},
 {'name':'find_bottlenecks','description':'Find the largest person-linked funnel drop-off by campaign and current threshold status.','parameters':{'type':'OBJECT','properties':{}}},
 {'name':'get_status_distribution','description':'Count campaigns by Scale, Watch, Fix and Stop status using editable settings thresholds.','parameters':{'type':'OBJECT','properties':{}}},
 {'name':'list_tasks','description':'List current execution tasks using optional campaign, status and owner filters.','parameters':{'type':'OBJECT','properties':{'campaign_id':{'type':'STRING'},'status':{'type':'STRING'},'owner':{'type':'STRING'}}}},
 {'name':'project_outcome','description':'Calculate the plan projection from editable campaign budgets and explicit diminishing-return, overlap and show-up assumptions.','parameters':{'type':'OBJECT','properties':{'budgets':{'type':'OBJECT'},'overlap_haircut':{'type':'NUMBER'},'paid_creator_showup':{'type':'NUMBER'},'reach_to_registration_multiplier':{'type':'NUMBER'}}}},
 {'name':'run_budget_scenario','description':'Simulate changes to campaign budgets; this does not save or apply them.','parameters':{'type':'OBJECT','properties':{'changes':{'type':'OBJECT'},'budgets':{'type':'OBJECT'},'name':{'type':'STRING'}}}},
 {'name':'data_availability','description':'Check whether the source schema can answer a topic and return missing fields, nearest proxy and data-collection suggestion.','parameters':{'type':'OBJECT','properties':{'question_topic':{'type':'STRING'}},'required':['question_topic']}},
 {'name':'propose_task','description':'Create one or more task drafts for the user to confirm. Never write into tasks directly.','parameters':{'type':'OBJECT','properties':{'session_id':{'type':'STRING'},'tasks':{'type':'ARRAY','items':{'type':'OBJECT','properties':{'title':{'type':'STRING'},'campaign_id':{'type':'STRING'},'owner':{'type':'STRING'},'due_date':{'type':'STRING'},'priority':{'type':'STRING'},'description':{'type':'STRING'},'rationale':{'type':'STRING'}}}}}}},
 {'name':'propose_plan_change','description':'Create a plan-change draft for user confirmation. Never apply directly.','parameters':{'type':'OBJECT','properties':{'session_id':{'type':'STRING'},'campaign_id':{'type':'STRING'},'budget_delta':{'type':'NUMBER'},'new_status':{'type':'STRING'},'rationale':{'type':'STRING'}},'required':['campaign_id','rationale']}},
]

SYSTEM_PROMPT = '''You are the CampusFest Growth Analyst. Your job is to answer from current application data, not generic marketing knowledge. Use tools for all metrics, arithmetic, comparisons, and projections. Never invent metrics, demographics, colleges, cities of origin, creator-level performance, revenues, no-show reasons, causal uplift, or post-20-Apr-2025 actuals. The source ends 2025-04-20. Campaign attribution is People.first_campaign_id (first touch). reported_reach and impressions are anonymous, non-unique platform counts; do not describe them as unique people. Sponsor activations are associations, not causal evidence. The 2025 event and records are fictional. In each analytical response use two labels: Evidence (from data) and Assumption / inference. State tables/fields and date range. If a field is missing, explain exactly what is missing, nearest proxy and how to collect it. The 2027 plan is an editable scenario, not observed actuals. Write tools only create draft cards; never claim a task/plan change was executed until the user confirms. Definitions you must follow: 'spend' means ACTUAL marketing spend from the daily marketing records (get_funnel totals.spend; ₹274,000 in the 2025 data). 'Budget', 'target budget' and 'plan' mean PLANNED money (₹240,000 and ₹300,000 target versions; the editable plan envelope). Never report a budget as spend or spend as a budget. If a question could mean either, answer both with their difference and say which is which. Mention the tool trace. For status recommendations, use the current threshold configuration returned by tools.''' 


LLM_API_KEY = (os.environ.get('LLM_API_KEY') or os.environ.get('GROQ_API_KEY') or os.environ.get('OPENROUTER_API_KEY') or '').strip()
LLM_BASE_URL = os.environ.get('LLM_BASE_URL', 'https://api.groq.com/openai/v1').rstrip('/')
LLM_MODEL = os.environ.get('LLM_MODEL', 'llama-3.3-70b-versatile').strip()

def _lower_types(o):
    if isinstance(o, dict): return {k: (v.lower() if k == 'type' and isinstance(v, str) else _lower_types(v)) for k, v in o.items()}
    if isinstance(o, list): return [_lower_types(x) for x in o]
    return o

def _openai_tools():
    return [{'type': 'function', 'function': {'name': d['name'], 'description': d['description'], 'parameters': _lower_types(d['parameters'])}} for d in TOOL_DECLARATIONS]

def _openai_request(messages):
    body = {'model': LLM_MODEL, 'messages': messages, 'tools': _openai_tools(), 'tool_choice': 'auto', 'temperature': 0.15, 'max_tokens': 1500}
    req = urllib.request.Request(LLM_BASE_URL + '/chat/completions', data=json.dumps(body).encode(), method='POST',
                                 headers={'Content-Type': 'application/json', 'Authorization': 'Bearer ' + LLM_API_KEY, 'User-Agent': 'campusfest-growth-center/1.0'})
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.loads(resp.read().decode())

def _openai_chat(conn, session_id, history, question):
    """Tool-calling loop for any OpenAI-compatible endpoint (Groq, OpenRouter, Cerebras, Mistral, GitHub Models...)."""
    if not LLM_API_KEY: return None
    messages = [{'role': 'system', 'content': SYSTEM_PROMPT}]
    for m in history[-8:]:
        if m['role'] in ('user', 'model'): messages.append({'role': 'assistant' if m['role'] == 'model' else 'user', 'content': m['content']})
    messages.append({'role': 'user', 'content': question})
    trace = []; drafts = []
    for _ in range(5):
        try:
            msg = _openai_request(messages)['choices'][0]['message']
        except Exception as e:
            return {'text': f'The LLM API could not be reached or rejected the request ({type(e).__name__}). Falling back to the local, database-grounded analyst for this turn.', 'trace': trace, 'drafts': drafts, 'provider': 'local fallback'}
        calls = msg.get('tool_calls') or []
        if not calls:
            if msg.get('content'): return {'text': msg['content'], 'trace': trace, 'drafts': drafts, 'provider': LLM_MODEL}
            break
        messages.append({'role': 'assistant', 'content': msg.get('content') or '', 'tool_calls': calls})
        for call in calls:
            name = call['function']['name']
            try: args = json.loads(call['function'].get('arguments') or '{}')
            except ValueError: args = {}
            args['session_id'] = session_id if name in ('propose_task', 'propose_plan_change') else args.get('session_id')
            result = run_tool(conn, name, args)
            trace.append({'tool': name, 'arguments': {k: v for k, v in args.items() if k != 'session_id'}, 'result_summary': _summarize_tool(name, result)})
            if name == 'propose_task': drafts.extend(result.get('drafts', []))
            if name == 'propose_plan_change' and result.get('draft'): drafts.append(result['draft'])
            messages.append({'role': 'tool', 'tool_call_id': call.get('id', name), 'content': json.dumps(result, default=str, ensure_ascii=False)[:6000]})
    return {'text': 'I received an incomplete model response. Please retry; no write action has been executed.', 'trace': trace, 'drafts': drafts, 'provider': LLM_MODEL}


def _gemini_request(contents, tools=True):
    if not GEMINI_API_KEY:
        return None
    url = f'{GEMINI_BASE_URL}/models/{GEMINI_MODEL}:generateContent'
    gen = {'maxOutputTokens': 4096}
    if GEMINI_MODEL.startswith('gemini-3'):
        # Gemini 3.x: temperature/top_p/top_k are deprecated; control effort with thinking level (minimal is NOT supported on 3.8 Flash)
        gen['thinkingConfig'] = {'thinkingLevel': GEMINI_THINKING if GEMINI_THINKING in ('low', 'medium', 'high') else 'medium'}
    else:
        gen['temperature'] = 0.15
    body = {'systemInstruction': {'parts':[{'text':SYSTEM_PROMPT}]}, 'contents': contents, 'generationConfig': gen}
    if tools:
        body['tools']=[{'functionDeclarations':TOOL_DECLARATIONS}]
        body['toolConfig']={'functionCallingConfig':{'mode':'AUTO'}}
    req=urllib.request.Request(url,data=json.dumps(body).encode(),headers={'Content-Type':'application/json','x-goog-api-key':GEMINI_API_KEY},method='POST')
    with urllib.request.urlopen(req,timeout=60) as resp:
        return json.loads(resp.read().decode())

def _parts_from_response(resp):
    try:
        return resp['candidates'][0]['content']['parts']
    except (KeyError,IndexError,TypeError):
        return []

def _gemini_chat(conn, session_id, history, question):
    if not GEMINI_API_KEY:
        return None
    contents=[]
    for msg in history[-8:]:
        if msg['role'] in ('user','model') and (msg.get('content') or '').strip():
            contents.append({'role':msg['role'],'parts':[{'text':msg['content']}]})
    contents.append({'role':'user','parts':[{'text':question}]})
    trace=[]; created_drafts=[]
    for _ in range(5):
        try:
            resp=_gemini_request(contents,True)
        except Exception as e:
            return {'text':f'Gemini API could not be reached ({type(e).__name__}). I am falling back to the local, database-grounded analyst for this turn.', 'trace':trace,'drafts':created_drafts,'provider':'local fallback'}
        parts=_parts_from_response(resp)
        if not parts:
            break
        calls=[p.get('functionCall') for p in parts if isinstance(p,dict) and p.get('functionCall')]
        if not calls:
            answer='\n'.join(p.get('text','') for p in parts if isinstance(p,dict) and p.get('text'))
            if answer:
                return {'text':answer,'trace':trace,'drafts':created_drafts,'provider':GEMINI_MODEL}
            break
        contents.append({'role':'model','parts':parts})
        responses=[]
        for call in calls:
            name=call.get('name'); args=call.get('args') or {}
            args['session_id']=session_id if name in ('propose_task','propose_plan_change') else args.get('session_id')
            result=run_tool(conn,name,args)
            trace.append({'tool':name,'arguments':{k:v for k,v in args.items() if k!='session_id'},'result_summary':_summarize_tool(name,result)})
            if name=='propose_task': created_drafts.extend(result.get('drafts',[]))
            if name=='propose_plan_change' and result.get('draft'): created_drafts.append(result['draft'])
            fr = {'name': name, 'response': {'result': result}}
            if call.get('id'): fr['id'] = call['id']
            responses.append({'functionResponse': fr})
        contents.append({'role':'user','parts':responses})
    return {'text':'I received an incomplete model response. Please retry; no write action has been executed.', 'trace':trace,'drafts':created_drafts,'provider':GEMINI_MODEL}

def _summarize_tool(name, result):
    if name=='get_campaign_metrics' and result.get('campaign_id'):
        c=result['cost_per_attendee']; cs=f'₹{c:.0f}/attendee' if c else 'cost per attendee n/a (no verified attendees)'
        return f"{result['campaign_name']}: {cs}, {result['showup_rate']:.0%} show-up, {result['attended']} verified attendees"
    if name=='find_bottlenecks':
        items=result.get('items',[]); w=sorted(items,key=lambda x:x['showup_rate'])[:2]
        return f"Diagnostics for {len(items)} campaigns; lowest show-up: "+', '.join(f"{x['campaign_name']} {x['showup_rate']:.0%}" for x in w)
    if name=='get_funnel':
        t=result.get('totals',{}); return f"{t.get('registrations',0)} registrations, {t.get('attended_attributed',0)} attributed verified attendees"
    if name=='run_budget_scenario':
        return f"Scenario projects {result.get('attendees',0):.0f} attendees at ₹{result.get('budget',0):,.0f}; delta vs current {result.get('change_vs_current',0):+.0f}"
    return f"{name} returned live data."


def local_answer(conn, question, session_id, history):
    try:
        return _local_answer(conn, question, session_id, history)
    except (TypeError, ZeroDivisionError):
        return {'text': '**Evidence (from data)**\nAt least one campaign has no verified attendees or registrations in the current data, so ratios such as cost per attendee are undefined for it. Ask for registrations, spend or attendees per campaign instead, or check the data in Diagnostics.\n\n**Assumption / inference**\nNone made; I will not substitute a value.', 'trace': [], 'drafts': [], 'provider': 'local data-grounded mode'}

ALIASES = {'Campus Ambassadors': ['campus ambassadors', 'ambassador'], 'Paid Social': ['paid social', 'paid'], 'Creator Partners': ['creator partners', 'creator'],
           'College Partnerships': ['college partnerships', 'college'], 'Student Referrals': ['student referrals', 'referral'], 'Organic Search': ['organic search', 'organic'], 'Community Groups': ['community groups', 'community']}
METRICS = [('cost per registration', 'cost_per_registration', '₹', 'cost per registration'), ('cost per attendee', 'cost_per_attendee', '₹', 'cost per verified attendee'), ('cost per verified', 'cost_per_attendee', '₹', 'cost per verified attendee'), ('cpa', 'cost_per_attendee', '₹', 'cost per verified attendee'),
           ('show-up', 'showup_rate', '%', 'show-up rate'), ('show up', 'showup_rate', '%', 'show-up rate'), ('opt-out rate', 'optout_rate', '%', 'opt-out rate'), ('opt-out', 'optouts', '', 'opt-outs'), ('opt out', 'optouts', '', 'opt-outs'),
           ('registration', 'registrations', '', 'registrations'), ('register', 'registrations', '', 'registrations'), ('spend', 'spend', '₹', 'spend'), ('spent', 'spend', '₹', 'spend'), ('attend', 'attended', '', 'verified attendees'), ('reach', 'platform_reach', '', 'platform-reported reach (non-unique)')]
MONTHS = {m: i + 1 for i, m in enumerate(['january', 'february', 'march', 'april', 'may', 'june', 'july', 'august', 'september', 'october', 'november', 'december'])}

def _fmtv(v, kind):
    if v is None: return 'n/a (undefined: no denominator)'
    return f'₹{v:,.0f}' if kind == '₹' else (f'{v:.1%}' if kind == '%' else f'{v:,.0f}')

def _extra_intents(conn, q, tool):
    metric = next(((k, f, lab) for t, k, f, lab in [(a, b, c, d) for a, b, c, d in METRICS] if t in q), None)
    found = []
    for name, al in ALIASES.items():
        pos = [q.find(a) for a in al if a in q]
        if pos: found.append((min(pos), name))
    found = [n for _, n in sorted(found)]
    mv = re.search(r'move\s+₹?\s*(\d+(?:\.\d+)?)\s*(k|l|lakh|lakhs)?\s+(?:from)\s+(.+?)\s+(?:to|into)\s+(.+)', q)
    if mv and len(found) >= 2:
        amt = float(mv.group(1)) * {'k': 1000, 'l': 100000, 'lakh': 100000, 'lakhs': 100000}.get(mv.group(2) or '', 1)
        src = next(n for _, n in sorted((q.find(a), nm) for nm, al in ALIASES.items() for a in al if a in mv.group(3)) )
        dst = next(n for _, n in sorted((q.find(a), nm) for nm, al in ALIASES.items() for a in al if a in mv.group(4)) )
        ids = {r['campaign_name']: r['campaign_id'] for r in conn.execute('SELECT campaign_id,campaign_name FROM campaigns')}
        r = tool('run_budget_scenario', {'changes': {ids[src]: -amt, ids[dst]: amt}, 'name': f'Move ₹{amt:,.0f} {src} → {dst}'})
        cap = r['capacity']
        return (f"**Evidence (from data)**\nBudget source: current plan layer (editable). Historical CPA/show-up: 2025 first-touch cohorts.\n\n**Scenario result (model, not an observed outcome)**\nMoving ₹{amt:,.0f} from {src} to {dst} gives {r['attendees']:,.0f} projected campaign-attributed attendees, a change of {r['change_vs_current']:+,.0f} vs the current plan and {r['change_vs_base']:+,.0f} vs the original base plan, at ₹{r['budget']:,.0f} total budget (₹{r['cost_per_attendee']:,.0f} per attendee). "
                f"Expected peak-day load is {cap['expected_peak_day_load']:,.0f} vs {cap['daily_capacity']:,} per day capacity.\n\n**Assumption / inference**\nSpend above 1.5× the 2025 level is priced at +30% cost per attendee; show-up uplift assumptions apply to Paid Social and Creator Partners; an 8% overlap reserve applies. This is a model, not causal evidence. Nothing has been saved.")
    for mname, mnum in MONTHS.items():
        if mname in q and ('regist' in q or 'sign' in q):
            import calendar
            y = 2025; start = f'{y}-{mnum:02d}-01'; end = f'{y}-{mnum:02d}-{calendar.monthrange(y, mnum)[1]}'
            d = tool('get_funnel', {'start_date': start, 'end_date': end})
            return f"**Evidence (from data)**\n{d['totals']['registrations']:,} registrations were recorded between {start} and {end} (Registrations.registered_at, deduplicated by registration_id). Statuses use the latest history version available by the end of that period.\n\n**Assumption / inference**\nNone; year assumed 2025 because the source ends 20 Apr 2025."
    if metric and re.search(r'\b(most|highest|top|best|lowest|least|worst|fewest)\b', q) and 'campaign' in q or (metric and re.search(r'\b(most|highest|lowest|least|fewest)\b', q) and not found):
        key, kind, lab = metric
        rows = [x for x in baseline_metrics(conn)['campaigns']]
        tool('get_funnel', {})
        low = re.search(r'\b(lowest|least|worst|fewest)\b', q) is not None
        if key.startswith('cost') and re.search(r'\b(best)\b', q): low = True
        vals = [(x['campaign_name'], x[key]) for x in rows if x[key] is not None]
        vals.sort(key=lambda t: t[1], reverse=not low)
        lines = '\n'.join(f"{i+1}. {n}: {_fmtv(v, kind)}" for i, (n, v) in enumerate(vals))
        return f"**Evidence (from data)**\n{'Lowest' if low else 'Highest'} {lab} by campaign (2025, first-touch attribution): **{vals[0][0]}** at {_fmtv(vals[0][1], kind)}.\n{lines}\n\n**Assumption / inference**\nRanking is descriptive; it does not show a campaign caused the result."
    if metric and len(found) >= 2:
        key, kind, lab = metric
        rows = {x['campaign_name']: x for x in baseline_metrics(conn)['campaigns']}
        tool('get_funnel', {})
        lines = '\n'.join(f"- {n}: {_fmtv(rows[n][key], kind)}" for n in found)
        return f"**Evidence (from data)**\n{lab.capitalize()} (2025, first-touch attribution):\n{lines}\n\n**Assumption / inference**\nObservational cohorts; differences are associations, not causal effects."
    if metric and 'total' in q and not found:
        key, kind, lab = metric
        d = tool('get_funnel', {})['totals']
        tk = {'spend': 'spend', 'registrations': 'registrations', 'attended': 'attended_attributed', 'optouts': 'optouts', 'platform_reach': 'platform_reach', 'cost_per_attendee': 'cost_per_attendee', 'cost_per_registration': 'cost_per_registration'}.get(key)
        if tk and d.get(tk) is not None:
            extra = f" Plus {d['walkins']} unattributed walk-ins ({d['attended_total']:,} total unique verified external attendees)." if key == 'attended' else ''
            return f"**Evidence (from data)**\nTotal {lab}: **{_fmtv(d[tk], kind)}** across all seven campaigns (Jan 15 to Apr 20, 2025, duplicates removed).{extra}\n\n**Assumption / inference**\nNone."
    if re.search(r'\b(owner|owners|manager|manages|managing)\b', q) and 'campaign' in q:
        rows = [dict(r) for r in conn.execute('SELECT owner_name, campaign_name FROM campaigns')]
        by = defaultdict(list)
        for r in rows: by[r['owner_name']].append(r['campaign_name'])
        tool('get_funnel', {})
        lines = '\n'.join(f"- {o}: {len(c)} ({', '.join(c)})" for o, c in sorted(by.items(), key=lambda t: -len(t[1])))
        return f"**Evidence (from data)**\nCampaign owners (Campaigns.owner_name):\n{lines}\n\n**Assumption / inference**\nNone."
    return None

def _local_answer(conn, question, session_id, history):
    q=question.lower()
    trace=[]; drafts=[]
    # Resolve concise follow-ups from the latest conversation context.
    previous_campaign = None
    for m in reversed(history):
        if m['role']=='user':
            match=re.search(r'(paid social|creator partners|college partnerships|student referrals|campus ambassadors|organic search|community groups)',m['content'],re.I)
            if match: previous_campaign=match.group(1); break
    campaign_names=['Campus Ambassadors','Paid Social','Creator Partners','College Partnerships','Student Referrals','Organic Search','Community Groups']
    requested_campaign=next((n for n in campaign_names if n.lower() in q),None)
    if not requested_campaign and (q.strip().startswith(('and what about','what about','why','compare it','how about')) or 'that campaign' in q):
        requested_campaign=previous_campaign

    def tool(name,args=None):
        result=run_tool(conn,name,args or {})
        trace.append({'tool':name,'arguments':args or {},'result_summary':_summarize_tool(name,result)})
        return result

    extra=_extra_intents(conn,q,tool)
    if extra:
        text=extra; res=None
    elif any(k in q for k in ['college did','which college','which colleges','university did','where did our attendees']):
        res=tool('data_availability',{'question_topic':'college'})
        text=f"**Evidence (from data)**\nThe uploaded schema does not contain a college, university, campus, department or institution field in People, Registrations, Registration History, Interactions or Check-ins. I therefore cannot identify which colleges attendees came from.\n\n**Nearest proxy**\nFirst-touch campaign (`People.first_campaign_id`) can identify a broad channel such as College Partnerships, but it does not identify a particular institution.\n\n**How to collect it**\nAdd a required `college_id` / institution field at registration, store the normalized value against `person_id`, and validate it at check-in.\n\n**Source window**\nCampusFest 2025 records through 20 April 2025. No institution-level result is inferred."
    elif ('create task' in q or 'create tasks' in q or 'tasks for this' in q or 'make tasks' in q):
        suggestions=[
            {'title':'Launch T-7 / T-2 / event-day reminder experiment','campaign_id':'C02','owner':'Arjun Verma','due_date':'2027-03-08','priority':'High','description':'Build confirmation, reminder and calendar-add sequence. Exclude opted-out contacts; add control cohort.','rationale':'Paid Social had 50% 2025 show-up and 117 opt-outs; test lift without over-contact.'},
            {'title':'Pilot 10 college club bundles and partner codes','campaign_id':'C04','owner':'Meera Iyer','due_date':'2027-03-01','priority':'High','description':'Match 10 partner colleges with 10 holdouts; track registrations, admitted attendees and CPA.','rationale':'College Partnerships had 86% show-up and ₹81 cost per verified attendee in 2025.'},
            {'title':'Prepare ₹30k Paid Social → College Partnerships reallocation test','campaign_id':'C04','owner':'Meera Iyer','due_date':'2027-03-05','priority':'High','description':'Run a two-week scenario with budget locked; compare verified attendee CPA before applying the full move.','rationale':'Current budget scenario estimates about +143 net attendees at the same total spend; it remains a model, not causal evidence.'},
        ]
        res=tool('propose_task',{'session_id':session_id,'tasks':suggestions})
        drafts=res.get('drafts',[])
        text='**Evidence (from data)**\nThe proposed work is tied to the observed weak show-up on Paid Social (50%), high CPA (₹274), the stronger College Partnerships cohort (86% show-up; ₹81 CPA), and the 2025 opt-out record.\n\n**Draft actions**\nI have prepared three task cards below. They are not saved to Execution until you confirm each card.\n\n**Assumption / inference**\nThe due dates are illustrative and assume an 11–12 April 2026 event date. The ₹30k reallocation result is a modeled scenario, not measured causal uplift.'
    elif 'move' in q and '30' in q and ('paid' in q or 'college' in q):
        result=tool('run_budget_scenario',{'changes':{'C02':-30000,'C04':30000},'name':'₹30k Paid Social → College Partnerships'})
        text=f"**Evidence (from data)**\n2025 Paid Social: ₹{next(x['cost_per_attendee'] for x in baseline_metrics(conn)['campaigns'] if x['campaign_id']=='C02'):.0f} per verified attendee and 50% registration-to-attendance; College Partnerships: ₹{next(x['cost_per_attendee'] for x in baseline_metrics(conn)['campaigns'] if x['campaign_id']=='C04'):.0f} and 86%.\n\n**Scenario result (not an observed outcome)**\nMoving ₹30,000 from Paid Social to College Partnerships keeps the budget at ₹{result['budget']:,.0f}. The current plan projects {result['attendees']-result['change_vs_current']:.0f} attendees; the revised mix projects {result['attendees']:.0f}, a modeled change of **{result['change_vs_current']:+.0f} net attendees** after the 8% overlap reserve.\n\n**Assumption / inference**\nThis uses 2025 channel CPAs, a 30% marginal-CPA penalty after spend exceeds 150% of each channel's 2025 spend, a 60% show-up target for Paid Social/Creators, and an 8% overlap haircut. It is not a causal forecast. The scenario is not applied; use Budget Allocator → Apply to plan to commit it.\n\n**Capacity**\nExpected attendance {result['attendees']:.0f} vs 3,600 hard two-day capacity; confirmed-registration cap with 10% buffer is 4,000. Current scenario's projected confirmations are {result['totals']['confirmed']:.0f} ({'OVER by '+str(round(result['capacity']['confirmed_overage'])) if result['capacity']['confirmed_overage']>0 else 'within cap'})."
    elif 'cost per verified attendee' in q or ('cost per attendee' in q) or ('cpa' in q and requested_campaign):
        if requested_campaign:
            m=tool('get_campaign_metrics',{'campaign':requested_campaign})
            if m.get('campaign_id'):
                text=f"**Evidence (from data)**\n{m['campaign_name']} spent ₹{m['spend']:,.0f} and had {m['attended']:,} unique verified external attendees attributed by `People.first_campaign_id`. Cost per verified attendee = ₹{m['spend']:,.0f} ÷ {m['attended']:,} = **₹{m['cost_per_attendee']:.2f}** (≈₹{round(m['cost_per_attendee'])}). Registrations: {m['registrations']:,}; show-up: {m['showup_rate']:.1%}.\n\n**Assumption / inference**\nNo assumption is needed for this historical ratio. Source window: 15 January–20 April 2025. Tables: Daily Marketing, People, Registrations, Registration History, Check-ins."
            else:
                text='I could not match that campaign in the baseline.'
        else:
            names=' and '.join(campaign_names)
            text=f"Which campaign should I calculate the cost for? Available: {names}."
    elif ('underperform' in q or 'why' in q and 'campaign' in q or 'diagnos' in q or 'bottleneck' in q):
        rows=tool('find_bottlenecks')['items']
        weak=sorted(rows,key=lambda x: (x['cost_per_attendee'] or 0),reverse=True)[:2]
        weak_lines='\n'.join([f"- **{m['campaign_name']}**: ₹{m['cost_per_attendee']:.0f} per verified attendee; {m['showup_rate']:.0%} show-up; {m['optout_rate']:.1%} opt-out; bottleneck: {m['bottleneck']}." for m in weak])
        strong=sorted(rows,key=lambda x: (x['cost_per_attendee'] or 1e9))[:3]
        strong_lines='; '.join(f"{m['campaign_name']} ₹{m['cost_per_attendee']:.0f} / attendee, {m['showup_rate']:.0%} show-up" for m in strong)
        text=f"**Evidence (from data)**\nThe two weakest campaigns by cost per verified attendee are:\n{weak_lines}\n\nThe efficient comparison set is {strong_lines}. Paid Social and Creator Partners also have the lowest show-up rates (50% each). Paid Social recorded 117 opt-outs (12.2% of its identified first-touch cohort); Creator Partners recorded 43 (8.8%).\n\n**Assumption / inference**\nThe observed bottleneck is post-registration attendance for Paid Social and Creator Partners, not proof that reach caused the outcome. The next bet is a confirmation/reminder test and performance-based creator payouts.\n\n**Source**\nDaily Marketing, People, Interactions, Registrations, latest Registration History, and Check-ins; 15 January–20 April 2025; attribution = `People.first_campaign_id`. Platform reported reach remains non-unique."
    elif 'reach, registration, or show-up' in q or 'reach registration show' in q:
        f=tool('get_funnel',{})
        rows=f['campaigns']
        paid=next(x for x in rows if x['campaign_id']=='C02'); creator=next(x for x in rows if x['campaign_id']=='C03')
        text=f"**Evidence (from data)**\nAcross the 2025 cohort the stage counts are: {f['totals']['platform_reach']:,.0f} platform-reported reach (non-unique) → {f['totals']['landing_sessions']:,.0f} landing sessions → {f['totals']['identified_people']:,} identified first-touch people → {f['totals']['registration_starts']:,} unique registration-start people → {f['totals']['registrations']:,} registrations → {f['totals']['confirmed']:,} confirmed → {f['totals']['attended_attributed']:,} campaign-attributed admitted attendees.\n\nPaid Social: {paid['registrations']} registrations, {paid['confirmed']} confirmed, {paid['attended']} admitted ({paid['showup_rate']:.0%}). Creator Partners: {creator['registrations']} registrations, {creator['confirmed']} confirmed, {creator['attended']} admitted ({creator['showup_rate']:.0%}).\n\n**Assumption / inference**\nThe largest commercially meaningful loss is after registration: both Paid Social and Creator Partners convert only 50% of registrations to verified attendance. The reach figures are platform aggregates and cannot establish unique reach or a person-level reach conversion. Organic Search has 290 registrations against 265 logged unique registration-start people, indicating incomplete event logging at that stage.\n\n**Source**\nDaily Marketing, People, Interactions, Registrations, Registration History, Check-ins; full 2025 source window."
    elif requested_campaign:
        m=tool('get_campaign_metrics',{'campaign':requested_campaign})
        if m.get('campaign_id'):
            text=f"**Evidence (from data)**\n{m['campaign_name']} recorded {m['registrations']} registrations, {m['confirmed']} confirmed, {m['attended']} unique verified external attendees, ₹{m['spend']:,.0f} spend, ₹{m['cost_per_attendee']:.0f} cost per attendee, {m['showup_rate']:.0%} show-up and {m['optout_rate']:.1%} opt-out.\n\n**Assumption / inference**\n{('This cohort is a high-priority fix because show-up is below the 60% change threshold.' if m['showup_rate']<0.60 else 'Use the threshold view to decide whether to scale or keep testing.') }\n\nSource: Daily Marketing, People, Registrations, latest Registration History, Interactions and Check-ins; 15 January–20 April 2025."
        else: text='That campaign was not present in the provided baseline.'
    elif 'target' in q or 'budget' in q or 'projection' in q or 'forecast' in q:
        r=tool('get_targets_and_budget')
        active=r.get('active_historical_target') or {}
        plan=forecast_plan(conn)
        text=f"**Evidence (from data)**\nThe revised 2025 target (effective 15 March 2025) was {active.get('registration_goal',0):,} registrations and ₹{active.get('marketing_budget_inr',0):,.0f} budget; actual net spend was ₹274,000.\n\n**2026 plan projection**\nCurrent editable plan budget: ₹{plan['budget']:,.0f}; projected campaign-attributed verified attendees: {plan['attendees']:,.0f}; projected CPA: ₹{plan['cost_per_attendee']:.0f}.\n\n**Assumption / inference**\nThe plan forecast extrapolates 2025 CPAs, a 30% marginal-cost penalty beyond 150% of historical spend, 60% show-up for Paid Social/Creators, and an 8% overlap reserve. It is not a 2026 actual. Capacity warning: {'yes' if plan['capacity']['warning'] else 'no'}; projected confirmed overage {plan['capacity']['confirmed_overage']:.0f}."
    elif 'opt-out' in q or 'opt out' in q:
        f=tool('get_funnel',{})
        text=f"**Evidence (from data)**\nThere are {f['totals']['optouts']} unique opt-out people across the seven campaigns. This is the event type `opted_out`. Community Groups recorded 10 opt-outs (4.0% of its identified cohort); Paid Social recorded 117 (12.2%).\n\n**Assumption / inference**\nSuppress all opted-out people from campaign nurture. Track opt-out rate by campaign and variant; never use a recovery sequence to re-contact an opted-out record.\n\nSource: Interest and Engagement + People, 15 January–20 April 2025."
    else:
        res=tool('data_availability',{'question_topic':question_topic_from_text(question)})
        text=f"**Evidence (from data)**\nThe current application contains 2025 campaign, daily marketing, people, interaction, registration, registration-history and verified check-in fields. The question does not map to a supported measured field in the source.\n\n**What is missing**\n{res['missing']}\n\n**Nearest proxy**\n{res['proxy']}\n\n**How to collect it**\n{res['collection']}\n\nI will not infer a value that the workbook does not record."
    return {'text':text,'trace':trace,'drafts':drafts,'provider':'local data-grounded mode'}

def question_topic_from_text(text):
    q=text.lower()
    for key,terms in {
        'college':['college','university','campus','institution'],'demographic':['age','gender','demographic','course','year of study'],
        'city':['city','location','origin','where do attendees live'],'creator':['creator-level','per creator','influencer'],
        'revenue':['revenue','ticket','sales','income'],'causal':['causal','incremental uplift','caused','lift'],
        'walkin':['walk-in','walk in'],'post event':['2026','after 2025','later campaign'],'no show':['no-show','no show','reason for not attending']}.items():
        if any(re.search(r'(?<![a-z])'+re.escape(t)+r'(?![a-z])',q) for t in terms): return key
    return text


def get_bootstrap(conn):
    overview=baseline_metrics(conn)
    campaigns=diagnose(conn)
    plan=forecast_plan(conn)
    targets=get_targets_and_budget(conn)
    tasks=list_tasks(conn)
    plan_rows=[dict(r) for r in conn.execute('SELECT * FROM plan_campaigns ORDER BY campaign_id').fetchall()]
    experiments=[]
    for e in EXPERIMENTS:
        experiments.append({**e,'status':experiment_status(conn,e,campaigns)})
    history_meta=load_json(DATA/'ingestion_summary.json')
    return {'event':dict(conn.execute('SELECT * FROM events').fetchone()),'overview':overview,
            'diagnostics':campaigns,'plan':plan,'plan_rows':plan_rows,'targets':targets,
            'tasks':tasks,'experiments':experiments,'thresholds':get_thresholds(conn),
            'ingestion':history_meta,'activations':[dict(r) for r in conn.execute('SELECT * FROM sponsor_activations').fetchall()]}

def experiment_status(conn, experiment, campaigns):
    byid={m['campaign_id']:m for m in campaigns}
    if experiment['id']=='EXP01':
        return 'Change' if byid['C02']['showup_rate']<0.60 or byid['C03']['showup_rate']<0.60 else 'Scale'
    if experiment['id']=='EXP02':
        m=byid['C04']; return 'Scale' if m['cost_per_attendee']<=100 and m['showup_rate']>=0.8 else 'Change'
    if experiment['id']=='EXP03':
        m=byid['C05']; return 'Scale' if m['cost_per_attendee']<=90 and m['showup_rate']>=0.75 else 'Change'
    if experiment['id']=='EXP04':
        return 'Scale' if forecast_plan(conn)['cost_per_attendee']<=125 else 'Watch'
    if experiment['id']=='EXP05':
        return 'Awaiting data'  # no recovery outcomes in the source
    return 'Watch'


def create_task(conn, payload):
    cur=conn.execute('''INSERT INTO tasks(title,campaign_id,owner,due_date,status,priority,source,created_by,description,created_at)
                        VALUES(?,?,?,?,?,?,?,?,?,?)''', (payload.get('title'),payload.get('campaign_id'),payload.get('owner'),payload.get('due_date'),payload.get('status','Not started'),payload.get('priority','Medium'),payload.get('source','manual'),payload.get('created_by','user'),payload.get('description',''),now_iso()))
    conn.commit()
    return dict(conn.execute('SELECT * FROM tasks WHERE task_id=?',(cur.lastrowid,)).fetchone())

def confirm_draft(conn, draft_id):
    draft=conn.execute('SELECT * FROM action_drafts WHERE draft_id=?',(draft_id,)).fetchone()
    if not draft or draft['status']!='pending_confirmation':
        raise ValueError('Draft not found or already handled.')
    payload=json.loads(draft['payload_json'])
    if draft['draft_type']=='task':
        item=create_task(conn,payload)
        result={'type':'task','task':item}
        conn.execute('UPDATE action_drafts SET status="confirmed" WHERE draft_id=?',(draft_id,))
        conn.execute('INSERT INTO decisions_log(decision,campaign_id,reason,before_json,after_json,created_at) VALUES(?,?,?,?,?,?)',('create_task',payload.get('campaign_id'),draft['rationale'],'{}',json.dumps(item,ensure_ascii=False),now_iso()))
    elif draft['draft_type']=='plan_change':
        cid=payload['campaign_id']
        row=conn.execute('SELECT * FROM plan_campaigns WHERE campaign_id=?',(cid,)).fetchone()
        if not row: raise ValueError('Unknown campaign id')
        before=dict(row); after_budget=float(row['budget'])+float(payload.get('budget_delta') or 0)
        after_status=payload.get('new_status') or row['status']
        conn.execute('UPDATE plan_campaigns SET budget=?,status=? WHERE campaign_id=?',(after_budget,after_status,cid))
        after=dict(conn.execute('SELECT * FROM plan_campaigns WHERE campaign_id=?',(cid,)).fetchone())
        conn.execute('UPDATE action_drafts SET status="confirmed" WHERE draft_id=?',(draft_id,))
        conn.execute('INSERT INTO decisions_log(decision,campaign_id,reason,before_json,after_json,created_at) VALUES(?,?,?,?,?,?)',('plan_change',cid,payload.get('rationale',''),json.dumps(before,ensure_ascii=False),json.dumps(after,ensure_ascii=False),now_iso()))
        result={'type':'plan_change','before':before,'after':after}
    else:
        raise ValueError('Unsupported draft type')
    conn.commit()
    return result


class Handler(SimpleHTTPRequestHandler):
    def __init__(self,*args,**kwargs):
        super().__init__(*args,directory=str(STATIC),**kwargs)
    def log_message(self,format,*args):
        print('[http]',format%args)
    def _json(self,status,payload):
        body=json.dumps(payload,ensure_ascii=False,default=str).encode('utf-8')
        self.send_response(status); self.send_header('Content-Type','application/json; charset=utf-8')
        self.send_header('Content-Length',str(len(body))); self.send_header('Cache-Control','no-store'); self.end_headers(); self.wfile.write(body)
    def _body(self):
        length=int(self.headers.get('Content-Length','0'))
        return json.loads(self.rfile.read(length).decode('utf-8')) if length else {}
    def do_GET(self):
        parsed=urlparse(self.path); path=parsed.path; query=parse_qs(parsed.query)
        conn=connect()
        try:
            if path=='/api/bootstrap': return self._json(200,get_bootstrap(conn))
            if path=='/api/overview':
                d=baseline_metrics(conn,(query.get('start') or [None])[0],(query.get('end') or [None])[0],(query.get('campaign') or [None])[0])
                return self._json(200,{'data':d,'plan':forecast_plan(conn)})
            if path=='/api/diagnostics': return self._json(200,{'campaigns':diagnose(conn)})
            if path=='/api/sensitivity': return self._json(200,sensitivity_analysis(conn))
            if path=='/api/trend':
                metric=(query.get('metric') or ['attended'])[0]; grain=(query.get('grain') or ['month'])[0]; campaign=(query.get('campaign') or [None])[0]
                return self._json(200,get_trend(conn,metric,campaign,grain))
            if path=='/api/tasks': return self._json(200,{'tasks':list_tasks(conn)})
            if path=='/api/decisions': return self._json(200,{'decisions':[dict(r) for r in conn.execute('SELECT * FROM decisions_log ORDER BY decision_id DESC LIMIT 100').fetchall()]})
            if path=='/api/trace': return self._json(200,{'messages':[dict(r) for r in conn.execute('SELECT * FROM chat_messages ORDER BY message_id DESC LIMIT 30').fetchall()]})
            if path=='/api/health': return self._json(200,{'ok':True,'llm_enabled':bool(LLM_API_KEY or GEMINI_API_KEY),'provider':('openai-compatible' if LLM_API_KEY else ('gemini' if GEMINI_API_KEY else 'local')),'gemini_enabled':bool(GEMINI_API_KEY),'model':(LLM_MODEL if LLM_API_KEY else (GEMINI_MODEL if GEMINI_API_KEY else None))})
            return super().do_GET()
        except Exception as e:
            return self._json(500,{'error':str(e)})
        finally:
            conn.close()
    def do_POST(self):
        parsed=urlparse(self.path); path=parsed.path; data=self._body(); conn=connect()
        try:
            if path=='/api/reset':
                if os.environ.get('ADMIN_TOKEN') and self.headers.get('X-Admin-Token')!=os.environ['ADMIN_TOKEN']: return self._json(403,{'error':'Reset requires the admin token'})
                clean_seed(conn)
                return self._json(200,{'ok':True,'message':'Baseline restored from cleaned source data; plan layer and tasks reset to seed.'})
            if path=='/api/scenario':
                result=run_budget_scenario(conn,data.get('changes'),data.get('budgets'),data.get('name','Scenario'))
                return self._json(200,result)
            if path=='/api/scenario/save':
                budgets=data.get('budgets') or {}
                result=forecast_plan(conn,budgets)
                cur=conn.execute('INSERT INTO plan_scenarios(name,budgets_json,output_json,created_at) VALUES(?,?,?,?)',(data.get('name','Saved scenario'),json.dumps(budgets),json.dumps(result),now_iso()))
                conn.commit(); result['scenario_id']=cur.lastrowid
                return self._json(200,result)
            if path=='/api/scenario/apply':
                budgets=data.get('budgets') or {}
                before={r['campaign_id']:float(r['budget']) for r in conn.execute('SELECT campaign_id,budget FROM plan_campaigns').fetchall()}
                after={cid:max(0,float(budgets.get(cid,before[cid]))) for cid in before}
                for cid,budget in after.items(): conn.execute('UPDATE plan_campaigns SET budget=? WHERE campaign_id=?',(budget,cid))
                conn.execute('INSERT INTO decisions_log(decision,reason,before_json,after_json,created_at) VALUES(?,?,?,?,?)',('apply_budget_scenario',data.get('reason','Budget allocator scenario'),json.dumps(before),json.dumps(after),now_iso()))
                conn.commit(); return self._json(200,{'ok':True,'plan':forecast_plan(conn)})
            if path=='/api/plan/update':
                cid=data.get('campaign_id'); row=conn.execute('SELECT * FROM plan_campaigns WHERE campaign_id=?',(cid,)).fetchone()
                if not row: return self._json(404,{'error':'Campaign not found'})
                before=dict(row); allowed=['status','budget','target_attendees','actual_registrations','actual_attendees','actual_spend','owner_name','notes']
                updates={k:data[k] for k in allowed if k in data}
                if not updates: return self._json(400,{'error':'No editable field supplied'})
                for key in ['budget','target_attendees','actual_registrations','actual_attendees','actual_spend']:
                    if key in updates:
                        updates[key]=float(updates[key] or 0)
                        if updates[key]<0: return self._json(400,{'error':key+' cannot be negative'})
                if 'status' in updates and updates['status'] not in ('Active','Paused','Completed'): return self._json(400,{'error':'status must be Active, Paused or Completed'})
                sql='UPDATE plan_campaigns SET '+','.join(k+'=?' for k in updates)+' WHERE campaign_id=?'
                conn.execute(sql,(*updates.values(),cid))
                after=dict(conn.execute('SELECT * FROM plan_campaigns WHERE campaign_id=?',(cid,)).fetchone())
                conn.execute('INSERT INTO decisions_log(decision,campaign_id,reason,before_json,after_json,created_at) VALUES(?,?,?,?,?,?)',('edit_plan_campaign',cid,'User edited the CampusFest 2026 plan layer.',json.dumps(before),json.dumps(after),now_iso()))
                conn.commit()
                return self._json(200,{'campaign':after,'plan':forecast_plan(conn)})
            if path=='/api/tasks':
                task=create_task(conn,data); return self._json(201,{'task':task})
            if path=='/api/tasks/edit-draft':
                draft=conn.execute('SELECT * FROM action_drafts WHERE draft_id=? AND status="pending_confirmation" AND draft_type="task"',(int(data.get('draft_id')),)).fetchone()
                if not draft: return self._json(404,{'error':'Pending task draft not found'})
                payload=json.loads(draft['payload_json'])
                for key in ['title','campaign_id','owner','due_date','priority','description','status']:
                    if key in data: payload[key]=data[key]
                conn.execute('UPDATE action_drafts SET payload_json=? WHERE draft_id=?',(json.dumps(payload,ensure_ascii=False),int(data.get('draft_id'))))
                conn.commit(); return self._json(200,{'draft_id':int(data.get('draft_id')),'payload':payload})
            if path=='/api/tasks/confirm':
                return self._json(200,confirm_draft(conn,int(data.get('draft_id'))))
            if path=='/api/tasks/cancel-draft':
                conn.execute('UPDATE action_drafts SET status="cancelled" WHERE draft_id=? AND status="pending_confirmation"',(int(data.get('draft_id')),)); conn.commit()
                return self._json(200,{'ok':True})
            if path=='/api/tasks/update':
                tid=int(data.get('task_id')); row=conn.execute('SELECT * FROM tasks WHERE task_id=?',(tid,)).fetchone()
                if not row: return self._json(404,{'error':'Task not found'})
                before=dict(row); fields=['title','campaign_id','owner','due_date','status','priority','description']
                upd={k:data[k] for k in fields if k in data}
                if upd:
                    conn.execute('UPDATE tasks SET '+','.join(k+'=?' for k in upd)+' WHERE task_id=?',(*upd.values(),tid))
                    after=dict(conn.execute('SELECT * FROM tasks WHERE task_id=?',(tid,)).fetchone())
                    conn.execute('INSERT INTO decisions_log(decision,campaign_id,reason,before_json,after_json,created_at) VALUES(?,?,?,?,?,?)',('edit_task',before.get('campaign_id'),'Task updated.',json.dumps(before),json.dumps(after),now_iso()))
                    conn.commit(); return self._json(200,{'task':after})
                return self._json(400,{'error':'No changes'})
            if path=='/api/tasks/delete':
                tid=int(data.get('task_id')); conn.execute('DELETE FROM tasks WHERE task_id=?',(tid,)); conn.commit(); return self._json(200,{'ok':True})
            if path=='/api/thresholds':
                for k,v in data.items():
                    if k in DEFAULT_THRESHOLDS:
                        conn.execute('INSERT INTO thresholds(threshold_key,threshold_value) VALUES(?,?) ON CONFLICT(threshold_key) DO UPDATE SET threshold_value=excluded.threshold_value',(k,float(v)))
                conn.commit(); return self._json(200,{'thresholds':get_thresholds(conn),'diagnostics':diagnose(conn)})
            if path=='/api/chat':
                question=(data.get('message') or '').strip(); session_id=data.get('session_id') or 'campusfest-demo'
                if not question: return self._json(400,{'error':'Message is empty'})
                conn.execute('INSERT OR IGNORE INTO chat_sessions(session_id,title,created_at,updated_at) VALUES(?,?,?,?)',(session_id,question[:70],now_iso(),now_iso()))
                history=[dict(r) for r in conn.execute('SELECT role,content FROM chat_messages WHERE session_id=? ORDER BY message_id',(session_id,)).fetchall()]
                response=_openai_chat(conn,session_id,history,question) if LLM_API_KEY else (_gemini_chat(conn,session_id,history,question) if GEMINI_API_KEY else None)
                if response is None or response.get('provider')=='local fallback':
                    response=local_answer(conn,question,session_id,history)
                conn.execute('INSERT INTO chat_messages(session_id,role,content,trace_json,created_at) VALUES(?,?,?,?,?)',(session_id,'user',question,'[]',now_iso()))
                conn.execute('INSERT INTO chat_messages(session_id,role,content,trace_json,created_at) VALUES(?,?,?,?,?)',(session_id,'model',response['text'],json.dumps(response.get('trace',[]),ensure_ascii=False),now_iso()))
                conn.execute('UPDATE chat_sessions SET updated_at=? WHERE session_id=?',(now_iso(),session_id)); conn.commit()
                return self._json(200,{**response,'session_id':session_id})
            if path=='/api/chat/history':
                session_id=data.get('session_id') or 'campusfest-demo'
                messages=[dict(r) for r in conn.execute('SELECT * FROM chat_messages WHERE session_id=? ORDER BY message_id',(session_id,)).fetchall()]
                drafts=[dict(r) for r in conn.execute('SELECT * FROM action_drafts WHERE session_id=? AND status="pending_confirmation" ORDER BY draft_id DESC',(session_id,)).fetchall()]
                for d in drafts: d['payload']=json.loads(d['payload_json'])
                return self._json(200,{'messages':messages,'drafts':drafts})
            return self._json(404,{'error':'Unknown endpoint'})
        except Exception as e:
            print('[error]',repr(e))
            return self._json(500,{'error':'Internal error; see server log'})
        finally:
            conn.close()
    def do_PATCH(self):
        return self.do_POST()


def serve():
    setup_db()
    print(f'CampusFest Growth Center running at http://{HOST}:{PORT}')
    print('Persistent database:', DB_PATH)
    print('.env check:', ' | '.join(DOTENV_REPORT))
    print('LLM:', (LLM_MODEL + ' via ' + LLM_BASE_URL) if LLM_API_KEY else (GEMINI_MODEL if GEMINI_API_KEY else 'not configured; local database-grounded analyst enabled'))
    ThreadingHTTPServer((HOST,PORT),Handler).serve_forever()

if __name__=='__main__':
    serve()
