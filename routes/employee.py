from flask import Blueprint, render_template, redirect, url_for, flash, request, current_app
from flask_login import login_required, current_user
from functools import wraps
from datetime import datetime, timedelta
import mysql.connector
import json

employee_bp = Blueprint('employee', __name__, url_prefix='/employee')


def get_db():
    conn = mysql.connector.connect(
        host=current_app.config['MYSQL_HOST'],
        user=current_app.config['MYSQL_USER'],
        password=current_app.config['MYSQL_PASSWORD'],
        database=current_app.config['MYSQL_DB']
    )
    return conn


def employee_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if not current_user.is_authenticated:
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


@employee_bp.route('/dashboard')
@login_required
@employee_required
def dashboard():
    conn = get_db()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("""
        SELECT e.*, c.title, c.category, c.deadline_days
        FROM enrollments e
        JOIN courses c ON e.course_id = c.id
        WHERE e.user_id = %s
        ORDER BY e.enrolled_at DESC
    """, (current_user.id,))
    enrollments = cursor.fetchall()

    cursor.execute("""
        SELECT qa.*, qz.title as quiz_title, c.title as course_title
        FROM quiz_attempts qa
        JOIN quizzes qz ON qa.quiz_id = qz.id
        JOIN courses c ON qz.course_id = c.id
        WHERE qa.user_id = %s
        ORDER BY qa.completed_at DESC LIMIT 5
    """, (current_user.id,))
    recent_quizzes = cursor.fetchall()

    cursor.execute("""
        SELECT COUNT(*) as total,
               SUM(CASE WHEN user_prediction=is_phishing_actual THEN 1 ELSE 0 END) as correct
        FROM phishing_tests
        WHERE user_id = %s
    """, (current_user.id,))
    phishing_stats = cursor.fetchone()

    phishing_accuracy = 0
    if phishing_stats['total'] and phishing_stats['total'] > 0:
        phishing_accuracy = round((float(phishing_stats['correct']) / float(phishing_stats['total'])) * 100, 1)

    # Calculate security score
    cursor.execute("""
        SELECT AVG(score/total_questions*100) as avg_score FROM quiz_attempts WHERE user_id=%s
    """, (current_user.id,))
    avg_quiz = float(cursor.fetchone()['avg_score'] or 0)

    completed = sum(1 for e in enrollments if e['status'] == 'completed')
    total_enrolled = len(enrollments)
    course_pct = float(completed) / float(total_enrolled) * 100 if total_enrolled > 0 else 0
    security_score = round((avg_quiz * 0.4) + (phishing_accuracy * 0.4) + (course_pct * 0.2), 1)

    upcoming_deadlines = [
        e for e in enrollments
        if e['deadline_at'] and e['status'] != 'completed'
        and e['deadline_at'] > datetime.now()
        and (e['deadline_at'] - datetime.now()).days <= 7
    ]

    cursor.close()
    conn.close()
    return render_template('employee/dashboard.html',
                           enrollments=enrollments,
                           recent_quizzes=recent_quizzes,
                           phishing_accuracy=phishing_accuracy,
                           phishing_total=phishing_stats['total'] or 0,
                           security_score=security_score,
                           upcoming_deadlines=upcoming_deadlines,
                           avg_quiz_score=round(avg_quiz, 1))


@employee_bp.route('/courses')
@login_required
@employee_required
def courses():
    conn = get_db()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("""
        SELECT c.*,
               e.id as enrollment_id,
               e.status as enrollment_status,
               e.deadline_at,
               e.enrolled_at
        FROM courses c
        LEFT JOIN enrollments e ON c.id = e.course_id AND e.user_id = %s
        WHERE c.is_active = 1
        ORDER BY c.created_at DESC
    """, (current_user.id,))
    courses_list = cursor.fetchall()
    cursor.close()
    conn.close()
    return render_template('employee/courses.html', courses=courses_list)


@employee_bp.route('/courses/<int:course_id>/enroll', methods=['POST'])
@login_required
@employee_required
def enroll_course(course_id):
    conn = get_db()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT * FROM courses WHERE id=%s AND is_active=1", (course_id,))
    course = cursor.fetchone()
    if not course:
        flash('Course not found.', 'danger')
        cursor.close()
        conn.close()
        return redirect(url_for('employee.courses'))

    cursor.execute("SELECT id FROM enrollments WHERE user_id=%s AND course_id=%s", (current_user.id, course_id))
    existing = cursor.fetchone()
    if existing:
        flash('Already enrolled in this course.', 'info')
        cursor.close()
        conn.close()
        return redirect(url_for('employee.courses'))

    deadline = datetime.now() + timedelta(days=course['deadline_days'])
    cursor.execute(
        "INSERT INTO enrollments (user_id, course_id, deadline_at, status) VALUES (%s, %s, %s, 'enrolled')",
        (current_user.id, course_id, deadline)
    )
    conn.commit()
    cursor.close()
    conn.close()
    log_activity(current_user.id, 'enroll_course', f"Enrolled in course {course_id}", request.remote_addr)
    flash(f'Enrolled in "{course["title"]}"! Deadline: {deadline.strftime("%Y-%m-%d")}', 'success')
    return redirect(url_for('employee.course_detail', course_id=course_id))


@employee_bp.route('/courses/<int:course_id>')
@login_required
@employee_required
def course_detail(course_id):
    conn = get_db()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT * FROM courses WHERE id=%s AND is_active=1", (course_id,))
    course = cursor.fetchone()
    if not course:
        flash('Course not found.', 'danger')
        cursor.close()
        conn.close()
        return redirect(url_for('employee.courses'))

    cursor.execute("SELECT * FROM enrollments WHERE user_id=%s AND course_id=%s", (current_user.id, course_id))
    enrollment = cursor.fetchone()

    cursor.execute("SELECT * FROM quizzes WHERE course_id=%s", (course_id,))
    quiz = cursor.fetchone()

    quiz_attempts = []
    attempts_count = 0
    if quiz:
        cursor.execute("""
            SELECT * FROM quiz_attempts
            WHERE user_id=%s AND quiz_id=%s
            ORDER BY completed_at DESC
        """, (current_user.id, quiz['id']))
        quiz_attempts = cursor.fetchall()
        attempts_count = len(quiz_attempts)

    if enrollment and enrollment['status'] == 'enrolled':
        cursor.execute("UPDATE enrollments SET status='in_progress' WHERE id=%s", (enrollment['id'],))
        conn.commit()
        enrollment['status'] = 'in_progress'

    cursor.close()
    conn.close()
    return render_template('employee/course_detail.html',
                           course=course,
                           enrollment=enrollment,
                           quiz=quiz,
                           quiz_attempts=quiz_attempts,
                           attempts_count=attempts_count)


@employee_bp.route('/quiz/<int:quiz_id>', methods=['GET', 'POST'])
@login_required
@employee_required
def take_quiz(quiz_id):
    conn = get_db()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("SELECT * FROM quizzes WHERE id=%s", (quiz_id,))
    quiz = cursor.fetchone()
    if not quiz:
        flash('Quiz not found.', 'danger')
        cursor.close()
        conn.close()
        return redirect(url_for('employee.dashboard'))

    cursor.execute("SELECT * FROM courses WHERE id=%s", (quiz['course_id'],))
    course = cursor.fetchone()

    cursor.execute("SELECT * FROM enrollments WHERE user_id=%s AND course_id=%s", (current_user.id, quiz['course_id']))
    enrollment = cursor.fetchone()
    if not enrollment:
        flash('You must enroll in this course first.', 'warning')
        cursor.close()
        conn.close()
        return redirect(url_for('employee.courses'))

    cursor.execute("SELECT COUNT(*) as cnt FROM quiz_attempts WHERE user_id=%s AND quiz_id=%s", (current_user.id, quiz_id))
    attempt_count = cursor.fetchone()['cnt']

    if attempt_count >= 3:
        flash('You have reached the maximum number of attempts (3) for this quiz.', 'warning')
        cursor.close()
        conn.close()
        return redirect(url_for('employee.course_detail', course_id=quiz['course_id']))

    cursor.execute("SELECT * FROM quiz_questions WHERE quiz_id=%s ORDER BY id", (quiz_id,))
    questions = cursor.fetchall()

    if request.method == 'POST':
        answers = {}
        score = 0
        results = []

        for q in questions:
            selected = request.form.get(f'q_{q["id"]}', '')
            correct = q['correct_answer']
            is_correct = selected.lower() == correct.lower()
            if is_correct:
                score += 1
            answers[str(q['id'])] = {
                'selected': selected,
                'correct': correct,
                'is_correct': is_correct,
                'question': q['question_text'],
                'option_a': q['option_a'],
                'option_b': q['option_b'],
                'option_c': q['option_c'],
                'option_d': q['option_d'],
                'explanation': q.get('explanation', '')
            }
            results.append({
                'question': q['question_text'],
                'selected': selected,
                'correct': correct,
                'is_correct': is_correct,
                'option_a': q['option_a'],
                'option_b': q['option_b'],
                'option_c': q['option_c'],
                'option_d': q['option_d'],
                'explanation': q.get('explanation', '')
            })

        attempt_number = attempt_count + 1
        cursor.execute(
            """INSERT INTO quiz_attempts (user_id, quiz_id, score, total_questions, attempt_number, answers_json)
               VALUES (%s, %s, %s, %s, %s, %s)""",
            (current_user.id, quiz_id, score, len(questions), attempt_number, json.dumps(answers))
        )

        # Mark course as completed if score >= 60%
        if score / len(questions) >= 0.6:
            cursor.execute("""
                UPDATE enrollments SET status='completed', completed_at=NOW()
                WHERE user_id=%s AND course_id=%s
            """, (current_user.id, quiz['course_id']))

        conn.commit()
        cursor.close()
        conn.close()

        log_activity(current_user.id, 'quiz_attempt',
                     f"Quiz {quiz_id} attempt {attempt_number}: {score}/{len(questions)}", request.remote_addr)

        return render_template('employee/quiz_result.html',
                               quiz=quiz,
                               course=course,
                               score=score,
                               total=len(questions),
                               results=results,
                               attempt_number=attempt_number,
                               attempts_remaining=3 - attempt_number)

    cursor.close()
    conn.close()
    return render_template('employee/quiz.html',
                           quiz=quiz,
                           course=course,
                           questions=questions,
                           attempts_remaining=3 - attempt_count)


@employee_bp.route('/password-analyzer')
@login_required
@employee_required
def password_analyzer():
    return render_template('employee/password_analyzer.html')


@employee_bp.route('/profile', methods=['GET', 'POST'])
@login_required
@employee_required
def profile():
    conn = get_db()
    cursor = conn.cursor(dictionary=True)

    if request.method == 'POST':
        action = request.form.get('action')

        if action == 'update_info':
            first_name = request.form.get('first_name', '').strip()
            last_name = request.form.get('last_name', '').strip()
            phone = request.form.get('phone', '').strip()
            department = request.form.get('department', '').strip()
            employee_id = request.form.get('employee_id', '').strip()

            cursor.execute(
                "UPDATE users SET first_name=%s, last_name=%s, phone=%s, department=%s, employee_id=%s WHERE id=%s",
                (first_name, last_name, phone, department, employee_id, current_user.id)
            )
            conn.commit()
            flash('Profile updated successfully.', 'success')
            log_activity(current_user.id, 'update_profile', 'Profile info updated', request.remote_addr)

        elif action == 'change_password':
            current_pw = request.form.get('current_password', '')
            new_pw = request.form.get('new_password', '')
            confirm_pw = request.form.get('confirm_password', '')

            bcrypt = current_app.extensions.get('flask_bcrypt') or current_app.bcrypt

            cursor.execute("SELECT password_hash FROM users WHERE id=%s", (current_user.id,))
            row = cursor.fetchone()

            if not bcrypt.check_password_hash(row['password_hash'], current_pw):
                flash('Current password is incorrect.', 'danger')
            elif new_pw != confirm_pw:
                flash('New passwords do not match.', 'danger')
            elif len(new_pw) < 6:
                flash('Password must be at least 6 characters.', 'danger')
            else:
                new_hash = bcrypt.generate_password_hash(new_pw).decode('utf-8')
                cursor.execute("UPDATE users SET password_hash=%s WHERE id=%s", (new_hash, current_user.id))
                conn.commit()
                flash('Password changed successfully.', 'success')
                log_activity(current_user.id, 'change_password', 'Password changed', request.remote_addr)

        cursor.close()
        conn.close()
        return redirect(url_for('employee.profile'))

    cursor.execute("SELECT * FROM users WHERE id=%s", (current_user.id,))
    user_data = cursor.fetchone()

    # Security score
    cursor.execute("SELECT AVG(score/total_questions*100) as avg_score FROM quiz_attempts WHERE user_id=%s", (current_user.id,))
    avg_quiz = float(cursor.fetchone()['avg_score'] or 0)

    cursor.execute("""
        SELECT COUNT(*) as total,
               SUM(CASE WHEN user_prediction=is_phishing_actual THEN 1 ELSE 0 END) as correct
        FROM phishing_tests WHERE user_id=%s
    """, (current_user.id,))
    ph = cursor.fetchone()
    ph_acc = float(ph['correct']) / float(ph['total']) * 100 if ph['total'] else 0

    cursor.execute("SELECT COUNT(*) as total, SUM(CASE WHEN status='completed' THEN 1 ELSE 0 END) as done FROM enrollments WHERE user_id=%s", (current_user.id,))
    enr = cursor.fetchone()
    course_pct = float(enr['done']) / float(enr['total']) * 100 if enr['total'] else 0

    security_score = round((avg_quiz * 0.4) + (ph_acc * 0.4) + (course_pct * 0.2), 1)

    cursor.close()
    conn.close()
    return render_template('employee/profile.html',
                           user_data=user_data,
                           security_score=security_score,
                           avg_quiz_score=round(avg_quiz, 1),
                           phishing_accuracy=round(ph_acc, 1))
