import importlib.util, io, json, sys, unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT))


def _load():
    spec = importlib.util.spec_from_file_location('vercel_index', ROOT / 'api' / 'index.py'); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m


def _call(m, method, path, body=None):
    b = json.dumps(body).encode() if body is not None else b''; out = {}
    env = {'REQUEST_METHOD': method, 'PATH_INFO': path, 'QUERY_STRING': '', 'wsgi.input': io.BytesIO(b), 'CONTENT_LENGTH': str(len(b)), 'CONTENT_TYPE': 'application/json'}
    res = m.app(env, lambda s, h: out.update(status=s, headers=dict(h)))
    return out['status'], b''.join(res)


class VercelAdapterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls): cls.m = _load()

    def test_static_index_and_health(self):
        st, body = _call(self.m, 'GET', '/'); self.assertTrue(st.startswith('200') and b'<html' in body.lower())
        st, body = _call(self.m, 'GET', '/api/health'); self.assertTrue(json.loads(body)['ok'])

    def test_validation_errors_pass_through_with_status(self):
        st, body = _call(self.m, 'POST', '/api/plan/update', {'campaign_id': 'C02', 'status': 'paused'}); self.assertTrue(st.startswith('400'))

    def test_unknown_route_is_404_and_bad_method_405(self):
        self.assertTrue(_call(self.m, 'GET', '/nope')[0].startswith('404'))
        self.assertTrue(_call(self.m, 'TRACE', '/')[0].startswith('405'))


if __name__ == '__main__':
    unittest.main()
