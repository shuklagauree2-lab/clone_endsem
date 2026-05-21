import os
import smtplib
import csv
import re
import time

from dotenv import load_dotenv
from email.message import EmailMessage

load_dotenv()
EMAIL_ADD = os.getenv('USER_EMAIL')
EMAIL_PASSWORD = os.getenv('USER_PASSWORD')


def is_valid_email(email):
    pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
    return re.match(pattern, email) is not None


def send_email(to_email, subject, content, file_paths=None):
    msg = EmailMessage()
    msg['Subject'] = subject
    msg['From'] = EMAIL_ADD
    msg['To'] = to_email
    msg.set_content(content)

    if file_paths:
        for p in file_paths:
            if os.path.exists(p) and os.path.isfile(p):
                with open(p, 'rb') as f:
                    file_data = f.read()
                    file_name = os.path.basename(p)

                msg.add_attachment(
                    file_data,
                    maintype='application',
                    subtype='octet-stream',
                    filename=file_name
                )
                print(f' Attachment added: {file_name}')
            else:
                print(f'File not found at {p}')

    try:
        with smtplib.SMTP_SSL('smtp.gmail.com', 465) as smtp:
            smtp.login(EMAIL_ADD, EMAIL_PASSWORD)
            smtp.send_message(msg)
            print(' Email sent successfully!!!')

    except smtplib.SMTPAuthenticationError:
        print("Error: Login failed. Check App Password.")
    except smtplib.SMTPConnectError:
        print("Error: Network issue. Failed to connect to server.")
    except Exception as e:
        print(f" Error: {type(e).__name__} occurred.")


if __name__ == '__main__':
    success_list = []
    failed_list = []
    invalid_list = []

    print("Starting Stage 2")

    try:
        with open('recipients.csv', mode='r', encoding='utf-8') as file:
            reader = csv.DictReader(file)

            for row in reader:
                name = row['name']
                email = row['email']

                if not is_valid_email(email):
                    print(f" Skipping {name}: Invalid format ({email})")
                    invalid_list.append(f"{name} ({email})")
                    continue

                subject = f"Priority Update for {name}"
                body = f"Hi {name},\n\nThis is a personalized bulk email for the Stage 2 task."

                attachments = ['cvgauree.pdf', 'attachment2.jpg']

                print(f" Processing {name}...")
                try:
                    send_email(email, subject, body, file_paths=attachments)
                    success_list.append(f"{name} ({email})")
                except Exception:
                             failed_list.append(f"{name} ({email})")
            print(" Waiting 5 seconds for rate limiting...")
            time.sleep(5)

        with open('email_log.txt', 'w') as log:
            log.write("--- IITPL STAGE 2 AUTOMATION LOG ---\n")
            log.write(f"Date: {time.ctime()}\n")
            log.write(f"Total Success: {len(success_list)}\n")
            log.write(f"Total Invalid: {len(invalid_list)}\n\n")
            log.write("SUCCESSFUL RECIPIENTS:\n" + "\n".join(success_list) + "\n\n")
            log.write("INVALID RECIPIENTS:\n" + "\n".join(invalid_list))

        print(f"\n Task Complete! Audit report saved to 'email_log.txt'")

    except FileNotFoundError:
        print(" Error: 'recipients.csv' not found! Please create it in your project folder.")
