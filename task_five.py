import os
import smtplib
import csv
import re
import sqlite3
import logging  # <--- STAGE 7 IMPROVEMENT: For Log Aggregation
import time
from datetime import datetime
from dotenv import load_dotenv
from email.message import EmailMessage
from celery import Celery
import importlib.util

# --- STAGE 7 IMPROVEMENT: MONITORING / LOG AGGREGATION SETUP ---
# This creates the 'app_logs.log' file to keep a history of everything.
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler("app_logs.log"),
        logging.StreamHandler()
    ]
)

load_dotenv()
EMAIL_ADD = os.getenv('USER_EMAIL')
EMAIL_PASSWORD = os.getenv('USER_PASSWORD')

celery_app = Celery('task_five', broker='redis://redis:6379/0')

def init_db():
    conn = sqlite3.connect('email_tracker.db')
    cursor = conn.cursor()
    cursor.execute('''
                   CREATE TABLE IF NOT EXISTS logs
                   (
                       id
                       INTEGER
                       PRIMARY
                       KEY
                       AUTOINCREMENT,
                       recipient
                       TEXT,
                       status
                       TEXT,
                       timestamp
                       DATETIME
                   )
                   ''')
    conn.commit()
    conn.close()


def log_to_db(recipient, status):
    conn = sqlite3.connect('email_tracker.db', timeout=10)
    try:
        cursor = conn.cursor()
        cursor.execute('INSERT INTO logs (recipient, status, timestamp) VALUES (?, ?, ?)',
                       (recipient, status, datetime.now()))
        conn.commit()
    except Exception as e:
        logging.error(f"Database Error: {e}")
    finally:
        conn.close()  # This ensures the DB is unlocked even if there's an error


def generate_report_summary():
    conn = sqlite3.connect('email_tracker.db', timeout=10)
    try:
        cursor = conn.cursor()

        cursor.execute("SELECT COUNT(*) FROM logs WHERE status = 'Sent'")
        sent_count = cursor.fetchone()[0]

        cursor.execute("SELECT COUNT(*) FROM logs WHERE status = 'Failed'")
        failed_count = cursor.fetchone()[0]

        logging.info(f"--- PERFORMANCE REPORT SUMMARY ---")
        logging.info(f"Total Successful so far: {sent_count} | Total Failed so far: {failed_count}")
    except Exception as e:
        logging.error(f"Report Error: {e}")
    finally:
        conn.close()


def is_valid_email(email):
    pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
    return re.match(pattern, email) is not None

@celery_app.task
def send_email(to_email, subject, plain_content, html_content, file_paths=None):
    msg = EmailMessage()
    msg['Subject'] = subject
    msg['From'] = EMAIL_ADD
    msg['To'] = to_email
    msg.set_content(plain_content)
    msg.add_alternative(html_content, subtype='html')

    if file_paths:
        for p in file_paths:
            if os.path.exists(p) and os.path.isfile(p):
                with open(p, 'rb') as f:
                    file_data = f.read()
                    file_name = os.path.basename(p)
                msg.add_attachment(file_data, maintype='application', subtype='octet-stream', filename=file_name)
            else:
                logging.warning(f" ATTACHMENT NOT FOUND: {p}")

    # --- STAGE 7 IMPROVEMENT: ADD RETRY MECHANISM ---
    # Instead of one try, we loop 3 times.
    max_retries = 3
    retry_delay = 2

    for attempt in range(max_retries):
        try:
            with smtplib.SMTP_SSL('smtp.gmail.com', 465) as smtp:
                smtp.login(EMAIL_ADD, EMAIL_PASSWORD)
                smtp.send_message(msg)
                log_to_db(to_email, 'Sent')

                # STAGE 7 IMPROVEMENT: Log success to monitoring file
                logging.info(f"✅ Success: Email sent to {to_email} on attempt {attempt + 1}")
                return True

        except Exception as e:
            # --- STAGE 7 IMPROVEMENT: ADD EXPONENTIAL BACKOFF ---
            # If it fails, wait longer each time (2s, 4s, 8s)
            wait_time = retry_delay * (2 ** attempt)

            if attempt < max_retries - 1:
                logging.warning(f"⚠ Attempt {attempt + 1} failed for {to_email}. Retrying in {wait_time}s...")
                time.sleep(wait_time)
            else:
                # This only runs if ALL 3 attempts fail
                log_to_db(to_email, 'Failed')
                logging.error(f" Final failure for {to_email} after {max_retries} attempts: {e}")
                return False


def run_automation_task():
    logging.info(f"Starting Automation Task at {datetime.now()}")

    # 1. Load the HTML Template once
    try:
        with open('template.html', 'r', encoding='utf-8') as f:
            template_str = f.read()
    except FileNotFoundError:
        logging.error("CRITICAL: template.html not found!")
        return

    # 2. Open 'contacts.csv' (This matches what your React Upload button saves)
    try:
        # Check if file exists first
        if not os.path.exists('contacts.csv'):
            logging.error("contacts.csv not found! Please upload it via the dashboard.")
            return

        with open('contacts.csv', mode='r', encoding='utf-8') as file:
            reader = csv.DictReader(file)

            for row in reader:
                name = row.get('name')
                email = row.get('email')

                # Skip if data is missing or email is invalid
                if not name or not email or not is_valid_email(email):
                    logging.warning(f"Skipping invalid row: {row}")
                    continue

                # Personalize the template for this specific person
                personalized_html = template_str.replace('{{name}}', name)

                # Send the email
                # NOTE: If you are using Celery, use send_email.delay()
                # If you aren't using Celery right now, use send_email()
                success = send_email(
                    email,
                    f"Update for {name} - Prowess IT",
                    f"Hi {name}, please view this email in HTML.",
                    personalized_html
                )

                if success:
                    logging.info(f"✅ Bulk email queued/sent to: {email}")
                else:
                    logging.error(f"❌ Failed to send bulk email to: {email}")

        generate_report_summary()
        logging.info("Automation Task Completed Successfully.")

    except Exception as e:
        logging.error(f"Error during automation task: {e}")


if __name__== '__main__':
    init_db()
    logging.info("Email Tracker DB Initialized.")

    # Run once immediately
    run_automation_task()

    # THE NUCLEAR FIX: Import by absolute path to bypass the name conflict



    # This finds where the ACTUAL schedule library is hidden
    spec = importlib.util.find_spec('schedule', package='/usr/local/lib/python3.11/site-packages')
    actual_scheduler = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(actual_scheduler)

    # Now use it!
    actual_scheduler.every().day.at("22:07").do(run_automation_task)

    try:
        while True:
            actual_scheduler.run_pending()
            time.sleep(1)
    except KeyboardInterrupt:
        logging.info("\nAutomation Stopped.")