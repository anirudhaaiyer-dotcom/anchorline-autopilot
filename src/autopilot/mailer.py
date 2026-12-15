"""Outbound mail. One recipient only: REPORT_TO. There is no `to` argument on purpose."""
import os
import smtplib
import ssl
from email.message import EmailMessage

from . import logs, runtime


class MailRefused(Exception):
    pass


def build(subject: str, text: str, html: str | None = None) -> EmailMessage:
    to, frm = os.environ.get("REPORT_TO", "").strip(), os.environ.get("BOT_GMAIL_ADDRESS", "").strip()
    if not to or not frm:
        raise MailRefused("REPORT_TO or BOT_GMAIL_ADDRESS not set")
    m = EmailMessage()
    m["From"], m["To"], m["Subject"] = frm, to, ("[HALTED] " if runtime.halted() else "") + subject
    m.set_content(text)
    if html:
        m.add_alternative(html, subtype="html")
    return m


def send(subject: str, text: str, html: str | None = None, transport=None) -> None:
    m = build(subject, text, html)
    if transport is None:
        pw = os.environ.get("BOT_GMAIL_APP_PASSWORD", "")
        if not pw:
            raise MailRefused("BOT_GMAIL_APP_PASSWORD not set")

        def transport(msg):
            with smtplib.SMTP_SSL("smtp.gmail.com", 465, context=ssl.create_default_context(), timeout=30) as s:
                s.login(msg["From"], pw)
                s.send_message(msg)
    transport(m)
    logs.log("mail_sent", subject=subject[:120], kind="outbound")
