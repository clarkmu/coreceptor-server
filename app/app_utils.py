import tarfile
import zipfile
import tempfile
import os
from email.message import EmailMessage
from aiosmtplib import SMTP
from typing import Tuple
import shutil

def compress_directory(data_dir: str, results_format: str, job_id: str) -> Tuple[bytes, str, str, str]:
    # Move the data dir from ./data/{id} to ./data/{job_id}
    parent_dir = os.path.dirname(data_dir)
    new_data_dir = os.path.join(parent_dir, job_id)

    if os.path.exists(new_data_dir):
        shutil.rmtree(new_data_dir)
    shutil.move(data_dir, new_data_dir)

    if results_format == "tar":
        filename = f"{job_id}.tar.gz"
        with tempfile.NamedTemporaryFile(suffix=".tar.gz", delete=False) as tmp:
            with tarfile.open(tmp.name, "w:gz") as tar:
                tar.add(new_data_dir, arcname=job_id)
            with open(tmp.name, "rb") as f:
                content = f.read()
        os.remove(tmp.name)
        return content, "application", "gzip", filename
    else:
        filename = f"{job_id}.zip"
        with tempfile.NamedTemporaryFile(suffix=".zip", delete=False) as tmp:
            with zipfile.ZipFile(tmp.name, 'w', zipfile.ZIP_DEFLATED) as zipf:
                for root, _, files in os.walk(new_data_dir):
                    for file in files:
                        full_path = os.path.join(root, file)
                        arcname = os.path.relpath(full_path, start=parent_dir)
                        zipf.write(full_path, arcname)
            with open(tmp.name, "rb") as f:
                content = f.read()
        os.remove(tmp.name)
        return content, "application", "zip", filename

async def send_email(message: EmailMessage):
    if os.environ.get("DEV_ENV"):
        print(f"[DEV MODE] Skipping email to {message['To']}")
        return

    # SMTP config from env
    SMTP_HOST = os.getenv("SMTP_HOST", "smtp.example.com")
    SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
    SMTP_USER = os.getenv("SMTP_USER", "")
    SMTP_PASS = os.getenv("SMTP_PASS", "")

    smtp = SMTP(hostname=SMTP_HOST, port=SMTP_PORT, start_tls=True)
    await smtp.connect()
    if SMTP_USER and SMTP_PASS:
        await smtp.login(SMTP_USER, SMTP_PASS)
    await smtp.send_message(message)
    await smtp.quit()

async def send_confirmation(email: str, id_: str, results_format: str = "zip", job_id: str = "job"):
    data_dir = f"./data/{id_}"

    content, maintype, subtype, filename = compress_directory(data_dir, results_format, job_id)

    SMTP_FROM = os.getenv("SMTP_FROM", "noreply@example.com")

    message = EmailMessage()
    message["From"] = SMTP_FROM
    message["To"] = email
    message["Subject"] = f"Submission Received - ID {id_}"
    message.set_content(
        f"Your submission for ID {id_} has been processed.\nOutput is attached as a {results_format} file."
    )
    message.add_attachment(content, maintype=maintype, subtype=subtype, filename=filename)

    await send_email(message)


async def send_failure(email: str, id_: str):
    if os.environ.get("DEV_ENV"):
        print(f"[DEV MODE] Skipping failure email to {email}")
        return

    SMTP_FROM = os.getenv("SMTP_FROM", "noreply@example.com")

    message = EmailMessage()
    message["From"] = SMTP_FROM
    message["To"] = email
    message["Subject"] = f"Submission Failed - ID {id_}"
    message.set_content(
        f"Unfortunately, your submission for ID {id_} failed to process. Please try again later."
    )

    await send_email(message)