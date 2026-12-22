import logging
import smtplib
from abc import ABC, abstractmethod
from email.message import EmailMessage

from app.exceptions import EmailDeliveryError

log = logging.getLogger("signsafe.email")


class EmailSender(ABC):
    """Strategy interface: OtpService only knows `send`, never SMTP or console."""

    @abstractmethod
    def send(self, to: str, subject: str, body: str) -> None: ...


class SmtpEmailSender(EmailSender):
    def __init__(self, host: str, port: int, sender: str) -> None:
        self.host, self.port, self.sender = host, port, sender

    def send(self, to, subject, body):
        msg = EmailMessage()
        msg["From"], msg["To"], msg["Subject"] = self.sender, to, subject
        msg.set_content(body)
        try:
            with smtplib.SMTP(self.host, self.port, timeout=10) as smtp:
                smtp.send_message(msg)
        except (OSError, smtplib.SMTPException) as exc:
            log.error("SMTP delivery failed: %s", exc)
            raise EmailDeliveryError() from exc


class ConsoleEmailSender(EmailSender):
    def send(self, to, subject, body):
        log.warning("EMAIL to=%s subject=%s\n%s", to, subject, body)
        print(f"\n--- EMAIL to {to}: {subject}\n{body}\n---", flush=True)
