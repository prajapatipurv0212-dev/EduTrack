import datetime
import time
import bcrypt
import jwt
from django.conf import settings
from django.db import connection
from rest_framework.permissions import AllowAny
from rest_framework.views import APIView

from core.audit import get_client_ip, log_audit
from core.db import execute, query, with_transaction
from core.deletion import delete_user_from_db
from core.exceptions import ApiError
from core.pagination import build_pagination_meta, parse_pagination
from core.permissions import require_roles
from core.rate_limit import check_login_rate_limit
from core.response import api_response

START_TIME = time.time()
ALLOWED_USER_SORT = {
    'id': 'id',
    'full_name': 'full_name',
    'email': 'email',
    'role': 'role',
    'created_at': 'created_at',
}


def _parse_expires_seconds(val):
    s = str(val or '1h').strip().lower()
    if s.endswith('h'):
        return int(s[:-1]) * 3600
    if s.endswith('m'):
        return int(s[:-1]) * 60
    return 3600


class HealthView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request):
        db_status = 'disconnected'
        try:
            with connection.cursor() as cursor:
                cursor.execute('SELECT 1')
                db_status = 'connected'
        except Exception:
            db_status = 'disconnected'

        return api_response(
            'EduTrack API is healthy',
            {
                'status': 'ok',
                'database': db_status,
                'uptimeSeconds': int(time.time() - START_TIME),
                'timestamp': datetime.datetime.now(datetime.timezone.utc).isoformat(),
            },
        )


class LoginView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, request):
        ip = get_client_ip(request)
        check_login_rate_limit(ip)

        email = str(request.data.get('email', '')).strip().lower()
        password = str(request.data.get('password', ''))
        if not email or not password:
            raise ApiError(400, 'Email and password are required')

        users = query(
            'SELECT id, full_name, email, password_hash, role, phone, is_active FROM users WHERE email = %s LIMIT 1',
            [email],
        )
        if not users:
            log_audit(None, 'LOGIN_FAILED', 'auth', email, {'reason': 'Email not found'}, ip)
            raise ApiError(401, 'Invalid email or password')

        user = users[0]
        if not user['is_active']:
            log_audit(user['id'], 'LOGIN_FAILED', 'auth', user['id'], {'reason': 'Account deactivated'}, ip)
            raise ApiError(403, 'Account is deactivated. Contact administrator.')

        if not bcrypt.checkpw(password.encode('utf-8'), user['password_hash'].encode('utf-8')):
            log_audit(user['id'], 'LOGIN_FAILED', 'auth', user['id'], {'reason': 'Wrong password'}, ip)
            raise ApiError(401, 'Invalid email or password')

        execute('UPDATE users SET last_login_at = NOW() WHERE id = %s', [user['id']])

        exp = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(
            seconds=_parse_expires_seconds(settings.JWT_EXPIRES_IN)
        )
        token = jwt.encode({'userId': user['id'], 'role': user['role'], 'exp': exp}, settings.JWT_SECRET, algorithm='HS256')
        if isinstance(token, bytes):
            token = token.decode('utf-8')

        safe_user = {
            'id': user['id'],
            'full_name': user['full_name'],
            'email': user['email'],
            'role': user['role'],
            'phone': user['phone'],
            'is_active': bool(user['is_active']),
        }
        return api_response('Login successful', {'token': token, 'user': safe_user})


class MeView(APIView):
    def get(self, request):
        u = request.user
        profile = {
            'id': u.id,
            'full_name': u.full_name,
            'email': u.email,
            'role': u.role,
            'phone': u.phone,
            'is_active': u.is_active,
        }
        if u.role == 'teacher':
            rows = query(
                'SELECT id, employee_code, department, qualification, joining_date FROM teachers WHERE user_id = %s AND is_active = 1 LIMIT 1',
                [u.id],
            )
            profile['teacher'] = rows[0] if rows else None
        elif u.role == 'student':
            rows = query(
                '''SELECT s.id, s.admission_no, s.roll_no, s.class_id, s.section_id, s.date_of_birth, s.gender,
                          c.name AS class_name, sec.name AS section_name
                   FROM students s
                   JOIN classes c ON c.id = s.class_id
                   JOIN sections sec ON sec.id = s.section_id
                   WHERE s.user_id = %s AND s.is_active = 1 LIMIT 1''',
                [u.id],
            )
            profile['student'] = rows[0] if rows else None
        elif u.role == 'parent':
            g_rows = query('SELECT id, occupation, address FROM guardians WHERE user_id = %s AND is_active = 1 LIMIT 1', [u.id])
            profile['guardian'] = g_rows[0] if g_rows else None
            if g_rows:
                profile['children'] = query(
                    '''SELECT s.id AS student_id, u.full_name, s.admission_no, s.roll_no,
                              s.class_id, s.section_id, c.name AS class_name, sec.name AS section_name, sg.relationship
                       FROM student_guardian sg
                       JOIN students s ON s.id = sg.student_id AND s.is_active = 1
                       JOIN users u ON u.id = s.user_id AND u.is_active = 1
                       JOIN classes c ON c.id = s.class_id
                       JOIN sections sec ON sec.id = s.section_id
                       WHERE sg.guardian_id = %s
                       ORDER BY s.id ASC''',
                    [g_rows[0]['id']],
                )
            else:
                profile['children'] = []
        return api_response('Profile fetched successfully', profile)


class ChangePasswordView(APIView):
    def put(self, request):
        current_pw = str(request.data.get('currentPassword', ''))
        new_pw = str(request.data.get('newPassword', ''))
        if len(new_pw) < 6:
            raise ApiError(400, 'New password must be at least 6 characters')

        rows = query('SELECT id, password_hash FROM users WHERE id = %s LIMIT 1', [request.user.id])
        if not rows or not bcrypt.checkpw(current_pw.encode('utf-8'), rows[0]['password_hash'].encode('utf-8')):
            raise ApiError(400, 'Current password is incorrect')

        new_hash = bcrypt.hashpw(new_pw.encode('utf-8'), bcrypt.gensalt(10)).decode('utf-8')
        execute('UPDATE users SET password_hash = %s WHERE id = %s', [new_hash, request.user.id])
        log_audit(request.user.id, 'PASSWORD_CHANGED', 'users', request.user.id, {'selfService': True}, get_client_ip(request))
        return api_response('Password changed successfully')


class UsersListCreateView(APIView):
    permission_classes = [require_roles('admin')]

    def get(self, request):
        page, limit, offset, search, sort_col, sort_order = parse_pagination(request.query_params, ALLOWED_USER_SORT, 'id')
        where, params = [], []
        if search:
            where.append('(full_name LIKE %s OR email LIKE %s)')
            params.extend([f'%{search}%', f'%{search}%'])
        if request.query_params.get('role'):
            where.append('role = %s')
            params.append(request.query_params['role'])
        if request.query_params.get('isActive') not in (None, ''):
            where.append('is_active = %s')
            params.append(1 if request.query_params['isActive'] in ('true', '1') else 0)

        wc = f"WHERE {' AND '.join(where)}" if where else ''
        total = query(f'SELECT COUNT(*) AS total FROM users {wc}', params)[0]['total']
        rows = query(
            f'''SELECT id, full_name, email, role, phone, is_active, last_login_at, created_at
                FROM users {wc} ORDER BY {sort_col} {sort_order} LIMIT {limit} OFFSET {offset}''',
            params,
        )
        for r in rows:
            r['is_active'] = bool(r['is_active'])
        return api_response('Users fetched successfully', {'items': rows, 'pagination': build_pagination_meta(total, page, limit)})

    def post(self, request):
        d = request.data
        email = str(d.get('email', '')).strip().lower()
        full_name = str(d.get('fullName', '')).strip()
        password = str(d.get('password', ''))
        role = d.get('role')
        if not email or not full_name or len(password) < 6 or role not in ('admin', 'teacher', 'student', 'parent'):
            raise ApiError(400, 'Invalid user fields')

        if query('SELECT id FROM users WHERE email = %s LIMIT 1', [email]):
            raise ApiError(409, 'Email is already registered')

        pw_hash = bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt(10)).decode('utf-8')
        uid, _ = execute(
            'INSERT INTO users (full_name, email, password_hash, role, phone, is_active) VALUES (%s, %s, %s, %s, %s, 1)',
            [full_name, email, pw_hash, role, d.get('phone') or None],
        )
        created = query('SELECT id, full_name, email, role, phone, is_active, created_at FROM users WHERE id = %s LIMIT 1', [uid])[0]
        created['is_active'] = bool(created['is_active'])
        log_audit(request.user.id, 'USER_CREATED', 'users', uid, {'email': email, 'role': role}, get_client_ip(request))
        return api_response('User created successfully', created, 201)


class UserStatusView(APIView):
    permission_classes = [require_roles('admin')]

    def patch(self, request, user_id):
        is_active = bool(request.data.get('isActive'))
        if int(user_id) == int(request.user.id) and not is_active:
            raise ApiError(400, 'You cannot deactivate your own admin account')
        rows = query('SELECT id, email FROM users WHERE id = %s LIMIT 1', [user_id])
        if not rows:
            raise ApiError(404, 'User not found')
        execute('UPDATE users SET is_active = %s WHERE id = %s', [1 if is_active else 0, user_id])
        log_audit(
            request.user.id,
            'USER_ACTIVATED' if is_active else 'USER_DEACTIVATED',
            'users',
            user_id,
            {'email': rows[0]['email'], 'isActive': is_active},
            get_client_ip(request),
        )
        return api_response('User status updated successfully', {'id': int(user_id), 'is_active': is_active})


class UserResetPasswordView(APIView):
    permission_classes = [require_roles('admin')]

    def patch(self, request, user_id):
        new_pw = str(request.data.get('newPassword', ''))
        if len(new_pw) < 6:
            raise ApiError(400, 'New password must be at least 6 characters')
        rows = query('SELECT id, email FROM users WHERE id = %s LIMIT 1', [user_id])
        if not rows:
            raise ApiError(404, 'User not found')
        pw_hash = bcrypt.hashpw(new_pw.encode('utf-8'), bcrypt.gensalt(10)).decode('utf-8')
        execute('UPDATE users SET password_hash = %s WHERE id = %s', [pw_hash, user_id])
        log_audit(request.user.id, 'USER_PASSWORD_RESET', 'users', user_id, {'email': rows[0]['email']}, get_client_ip(request))
        return api_response('User password reset successfully')


class UserDetailView(APIView):
    permission_classes = [require_roles('admin')]

    def delete(self, request, user_id):
        with with_transaction():
            deleted = delete_user_from_db(user_id, request.user.id)
        log_audit(
            request.user.id,
            'USER_DELETED',
            'users',
            user_id,
            {'email': deleted['email'], 'role': deleted['role']},
            get_client_ip(request),
        )
        return api_response('User deleted permanently from database')
