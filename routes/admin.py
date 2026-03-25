from flask import Blueprint, render_template, redirect, url_for, flash, request, current_app, jsonify, send_from_directory
from flask_login import login_required, current_user
from functools import wraps
import mysql.connector
import json
import os
import uuid
from werkzeug.utils import secure_filename

ALLOWED_EXTENSIONS = {'pdf', 'doc', 'docx', 'ppt', 'pptx', 'txt', 'png', 'jpg', 'jpeg', 'gif', 'mp4', 'zip'}

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

admin_bp = Blueprint('admin', __name__, url_prefix='/admin')


def get_db():
    conn = mysql.connector.connect(
        host=current_app.config['MYSQL_HOST'],
        user=current_app.config['MYSQL_USER'],
        password=current_app.config['MYSQL_PASSWORD'],
        database=current_app.config['MYSQL_DB']
    )
    return conn


def admin_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if not current_user.is_authenticated or not current_user.is_admin():
            flash('Admin access required.', 'danger')
            return redirect(url_for('auth.login'))
        return f(*args, **kwargs)
    return decorated


def log_activity(user_id, action, details='', ip=''):
    try:
        conn = get_db()
        cursor = conn.cursor()
        cursor.execute(
            "INSERT INTO activity_logs (user_id, action, details, ip_address) VALUES (%s, %s, %s, %s)",
            (user_id, action, details, ip)
        )
        conn.commit()
        cursor.close()
        conn.close()
    except Exception:
        pass


@admin_bp.route('/dashboard')
@login_required
@admin_required
def dashboard():
    conn = get_db()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("SELECT COUNT(*) as cnt FROM users WHERE role='employee'")
    total_users = cursor.fetchone()['cnt']

    cursor.execute("SELECT COUNT(*) as cnt FROM courses WHERE is_active=1")
    active_courses = cursor.fetchone()['cnt']

    cursor.execute("SELECT AVG(score/total_questions*100) as avg_score FROM quiz_attempts")
    avg_score_row = cursor.fetchone()
    avg_score = round(float(avg_score_row['avg_score']), 1) if avg_score_row['avg_score'] else 0

    cursor.execute("SELECT COUNT(*) as total, SUM(CASE WHEN user_prediction=is_phishing_actual THEN 1 ELSE 0 END) as correct FROM phishing_tests")
    phishing_row = cursor.fetchone()
    phishing_accuracy = 0
    if phishing_row['total'] and phishing_row['total'] > 0:
        phishing_accuracy = round((float(phishing_row['correct']) / float(phishing_row['total'])) * 100, 1)

    # Pending phishing reports
    pending_reports = 0
    try:
        cursor.execute("SELECT COUNT(*) as cnt FROM phishing_reports WHERE status='pending'")
        pending_reports = cursor.fetchone()['cnt']
    except Exception:
        pass

    # Engagement: users with at least 1 enrollment / total users
    engagement_pct = 0
    try:
        cursor.execute("SELECT COUNT(DISTINCT user_id) as engaged FROM enrollments")
        engaged = cursor.fetchone()['engaged']
        if total_users > 0:
            engagement_pct = round(float(engaged) / float(total_users) * 100, 1)
    except Exception:
        pass

    # Completion rate
    completion_rate = 0
    try:
        cursor.execute("SELECT COUNT(*) as total, SUM(CASE WHEN status='completed' THEN 1 ELSE 0 END) as done FROM enrollments")
        enr = cursor.fetchone()
        if enr['total'] and enr['total'] > 0:
            completion_rate = round(float(enr['done']) / float(enr['total']) * 100, 1)
    except Exception:
        pass

    # Quiz pass rate
    quiz_pass_rate = 0
    try:
        cursor.execute("SELECT COUNT(*) as total, SUM(CASE WHEN score/total_questions >= 0.6 THEN 1 ELSE 0 END) as passed FROM quiz_attempts")
        qr = cursor.fetchone()
        if qr['total'] and qr['total'] > 0:
            quiz_pass_rate = round(float(qr['passed']) / float(qr['total']) * 100, 1)
    except Exception:
        pass

    # Recent phishing reports
    recent_reports = []
    try:
        cursor.execute("""
            SELECT pr.*, u.first_name, u.last_name, u.email
            FROM phishing_reports pr
            LEFT JOIN users u ON pr.user_id = u.id
            ORDER BY pr.created_at DESC LIMIT 3
        """)
        recent_reports = cursor.fetchall()
    except Exception:
        pass

    cursor.execute("""
        SELECT al.*, u.first_name, u.last_name, u.email
        FROM activity_logs al
        LEFT JOIN users u ON al.user_id = u.id
        ORDER BY al.created_at DESC LIMIT 15
    """)
    recent_activity = cursor.fetchall()

    cursor.execute("""
        SELECT u.first_name, u.last_name, u.email, u.department,
               COUNT(DISTINCT qa.id) as quiz_attempts,
               COUNT(DISTINCT pt.id) as phishing_tests,
               AVG(qa.score/qa.total_questions*100) as avg_quiz_score
        FROM users u
        LEFT JOIN quiz_attempts qa ON u.id = qa.user_id
        LEFT JOIN phishing_tests pt ON u.id = pt.user_id
        WHERE u.role = 'employee'
        GROUP BY u.id
        ORDER BY avg_quiz_score DESC LIMIT 5
    """)
    top_users = cursor.fetchall()

    cursor.execute("""
        SELECT c.title, COUNT(e.id) as enrolled
        FROM courses c
        LEFT JOIN enrollments e ON c.id = e.course_id
        WHERE c.is_active=1
        GROUP BY c.id
        ORDER BY enrolled DESC LIMIT 5
    """)
    popular_courses = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template('admin/dashboard.html',
                           total_users=total_users,
                           active_courses=active_courses,
                           avg_score=avg_score,
                           phishing_accuracy=phishing_accuracy,
                           pending_reports=pending_reports,
                           engagement_pct=engagement_pct,
                           completion_rate=completion_rate,
                           quiz_pass_rate=quiz_pass_rate,
                           recent_reports=recent_reports,
                           recent_activity=recent_activity,
                           top_users=top_users,
                           popular_courses=popular_courses)


# ─── USERS ───────────────────────────────────────────────────────────────────

@admin_bp.route('/users')
@login_required
@admin_required
def users():
    conn = get_db()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("""
        SELECT u.*,
               COUNT(DISTINCT e.id) as enrolled_courses,
               COUNT(DISTINCT qa.id) as quiz_attempts,
               AVG(qa.score/qa.total_questions*100) as avg_score
        FROM users u
        LEFT JOIN enrollments e ON u.id = e.user_id
        LEFT JOIN quiz_attempts qa ON u.id = qa.user_id
        GROUP BY u.id
        ORDER BY u.created_at DESC
    """)
    users_list = cursor.fetchall()
    cursor.close()
    conn.close()
    return render_template('admin/users.html', users=users_list)


@admin_bp.route('/users/create', methods=['POST'])
@login_required
@admin_required
def create_user():
    first_name = request.form.get('first_name', '').strip()
    last_name = request.form.get('last_name', '').strip()
    email = request.form.get('email', '').strip().lower()
    password = request.form.get('password', '')
    department = request.form.get('department', '').strip()
    employee_id = request.form.get('employee_id', '').strip()
    role = request.form.get('role', 'employee')

    if not first_name or not last_name or not email or not password:
        flash('First name, last name, email and password are required.', 'danger')
        return redirect(url_for('admin.users'))

    if role not in ('admin', 'employee'):
        role = 'employee'

    try:
        bcrypt = current_app.bcrypt
        password_hash = bcrypt.generate_password_hash(password).decode('utf-8')

        conn = get_db()
        cursor = conn.cursor()
        cursor.execute(
            """INSERT INTO users (email, password_hash, first_name, last_name,
               department, employee_id, role, is_active)
               VALUES (%s, %s, %s, %s, %s, %s, %s, 1)""",
            (email, password_hash, first_name, last_name, department or None, employee_id or None, role)
        )
        conn.commit()
        cursor.close()
        conn.close()
        log_activity(current_user.id, 'create_user', f"Created user {email}", request.remote_addr)
        flash(f'User {first_name} {last_name} created successfully.', 'success')
    except Exception as e:
        if '1062' in str(e) or 'Duplicate' in str(e):
            flash('A user with that email already exists.', 'danger')
        else:
            flash(f'Error creating user: {str(e)}', 'danger')

    return redirect(url_for('admin.users'))


@admin_bp.route('/users/<int:user_id>/toggle', methods=['POST'])
@login_required
@admin_required
def toggle_user(user_id):
    conn = get_db()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT is_active, email FROM users WHERE id=%s", (user_id,))
    user = cursor.fetchone()
    if user:
        new_status = 0 if user['is_active'] else 1
        cursor.execute("UPDATE users SET is_active=%s WHERE id=%s", (new_status, user_id))
        conn.commit()
        status_text = 'activated' if new_status else 'deactivated'
        log_activity(current_user.id, 'toggle_user', f"User {user['email']} {status_text}", request.remote_addr)
        flash(f"User {status_text} successfully.", 'success')
    cursor.close()
    conn.close()
    return redirect(url_for('admin.users'))


@admin_bp.route('/users/<int:user_id>/role', methods=['POST'])
@login_required
@admin_required
def change_role(user_id):
    new_role = request.form.get('role')
    if new_role not in ('admin', 'employee'):
        flash('Invalid role.', 'danger')
        return redirect(url_for('admin.users'))
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("UPDATE users SET role=%s WHERE id=%s", (new_role, user_id))
    conn.commit()
    cursor.close()
    conn.close()
    log_activity(current_user.id, 'change_role', f"User {user_id} role changed to {new_role}", request.remote_addr)
    flash('User role updated.', 'success')
    return redirect(url_for('admin.users'))


# ─── COURSES ─────────────────────────────────────────────────────────────────

@admin_bp.route('/courses')
@login_required
@admin_required
def courses():
    conn = get_db()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("""
        SELECT c.*, u.first_name, u.last_name,
               COUNT(DISTINCT e.id) as enrolled_count,
               COUNT(DISTINCT q.id) as has_quiz
        FROM courses c
        LEFT JOIN users u ON c.created_by = u.id
        LEFT JOIN enrollments e ON c.id = e.course_id
        LEFT JOIN quizzes q ON c.id = q.course_id
        GROUP BY c.id
        ORDER BY c.created_at DESC
    """)
    courses_list = cursor.fetchall()
    cursor.close()
    conn.close()
    return render_template('admin/courses.html', courses=courses_list)


@admin_bp.route('/courses/create', methods=['GET', 'POST'])
@login_required
@admin_required
def create_course():
    if request.method == 'POST':
        title = request.form.get('title', '').strip()
        description = request.form.get('description', '').strip()
        category = request.form.get('category', '')
        content = request.form.get('content', '').strip()
        deadline_days = request.form.get('deadline_days', 7)

        if not title or not category:
            flash('Title and category are required.', 'danger')
            return render_template('admin/course_form.html', course=None)

        attachment_filename = None
        attachment_original_name = None
        file = request.files.get('attachment')
        if file and file.filename and allowed_file(file.filename):
            original_name = secure_filename(file.filename)
            ext = original_name.rsplit('.', 1)[1].lower()
            attachment_filename = f"{uuid.uuid4().hex}.{ext}"
            upload_dir = os.path.join(current_app.root_path, 'static', 'uploads', 'courses')
            os.makedirs(upload_dir, exist_ok=True)
            file.save(os.path.join(upload_dir, attachment_filename))
            attachment_original_name = original_name

        conn = get_db()
        cursor = conn.cursor()
        cursor.execute(
            """INSERT INTO courses (title, description, category, content, created_by, deadline_days,
               attachment_filename, attachment_original_name, is_active)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 1)""",
            (title, description, category, content, current_user.id, int(deadline_days),
             attachment_filename, attachment_original_name)
        )
        conn.commit()
        course_id = cursor.lastrowid
        cursor.close()
        conn.close()

        log_activity(current_user.id, 'create_course', f"Course '{title}' created", request.remote_addr)
        flash('Course created successfully! Now add a quiz.', 'success')
        return redirect(url_for('admin.create_quiz', course_id=course_id))

    return render_template('admin/course_form.html', course=None)


@admin_bp.route('/courses/<int:course_id>/edit', methods=['GET', 'POST'])
@login_required
@admin_required
def edit_course(course_id):
    conn = get_db()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT * FROM courses WHERE id=%s", (course_id,))
    course = cursor.fetchone()

    if not course:
        flash('Course not found.', 'danger')
        cursor.close()
        conn.close()
        return redirect(url_for('admin.courses'))

    if request.method == 'POST':
        title = request.form.get('title', '').strip()
        description = request.form.get('description', '').strip()
        category = request.form.get('category', '')
        content = request.form.get('content', '').strip()
        deadline_days = request.form.get('deadline_days', 7)
        is_active = 1 if request.form.get('is_active') else 0

        attachment_filename = course.get('attachment_filename')
        attachment_original_name = course.get('attachment_original_name')

        # Handle new file upload
        file = request.files.get('attachment')
        if file and file.filename and allowed_file(file.filename):
            # Remove old file if exists
            if attachment_filename:
                old_path = os.path.join(current_app.root_path, 'static', 'uploads', 'courses', attachment_filename)
                if os.path.exists(old_path):
                    os.remove(old_path)
            original_name = secure_filename(file.filename)
            ext = original_name.rsplit('.', 1)[1].lower()
            attachment_filename = f"{uuid.uuid4().hex}.{ext}"
            upload_dir = os.path.join(current_app.root_path, 'static', 'uploads', 'courses')
            os.makedirs(upload_dir, exist_ok=True)
            file.save(os.path.join(upload_dir, attachment_filename))
            attachment_original_name = original_name

        # Handle remove attachment
        if request.form.get('remove_attachment') and attachment_filename:
            old_path = os.path.join(current_app.root_path, 'static', 'uploads', 'courses', attachment_filename)
            if os.path.exists(old_path):
                os.remove(old_path)
            attachment_filename = None
            attachment_original_name = None

        cursor.execute(
            """UPDATE courses SET title=%s, description=%s, category=%s, content=%s,
               deadline_days=%s, is_active=%s, attachment_filename=%s, attachment_original_name=%s
               WHERE id=%s""",
            (title, description, category, content, int(deadline_days), is_active,
             attachment_filename, attachment_original_name, course_id)
        )
        conn.commit()
        cursor.close()
        conn.close()
        log_activity(current_user.id, 'edit_course', f"Course {course_id} updated", request.remote_addr)
        flash('Course updated successfully.', 'success')
        return redirect(url_for('admin.courses'))

    cursor.close()
    conn.close()
    return render_template('admin/course_form.html', course=course)


@admin_bp.route('/courses/<int:course_id>/delete', methods=['POST'])
@login_required
@admin_required
def delete_course(course_id):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM courses WHERE id=%s", (course_id,))
    conn.commit()
    cursor.close()
    conn.close()
    log_activity(current_user.id, 'delete_course', f"Course {course_id} deleted", request.remote_addr)
    flash('Course deleted.', 'success')
    return redirect(url_for('admin.courses'))


@admin_bp.route('/courses/<int:course_id>/quiz/create', methods=['GET', 'POST'])
@login_required
@admin_required
def create_quiz(course_id):
    conn = get_db()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT * FROM courses WHERE id=%s", (course_id,))
    course = cursor.fetchone()

    if not course:
        flash('Course not found.', 'danger')
        cursor.close()
        conn.close()
        return redirect(url_for('admin.courses'))

    # Check if quiz already exists
    cursor.execute("SELECT * FROM quizzes WHERE course_id=%s", (course_id,))
    existing_quiz = cursor.fetchone()

    if request.method == 'POST':
        quiz_title = request.form.get('quiz_title', '').strip() or f"{course['title']} Quiz"

        if existing_quiz:
            quiz_id = existing_quiz['id']
            cursor.execute("UPDATE quizzes SET title=%s WHERE id=%s", (quiz_title, quiz_id))
            cursor.execute("DELETE FROM quiz_questions WHERE quiz_id=%s", (quiz_id,))
        else:
            cursor.execute("INSERT INTO quizzes (course_id, title) VALUES (%s, %s)", (course_id, quiz_title))
            conn.commit()
            quiz_id = cursor.lastrowid

        for i in range(1, 6):
            q_text = request.form.get(f'q{i}_text', '').strip()
            opt_a = request.form.get(f'q{i}_a', '').strip()
            opt_b = request.form.get(f'q{i}_b', '').strip()
            opt_c = request.form.get(f'q{i}_c', '').strip()
            opt_d = request.form.get(f'q{i}_d', '').strip()
            correct = request.form.get(f'q{i}_correct', '').lower()
            explanation = request.form.get(f'q{i}_explanation', '').strip()

            if q_text and opt_a and opt_b and opt_c and opt_d and correct in ('a', 'b', 'c', 'd'):
                cursor.execute(
                    """INSERT INTO quiz_questions (quiz_id, question_text, option_a, option_b,
                       option_c, option_d, correct_answer, explanation)
                       VALUES (%s, %s, %s, %s, %s, %s, %s, %s)""",
                    (quiz_id, q_text, opt_a, opt_b, opt_c, opt_d, correct, explanation)
                )

        conn.commit()
        cursor.close()
        conn.close()
        log_activity(current_user.id, 'create_quiz', f"Quiz for course {course_id} saved", request.remote_addr)
        flash('Quiz saved successfully!', 'success')
        return redirect(url_for('admin.courses'))

    existing_questions = []
    if existing_quiz:
        cursor.execute("SELECT * FROM quiz_questions WHERE quiz_id=%s ORDER BY id", (existing_quiz['id'],))
        existing_questions = cursor.fetchall()

    cursor.close()
    conn.close()
    return render_template('admin/quiz_form.html',
                           course=course,
                           existing_quiz=existing_quiz,
                           existing_questions=existing_questions)


@admin_bp.route('/courses/<int:course_id>/download-attachment')
@login_required
def download_attachment(course_id):
    conn = get_db()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT attachment_filename, attachment_original_name FROM courses WHERE id=%s", (course_id,))
    course = cursor.fetchone()
    cursor.close()
    conn.close()
    if not course or not course['attachment_filename']:
        flash('No attachment found.', 'warning')
        return redirect(request.referrer or url_for('employee.courses'))
    upload_dir = os.path.join(current_app.root_path, 'static', 'uploads', 'courses')
    return send_from_directory(upload_dir, course['attachment_filename'],
                               as_attachment=True,
                               download_name=course['attachment_original_name'])


@admin_bp.route('/courses/<int:course_id>/students')
@login_required
@admin_required
def course_students(course_id):
    conn = get_db()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT * FROM courses WHERE id=%s", (course_id,))
    course = cursor.fetchone()
    cursor.execute("""
        SELECT u.first_name, u.last_name, u.email, u.department,
               e.enrolled_at, e.deadline_at, e.completed_at, e.status,
               MAX(qa.score) as best_score, MAX(qa.total_questions) as total_q,
               COUNT(qa.id) as attempts
        FROM enrollments e
        JOIN users u ON e.user_id = u.id
        LEFT JOIN quizzes qz ON qz.course_id = e.course_id
        LEFT JOIN quiz_attempts qa ON qa.user_id = u.id AND qa.quiz_id = qz.id
        WHERE e.course_id = %s
        GROUP BY u.id, e.id
    """, (course_id,))
    students = cursor.fetchall()
    cursor.close()
    conn.close()
    return render_template('admin/course_students.html', course=course, students=students)


# ─── REPORTS ─────────────────────────────────────────────────────────────────

@admin_bp.route('/reports')
@login_required
@admin_required
def reports():
    conn = get_db()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("""
        SELECT u.id, u.first_name, u.last_name, u.email, u.department,
               COUNT(DISTINCT e.id) as courses_enrolled,
               COUNT(DISTINCT CASE WHEN e.status='completed' THEN e.id END) as courses_completed,
               AVG(qa.score/qa.total_questions*100) as avg_quiz_score,
               COUNT(DISTINCT qa.id) as total_quiz_attempts,
               COUNT(DISTINCT pt.id) as phishing_tests_taken,
               SUM(CASE WHEN pt.user_prediction=pt.is_phishing_actual THEN 1 ELSE 0 END) as phishing_correct
        FROM users u
        LEFT JOIN enrollments e ON u.id = e.user_id
        LEFT JOIN quiz_attempts qa ON u.id = qa.user_id
        LEFT JOIN phishing_tests pt ON u.id = pt.user_id
        WHERE u.role = 'employee'
        GROUP BY u.id
        ORDER BY avg_quiz_score DESC
    """)
    user_reports = cursor.fetchall()

    # Compute security score per user
    for ur in user_reports:
        quiz_score = float(ur['avg_quiz_score'] or 0)
        phishing_total = ur['phishing_tests_taken'] or 0
        phishing_correct = float(ur['phishing_correct'] or 0)
        phishing_pct = float(phishing_correct) / float(phishing_total) * 100 if phishing_total > 0 else 0.0
        courses_pct = 0.0
        if ur['courses_enrolled'] and ur['courses_enrolled'] > 0:
            courses_pct = float(ur['courses_completed']) / float(ur['courses_enrolled']) * 100
        ur['security_score'] = round((quiz_score * 0.4) + (phishing_pct * 0.4) + (courses_pct * 0.2), 1)
        ur['phishing_accuracy'] = round(phishing_pct, 1)
        ur['avg_quiz_score'] = round(quiz_score, 1)

    cursor.execute("""
        SELECT c.title, c.category,
               COUNT(DISTINCT e.id) as enrolled,
               COUNT(DISTINCT CASE WHEN e.status='completed' THEN e.id END) as completed,
               AVG(qa.score/qa.total_questions*100) as avg_quiz_score
        FROM courses c
        LEFT JOIN enrollments e ON c.id = e.course_id
        LEFT JOIN quizzes qz ON qz.course_id = c.id
        LEFT JOIN quiz_attempts qa ON qa.quiz_id = qz.id
        WHERE c.is_active=1
        GROUP BY c.id
    """)
    course_reports = cursor.fetchall()

    cursor.close()
    conn.close()
    return render_template('admin/reports.html',
                           user_reports=user_reports,
                           course_reports=course_reports)


# ─── PHISHING REPORTS ─────────────────────────────────────────────────────────

@admin_bp.route('/phishing-reports')
@login_required
@admin_required
def phishing_reports():
    conn = get_db()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute("""
            SELECT pr.*, u.first_name, u.last_name, u.email
            FROM phishing_reports pr
            LEFT JOIN users u ON pr.user_id = u.id
            ORDER BY pr.created_at DESC
        """)
        reports = cursor.fetchall()
    except Exception:
        reports = []
    cursor.close()
    conn.close()
    return render_template('admin/phishing_reports.html', reports=reports)


@admin_bp.route('/phishing-reports/<int:report_id>/update', methods=['POST'])
@login_required
@admin_required
def update_phishing_report(report_id):
    status = request.form.get('status', 'pending')
    admin_comment = request.form.get('admin_comment', '').strip()
    if status not in ('pending', 'investigating', 'resolved', 'dismissed'):
        status = 'pending'
    try:
        conn = get_db()
        cursor = conn.cursor()
        cursor.execute(
            """UPDATE phishing_reports SET status=%s, admin_comment=%s, admin_id=%s,
               updated_at=NOW() WHERE id=%s""",
            (status, admin_comment or None, current_user.id, report_id)
        )
        conn.commit()
        cursor.close()
        conn.close()
        log_activity(current_user.id, 'update_phishing_report',
                     f"Report {report_id} updated to {status}", request.remote_addr)
        flash('Report updated successfully.', 'success')
    except Exception as e:
        flash(f'Error updating report: {str(e)}', 'danger')
    return redirect(url_for('admin.phishing_reports'))
