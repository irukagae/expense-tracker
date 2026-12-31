from email.message import EmailMessage
from pathlib import Path

import aiosmtplib
from fastapi.templating import Jinja2Templates

from config import settings


templates = Jinja2Templates(directory=str(Path(__file__).parent / "templates"))


async def send_email(
    to_email: str,
    subject: str,
    plain_text: str,
    html_content: str | None = None,
):
    message = EmailMessage()
    message["From"] = settings.mail_from
    message["To"] = to_email
    message["Subject"] = subject
    message.set_content(plain_text)

    if html_content:
        message.add_alternative(html_content, subtype="html")

    await aiosmtplib.send(
        message,
        hostname=settings.mail_server,
        port=settings.mail_port,
        username=settings.mail_username or None,
        password=settings.mail_password.get_secret_value() or None,
        start_tls=settings.mail_use_tls,
    )


async def send_password_reset_email(to_email: str, username: str, token: str):
    reset_url = f"{settings.frontend_url.rstrip('/')}/reset-password?token={token}"

    template = templates.env.get_template("email/password_reset.html")
    html_content = template.render(reset_url=reset_url, username=username)

    plain_text = (
        f"Hi {username},\n\n"
        "Use this link to set a new password for your Expense Tracker account:\n"
        f"{reset_url}\n\n"
        f"This link expires in {settings.reset_token_expire_minutes} minutes.\n"
        "If you didn't request a password reset, you can ignore this email.\n\n"
        "Expense Tracker"
    )

    await send_email(
        to_email=to_email,
        subject="Reset your password - Expense Tracker",
        plain_text=plain_text,
        html_content=html_content,
    )