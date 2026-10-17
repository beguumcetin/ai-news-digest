"""Sends the digest through Gmail SMTP (requires a Google "App Password", not the account password)."""

import os
import smtplib
import ssl
from email.message import EmailMessage


def send_email(subject: str, html_body: str, text_body: str) -> None:
    user = os.environ.get("SMTP_USER")
    password = os.environ.get("SMTP_PASSWORD")
    recipient = os.environ.get("MAIL_TO") or user
    if not user or not password:
        raise RuntimeError("SMTP_USER / SMTP_PASSWORD .env dosyasında tanımlı değil.")

    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = f"AI Haber Bülteni <{user}>"
    message["To"] = recipient
    message.set_content(text_body)
    message.add_alternative(html_body, subtype="html")

    host = os.environ.get("SMTP_HOST", "smtp.gmail.com")
    port = int(os.environ.get("SMTP_PORT", "465"))
    with smtplib.SMTP_SSL(host, port, context=ssl.create_default_context()) as server:
        server.login(user, password.replace(" ", ""))
        server.send_message(message)
