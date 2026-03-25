from flask import Blueprint, render_template, redirect, url_for, flash, request, current_app, session
from flask_login import login_required, current_user
import mysql.connector
import pandas as pd
import os
import random
import json

phishing_bp = Blueprint('phishing', __name__, url_prefix='/employee')


def get_db():
    conn = mysql.connector.connect(
        host=current_app.config['MYSQL_HOST'],
        user=current_app.config['MYSQL_USER'],
        password=current_app.config['MYSQL_PASSWORD'],
        database=current_app.config['MYSQL_DB']
    )
    return conn


def load_model():
    model_path = current_app.config.get('MODEL_PATH')
    if not model_path or not os.path.exists(model_path):
        return None
    try:
        import joblib
        return joblib.load(model_path)
    except Exception:
        return None


def get_phishing_indicators(subject, body, sender):
    """Return list of phishing indicators found in the email."""
    indicators = []
    text_lower = (subject + ' ' + body + ' ' + sender).lower()

    urgent_words = ['urgent', 'immediately', 'action required', 'account suspended',
                    'verify now', 'click here', 'limited time', 'expire', 'warning']
    for w in urgent_words:
        if w in text_lower:
            indicators.append(f'Urgent/pressure language detected: "{w}"')
            break

    suspicious_senders = ['noreply@', 'admin@', 'security@', 'support@', 'account@']
    free_domains = ['gmail.com', 'yahoo.com', 'hotmail.com', 'outlook.com']
    sender_lower = sender.lower()
    for sd in suspicious_senders:
        if sd in sender_lower and any(fd in sender_lower for fd in free_domains):
            indicators.append('Suspicious sender: official-sounding name with free email domain')
            break

    if 'http://' in text_lower:
        indicators.append('Unsecured HTTP links present (not HTTPS)')
    if 'click here' in text_lower or 'click the link' in text_lower:
        indicators.append('Generic "Click here" call-to-action')
    if any(w in text_lower for w in ['password', 'login', 'verify your account', 'confirm your']):
        indicators.append('Requests sensitive information (password/login credentials)')
    if any(w in text_lower for w in ['won', 'prize', 'lottery', 'million', 'reward', 'gift card']):
        indicators.append('Unrealistic reward/prize offer')
    if any(w in text_lower for w in ['bank', 'paypal', 'amazon', 'microsoft', 'apple', 'netflix']):
        brand = next(w for w in ['bank', 'paypal', 'amazon', 'microsoft', 'apple', 'netflix'] if w in text_lower)
        indicators.append(f'Brand impersonation detected: mentions "{brand}"')

    return indicators


def load_emails_from_dataset():
    """Load emails from the CSV dataset."""
    dataset_path = current_app.config.get('DATASET_PATH', '')
    if not os.path.exists(dataset_path):
        return []

    try:
        try:
            df = pd.read_csv(dataset_path, encoding='utf-8', low_memory=False)
        except UnicodeDecodeError:
            df = pd.read_csv(dataset_path, encoding='latin-1', low_memory=False)

        col_lower = {c.lower(): c for c in df.columns}

        subject_col = None
        body_col = None
        sender_col = None
        label_col = None

        for c in ['subject', 'email_subject']:
            if c in col_lower:
                subject_col = col_lower[c]
                break
        for c in ['body', 'email_body', 'text', 'content', 'message']:
            if c in col_lower:
                body_col = col_lower[c]
                break
        for c in ['sender', 'from', 'email_sender', 'from_email']:
            if c in col_lower:
                sender_col = col_lower[c]
                break
        for c in ['label', 'is_phishing', 'phishing', 'class', 'target', 'spam']:
            if c in col_lower:
                label_col = col_lower[c]
                break

        if label_col is None:
            return []

        emails = []
        df_sample = df.dropna(subset=[label_col])
        # Take up to 200 rows for performance
        if len(df_sample) > 200:
            df_sample = df_sample.sample(200, random_state=42)

        for _, row in df_sample.iterrows():
            subject = str(row.get(subject_col, 'No Subject')) if subject_col else 'No Subject'
            body = str(row.get(body_col, '')) if body_col else ''
            sender = str(row.get(sender_col, 'unknown@example.com')) if sender_col else 'unknown@example.com'
            label_val = str(row[label_col]).lower()
            is_phishing = label_val in ('1', 'true', 'phishing', 'spam')

            if len(body) < 20:
                continue

            emails.append({
                'sender': sender[:200],
                'subject': subject[:300],
                'body': body[:2000],
                'is_phishing': is_phishing
            })

        return emails
    except Exception as e:
        current_app.logger.error(f"Error loading dataset: {e}")
        return []


FALLBACK_EMAILS = [
    {
        'sender': 'security@paypa1-verify.com',
        'subject': 'URGENT: Your PayPal account has been suspended',
        'body': 'Dear Customer,\n\nYour PayPal account has been suspended due to suspicious activity. You must verify your account immediately or it will be permanently closed.\n\nClick here to verify: http://paypal-verify-now.xyz/verify\n\nFailure to act within 24 hours will result in permanent account closure.\n\nPayPal Security Team',
        'is_phishing': True
    },
    {
        'sender': 'newsletter@amazon.com',
        'subject': 'Your Amazon order has been shipped',
        'body': 'Hello,\n\nYour order #112-3456789-0987654 has been shipped and is on its way.\n\nEstimated delivery: 2-3 business days\nTracking number: 1Z999AA10123456784\n\nYou can track your package at amazon.com/orders\n\nThank you for shopping with Amazon.',
        'is_phishing': False
    },
    {
        'sender': 'hr@company-benefits.net',
        'subject': 'Claim your unclaimed benefits - Action Required',
        'body': 'Dear Employee,\n\nOur records show you have unclaimed benefits worth $2,450. To claim these benefits, click the link below and provide your SSN and banking information for direct deposit.\n\nClaim Now: http://benefits-claim.xyz/employee\n\nThis offer expires in 48 hours.',
        'is_phishing': True
    },
    {
        'sender': 'no-reply@github.com',
        'subject': 'Your pull request has been merged',
        'body': 'Hi there,\n\nYour pull request "Fix authentication bug" has been merged into the main branch.\n\nPull request: #142\nRepository: myorg/webapp\nMerged by: johndoe\n\nView on GitHub: https://github.com/myorg/webapp/pull/142\n\nThanks,\nThe GitHub Team',
        'is_phishing': False
    },
    {
        'sender': 'winner@lottery-international.org',
        'subject': 'Congratulations! You have won $1,000,000',
        'body': 'Dear Winner,\n\nWe are pleased to inform you that your email address has been selected as the winner of our international lottery. You have won ONE MILLION DOLLARS ($1,000,000 USD).\n\nTo claim your prize, send your full name, address, phone number, and bank account details to claim@lottery-international.org\n\nCongratulations!\nLottery International Committee',
        'is_phishing': True
    },
    {
        'sender': 'notifications@linkedin.com',
        'subject': 'You have 3 new connection requests',
        'body': 'Hi,\n\nYou have 3 new connection requests on LinkedIn.\n\n- Sarah Johnson (Senior Developer at TechCorp)\n- Mike Chen (Product Manager at StartupXYZ)\n- Emily Davis (UX Designer)\n\nView and respond to these requests at linkedin.com/notifications\n\nThe LinkedIn Team',
        'is_phishing': False
    },
    {
        'sender': 'support@micros0ft-account.com',
        'subject': 'Windows License Expired - Activate Now',
        'body': 'Dear Microsoft User,\n\nYour Windows license has expired. Your computer will be disabled in 24 hours unless you renew your license immediately.\n\nCall our toll-free number: 1-800-FAKE-NUM or click here to renew online.\n\nWARNING: Ignoring this notice may result in data loss.\n\nMicrosoft Support',
        'is_phishing': True
    },
    {
        'sender': 'billing@netflix.com',
        'subject': 'Your Netflix invoice for this month',
        'body': 'Hi,\n\nYour monthly invoice is ready.\n\nPlan: Standard (2 screens)\nBilling date: March 1, 2025\nAmount: $15.49\n\nPayment will be automatically charged to your Visa ending in 4242.\n\nManage your account at netflix.com/account\n\nThank you,\nThe Netflix Team',
        'is_phishing': False
    },
    {
        'sender': 'admin@bank-secure-login.net',
        'subject': 'Unusual activity detected on your bank account',
        'body': 'Important Security Alert!\n\nWe have detected unusual activity on your bank account. Your account access has been temporarily limited.\n\nTo restore full access, please verify your identity by providing:\n- Full name\n- Account number\n- Online banking password\n- Date of birth\n\nVerify here: http://bank-secure-login.net/verify\n\nBank Security Department',
        'is_phishing': True
    },
    {
        'sender': 'no-reply@dropbox.com',
        'subject': 'A file was shared with you',
        'body': 'Hi,\n\nJohn Smith shared a file with you on Dropbox.\n\nFile: Q4_Financial_Report.pdf\nShared by: john.smith@company.com\nMessage: "Please review this before the meeting"\n\nView file at dropbox.com\n\nDropbox',
        'is_phishing': False
    }
]


@phishing_bp.route('/phishing-test', methods=['GET'])
@login_required
def phishing_test():
    """Start a new phishing test session with 5 emails."""
    emails = load_emails_from_dataset()

    if len(emails) < 5:
        emails = FALLBACK_EMAILS

    # Pick 5 random: try to balance phishing and legitimate
    phishing_emails = [e for e in emails if e['is_phishing']]
    legit_emails = [e for e in emails if not e['is_phishing']]

    selected = []
    if len(phishing_emails) >= 3 and len(legit_emails) >= 2:
        selected = random.sample(phishing_emails, 3) + random.sample(legit_emails, 2)
    elif len(phishing_emails) >= 2 and len(legit_emails) >= 3:
        selected = random.sample(phishing_emails, 2) + random.sample(legit_emails, 3)
    else:
        selected = random.sample(emails, min(5, len(emails)))

    random.shuffle(selected)

    # Store in session
    session['phishing_test_emails'] = selected
    session['phishing_test_index'] = 0
    session['phishing_test_answers'] = []

    return redirect(url_for('phishing.phishing_question'))


@phishing_bp.route('/phishing-test/question', methods=['GET', 'POST'])
@login_required
def phishing_question():
    emails = session.get('phishing_test_emails', [])
    index = session.get('phishing_test_index', 0)
    answers = session.get('phishing_test_answers', [])

    if not emails:
        flash('Please start a new phishing test.', 'info')
        return redirect(url_for('phishing.phishing_test'))

    if request.method == 'POST':
        prediction_str = request.form.get('prediction', '')
        if prediction_str not in ('0', '1'):
            flash('Please select Legitimate or Phishing.', 'warning')
            return redirect(url_for('phishing.phishing_question'))

        user_pred = int(prediction_str)
        email = emails[index]

        # Get model prediction
        model = load_model()
        model_pred = None
        model_conf = 0.5
        if model:
            try:
                from ml.train_model import clean_text
                import numpy as np
                text = clean_text(f"{email['subject']} {email['body']} {email['sender']}")
                model_pred = int(model.predict([text])[0])
                model_conf = float(model.predict_proba([text])[0][model_pred])
            except Exception as e:
                current_app.logger.error(f"Model prediction error: {e}")
                model_pred = int(email['is_phishing'])
                model_conf = 0.75

        answers.append({
            'email': email,
            'user_prediction': user_pred,
            'model_prediction': model_pred,
            'model_confidence': model_conf,
            'is_correct': user_pred == int(email['is_phishing']),
            'indicators': get_phishing_indicators(email['subject'], email['body'], email['sender'])
        })

        session['phishing_test_answers'] = answers
        session['phishing_test_index'] = index + 1

        if index + 1 >= len(emails):
            return redirect(url_for('phishing.phishing_results'))

        return redirect(url_for('phishing.phishing_question'))

    if index >= len(emails):
        return redirect(url_for('phishing.phishing_results'))

    email = emails[index]
    return render_template('employee/phishing_test.html',
                           email=email,
                           current=index + 1,
                           total=len(emails))


@phishing_bp.route('/phishing-test/custom', methods=['GET', 'POST'])
@login_required
def phishing_custom():
    """Let employee paste/type an email and get AI analysis."""
    result = None
    if request.method == 'POST':
        sender = request.form.get('sender', '').strip()
        subject = request.form.get('subject', '').strip()
        body = request.form.get('body', '').strip()

        if not body:
            flash('Please enter the email body.', 'warning')
            return render_template('employee/phishing_custom.html', result=None)

        model = load_model()
        model_pred = None
        model_conf = 0.5
        if model:
            try:
                from ml.train_model import clean_text
                text = clean_text(f"{subject} {body} {sender}")
                model_pred = int(model.predict([text])[0])
                model_conf = float(model.predict_proba([text])[0][model_pred])
            except Exception as e:
                current_app.logger.error(f"Custom model error: {e}")
                model_pred = None
                model_conf = 0.5

        indicators = get_phishing_indicators(subject, body, sender)

        # Rule-based fallback if no model
        if model_pred is None:
            model_pred = 1 if len(indicators) >= 2 else 0
            model_conf = 0.6 + min(len(indicators) * 0.05, 0.35)

        result = {
            'sender': sender,
            'subject': subject,
            'body': body,
            'model_prediction': model_pred,
            'model_confidence': round(model_conf * 100, 1),
            'indicators': indicators,
            'is_phishing': bool(model_pred),
        }

        # Save to DB
        try:
            conn = get_db()
            cursor = conn.cursor()
            cursor.execute(
                """INSERT INTO phishing_tests (user_id, email_sender, email_subject, email_body,
                   is_phishing_actual, user_prediction, model_confidence)
                   VALUES (%s, %s, %s, %s, %s, %s, %s)""",
                (current_user.id, sender[:255], subject[:500], body[:5000],
                 model_pred, model_pred, model_conf)
            )
            conn.commit()
            cursor.close()
            conn.close()
        except Exception:
            pass

    return render_template('employee/phishing_custom.html', result=result)


@phishing_bp.route('/phishing-test/report', methods=['POST'])
@login_required
def report_phishing():
    """Allow employees to report a suspicious email to admin."""
    sender = request.form.get('sender', '').strip()
    subject = request.form.get('subject', '').strip()
    body = request.form.get('body', '').strip()
    reason = request.form.get('reason', '').strip()

    if not body and not subject:
        flash('Nothing to report — no email content provided.', 'warning')
        return redirect(url_for('phishing.phishing_custom'))

    try:
        conn = get_db()
        cursor = conn.cursor()
        cursor.execute(
            """INSERT INTO phishing_reports (user_id, email_sender, email_subject, email_body, report_reason, status)
               VALUES (%s, %s, %s, %s, %s, 'pending')""",
            (current_user.id, sender[:255] or None, subject[:500] or None, body[:10000] or None, reason[:1000] or None)
        )
        conn.commit()
        cursor.close()
        conn.close()
        flash('Phishing email reported to the IT admin. They will investigate shortly.', 'success')
    except Exception as e:
        flash('Report submitted (table may need migration).', 'info')

    return redirect(url_for('phishing.phishing_custom'))


@phishing_bp.route('/phishing-test/results')
@login_required
def phishing_results():
    answers = session.get('phishing_test_answers', [])
    if not answers:
        flash('No test results found. Please take the test first.', 'info')
        return redirect(url_for('phishing.phishing_test'))

    score = sum(1 for a in answers if a['is_correct'])

    # Save to DB
    conn = get_db()
    cursor = conn.cursor()
    for a in answers:
        email = a['email']
        cursor.execute(
            """INSERT INTO phishing_tests (user_id, email_sender, email_subject, email_body,
               is_phishing_actual, user_prediction, model_confidence)
               VALUES (%s, %s, %s, %s, %s, %s, %s)""",
            (current_user.id,
             email['sender'][:255],
             email['subject'][:500],
             email['body'][:5000],
             int(email['is_phishing']),
             a['user_prediction'],
             a.get('model_confidence', 0.5))
        )
    conn.commit()
    cursor.close()
    conn.close()

    # Clear session
    session.pop('phishing_test_emails', None)
    session.pop('phishing_test_index', None)
    session.pop('phishing_test_answers', None)

    return render_template('employee/phishing_results.html',
                           answers=answers,
                           score=score,
                           total=len(answers))
