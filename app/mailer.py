"""Sends the digest through Gmail SMTP (requires a Google "App Password", not the account password)."""

import os
import smtplib
import ssl
from email.message import EmailMessage


def _credentials() -> tuple[str, str]:
    user = os.environ.get("SMTP_USER", "").strip()
    # App passwords are shown as "abcd efgh ijkl mnop"; Gmail expects them without spaces
    password = "".join(os.environ.get("SMTP_PASSWORD", "").split())
    if not user or not password:
        raise RuntimeError("SMTP_USER / SMTP_PASSWORD .env dosyasında tanımlı değil.")
    return user, password


def _connect() -> smtplib.SMTP_SSL:
    host = os.environ.get("SMTP_HOST", "smtp.gmail.com")
    port = int(os.environ.get("SMTP_PORT", "465"))
    return smtplib.SMTP_SSL(host, port, context=ssl.create_default_context(), timeout=30)


def check_login() -> None:
    """Reports the credential format (never the values) and tries to log in."""
    user, password = _credentials()
    print(f"SMTP_USER: {len(user)} karakter, '@' içeriyor: {'@' in user}, "
          f"ASCII: {user.isascii()}, alan adı: {user.rpartition('@')[2] or '-'}")
    print(f"SMTP_PASSWORD: {len(password)} karakter (16 olmalı), "
          f"sadece harf: {password.isalpha()}, ASCII: {password.isascii()}")
    with _connect() as server:
        server.login(user, password)
    print("Gmail girişi BAŞARILI")


def send_email(subject: str, html_body: str, text_body: str) -> None:
    user, password = _credentials()
    recipient = os.environ.get("MAIL_TO", "").strip() or user

    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = f"AI Haber Bülteni <{user}>"
    message["To"] = recipient
    message.set_content(text_body)
    message.add_alternative(html_body, subtype="html")

    with _connect() as server:
        server.login(user, password)
        server.send_message(message)
