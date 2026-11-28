import json
import tempfile
import unittest
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import app


class GrowthCenterTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Path(self.tmp.name) / 'test.sqlite3'
        seed_conn = app.setup_db(self.db, reset=True)
        seed_conn.close()
        self.conn = app.connect(self.db)

    def tearDown(self):
        self.conn.close()
        self.tmp.cleanup()

    def test_pipeline_reproduces_verified_baseline(self):
        d = app.baseline_metrics(self.conn)
        t = d['totals']
        self.assertEqual(t['spend'], 274000)
        self.assertEqual(t['registrations'], 2840)
        self.assertEqual((t['confirmed'], t['cancelled'], t['waitlisted'], t['interested']), (2540, 183, 88, 29))
        self.assertEqual(t['attended_attributed'], 1925)
        self.assertEqual(t['walkins'], 125)
        self.assertEqual(t['attended_total'], 2050)
        self.assertEqual(t['optouts'], 229)
        by = {x['campaign_name']: x for x in d['campaigns']}
        expected = {
            'Campus Ambassadors': (42000, 520, 390, 107.6923077),
            'College Partnerships': (31000, 450, 385, 80.5194805),
            'Community Groups': (16000, 200, 165, 96.969697),
            'Creator Partners': (59000, 350, 175, 337.142857),
            'Organic Search': (14000, 290, 195, 71.794872),
            'Paid Social': (93000, 680, 340, 273.529412),
            'Student Referrals': (19000, 350, 275, 69.090909),
        }
        for name, (spend, regs, attended, cpa) in expected.items():
            self.assertEqual(by[name]['spend'], spend, name)
            self.assertEqual(by[name]['registrations'], regs, name)
            self.assertEqual(by[name]['attended'], attended, name)
            self.assertAlmostEqual(by[name]['cost_per_attendee'], cpa, places=5, msg=name)

    def test_cleaning_counts_are_reproducible(self):
        summary = app.load_json(app.DATA / 'ingestion_summary.json')
        self.assertEqual(summary['duplicate_rows_removed']['daily_marketing'], 2)
        self.assertEqual(summary['duplicate_rows_removed']['registration_history'], 4)
        self.assertEqual(summary['duplicate_rows_removed']['checkins'], 20)
        self.assertEqual(sum(summary['duplicate_rows_removed'].values()), 26)

    def test_campaign_budget_edit_changes_projection(self):
        before = app.forecast_plan(self.conn)
        self.conn.execute("UPDATE plan_campaigns SET budget=25000 WHERE campaign_id='C02'")
        self.conn.commit()
        after = app.forecast_plan(self.conn)
        self.assertNotEqual(before['attendees'], after['attendees'])
        self.assertEqual(after['budget'], 270000)

    def test_pausing_campaign_removes_its_plan_budget_from_projection(self):
        before = app.forecast_plan(self.conn)
        self.conn.execute("UPDATE plan_campaigns SET status='Paused' WHERE campaign_id='C02'")
        self.conn.commit()
        after = app.forecast_plan(self.conn)
        self.assertAlmostEqual(before['budget'] - after['budget'], 55000)
        self.assertLess(after['attendees'], before['attendees'])

    def test_ai_write_actions_require_confirmation(self):
        before_tasks = self.conn.execute('SELECT COUNT(*) FROM tasks').fetchone()[0]
        result = app.run_tool(self.conn, 'propose_task', {
            'session_id': 'test-session',
            'tasks': [{'title': 'Test draft', 'campaign_id': 'C02', 'owner': 'Test Owner', 'due_date': '2026-03-01', 'priority': 'High'}]
        })
        after_draft_tasks = self.conn.execute('SELECT COUNT(*) FROM tasks').fetchone()[0]
        self.assertEqual(before_tasks, after_draft_tasks)
        self.assertEqual(result['execution'], 'none; user confirmation required')
        draft_id = result['drafts'][0]['draft_id']
        confirmed = app.confirm_draft(self.conn, draft_id)
        self.assertEqual(confirmed['task']['title'], 'Test draft')
        after_confirm_tasks = self.conn.execute('SELECT COUNT(*) FROM tasks').fetchone()[0]
        self.assertEqual(after_confirm_tasks, before_tasks + 1)

    def test_ai_draft_can_be_edited_before_confirmation(self):
        result = app.run_tool(self.conn, 'propose_task', {
            'session_id': 'test-session', 'tasks': [{'title': 'Original', 'campaign_id': 'C04', 'owner': 'A'}]
        })
        draft_id = result['drafts'][0]['draft_id']
        payload = json.loads(self.conn.execute('SELECT payload_json FROM action_drafts WHERE draft_id=?', (draft_id,)).fetchone()[0])
        payload['title'] = 'Edited draft'
        self.conn.execute('UPDATE action_drafts SET payload_json=? WHERE draft_id=?', (json.dumps(payload), draft_id))
        self.conn.commit()
        created = app.confirm_draft(self.conn, draft_id)
        self.assertEqual(created['task']['title'], 'Edited draft')

    def test_unavailable_college_field_is_not_invented(self):
        data = app.data_availability('college')
        self.assertEqual(data['availability'], 'unavailable')
        self.assertIn('No college', data['missing'])
        answer = app.local_answer(self.conn, 'Which colleges did our attendees come from?', 's', [])
        self.assertIn('cannot identify', answer['text'])
        self.assertEqual(answer['drafts'], [])


    def test_trend_is_person_deduplicated_and_spend_uses_net_rows(self):
        attendees = app.get_trend(self.conn, metric='attended', grain='month')
        self.assertEqual(sum(x['value'] for x in attendees['series']), 2050)
        spend = app.get_trend(self.conn, metric='spend', grain='month')
        self.assertAlmostEqual(sum(x['value'] for x in spend['series']), 274000)

    def test_budget_scenario_and_sensitivity(self):
        base = app.forecast_plan(self.conn)
        stretch = app.forecast_plan(self.conn, app.STRETCH_ALLOC)
        self.assertAlmostEqual(base['attendees'], 2543.44898, places=3)
        self.assertAlmostEqual(stretch['attendees'], 3346.63546, places=3)
        self.assertGreater(stretch['capacity']['confirmed_overage'], 400)
        sens = app.sensitivity_analysis(self.conn)
        self.assertEqual(len(sens['rows']), 3)
        self.assertLess(sens['rows'][0]['low'], sens['base_attendees'])
        self.assertGreater(sens['rows'][0]['high'], sens['base_attendees'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
