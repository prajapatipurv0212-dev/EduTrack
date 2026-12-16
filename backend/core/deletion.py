from core.db import execute, query
from core.exceptions import ApiError


def _reassign_user_references(user_id, actor_user_id):
    """Reassign RESTRICT foreign keys on users(id) before deleting a user row."""
    if int(user_id) == int(actor_user_id):
        raise ApiError(400, 'You cannot delete your own admin account')
    execute('UPDATE attendance SET marked_by = %s WHERE marked_by = %s', [actor_user_id, user_id])
    execute('UPDATE marks SET entered_by = %s WHERE entered_by = %s', [actor_user_id, user_id])
    execute('UPDATE announcements SET created_by = %s WHERE created_by = %s', [actor_user_id, user_id])


def _delete_user_row(user_id, actor_user_id):
    _reassign_user_references(user_id, actor_user_id)
    execute('DELETE FROM users WHERE id = %s', [user_id])


def delete_student_from_db(student_id, actor_user_id):
    """Permanently delete a student, dependent academic records, and linked user account."""
    rows = query('SELECT id, user_id FROM students WHERE id = %s LIMIT 1', [student_id])
    if not rows:
        raise ApiError(404, 'Student not found')
    user_id = rows[0]['user_id']
    execute('DELETE FROM attendance WHERE student_id = %s', [student_id])
    execute('DELETE FROM marks WHERE student_id = %s', [student_id])
    execute('DELETE FROM assignment_submissions WHERE student_id = %s', [student_id])
    execute('DELETE FROM student_guardian WHERE student_id = %s', [student_id])
    execute('DELETE FROM students WHERE id = %s', [student_id])
    _delete_user_row(user_id, actor_user_id)
    return user_id


def delete_teacher_from_db(teacher_id, actor_user_id):
    """Permanently delete a teacher, allocations, timetable, assignments, and user account."""
    rows = query('SELECT id, user_id FROM teachers WHERE id = %s LIMIT 1', [teacher_id])
    if not rows:
        raise ApiError(404, 'Teacher not found')
    user_id = rows[0]['user_id']
    execute('DELETE FROM teacher_assignments WHERE teacher_id = %s', [teacher_id])
    execute('DELETE FROM timetable WHERE teacher_id = %s', [teacher_id])
    execute('DELETE FROM assignments WHERE teacher_id = %s', [teacher_id])
    execute('DELETE FROM teachers WHERE id = %s', [teacher_id])
    _delete_user_row(user_id, actor_user_id)
    return user_id


def delete_guardian_from_db(guardian_id, actor_user_id):
    """Permanently delete a parent/guardian profile, student links, and user account."""
    rows = query('SELECT id, user_id FROM guardians WHERE id = %s LIMIT 1', [guardian_id])
    if not rows:
        raise ApiError(404, 'Guardian not found')
    user_id = rows[0]['user_id']
    execute('DELETE FROM student_guardian WHERE guardian_id = %s', [guardian_id])
    execute('DELETE FROM guardians WHERE id = %s', [guardian_id])
    _delete_user_row(user_id, actor_user_id)
    return user_id


def delete_user_from_db(user_id, actor_user_id):
    """Permanently delete any user (admin, teacher, student, or parent) and linked profile."""
    if int(user_id) == int(actor_user_id):
        raise ApiError(400, 'You cannot delete your own admin account')
    users = query('SELECT id, email, role FROM users WHERE id = %s LIMIT 1', [user_id])
    if not users:
        raise ApiError(404, 'User not found')

    student_rows = query('SELECT id FROM students WHERE user_id = %s LIMIT 1', [user_id])
    if student_rows:
        delete_student_from_db(student_rows[0]['id'], actor_user_id)
        return users[0]

    teacher_rows = query('SELECT id FROM teachers WHERE user_id = %s LIMIT 1', [user_id])
    if teacher_rows:
        delete_teacher_from_db(teacher_rows[0]['id'], actor_user_id)
        return users[0]

    guardian_rows = query('SELECT id FROM guardians WHERE user_id = %s LIMIT 1', [user_id])
    if guardian_rows:
        delete_guardian_from_db(guardian_rows[0]['id'], actor_user_id)
        return users[0]

    _delete_user_row(user_id, actor_user_id)
    return users[0]
