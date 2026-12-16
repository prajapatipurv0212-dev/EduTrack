import contextlib
import datetime
from unittest.mock import patch
import bcrypt
import jwt
from django.conf import settings
from django.test import SimpleTestCase
from rest_framework.test import APIClient

from core.grades import calculate_grade


def make_token(user_id, role):
    exp = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=1)
    token = jwt.encode({'userId': user_id, 'role': role, 'exp': exp}, settings.JWT_SECRET, algorithm='HS256')
    return token.decode('utf-8') if isinstance(token, bytes) else token


class EduTrackDjangoApiTests(SimpleTestCase):
    def setUp(self):
        self.client = APIClient()
        self.demo_hash = bcrypt.hashpw(b'Demo@123', bcrypt.gensalt(10)).decode('utf-8')

    def test_grade_boundaries(self):
        self.assertEqual(calculate_grade(95), 'O')
        self.assertEqual(calculate_grade(82), 'A+')
        self.assertEqual(calculate_grade(71), 'A')
        self.assertEqual(calculate_grade(64), 'B')
        self.assertEqual(calculate_grade(50), 'C')
        self.assertEqual(calculate_grade(40), 'D')
        self.assertEqual(calculate_grade(39), 'F')

    def test_health_endpoint(self):
        res = self.client.get('/api/health')
        self.assertEqual(res.status_code, 200)
        self.assertTrue(res.json()['success'])

    @patch('apps.auth_users.views.execute')
    @patch('apps.auth_users.views.query')
    def test_login_success_and_no_password_hash(self, mock_query, mock_exec):
        mock_query.return_value = [{
            'id': 1,
            'full_name': 'Purv Prajapati',
            'email': 'admin@edutrack.edu',
            'password_hash': self.demo_hash,
            'role': 'admin',
            'phone': '9810000001',
            'is_active': 1,
        }]
        res = self.client.post('/api/auth/login', {'email': 'admin@edutrack.edu', 'password': 'Demo@123'}, format='json')
        self.assertEqual(res.status_code, 200)
        data = res.json()['data']
        self.assertIn('token', data)
        self.assertNotIn('password_hash', data['user'])

    @patch('core.authentication.query')
    def test_rbac_blocks_student_from_users(self, mock_auth_query):
        mock_auth_query.return_value = [{'id': 10, 'full_name': 'Student 1', 'email': 'student1@edutrack.edu', 'role': 'student', 'phone': None, 'is_active': 1}]
        token = make_token(10, 'student')
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {token}')
        res = self.client.get('/api/users')
        self.assertEqual(res.status_code, 403)

    @patch('core.authentication.query')
    def test_attendance_rejects_future_date(self, mock_auth_query):
        mock_auth_query.return_value = [{'id': 2, 'full_name': 'Teacher 1', 'email': 'teacher1@edutrack.edu', 'role': 'teacher', 'phone': None, 'is_active': 1}]
        token = make_token(2, 'teacher')
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {token}')
        future = (datetime.date.today() + datetime.timedelta(days=5)).isoformat()
        res = self.client.post('/api/attendance/bulk', {
            'classId': 1,
            'sectionId': 1,
            'attendanceDate': future,
            'records': [{'studentId': 1, 'status': 'present'}],
        }, format='json')
        self.assertEqual(res.status_code, 400)
        self.assertIn('future', res.json()['message'].lower())

    @patch('apps.operations.views.query')
    @patch('core.authentication.query')
    def test_timetable_clash_returns_409(self, mock_auth_query, mock_ops_query):
        mock_auth_query.return_value = [{'id': 1, 'full_name': 'Admin', 'email': 'admin@edutrack.edu', 'role': 'admin', 'phone': None, 'is_active': 1}]
        mock_ops_query.return_value = [{'id': 15}]
        token = make_token(1, 'admin')
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {token}')
        res = self.client.post('/api/timetable', {
            'classId': 1,
            'sectionId': 1,
            'subjectId': 1,
            'teacherId': 2,
            'dayOfWeek': 'Monday',
            'periodNumber': 1,
            'startTime': '09:00',
            'endTime': '09:55',
        }, format='json')
        self.assertEqual(res.status_code, 409)

    @patch('apps.assessments.views.query')
    @patch('core.authentication.query')
    def test_reports_pdf_and_csv_do_not_404(self, mock_auth_query, mock_assess_query):
        mock_auth_query.return_value = [{'id': 1, 'full_name': 'Admin', 'email': 'admin@edutrack.edu', 'role': 'admin', 'phone': None, 'is_active': 1}]
        mock_assess_query.return_value = []
        token = make_token(1, 'admin')
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {token}')
        pdf_res = self.client.get('/api/reports/attendance?format=pdf')
        self.assertEqual(pdf_res.status_code, 200)
        self.assertEqual(pdf_res['Content-Type'], 'application/pdf')
        csv_res = self.client.get('/api/reports/attendance?format=csv')
        self.assertEqual(csv_res.status_code, 200)
        self.assertEqual(csv_res['Content-Type'], 'text/csv')

    @patch('apps.academics.views.log_audit')
    @patch('apps.academics.views.delete_student_from_db')
    @patch('apps.academics.views.with_transaction', side_effect=contextlib.nullcontext)
    @patch('core.authentication.query')
    def test_admin_delete_student(self, mock_auth_query, _mock_tx, mock_del, _mock_audit):
        mock_auth_query.return_value = [{'id': 1, 'full_name': 'Purv Prajapati', 'email': 'admin@edutrack.edu', 'role': 'admin', 'phone': None, 'is_active': 1}]
        token = make_token(1, 'admin')
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {token}')
        res = self.client.delete('/api/students/10')
        self.assertEqual(res.status_code, 200)
        mock_del.assert_called_once_with(10, 1)

    @patch('apps.academics.views.log_audit')
    @patch('apps.academics.views.delete_teacher_from_db')
    @patch('apps.academics.views.with_transaction', side_effect=contextlib.nullcontext)
    @patch('core.authentication.query')
    def test_admin_delete_teacher(self, mock_auth_query, _mock_tx, mock_del, _mock_audit):
        mock_auth_query.return_value = [{'id': 1, 'full_name': 'Purv Prajapati', 'email': 'admin@edutrack.edu', 'role': 'admin', 'phone': None, 'is_active': 1}]
        token = make_token(1, 'admin')
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {token}')
        res = self.client.delete('/api/teachers/5')
        self.assertEqual(res.status_code, 200)
        mock_del.assert_called_once_with(5, 1)

    @patch('apps.auth_users.views.log_audit')
    @patch('apps.auth_users.views.delete_user_from_db', return_value={'id': 40, 'email': 'parent1@edutrack.edu', 'role': 'parent'})
    @patch('apps.auth_users.views.with_transaction', side_effect=contextlib.nullcontext)
    @patch('core.authentication.query')
    def test_admin_delete_parent_user(self, mock_auth_query, _mock_tx, mock_del, _mock_audit):
        mock_auth_query.return_value = [{'id': 1, 'full_name': 'Purv Prajapati', 'email': 'admin@edutrack.edu', 'role': 'admin', 'phone': None, 'is_active': 1}]
        token = make_token(1, 'admin')
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {token}')
        res = self.client.delete('/api/users/40')
        self.assertEqual(res.status_code, 200)
        mock_del.assert_called_once_with(40, 1)

    @patch('apps.auth_users.views.with_transaction', side_effect=contextlib.nullcontext)
    @patch('core.authentication.query')
    def test_admin_cannot_delete_self(self, mock_auth_query, _mock_tx):
        mock_auth_query.return_value = [{'id': 1, 'full_name': 'Purv Prajapati', 'email': 'admin@edutrack.edu', 'role': 'admin', 'phone': None, 'is_active': 1}]
        token = make_token(1, 'admin')
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {token}')
        res = self.client.delete('/api/users/1')
        self.assertEqual(res.status_code, 400)
