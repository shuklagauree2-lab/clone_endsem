import os
import smtplib
import csv
import re
import time
import schedule

from dotenv import load_dotenv
from email.message import EmailMessage

load_dotenv()
EMAIL_ADD = os.getenv('USER_EMAIL')
EMAIL_PASSWORD = os.getenv('USER_PASSWORD')


def is_valid_email(email):
    pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
    return re.match(pattern, email) is not None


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


def run_automation_task():
    print(f"\n [TRIGGERED] Starting Stage 4 Task: {time.ctime()}")
    success_list = []

    try:
        with open('template.html', 'r', encoding='utf-8') as f:
            template_str = f.read()
    except FileNotFoundError:
        print("Error: 'template.html' not found! Please create it.")
        return

    try:
        with open('recipients.csv', mode='r', encoding='utf-8') as file:
            reader = csv.DictReader(file)
            for row in reader:
                name = row['name']
                email = row['email']

                if not is_valid_email(email):
                    continue

                personalized_html = template_str.replace('{{name}}', name)

                subject = f"Technical Update for {name}"
                plain_body = f"Hi {name}, please use an HTML-compatible email client to view this message."

                send_email(
                    email,
                    subject,
                    plain_body,
                    personalized_html,
                    file_paths=['cvgauree.pdf' , 'attachments2.jpg']
                )

                success_list.append(f"{name} ({email})")
                time.sleep(2)

        with open('schedule_log.txt', 'a') as log:
            log.write(f"\n[{time.ctime()}] Stage 4 Run - Sent: {len(success_list)}")

    except FileNotFoundError:
        print("Error: 'recipients.csv' not found!")


if __name__ == '__main__':
    print(f" HTML Email Scheduler Active...")

    schedule.every().day.at("11:30").do(run_automation_task)
    schedule.every().saturday.at("12:49").do(run_automation_task)

    print(f"Waiting for tasks... Current Time: {time.strftime('%H:%M:%S')}")

    try:
        while True:
            schedule.run_pending()
            time.sleep(1)
    except KeyboardInterrupt:
        print("\n Scheduler stopped.")