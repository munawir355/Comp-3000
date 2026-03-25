import os
import mysql.connector
from flask import Flask, redirect, url_for, render_template
from flask_login import LoginManager
from flask_bcrypt import Bcrypt
from config import Config
from models.user import User

app = Flask(__name__)
app.config.from_object(Config)

bcrypt = Bcrypt(app)
app.bcrypt = bcrypt

login_manager = LoginManager(app)
login_manager.login_view = 'auth.login'
login_manager.login_message = 'Please log in to access this page.'
login_manager.login_message_category = 'warning'


def get_db():
    return mysql.connector.connect(
        host=app.config['MYSQL_HOST'],
        user=app.config['MYSQL_USER'],
        password=app.config['MYSQL_PASSWORD'],
        database=app.config['MYSQL_DB']
    )


@login_manager.user_loader
def load_user(user_id):
    try:
        conn = get_db()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT * FROM users WHERE id = %s", (int(user_id),))
        row = cursor.fetchone()
        cursor.close()
        conn.close()
        return User.from_db_row(row)
    except Exception:
        return None


# Register blueprints
from routes.auth import auth_bp
from routes.admin import admin_bp
from routes.employee import employee_bp
from routes.phishing import phishing_bp

app.register_blueprint(auth_bp)
app.register_blueprint(admin_bp)
app.register_blueprint(employee_bp)
app.register_blueprint(phishing_bp)


@app.route('/')
def index():
    return render_template('index.html')


@app.errorhandler(404)
def not_found(e):
    return render_template('errors/404.html'), 404


@app.errorhandler(500)
def server_error(e):
    return render_template('errors/500.html'), 500


def init_db():
    """Create database tables from schema.sql if they don't exist."""
    try:
        conn = mysql.connector.connect(
            host=app.config['MYSQL_HOST'],
            user=app.config['MYSQL_USER'],
            password=app.config['MYSQL_PASSWORD']
        )
        cursor = conn.cursor()
        cursor.execute(f"CREATE DATABASE IF NOT EXISTS {app.config['MYSQL_DB']}")
        cursor.execute(f"USE {app.config['MYSQL_DB']}")

        schema_path = os.path.join(os.path.dirname(__file__), 'schema.sql')
        with open(schema_path, 'r') as f:
            statements = f.read().split(';')
            for stmt in statements:
                stmt = stmt.strip()
                if stmt and not stmt.upper().startswith('CREATE DATABASE') and not stmt.upper().startswith('USE '):
                    try:
                        cursor.execute(stmt)
                    except mysql.connector.Error as e:
                        if e.errno != 1050:  # Table already exists
                            print(f"Schema warning: {e}")

        conn.commit()
        cursor.close()
        conn.close()
        print("Database initialized successfully.")
    except Exception as e:
        print(f"Database initialization error: {e}")


def migrate_db():
    """Apply any schema migrations for columns added after initial creation."""
    try:
        conn = get_db()
        cursor = conn.cursor()
        # Add attachment columns if they don't exist
        for col, definition in [
            ('attachment_filename', 'VARCHAR(255)'),
            ('attachment_original_name', 'VARCHAR(255)')
        ]:
            try:
                cursor.execute(f"ALTER TABLE courses ADD COLUMN {col} {definition}")
                conn.commit()
            except Exception:
                pass  # Column already exists
        # Create phishing_reports table if not exists
        try:
            cursor.execute("""CREATE TABLE IF NOT EXISTS phishing_reports (
                id INT AUTO_INCREMENT PRIMARY KEY,
                user_id INT NOT NULL,
                email_sender VARCHAR(255),
                email_subject VARCHAR(500),
                email_body TEXT,
                report_reason TEXT,
                status ENUM('pending','investigating','resolved','dismissed') DEFAULT 'pending',
                admin_comment TEXT,
                admin_id INT,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
                FOREIGN KEY (admin_id) REFERENCES users(id) ON DELETE SET NULL
            )""")
            conn.commit()
        except Exception:
            pass
        cursor.close()
        conn.close()
    except Exception as e:
        print(f"Migration warning: {e}")


def create_default_admin():
    """Create a default admin user if none exists."""
    try:
        conn = get_db()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT COUNT(*) as cnt FROM users WHERE role='admin'")
        admin_count = cursor.fetchone()['cnt']

        if admin_count == 0:
            password_hash = bcrypt.generate_password_hash('admin123').decode('utf-8')
            cursor.execute(
                """INSERT INTO users (email, password_hash, first_name, last_name,
                   department, role, is_active)
                   VALUES (%s, %s, %s, %s, %s, 'admin', 1)""",
                ('admin@cyberaware.com', password_hash, 'Admin', 'User', 'IT Security')
            )
            conn.commit()
            print("Default admin created: admin@cyberaware.com / admin123")

        cursor.close()
        conn.close()
    except Exception as e:
        print(f"Could not create default admin: {e}")


# Make enumerate available in Jinja2 templates
app.jinja_env.globals.update(enumerate=enumerate, zip=zip, len=len)


@app.context_processor
def inject_pending_reports_count():
    """Inject pending phishing reports count for admin sidebar badge."""
    from flask_login import current_user
    count = 0
    try:
        if current_user.is_authenticated and hasattr(current_user, 'role') and current_user.role == 'admin':
            conn = get_db()
            cursor = conn.cursor(dictionary=True)
            cursor.execute("SELECT COUNT(*) as cnt FROM phishing_reports WHERE status='pending'")
            count = cursor.fetchone()['cnt']
            cursor.close()
            conn.close()
    except Exception:
        pass
    return dict(pending_reports_count=count)

with app.app_context():
    init_db()
    migrate_db()
    create_default_admin()


if __name__ == '__main__':
    app.run(debug=True, port=5000)
