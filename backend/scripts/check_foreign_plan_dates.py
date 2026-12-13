"""Date-boundary regression checks; --local-db also checks local data with rollback."""
from datetime import date, time
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.services import foreign_teaching_service as service
from app.common.errors import ConflictError


class PlanDatesTest(unittest.TestCase):
    def setUp(self):
        self.day = date(2030, 1, 7)
        self.schedule = dict(id=1, class_id=1, class_name='Current', start_date=self.day,
                             end_date=date(2030, 6, 30), day_of_week=1,
                             start_time=time(17), end_time=time(19))
        self.future = dict(self.schedule, id=2, class_id=2, class_name='Future', start_date=date(2030, 2, 1))
        self.rule = dict(id=1, class_id=1, schedule_id=1, staff_id=1, start_time=time(17), end_time=time(17, 30))
        self.session = dict(id=1, class_id=1, session_date=self.day, start_time=time(17),
                            end_time=time(19), lecturer_id=99, assistant_id=None)

    def expand(self, rules, schedules, validate=True):
        with patch.object(service, '_schedules', return_value=schedules), \
             patch.object(service, '_teachers', return_value=[{'id': 1}]), \
             patch.object(service, '_occurrences', return_value=([self.session], {1: [self.session]})):
            return service._expanded(rules, self.day, validate=validate)

    def test_future_class_does_not_block_current_plan(self):
        self.assertEqual(len(self.expand([self.rule], [self.schedule, self.future])), 1)

    def test_newly_opened_class_blocks_activation_but_not_draft_edit(self):
        opened = dict(self.future, start_date=self.day)
        self.assertEqual(len(self.expand([self.rule], [self.schedule, opened], validate=False)), 1)
        with self.assertRaisesRegex(ConflictError, 'Future'):
            self.expand([self.rule], [self.schedule, opened])

    def test_duplicate_class_is_rejected_even_in_draft(self):
        with self.assertRaises(ConflictError):
            self.expand([self.rule, self.rule], [self.schedule], validate=False)

    def test_invalid_duration_is_rejected_even_in_draft(self):
        with self.assertRaises(ConflictError):
            self.expand([dict(self.rule, end_time=time(17, 40))], [self.schedule], validate=False)

    def test_teacher_overlap_is_rejected_even_in_draft(self):
        other = dict(self.schedule, id=2, class_id=2)
        second_session = dict(self.session, id=2, class_id=2)
        with patch.object(service, '_schedules', return_value=[self.schedule, other]), \
             patch.object(service, '_teachers', return_value=[{'id': 1}]), \
             patch.object(service, '_occurrences', return_value=([self.session, second_session], {1: [self.session], 2: [second_session]})):
            with self.assertRaisesRegex(ConflictError, 'trùng lịch'):
                service._expanded([self.rule, dict(self.rule, id=2, class_id=2, schedule_id=2)], self.day, validate=False)

    def test_sessions_before_opening_are_excluded(self):
        with patch.object(service, '_rows', return_value=[self.session]):
            _, occurrences = service._occurrences([dict(self.schedule, start_date=date(2030, 2, 1))], self.day)
        self.assertEqual(occurrences[1], [])

    def test_future_assignment_stays_out_of_current_load_until_opening(self):
        row = dict(self.rule, class_name='Future', teacher_name='Teacher', day_of_week=1,
                   class_status='PLANNED', start_date=date(2030, 2, 1), end_date=date(2030, 6, 30))
        view = service._assignment_view(row, self.day, self.day)
        self.assertEqual(view['timing'], 'upcoming')
        self.assertEqual(view['teachingFrom'], date(2030, 2, 1))
        self.assertEqual(service._assignment_view(row, self.day, date(2030, 2, 1))['timing'], 'current')
        self.assertEqual(service._assignment_view(row, self.day, date(2030, 7, 1))['timing'], 'ended')

    def test_future_plan_uses_later_of_plan_and_class_start(self):
        row = dict(self.rule, class_name='Current', teacher_name='Teacher', day_of_week=1,
                   class_status='ONGOING', start_date=self.day, end_date=date(2030, 6, 30))
        view = service._assignment_view(row, date(2030, 3, 1), date(2030, 3, 1))
        self.assertEqual(view['teachingFrom'], date(2030, 3, 1))


def check_local():
    from app import create_app
    from app.extensions import db
    from app.models import User
    from sqlalchemy import select, text
    with create_app().app_context():
        actor = db.session.scalar(select(User).where(User.username == 'mg01'))
        data = service.catalog(actor=actor)
        old = next(p for p in reversed(data['plans']) if p['status'] == 'DRAFT')
        rule = next(r for r in old['assignments'] if r['timing'] == 'current')
        before = db.session.execute(text('SELECT COUNT(*) FROM foreign_session_segments')).scalar_one()
        try:
            with patch.object(db.session, 'commit', side_effect=db.session.flush):
                service.update_rule(old['id'], rule['id'], dict(staffId=rule['staffId'],
                    scheduleId=rule['scheduleId'], startTime=rule['startTime']), actor=actor, ip_address=None)
            print('PASS: existing draft can be edited despite newly added future class.')
        finally:
            db.session.rollback()
        rules = service._balanced(service.today())
        schedules = service._schedules()
        future = {s['class_id'] for s in schedules if s['start_date'] > service.today()}
        assert not ({r['class_id'] for r in rules} & future)
        assert {r['class_id'] for r in rules} == service._required_classes(schedules, service.today())
        existing_ids={p['id'] for p in data['plans']}
        try:
            with patch.object(db.session, 'commit', side_effect=db.session.flush):
                created=service.create({'effectiveFrom':service.today()}, actor=actor, ip_address=None)
                new=next(p for p in created['plans'] if p['id'] not in existing_ids)
                assert sum(t['classCount'] for t in new['teacherLoads']) == len(rules)
                assert {c['id'] for c in new['upcomingClasses']} == future
                service.activate(new['id'], {'effectiveFrom':service.today()}, actor=actor, ip_address=None)
                invalid=db.session.execute(text('''SELECT COUNT(*) FROM foreign_session_segments f
                    JOIN class_sessions s ON s.id=f.session_id JOIN classes c ON c.id=s.class_id
                    JOIN foreign_teaching_rules r ON r.id=f.assignment_id
                    WHERE r.plan_id=:id AND s.session_date<c.start_date'''), {'id':new['id']}).scalar_one()
                assert invalid == 0
            print('PASS: create and activate current-class plan; no teaching before class start; rolling back.')
        finally:
            db.session.rollback()
        assert db.session.execute(text('SELECT COUNT(*) FROM foreign_session_segments')).scalar_one() == before
        db.session.rollback()
        print(f'PASS: new plan covers {len(rules)} current classes; future classes excluded; no schedule activated.')


if __name__ == '__main__':
    local = '--local-db' in sys.argv
    result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(PlanDatesTest))
    if not result.wasSuccessful():
        sys.exit(1)
    if local:
        check_local()
