"""Vercel entry point: wraps the stdlib request handler in a WSGI app.

Vercel's filesystem is read-only except /tmp, so the database lives in /tmp and is copied from
seed/growth_center_seed.sqlite3 on cold start. State therefore lives per serverless instance and
resets when the instance is recycled (see README, Vercel section).
"""
import http.client, io, os, shutil, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault('CAMPUSFEST_DB', '/tmp/growth_center.sqlite3')
_db = Path(os.environ['CAMPUSFEST_DB'])
_seed = ROOT / 'seed' / 'growth_center_seed.sqlite3'
if not _db.exists() and _seed.exists():
    _db.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(_seed, _db)

import app as growth_center  # the project's app.py (imported after the env vars above are set)

# Patch DB_PATH on the module so connect() with no args uses /tmp (writable on Vercel).
# DB_PATH is computed at module-import time from os.environ, but we patch it here to be safe.
growth_center.DB_PATH = _db

growth_center.setup_db(_db).close()  # creates/migrates tables; seeds from JSON only if the DB is empty

_HOP = {'connection', 'transfer-encoding', 'keep-alive'}


def app(environ, start_response):
    method = environ.get('REQUEST_METHOD', 'GET').upper()
    path = environ.get('PATH_INFO', '/') or '/'
    if environ.get('QUERY_STRING'):
        path += '?' + environ['QUERY_STRING']
    length = int(environ.get('CONTENT_LENGTH') or 0)
    body = environ['wsgi.input'].read(length) if length else b''

    h = growth_center.Handler.__new__(growth_center.Handler)
    h.directory = str(growth_center.STATIC)
    h.rfile, h.wfile = io.BytesIO(body), io.BytesIO()
    h.command, h.path, h.request_version = method, path, 'HTTP/1.1'
    h.requestline = f'{method} {path} HTTP/1.1'
    h.client_address, h.close_connection = ('0.0.0.0', 0), True
    h.headers = http.client.HTTPMessage()
    for k, v in environ.items():
        if k.startswith('HTTP_'): h.headers[k[5:].replace('_', '-').title()] = v
    if environ.get('CONTENT_TYPE'): h.headers['Content-Type'] = environ['CONTENT_TYPE']
    h.headers['Content-Length'] = str(len(body))

    fn = getattr(h, 'do_' + method, None)
    if fn is None:
        start_response('405 Method Not Allowed', [('Content-Type', 'text/plain')])
        return [b'Method not allowed']
    try:
        fn()
    except Exception as e:  # never leak details to the client
        print('[error]', repr(e))
        start_response('500 Internal Server Error', [('Content-Type', 'application/json')])
        return [b'{"error":"Internal error; see function logs"}']

    raw = h.wfile.getvalue()
    head, _, payload = raw.partition(b'\r\n\r\n')
    lines = head.decode('latin-1').split('\r\n')
    status = lines[0].split(' ', 1)[1] if ' ' in lines[0] else '200 OK'
    headers = [tuple(l.split(': ', 1)) for l in lines[1:] if ': ' in l and l.split(': ', 1)[0].lower() not in _HOP]
    start_response(status, headers)
    return [payload]
