"""Build seed/growth_center_seed.sqlite3 (the cleaned 2025 baseline + default 2027 plan) for serverless hosts."""
import os, sqlite3
from pathlib import Path
ROOT = Path(__file__).resolve().parent
out = ROOT / 'seed' / 'growth_center_seed.sqlite3'
out.parent.mkdir(exist_ok=True)
for suffix in ('', '-wal', '-shm'):
    Path(str(out) + suffix).unlink(missing_ok=True)
os.environ['CAMPUSFEST_DB'] = str(out)
import app
app.setup_db(out, reset=True).close()
c = sqlite3.connect(out); c.execute('PRAGMA wal_checkpoint(TRUNCATE)'); c.execute('PRAGMA journal_mode=DELETE'); c.close()
print('wrote', out, round(out.stat().st_size / 1e6, 1), 'MB')
