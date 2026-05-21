import os, sqlite3, smtplib, time, threading
from flask import Flask, request, jsonify
from flask_cors import CORS
import pandas as pd
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.mime.base import MIMEBase
from email import encoders
from datetime import datetime, timedelta
from dotenv import load_dotenv
from cryptography.fernet import Fernet

load_dotenv()

app = Flask(__name__)
CORS(app)

DB_FILE = "email_tracker.db"
TEMPLATE_FILE = "template.html"

ENCRYPTION_KEY = os.getenv("ENCRYPTION_KEY", "7S3WnL9mG6rX6_T6vL3mXv4K8zW4R4kL3Y6L9_X6kL4=")
cipher_suite = Fernet(ENCRYPTION_KEY.encode())


def encrypt_password(password):
    return cipher_suite.encrypt(password.encode()).decode()


def decrypt_password(encrypted_password):
    return cipher_suite.decrypt(encrypted_password.encode()).decode()


# --- DATABASE SETUP ---
def init_db():
    conn = sqlite3.connect(DB_FILE)
    conn.execute('''CREATE TABLE IF NOT EXISTS activity_logs
                    (
                        id
                        INTEGER
                        PRIMARY
                        KEY
                        AUTOINCREMENT,
                        timestamp
                        TEXT,
                        email
                        TEXT,
                        status
                        TEXT
                    )''')
    conn.execute('''CREATE TABLE IF NOT EXISTS saved_users
                    (
                        email
                        TEXT
                        PRIMARY
                        KEY,
                        app_password
                        TEXT,
                        display_name
                        TEXT
                    )''')
    conn.commit()
    conn.close()


init_db()


def log_to_db(email, status):
    try:
        conn = sqlite3.connect(DB_FILE)
        ist_now = datetime.utcnow() + timedelta(hours=5, minutes=30)
        timestamp_ist = ist_now.strftime("%Y-%m-%d %H:%M:%S")
        conn.execute("INSERT INTO activity_logs (timestamp, email, status) VALUES (?, ?, ?)",
                     (timestamp_ist, email, status))
        conn.commit()
        conn.close()
    except Exception as e:
        print(f"Logging Error: {e}")


# --- CREDENTIALS LOGIC ---
def get_user_credentials(user_type, passkey, provided_email=None, provided_password=None):
    if user_type == "itcraft":
        itcraft_key = os.getenv("ITCRAFT_PASSKEY")
        if passkey == itcraft_key:
            return {
                "email": os.getenv("ITCRAFT_EMAIL"),
                "password": os.getenv("ITCRAFT_APP_PASSWORD"),
                "display_name": "IT CRAFT Admin"
            }
        return None

    common_key = os.getenv("common_users")
    if passkey != common_key:
        return None

    if provided_email and provided_password:
        return {
            "email": provided_email,
            "password": provided_password,
            "display_name": provided_email.split('@')[0]
        }
    else:
        conn = sqlite3.connect(DB_FILE)
        conn.row_factory = sqlite3.Row
        user = conn.execute("SELECT * FROM saved_users WHERE email = ?", (user_type,)).fetchone()
        conn.close()
        if user:
            return {
                "email": user["email"],
                "password": decrypt_password(user["app_password"]),
                "display_name": user["display_name"]
            }
    return None


# --- EMAIL WORKER ---
def send_email_logic(name, recipient, attachment_payloads, creds, cc_emails=None):
    try:
        msg = MIMEMultipart()
        msg['Subject'] = "Exclusive Offer from IT CRAFT"
        msg['From'] = creds['email']
        msg['To'] = recipient
        if cc_emails: msg['Cc'] = cc_emails

        content = f"Hi {name},"
        if os.path.exists(TEMPLATE_FILE):
            with open(TEMPLATE_FILE, 'r', encoding='utf-8') as f:
                content = f.read().replace('{{name}}', name)

        msg.attach(MIMEText(content, 'html'))

        # ATTACHMENTS PROCESSING
        for att in attachment_payloads:
            part = MIMEBase("application", "octet-stream")
            part.set_payload(att["content"])
            encoders.encode_base64(part)
            part.add_header("Content-Disposition", f"attachment; filename={att['name']}")
            msg.attach(part)

        with smtplib.SMTP_SSL('smtp.gmail.com', 465) as server:
            server.login(creds['email'], creds['password'])
            server.send_message(msg)
        log_to_db(recipient, "Success")
    except Exception as e:
        log_to_db(recipient, f"Failed: {str(e)[:50]}")


# --- API ROUTES ---

@app.route('/api/send', methods=['POST'])
def send_email():
    user_type = request.form.get('user_type')
    passkey = request.form.get('passkey')
    provided_email = request.form.get('provided_email')
    provided_password = request.form.get('provided_password')

    creds = get_user_credentials(user_type, passkey, provided_email, provided_password)
    if not creds: return jsonify({"message": "Auth Failed"}), 403

    name = request.form.get('name')
    recipient = request.form.get('email')
    cc = request.form.get('cc')

    # Process Files
    attachment_files = request.files.getlist('attachments')
    payloads = []
    for f in attachment_files:
        if f.filename:
            payloads.append({"name": f.filename, "content": f.read()})

    threading.Thread(target=send_email_logic, args=(name, recipient, payloads, creds, cc)).start()
    return jsonify({"message": f"Sent as {creds['display_name']}"})


@app.route('/api/bulk', methods=['POST'])
def send_bulk():
    user_type = request.form.get('user_type')
    passkey = request.form.get('passkey')
    provided_email = request.form.get('provided_email')
    provided_password = request.form.get('provided_password')

    creds = get_user_credentials(user_type, passkey, provided_email, provided_password)
    if not creds: return jsonify({"message": "Auth Failed"}), 403

    csv_file = request.files.get('file')
    cc = request.form.get('cc')
    df = pd.read_csv(csv_file)

    # Process Bulk Files
    attachment_files = request.files.getlist('attachments')
    payloads = []
    for f in attachment_files:
        if f.filename:
            # Important: Read content now because files close after request finishes
            payloads.append({"name": f.filename, "content": f.read()})

    def bulk_task():
        for _, row in df.iterrows():
            send_email_logic(row['name'], row['email'], payloads, creds, cc)
            time.sleep(2)

    threading.Thread(target=bulk_task).start()
    return jsonify({"message": "Bulk process started."})


@app.route('/api/save-user', methods=['POST'])
def save_user():
    data = request.json
    email = data.get('email')
    password = data.get('app_password')
    name = data.get('display_name')
    if email and password:
        try:
            encrypted_pass = encrypt_password(password)
            conn = sqlite3.connect(DB_FILE)
            conn.execute("INSERT OR REPLACE INTO saved_users VALUES (?, ?, ?)", (email, encrypted_pass, name))
            conn.commit()
            conn.close()
            return jsonify({"message": "Saved"})
        except Exception as e:
            return jsonify({"message": str(e)}), 500
    return jsonify({"message": "Invalid data"}), 400


@app.route('/api/get-users', methods=['GET'])
def get_users():
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    users = conn.execute("SELECT email, display_name FROM saved_users").fetchall()
    conn.close()
    return jsonify([dict(u) for u in users])


@app.route('/api/logs', methods=['GET', 'DELETE'])
def manage_logs():
    conn = sqlite3.connect(DB_FILE)
    if request.method == 'DELETE':
        conn.execute("DELETE FROM activity_logs");
        conn.commit()
        return jsonify({"message": "Cleared"})
    conn.row_factory = sqlite3.Row
    logs = conn.execute("SELECT * FROM activity_logs ORDER BY id DESC").fetchall()
    return jsonify([dict(l) for l in logs])


if __name__ == '__main__':
    app.run(host='0.0.0.0', port=8000)