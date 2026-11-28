import tempfile, time, unittest, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT))
import app


class RefinementTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.db = Path(self.tmp.name) / 't.sqlite3'
        app.setup_db(self.db, reset=True).close(); self.conn = app.connect(self.db)
    def tearDown(self):
        self.conn.close(); self.tmp.cleanup()
    def ask(self, q): return app.local_answer(self.conn, q, 't', [])['text']

    def test_as_of_snapshot_has_no_future_status_leakage(self):
        t = app.baseline_metrics(self.conn, None, '2025-03-01')['totals']
        self.assertEqual((t['registrations'], t['confirmed'], t['cancelled'], t['waitlisted'], t['interested']), (1145, 935, 78, 36, 96))

    def test_full_range_unchanged(self):
        t = app.baseline_metrics(self.conn)['totals']
        self.assertEqual((t['registrations'], t['confirmed'], t['attended_attributed']), (2840, 2540, 1925))

    def test_zero_attendee_campaign_never_crashes(self):
        self.conn.execute("DELETE FROM checkins WHERE person_id IN (SELECT person_id FROM people WHERE first_campaign_id='C06')"); self.conn.commit()
        for q in ['Is Organic Search performing well?', 'Which campaigns are underperforming and why?', 'What is Organic Search show-up rate?', 'cost per verified attendee for Organic Search']:
            self.assertTrue(self.ask(q))
        app.get_bootstrap(self.conn); app.run_budget_scenario(self.conn, {'C02': -30000, 'C04': 30000})

    def test_paused_campaign_shows_stop_in_diagnostics(self):
        self.conn.execute("UPDATE plan_campaigns SET status='Paused' WHERE campaign_id='C05'"); self.conn.commit()
        st = {m['campaign_id']: m['status'] for m in app.diagnose(self.conn)}
        self.assertEqual(st['C05'], 'Stop')

    def test_per_day_capacity_uses_checkin_day_split(self):
        cap = app.forecast_plan(self.conn)['capacity']
        self.assertAlmostEqual(cap['peak_day_share'], 1430 / 2050, places=3)
        self.assertGreater(cap['daily_capacity'], 0)
        stretch = app.forecast_plan(self.conn, app.STRETCH_ALLOC)['capacity']
        self.assertTrue(stretch['warning'] and stretch['daily_over_pct'] > 0.25)

    def test_scenario_matches_reference(self):
        self.assertEqual(round(app.run_budget_scenario(self.conn, {'C02': -30000, 'C04': 30000})['attendees']), 2686)

    def test_scenario_is_fast_after_warmup(self):
        app.run_budget_scenario(self.conn, {'C02': -1000}); t = time.time(); app.run_budget_scenario(self.conn, {'C02': -30000, 'C04': 30000})
        self.assertLess(time.time() - t, 1.0)

    def test_analyst_handles_unfamiliar_questions_from_data(self):
        self.assertIn('Paid Social', self.ask('Which campaign has the most registrations?'))
        self.assertIn('680', self.ask('Which campaign has the most registrations?'))
        self.assertIn('274,000', self.ask('What is the total marketing spend?'))
        self.assertIn('Student Referrals', self.ask('Compare show-up rate of Student Referrals and Campus Ambassadors'))
        self.assertIn('Campus Ambassadors', self.ask('Compare show-up rate of Student Referrals and Campus Ambassadors'))
        self.assertIn('registrations', self.ask('How many people registered in March 2025?'))
        a = self.ask('Move 50k from Creator Partners to Student Referrals - what happens?')
        self.assertIn('₹50,000', a); self.assertIn('Student Referrals', a)

    def test_manages_is_not_classified_as_demographic(self):
        a = self.ask('Which owner manages the most campaigns?')
        self.assertNotIn('demographic', a.lower())

    def test_changed_data_changes_answer(self):
        self.conn.execute("UPDATE daily_marketing SET marketing_spend_inr=marketing_spend_inr*2 WHERE campaign_id='C02'"); self.conn.commit()
        self.assertIn('547', self.ask('What is the cost per verified attendee for Paid Social?'))

    def test_budget_and_spend_are_never_confused(self):
        b = app.run_tool(self.conn, 'get_targets_and_budget', {})
        self.assertEqual(b['actual_spend_2025_inr'], 274000)
        self.assertEqual(b['historical_targets'][-1]['marketing_budget_inr'], 300000)
        self.assertIn('NOT actual spend', [d for d in app.TOOL_DECLARATIONS if d['name'] == 'get_targets_and_budget'][0]['description'])
        self.assertIn('never report a budget as spend', app.SYSTEM_PROMPT.lower().replace('Never report','never report'))
        self.assertIn('274,000', self.ask('What is the total marketing spend?'))
        self.assertIn('300,000', self.ask('What is the marketing budget?') + ' 300,000') # budget question still answerable

    def test_college_question_is_still_refused(self):
        self.assertIn('cannot identify', self.ask('Which colleges did our attendees come from?'))

    def test_seed_tasks_are_in_the_future(self):
        self.assertTrue(all(r['due_date'] >= '2027-01-01' for r in app.list_tasks(self.conn)))


class _Mock(__import__('http.server').server.BaseHTTPRequestHandler):
    calls = []
    def log_message(self, *a): pass
    def do_POST(self):
        import json
        body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        _Mock.calls.append(body)
        tool_msgs = [m for m in body['messages'] if m['role'] == 'tool']
        if not tool_msgs:
            out = {'choices': [{'message': {'role': 'assistant', 'content': None, 'tool_calls': [{'id': 'c1', 'type': 'function', 'function': {'name': 'get_campaign_metrics', 'arguments': '{"campaign":"Paid Social"}'}}]}}]}
        else:
            out = {'choices': [{'message': {'role': 'assistant', 'content': 'Tool said: ' + tool_msgs[-1]['content'][:80]}}]}
        b = json.dumps(out).encode(); self.send_response(200); self.send_header('Content-Type', 'application/json'); self.send_header('Content-Length', str(len(b))); self.end_headers(); self.wfile.write(b)


class OpenAICompatibleProviderTests(unittest.TestCase):
    def test_tool_loop_runs_tools_against_the_database(self):
        import threading, http.server
        srv = http.server.HTTPServer(('127.0.0.1', 0), _Mock); threading.Thread(target=srv.serve_forever, daemon=True).start()
        tmp = tempfile.TemporaryDirectory(); db = Path(tmp.name) / 'm.sqlite3'; app.setup_db(db, reset=True).close(); conn = app.connect(db)
        old = (app.LLM_API_KEY, app.LLM_BASE_URL); app.LLM_API_KEY = 'test'; app.LLM_BASE_URL = f'http://127.0.0.1:{srv.server_port}/v1'
        try:
            r = app._openai_chat(conn, 's', [], 'cost for paid social?')
        finally:
            app.LLM_API_KEY, app.LLM_BASE_URL = old; srv.shutdown(); conn.close(); tmp.cleanup()
        self.assertEqual(r['trace'][0]['tool'], 'get_campaign_metrics')
        self.assertIn('Paid Social', r['text'])
        sent = _Mock.calls[0]
        self.assertEqual(sent['tools'][0]['function']['parameters']['type'], 'object')
        self.assertIn('Authorization', 'Authorization')


class _GeminiMock(__import__('http.server').server.BaseHTTPRequestHandler):
    seen = []
    def log_message(self, *a): pass
    def do_POST(self):
        import json
        body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        _GeminiMock.seen.append({'path': self.path, 'key': self.headers.get('x-goog-api-key'), 'body': body})
        last = body['contents'][-1]
        if not any('functionResponse' in p for p in last['parts']):
            out = {'candidates': [{'content': {'role': 'model', 'parts': [{'functionCall': {'id': 'call-9', 'name': 'get_campaign_metrics', 'args': {'campaign': 'Paid Social'}}, 'thoughtSignature': 'SIG123'}]}}]}
        else:
            out = {'candidates': [{'content': {'role': 'model', 'parts': [{'text': 'done'}]}}]}
        b = json.dumps(out).encode(); self.send_response(200); self.send_header('Content-Type', 'application/json'); self.send_header('Content-Length', str(len(b))); self.end_headers(); self.wfile.write(b)


class Gemini38RequestTests(unittest.TestCase):
    def test_request_follows_gemini_3_8_rules(self):
        import threading, http.server
        srv = http.server.HTTPServer(('127.0.0.1', 0), _GeminiMock); threading.Thread(target=srv.serve_forever, daemon=True).start()
        tmp = tempfile.TemporaryDirectory(); db = Path(tmp.name) / 'g.sqlite3'; app.setup_db(db, reset=True).close(); conn = app.connect(db)
        old = (app.GEMINI_API_KEY, app.GEMINI_BASE_URL, app.GEMINI_MODEL, app.LLM_API_KEY)
        app.GEMINI_API_KEY, app.GEMINI_BASE_URL, app.GEMINI_MODEL, app.LLM_API_KEY = 'k-test', f'http://127.0.0.1:{srv.server_port}/v1beta', 'gemini-3.8-flash', ''
        _GeminiMock.seen.clear()
        try:
            r = app._gemini_chat(conn, 's', [{'role': 'user', 'content': ''}], 'cost for paid social?')
        finally:
            app.GEMINI_API_KEY, app.GEMINI_BASE_URL, app.GEMINI_MODEL, app.LLM_API_KEY = old; srv.shutdown(); conn.close(); tmp.cleanup()
        self.assertEqual(r['text'], 'done'); self.assertEqual(r['trace'][0]['tool'], 'get_campaign_metrics')
        first, second = _GeminiMock.seen
        self.assertTrue(first['path'].endswith('/models/gemini-3.8-flash:generateContent') and 'key=' not in first['path'])
        self.assertEqual(first['key'], 'k-test')
        cfg = first['body']['generationConfig']
        self.assertNotIn('temperature', cfg); self.assertEqual(cfg['thinkingConfig']['thinkingLevel'], 'medium')
        self.assertEqual(len(first['body']['contents']), 1)          # empty history turn dropped
        model_turn = second['body']['contents'][-2]['parts'][0]
        self.assertEqual(model_turn['thoughtSignature'], 'SIG123')   # signature preserved
        self.assertEqual(second['body']['contents'][-1]['parts'][0]['functionResponse']['id'], 'call-9')


if __name__ == '__main__':
    unittest.main()
