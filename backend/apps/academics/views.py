import csv
import datetime
import io
import re
import bcrypt
from rest_framework.views import APIView

from core.audit import get_client_ip, log_audit
from core.db import execute, query, with_transaction
from core.deletion import delete_student_from_db, delete_teacher_from_db
from core.exceptions import ApiError
from core.ownership import (
    assert_can_access_student,
    get_guardian_by_user,
    get_student_by_user,
    get_teacher_by_user,
)
from core.pagination import build_pagination_meta, parse_pagination
from core.permissions import require_roles
from core.response import api_response

ALLOWED_STUDENT_SORT = {
    'id': 's.id',
    'full_name': 'u.full_name',
    'admission_no': 's.admission_no',
    'roll_no': 's.roll_no',
    'class_name': 'c.name',
}
ALLOWED_TEACHER_SORT = {
    'id': 't.id',
    'full_name': 'u.full_name',
    'employee_code': 't.employee_code',
    'department': 't.department',
}


def _require_admin(user):
    if user.role != 'admin':
        raise ApiError(403, 'Only administrators can perform this action')


# --- Academic Sessions ---
class SessionsView(APIView):
    def get(self, request):
        rows = query(
            'SELECT id, name, start_date, end_date, is_current, is_active FROM academic_sessions WHERE is_active = 1 ORDER BY start_date DESC'
        )
        return api_response('Academic sessions fetched', rows)

    def post(self, request):
        _require_admin(request.user)
        d = request.data
        with with_transaction():
            if d.get('isCurrent'):
                execute('UPDATE academic_sessions SET is_current = 0')
            sid, _ = execute(
                'INSERT INTO academic_sessions (name, start_date, end_date, is_current, is_active) VALUES (%s, %s, %s, %s, 1)',
                [d['name'], d['startDate'], d['endDate'], 1 if d.get('isCurrent') else 0],
            )
            log_audit(request.user.id, 'SESSION_CREATED', 'academic_sessions', sid, {'name': d['name']}, get_client_ip(request))
            return api_response('Academic session created', query('SELECT * FROM academic_sessions WHERE id = %s', [sid])[0], 201)


class SessionCurrentView(APIView):
    permission_classes = [require_roles('admin')]

    def patch(self, request, session_id):
        with with_transaction():
            if not query('SELECT id FROM academic_sessions WHERE id = %s AND is_active = 1', [session_id]):
                raise ApiError(404, 'Academic session not found')
            execute('UPDATE academic_sessions SET is_current = 0')
            execute('UPDATE academic_sessions SET is_current = 1 WHERE id = %s', [session_id])
            log_audit(request.user.id, 'SESSION_SET_CURRENT', 'academic_sessions', session_id, None, get_client_ip(request))
        return api_response('Current academic session updated', {'id': session_id, 'is_current': True})


# --- Classes ---
class ClassesView(APIView):
    def get(self, request):
        sql = '''SELECT c.id, c.session_id, s.name AS session_name, c.name, c.code, c.is_active,
                        (SELECT COUNT(*) FROM sections sec WHERE sec.class_id = c.id AND sec.is_active = 1) AS section_count,
                        (SELECT COUNT(*) FROM students st WHERE st.class_id = c.id AND st.is_active = 1) AS student_count
                 FROM classes c JOIN academic_sessions s ON s.id = c.session_id WHERE c.is_active = 1'''
        params = []
        if request.query_params.get('sessionId'):
            sql += ' AND c.session_id = %s'
            params.append(request.query_params['sessionId'])
        sql += ' ORDER BY c.id ASC'
        return api_response('Classes fetched', query(sql, params))

    def post(self, request):
        _require_admin(request.user)
        d = request.data
        cid, _ = execute(
            'INSERT INTO classes (session_id, name, code, is_active) VALUES (%s, %s, %s, 1)',
            [d['sessionId'], d['name'], str(d['code']).upper()],
        )
        log_audit(request.user.id, 'CLASS_CREATED', 'classes', cid, {'name': d['name'], 'code': d['code']}, get_client_ip(request))
        return api_response('Class created', query('SELECT * FROM classes WHERE id = %s', [cid])[0], 201)


class ClassDetailView(APIView):
    permission_classes = [require_roles('admin')]

    def put(self, request, class_id):
        if not query('SELECT id FROM classes WHERE id = %s AND is_active = 1', [class_id]):
            raise ApiError(404, 'Class not found')
        d = request.data
        execute('UPDATE classes SET name = %s, code = %s WHERE id = %s', [d['name'], str(d['code']).upper(), class_id])
        log_audit(request.user.id, 'CLASS_UPDATED', 'classes', class_id, None, get_client_ip(request))
        return api_response('Class updated', query('SELECT * FROM classes WHERE id = %s', [class_id])[0])

    def delete(self, request, class_id):
        if not query('SELECT id FROM classes WHERE id = %s AND is_active = 1', [class_id]):
            raise ApiError(404, 'Class not found')
        execute('UPDATE classes SET is_active = 0 WHERE id = %s', [class_id])
        log_audit(request.user.id, 'CLASS_DELETED', 'classes', class_id, None, get_client_ip(request))
        return api_response('Class deleted')


# --- Sections ---
class SectionsView(APIView):
    def get(self, request):
        sql = '''SELECT sec.id, sec.class_id, c.name AS class_name, c.code AS class_code, sec.name, sec.capacity, sec.is_active
                 FROM sections sec JOIN classes c ON c.id = sec.class_id AND c.is_active = 1
                 WHERE sec.is_active = 1'''
        params = []
        if request.query_params.get('classId'):
            sql += ' AND sec.class_id = %s'
            params.append(request.query_params['classId'])
        sql += ' ORDER BY sec.class_id ASC, sec.name ASC'
        return api_response('Sections fetched', query(sql, params))

    def post(self, request):
        _require_admin(request.user)
        d = request.data
        if not query('SELECT id FROM classes WHERE id = %s AND is_active = 1', [d['classId']]):
            raise ApiError(404, 'Class not found')
        sid, _ = execute(
            'INSERT INTO sections (class_id, name, capacity, is_active) VALUES (%s, %s, %s, 1)',
            [d['classId'], str(d['name']).upper(), d.get('capacity', 40)],
        )
        log_audit(request.user.id, 'SECTION_CREATED', 'sections', sid, {'classId': d['classId'], 'name': d['name']}, get_client_ip(request))
        return api_response('Section created', query('SELECT * FROM sections WHERE id = %s', [sid])[0], 201)


class SectionDetailView(APIView):
    permission_classes = [require_roles('admin')]

    def delete(self, request, section_id):
        if not query('SELECT id FROM sections WHERE id = %s AND is_active = 1', [section_id]):
            raise ApiError(404, 'Section not found')
        execute('UPDATE sections SET is_active = 0 WHERE id = %s', [section_id])
        log_audit(request.user.id, 'SECTION_DELETED', 'sections', section_id, None, get_client_ip(request))
        return api_response('Section deleted')


# --- Subjects ---
class SubjectsView(APIView):
    def get(self, request):
        return api_response('Subjects fetched', query('SELECT id, code, name, credits, is_active FROM subjects WHERE is_active = 1 ORDER BY code ASC'))

    def post(self, request):
        _require_admin(request.user)
        d = request.data
        sid, _ = execute(
            'INSERT INTO subjects (code, name, credits, is_active) VALUES (%s, %s, %s, 1)',
            [str(d['code']).upper(), d['name'], d.get('credits', 4)],
        )
        log_audit(request.user.id, 'SUBJECT_CREATED', 'subjects', sid, {'code': d['code'], 'name': d['name']}, get_client_ip(request))
        return api_response('Subject created', query('SELECT * FROM subjects WHERE id = %s', [sid])[0], 201)


class SubjectDetailView(APIView):
    permission_classes = [require_roles('admin')]

    def put(self, request, subject_id):
        if not query('SELECT id FROM subjects WHERE id = %s AND is_active = 1', [subject_id]):
            raise ApiError(404, 'Subject not found')
        d = request.data
        execute('UPDATE subjects SET code = %s, name = %s, credits = %s WHERE id = %s', [str(d['code']).upper(), d['name'], d.get('credits', 4), subject_id])
        log_audit(request.user.id, 'SUBJECT_UPDATED', 'subjects', subject_id, None, get_client_ip(request))
        return api_response('Subject updated', query('SELECT * FROM subjects WHERE id = %s', [subject_id])[0])

    def delete(self, request, subject_id):
        if not query('SELECT id FROM subjects WHERE id = %s AND is_active = 1', [subject_id]):
            raise ApiError(404, 'Subject not found')
        execute('UPDATE subjects SET is_active = 0 WHERE id = %s', [subject_id])
        log_audit(request.user.id, 'SUBJECT_DELETED', 'subjects', subject_id, None, get_client_ip(request))
        return api_response('Subject deleted')


# --- Class-Subjects ---
class ClassSubjectsView(APIView):
    def get(self, request):
        sql = '''SELECT cs.id, cs.class_id, c.name AS class_name, cs.subject_id, sub.code AS subject_code, sub.name AS subject_name, sub.credits
                 FROM class_subjects cs
                 JOIN classes c ON c.id = cs.class_id AND c.is_active = 1
                 JOIN subjects sub ON sub.id = cs.subject_id AND sub.is_active = 1
                 WHERE cs.is_active = 1'''
        params = []
        if request.query_params.get('classId'):
            sql += ' AND cs.class_id = %s'
            params.append(request.query_params['classId'])
        sql += ' ORDER BY cs.class_id ASC, sub.code ASC'
        return api_response('Class subjects fetched', query(sql, params))

    def post(self, request):
        _require_admin(request.user)
        d = request.data
        cs_id, _ = execute(
            'INSERT INTO class_subjects (class_id, subject_id, is_active) VALUES (%s, %s, 1) ON DUPLICATE KEY UPDATE is_active = 1',
            [d['classId'], d['subjectId']],
        )
        log_audit(request.user.id, 'CLASS_SUBJECT_ASSIGNED', 'class_subjects', cs_id or f"{d['classId']}:{d['subjectId']}", d, get_client_ip(request))
        return api_response('Subject assigned to class', {'classId': d['classId'], 'subjectId': d['subjectId']}, 201)


class ClassSubjectDetailView(APIView):
    permission_classes = [require_roles('admin')]

    def delete(self, request, cs_id):
        if not query('SELECT id FROM class_subjects WHERE id = %s AND is_active = 1', [cs_id]):
            raise ApiError(404, 'Class-subject mapping not found')
        execute('UPDATE class_subjects SET is_active = 0 WHERE id = %s', [cs_id])
        log_audit(request.user.id, 'CLASS_SUBJECT_REMOVED', 'class_subjects', cs_id, None, get_client_ip(request))
        return api_response('Class subject mapping removed')


# --- Students ---
def _link_guardian_internal(student_id, g_data):
    email = str(g_data.get('email', '')).strip().lower()
    existing_u = query('SELECT id, role FROM users WHERE email = %s LIMIT 1', [email])
    if existing_u:
        if existing_u[0]['role'] != 'parent':
            raise ApiError(400, f'Email {email} belongs to a non-parent user')
        g_user_id = existing_u[0]['id']
    else:
        pw_hash = bcrypt.hashpw(str(g_data.get('password') or 'Demo@123').encode('utf-8'), bcrypt.gensalt(10)).decode('utf-8')
        g_user_id, _ = execute(
            'INSERT INTO users (full_name, email, password_hash, role, phone, is_active) VALUES (%s, %s, %s, %s, %s, 1)',
            [g_data.get('fullName') or 'Parent/Guardian', email, pw_hash, 'parent', g_data.get('phone') or None],
        )

    existing_g = query('SELECT id FROM guardians WHERE user_id = %s LIMIT 1', [g_user_id])
    if existing_g:
        guardian_id = existing_g[0]['id']
    else:
        guardian_id, _ = execute(
            'INSERT INTO guardians (user_id, occupation, address, is_active) VALUES (%s, %s, %s, 1)',
            [g_user_id, g_data.get('occupation') or None, None],
        )

    execute(
        '''INSERT INTO student_guardian (student_id, guardian_id, relationship, is_primary) VALUES (%s, %s, %s, 1)
           ON DUPLICATE KEY UPDATE relationship = VALUES(relationship)''',
        [student_id, guardian_id, g_data.get('relationship') or 'Guardian'],
    )
    return guardian_id


def _get_student_detail(student_id):
    rows = query(
        '''SELECT s.id, s.user_id, u.full_name, u.email, u.phone, s.admission_no, s.roll_no,
                  s.class_id, c.name AS class_name, s.section_id, sec.name AS section_name,
                  s.date_of_birth, s.gender, s.address, s.admission_date
           FROM students s
           JOIN users u ON u.id = s.user_id
           JOIN classes c ON c.id = s.class_id
           JOIN sections sec ON sec.id = s.section_id
           WHERE s.id = %s AND s.is_active = 1 LIMIT 1''',
        [student_id],
    )
    if not rows:
        raise ApiError(404, 'Student not found')
    guardians = query(
        '''SELECT g.id, u.full_name, u.email, u.phone, g.occupation, sg.relationship, sg.is_primary
           FROM student_guardian sg
           JOIN guardians g ON g.id = sg.guardian_id AND g.is_active = 1
           JOIN users u ON u.id = g.user_id AND u.is_active = 1
           WHERE sg.student_id = %s''',
        [student_id],
    )
    return {**rows[0], 'guardians': guardians}


def _admit_student_internal(d, admin_id, ip):
    email = str(d.get('email', '')).strip().lower()
    adm_no = str(d.get('admissionNo', '')).strip()
    roll_no = str(d.get('rollNo', '')).strip()
    class_id = int(d['classId'])
    section_id = int(d['sectionId'])

    with with_transaction():
        if not query('SELECT id FROM sections WHERE id = %s AND class_id = %s AND is_active = 1 LIMIT 1', [section_id, class_id]):
            raise ApiError(400, 'Selected section does not belong to the specified class')
        if query('SELECT id FROM users WHERE email = %s LIMIT 1', [email]):
            raise ApiError(409, f'Student email "{email}" is already registered')
        if query('SELECT id FROM students WHERE admission_no = %s LIMIT 1', [adm_no]):
            raise ApiError(409, f'Admission number "{adm_no}" already exists')
        if query('SELECT id FROM students WHERE section_id = %s AND roll_no = %s LIMIT 1', [section_id, roll_no]):
            raise ApiError(409, f'Roll number "{roll_no}" is already taken in this section')

        pw_hash = bcrypt.hashpw(str(d.get('password') or 'Demo@123').encode('utf-8'), bcrypt.gensalt(10)).decode('utf-8')
        uid, _ = execute(
            'INSERT INTO users (full_name, email, password_hash, role, phone, is_active) VALUES (%s, %s, %s, %s, %s, 1)',
            [d['fullName'], email, pw_hash, 'student', d.get('phone') or None],
        )
        sid, _ = execute(
            '''INSERT INTO students (user_id, admission_no, roll_no, class_id, section_id, date_of_birth, gender, address, admission_date, is_active)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, 1)''',
            [
                uid, adm_no, roll_no, class_id, section_id,
                d.get('dateOfBirth') or None, d.get('gender') or 'Male', d.get('address') or None, d['admissionDate'],
            ],
        )
        if d.get('guardian') and d['guardian'].get('email'):
            _link_guardian_internal(sid, d['guardian'])

    log_audit(admin_id, 'STUDENT_ADMITTED', 'students', sid, {'admissionNo': adm_no, 'email': email}, ip)
    return _get_student_detail(sid)


class StudentsView(APIView):
    def get(self, request):
        page, limit, offset, search, sort_col, sort_order = parse_pagination(request.query_params, ALLOWED_STUDENT_SORT, 'id')
        where = ['s.is_active = 1', 'u.is_active = 1']
        params = []
        role = request.user.role

        if role == 'teacher':
            teacher = get_teacher_by_user(request.user.id)
            where.append('s.section_id IN (SELECT DISTINCT section_id FROM teacher_assignments WHERE teacher_id = %s AND is_active = 1)')
            params.append(teacher['id'])
        elif role == 'student':
            student = get_student_by_user(request.user.id)
            where.append('s.id = %s')
            params.append(student['id'])
        elif role == 'parent':
            guardian = get_guardian_by_user(request.user.id)
            where.append('s.id IN (SELECT student_id FROM student_guardian WHERE guardian_id = %s)')
            params.append(guardian['id'])

        if search:
            where.append('(u.full_name LIKE %s OR u.email LIKE %s OR s.admission_no LIKE %s OR s.roll_no LIKE %s)')
            like = f'%{search}%'
            params.extend([like, like, like, like])
        if request.query_params.get('classId'):
            where.append('s.class_id = %s')
            params.append(int(request.query_params['classId']))
        if request.query_params.get('sectionId'):
            where.append('s.section_id = %s')
            params.append(int(request.query_params['sectionId']))

        wc = f"WHERE {' AND '.join(where)}"
        total = query(
            f'SELECT COUNT(*) AS total FROM students s JOIN users u ON u.id = s.user_id JOIN classes c ON c.id = s.class_id {wc}',
            params,
        )[0]['total']

        rows = query(
            f'''SELECT s.id, s.user_id, u.full_name, u.email, u.phone, s.admission_no, s.roll_no,
                       s.class_id, c.name AS class_name, c.code AS class_code,
                       s.section_id, sec.name AS section_name, s.gender, s.date_of_birth, s.admission_date
                FROM students s
                JOIN users u ON u.id = s.user_id
                JOIN classes c ON c.id = s.class_id
                JOIN sections sec ON sec.id = s.section_id
                {wc} ORDER BY {sort_col} {sort_order} LIMIT {limit} OFFSET {offset}''',
            params,
        )
        return api_response('Students fetched successfully', {'items': rows, 'pagination': build_pagination_meta(total, page, limit)})

    def post(self, request):
        _require_admin(request.user)
        created = _admit_student_internal(request.data, request.user.id, get_client_ip(request))
        return api_response('Student admitted successfully', created, 201)


class StudentDetailView(APIView):
    def get(self, request, student_id):
        assert_can_access_student(request.user, student_id)
        return api_response('Student details fetched', _get_student_detail(student_id))

    def put(self, request, student_id):
        _require_admin(request.user)
        d = request.data
        with with_transaction():
            existing = query('SELECT id, user_id FROM students WHERE id = %s AND is_active = 1 LIMIT 1', [student_id])
            if not existing:
                raise ApiError(404, 'Student not found')
            if not query('SELECT id FROM sections WHERE id = %s AND class_id = %s AND is_active = 1 LIMIT 1', [d['sectionId'], d['classId']]):
                raise ApiError(400, 'Selected section does not belong to the specified class')
            if query('SELECT id FROM students WHERE section_id = %s AND roll_no = %s AND id <> %s LIMIT 1', [d['sectionId'], d['rollNo'], student_id]):
                raise ApiError(409, f'Roll number "{d["rollNo"]}" is already taken in this section')

            execute('UPDATE users SET full_name = %s, phone = %s WHERE id = %s', [d['fullName'], d.get('phone') or None, existing[0]['user_id']])
            execute(
                'UPDATE students SET roll_no = %s, class_id = %s, section_id = %s, date_of_birth = %s, gender = %s, address = %s WHERE id = %s',
                [d['rollNo'], d['classId'], d['sectionId'], d.get('dateOfBirth') or None, d['gender'], d.get('address') or None, student_id],
            )
        log_audit(request.user.id, 'STUDENT_UPDATED', 'students', student_id, None, get_client_ip(request))
        return api_response('Student updated successfully', _get_student_detail(student_id))

    def delete(self, request, student_id):
        _require_admin(request.user)
        with with_transaction():
            delete_student_from_db(student_id, request.user.id)
        log_audit(request.user.id, 'STUDENT_DELETED', 'students', student_id, None, get_client_ip(request))
        return api_response('Student deleted permanently from database')


class StudentGuardianView(APIView):
    permission_classes = [require_roles('admin')]

    def post(self, request, student_id):
        with with_transaction():
            if not query('SELECT id FROM students WHERE id = %s AND is_active = 1 LIMIT 1', [student_id]):
                raise ApiError(404, 'Student not found')
            gid = _link_guardian_internal(student_id, request.data)
        log_audit(request.user.id, 'GUARDIAN_LINKED', 'student_guardian', f'{student_id}:{gid}', {'email': request.data.get('email')}, get_client_ip(request))
        return api_response('Guardian linked successfully', _get_student_detail(student_id), 201)


class StudentBulkImportView(APIView):
    permission_classes = [require_roles('admin')]

    def post(self, request):
        csv_text = str(request.data.get('csvText', '')).strip()
        if not csv_text:
            raise ApiError(400, 'csvText is required')

        reader = csv.DictReader(io.StringIO(csv_text))
        if not reader.fieldnames:
            raise ApiError(400, 'CSV must contain a header row')
        headers = [h.strip().lower() for h in reader.fieldnames]
        required = ['full_name', 'email', 'admission_no', 'roll_no', 'class_code', 'section_name']
        missing = [h for h in required if h not in headers]
        if missing:
            raise ApiError(400, f"CSV missing required columns: {', '.join(missing)}")

        cs_rows = query(
            '''SELECT c.id AS class_id, UPPER(c.code) AS class_code, sec.id AS section_id, UPPER(sec.name) AS section_name
               FROM classes c JOIN sections sec ON sec.class_id = c.id AND sec.is_active = 1 WHERE c.is_active = 1'''
        )
        cs_map = {(r['class_code'], r['section_name']): (r['class_id'], r['section_id']) for r in cs_rows}

        created_count = 0
        errors = []
        total_rows = 0
        today_str = datetime.date.today().isoformat()

        for idx, raw_row in enumerate(reader, start=2):
            total_rows += 1
            rec = {str(k).strip().lower(): (v or '').strip() for k, v in raw_row.items() if k}
            try:
                if not rec.get('full_name') or not rec.get('email') or not rec.get('admission_no') or not rec.get('roll_no'):
                    raise ValueError('Missing required student fields')
                if not re.match(r'^[^\s@]+@[^\s@]+\.[^\s@]+$', rec['email']):
                    raise ValueError(f"Invalid email format: {rec['email']}")
                mapped = cs_map.get((rec.get('class_code', '').upper(), rec.get('section_name', '').upper()))
                if not mapped:
                    raise ValueError(f"Unknown class/section combination: {rec.get('class_code')} / {rec.get('section_name')}")

                payload = {
                    'fullName': rec['full_name'],
                    'email': rec['email'].lower(),
                    'password': rec.get('password') or 'Demo@123',
                    'phone': rec.get('phone') or None,
                    'admissionNo': rec['admission_no'],
                    'rollNo': rec['roll_no'],
                    'classId': mapped[0],
                    'sectionId': mapped[1],
                    'dateOfBirth': rec.get('date_of_birth') or None,
                    'gender': rec.get('gender') if rec.get('gender') in ('Male', 'Female', 'Other') else 'Male',
                    'address': rec.get('address') or None,
                    'admissionDate': rec.get('admission_date') or today_str,
                }
                if rec.get('guardian_email'):
                    payload['guardian'] = {
                        'fullName': rec.get('guardian_name') or 'Parent/Guardian',
                        'email': rec['guardian_email'].lower(),
                        'relationship': rec.get('relationship') if rec.get('relationship') in ('Father', 'Mother', 'Guardian') else 'Guardian',
                    }
                _admit_student_internal(payload, request.user.id, get_client_ip(request))
                created_count += 1
            except Exception as err:
                errors.append({
                    'row': idx,
                    'admissionNo': rec.get('admission_no', ''),
                    'email': rec.get('email', ''),
                    'error': getattr(err, 'message', str(err)),
                })

        log_audit(
            request.user.id,
            'STUDENTS_BULK_IMPORTED',
            'students',
            None,
            {'totalRows': total_rows, 'createdCount': created_count, 'failedCount': len(errors)},
            get_client_ip(request),
        )
        return api_response('Bulk student import processed', {
            'totalRows': total_rows,
            'createdCount': created_count,
            'failedCount': len(errors),
            'errors': errors,
        })


# --- Teachers ---
class TeachersView(APIView):
    permission_classes = [require_roles('admin', 'teacher')]

    def get(self, request):
        page, limit, offset, search, sort_col, sort_order = parse_pagination(request.query_params, ALLOWED_TEACHER_SORT, 'id')
        where, params = ['t.is_active = 1', 'u.is_active = 1'], []
        if request.user.role == 'teacher':
            where.append('t.user_id = %s')
            params.append(request.user.id)
        if search:
            where.append('(u.full_name LIKE %s OR u.email LIKE %s OR t.employee_code LIKE %s OR t.department LIKE %s)')
            like = f'%{search}%'
            params.extend([like, like, like, like])
        wc = f"WHERE {' AND '.join(where)}"
        total = query(f'SELECT COUNT(*) AS total FROM teachers t JOIN users u ON u.id = t.user_id {wc}', params)[0]['total']
        rows = query(
            f'''SELECT t.id, t.user_id, u.full_name, u.email, u.phone, t.employee_code, t.department, t.qualification, t.joining_date,
                       (SELECT COUNT(*) FROM teacher_assignments ta WHERE ta.teacher_id = t.id AND ta.is_active = 1) AS assignment_count,
                       (SELECT COUNT(*) FROM timetable tt WHERE tt.teacher_id = t.id AND tt.is_active = 1) AS weekly_periods
                FROM teachers t JOIN users u ON u.id = t.user_id {wc} ORDER BY {sort_col} {sort_order} LIMIT {limit} OFFSET {offset}''',
            params,
        )
        return api_response('Teachers fetched successfully', {'items': rows, 'pagination': build_pagination_meta(total, page, limit)})

    def post(self, request):
        _require_admin(request.user)
        d = request.data
        email = str(d['email']).strip().lower()
        with with_transaction():
            pw_hash = bcrypt.hashpw(str(d.get('password') or 'Demo@123').encode('utf-8'), bcrypt.gensalt(10)).decode('utf-8')
            uid, _ = execute(
                'INSERT INTO users (full_name, email, password_hash, role, phone, is_active) VALUES (%s, %s, %s, %s, %s, 1)',
                [d['fullName'], email, pw_hash, 'teacher', d.get('phone') or None],
            )
            tid, _ = execute(
                'INSERT INTO teachers (user_id, employee_code, department, qualification, joining_date, is_active) VALUES (%s, %s, %s, %s, %s, 1)',
                [uid, d['employeeCode'], d['department'], d['qualification'], d['joiningDate']],
            )
        log_audit(request.user.id, 'TEACHER_CREATED', 'teachers', tid, {'employeeCode': d['employeeCode'], 'email': email}, get_client_ip(request))
        created = query(
            'SELECT t.id, t.user_id, u.full_name, u.email, u.phone, t.employee_code, t.department, t.qualification, t.joining_date FROM teachers t JOIN users u ON u.id = t.user_id WHERE t.id = %s LIMIT 1',
            [tid],
        )[0]
        return api_response('Teacher created successfully', created, 201)


class TeacherDetailView(APIView):
    permission_classes = [require_roles('admin')]

    def put(self, request, teacher_id):
        d = request.data
        with with_transaction():
            existing = query('SELECT id, user_id FROM teachers WHERE id = %s AND is_active = 1 LIMIT 1', [teacher_id])
            if not existing:
                raise ApiError(404, 'Teacher not found')
            execute('UPDATE users SET full_name = %s, phone = %s WHERE id = %s', [d['fullName'], d.get('phone') or None, existing[0]['user_id']])
            execute('UPDATE teachers SET department = %s, qualification = %s WHERE id = %s', [d['department'], d['qualification'], teacher_id])
        log_audit(request.user.id, 'TEACHER_UPDATED', 'teachers', teacher_id, None, get_client_ip(request))
        row = query(
            'SELECT t.id, t.user_id, u.full_name, u.email, u.phone, t.employee_code, t.department, t.qualification, t.joining_date FROM teachers t JOIN users u ON u.id = t.user_id WHERE t.id = %s LIMIT 1',
            [teacher_id],
        )[0]
        return api_response('Teacher updated successfully', row)

    def delete(self, request, teacher_id):
        with with_transaction():
            delete_teacher_from_db(teacher_id, request.user.id)
        log_audit(request.user.id, 'TEACHER_DELETED', 'teachers', teacher_id, None, get_client_ip(request))
        return api_response('Teacher deleted permanently from database')


class TeacherWorkloadView(APIView):
    permission_classes = [require_roles('admin', 'teacher')]

    def get(self, request, teacher_id):
        if request.user.role == 'teacher':
            own = get_teacher_by_user(request.user.id)
            if int(own['id']) != int(teacher_id):
                raise ApiError(403, 'Teachers can only view their own workload')
        t_rows = query(
            'SELECT t.id, u.full_name, u.email, t.employee_code, t.department, t.qualification FROM teachers t JOIN users u ON u.id = t.user_id WHERE t.id = %s AND t.is_active = 1 LIMIT 1',
            [teacher_id],
        )
        if not t_rows:
            raise ApiError(404, 'Teacher not found')
        assignments = query(
            '''SELECT ta.id, ta.class_id, c.name AS class_name, ta.section_id, sec.name AS section_name,
                      ta.subject_id, sub.code AS subject_code, sub.name AS subject_name
               FROM teacher_assignments ta
               JOIN classes c ON c.id = ta.class_id
               JOIN sections sec ON sec.id = ta.section_id
               JOIN subjects sub ON sub.id = ta.subject_id
               WHERE ta.teacher_id = %s AND ta.is_active = 1
               ORDER BY c.id, sec.name, sub.code''',
            [teacher_id],
        )
        tt_cnt = query('SELECT COUNT(*) AS weekly_periods FROM timetable WHERE teacher_id = %s AND is_active = 1', [teacher_id])[0]['weekly_periods']
        return api_response('Teacher workload fetched', {
            'teacher': t_rows[0],
            'totalAssignedSubjects': len(assignments),
            'weeklyPeriods': int(tt_cnt or 0),
            'assignments': assignments,
        })


class TeacherAssignmentsView(APIView):
    permission_classes = [require_roles('admin', 'teacher')]

    def get(self, request):
        where, params = ['ta.is_active = 1'], []
        if request.user.role == 'teacher':
            own = get_teacher_by_user(request.user.id)
            where.append('ta.teacher_id = %s')
            params.append(own['id'])
        elif request.query_params.get('teacherId'):
            where.append('ta.teacher_id = %s')
            params.append(int(request.query_params['teacherId']))
        if request.query_params.get('classId'):
            where.append('ta.class_id = %s')
            params.append(int(request.query_params['classId']))
        if request.query_params.get('sectionId'):
            where.append('ta.section_id = %s')
            params.append(int(request.query_params['sectionId']))

        rows = query(
            f'''SELECT ta.id, ta.teacher_id, u.full_name AS teacher_name, t.employee_code,
                       ta.class_id, c.name AS class_name, ta.section_id, sec.name AS section_name,
                       ta.subject_id, sub.code AS subject_code, sub.name AS subject_name,
                       (SELECT COUNT(*) FROM students st WHERE st.section_id = ta.section_id AND st.is_active = 1) AS student_count
                FROM teacher_assignments ta
                JOIN teachers t ON t.id = ta.teacher_id AND t.is_active = 1
                JOIN users u ON u.id = t.user_id
                JOIN classes c ON c.id = ta.class_id
                JOIN sections sec ON sec.id = ta.section_id
                JOIN subjects sub ON sub.id = ta.subject_id
                WHERE {' AND '.join(where)}
                ORDER BY c.id, sec.name, sub.code''',
            params,
        )
        return api_response('Teacher assignments fetched', rows)

    def post(self, request):
        _require_admin(request.user)
        d = request.data
        if not query('SELECT id FROM sections WHERE id = %s AND class_id = %s AND is_active = 1 LIMIT 1', [d['sectionId'], d['classId']]):
            raise ApiError(400, 'Section does not belong to the specified class')
        if not query('SELECT id FROM teachers WHERE id = %s AND is_active = 1 LIMIT 1', [d['teacherId']]):
            raise ApiError(404, 'Teacher not found')
        execute(
            '''INSERT INTO teacher_assignments (teacher_id, class_id, section_id, subject_id, is_active)
               VALUES (%s, %s, %s, %s, 1)
               ON DUPLICATE KEY UPDATE teacher_id = VALUES(teacher_id), is_active = 1''',
            [d['teacherId'], d['classId'], d['sectionId'], d['subjectId']],
        )
        log_audit(request.user.id, 'TEACHER_ASSIGNED', 'teacher_assignments', None, d, get_client_ip(request))
        return api_response('Teacher assigned successfully', d, 201)


class TeacherAssignmentDetailView(APIView):
    permission_classes = [require_roles('admin')]

    def delete(self, request, assignment_id):
        if not query('SELECT id FROM teacher_assignments WHERE id = %s AND is_active = 1 LIMIT 1', [assignment_id]):
            raise ApiError(404, 'Teacher assignment not found')
        execute('UPDATE teacher_assignments SET is_active = 0 WHERE id = %s', [assignment_id])
        log_audit(request.user.id, 'TEACHER_ASSIGNMENT_REMOVED', 'teacher_assignments', assignment_id, None, get_client_ip(request))
        return api_response('Teacher assignment removed')
