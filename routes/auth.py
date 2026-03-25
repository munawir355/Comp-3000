from flask import Blueprint, render_template, redirect, url_for, flash, request, current_app
from flask_login import login_user, logout_user, login_required, current_user
from models.user import User
import mysql.connector

auth_bp = Blueprint('auth', __name__)


def get_db():
    conn = mysql.connector.connect(
        host=current_app.config['MYSQL_HOST'],
        user=current_app.config['MYSQL_USER'],
        password=current_app.config['MYSQL_PASSWORD'],
        database=current_app.config['MYSQL_DB']
    )
    return conn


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


@auth_bp.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        if current_user.is_admin():
            return redirect(url_for('admin.dashboard'))
        return redirect(url_for('employee.dashboard'))

    if request.method == 'POST':
        email = request.form.get('email', '').strip().lower()
        password = request.form.get('password', '')

        if not email or not password:
            flash('Please enter email and password.', 'danger')
            return render_template('auth/login.html')

        conn = get_db()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT * FROM users WHERE email = %s", (email,))
        row = cursor.fetchone()
        cursor.close()
        conn.close()

        if row is None:
            flash('Invalid email or password.', 'danger')
            return render_template('auth/login.html')

        bcrypt = current_app.extensions.get('flask_bcrypt') or current_app.bcrypt
        if not bcrypt.check_password_hash(row['password_hash'], password):
            flash('Invalid email or password.', 'danger')
            return render_template('auth/login.html')

        if not row['is_active']:
            flash('Your account has been deactivated. Please contact admin.', 'warning')
            return render_template('auth/login.html')

        user = User.from_db_row(row)
        login_user(user, remember=True)
        log_activity(user.id, 'login', 'User logged in', request.remote_addr)

        flash(f'Welcome back, {user.first_name}!', 'success')
        if user.is_admin():
            return redirect(url_for('admin.dashboard'))
        return redirect(url_for('employee.dashboard'))

    return render_template('auth/login.html')


@auth_bp.route('/register', methods=['GET', 'POST'])
def register():
    if current_user.is_authenticated:
        return redirect(url_for('auth.login'))

    if request.method == 'POST':
        email = request.form.get('email', '').strip().lower()
        password = request.form.get('password', '')
        confirm = request.form.get('confirm_password', '')
        first_name = request.form.get('first_name', '').strip()
        last_name = request.form.get('last_name', '').strip()
        phone = request.form.get('phone', '').strip()
        employee_id = request.form.get('employee_id', '').strip()
        department = request.form.get('department', '').strip()

        errors = []
        if not email or not password or not first_name or not last_name:
            errors.append('All required fields must be filled.')
        if password != confirm:
            errors.append('Passwords do not match.')
        if len(password) < 6:
            errors.append('Password must be at least 6 characters.')

        if errors:
            for e in errors:
                flash(e, 'danger')
            return render_template('auth/register.html')

        conn = get_db()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT id FROM users WHERE email = %s", (email,))
        existing = cursor.fetchone()

        if existing:
            cursor.close()
            conn.close()
            flash('Email already registered.', 'danger')
            return render_template('auth/register.html')

        # Check if first user (becomes admin)
        cursor.execute("SELECT COUNT(*) as cnt FROM users")
        count = cursor.fetchone()['cnt']
        role = 'admin' if count == 0 else 'employee'

        bcrypt = current_app.extensions.get('flask_bcrypt') or current_app.bcrypt
        password_hash = bcrypt.generate_password_hash(password).decode('utf-8')

        cursor.execute(
            """INSERT INTO users (email, password_hash, first_name, last_name, phone,
               employee_id, department, role, is_active)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 1)""",
            (email, password_hash, first_name, last_name, phone, employee_id, department, role)
        )
        conn.commit()
        new_id = cursor.lastrowid
        cursor.close()
        conn.close()

        log_activity(new_id, 'register', f'New user registered as {role}', request.remote_addr)
        flash('Registration successful! You can now log in.', 'success')
        return redirect(url_for('auth.login'))

    return render_template('auth/register.html')


@auth_bp.route('/logout')
@login_required
def logout():
    log_activity(current_user.id, 'logout', 'User logged out', request.remote_addr)
    logout_user()
    flash('You have been logged out.', 'info')
    return redirect(url_for('auth.login'))
