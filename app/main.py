from fastapi import FastAPI, UploadFile, Form
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import EmailStr
from app_utils import send_confirmation, send_failure
import os
import shutil
import asyncio
import subprocess
import re
import uuid

accepted_extensions = (".fasta", ".fa", ".txt")

app = FastAPI()
queue = asyncio.Queue()
# os.makedirs("data", exist_ok=True)

dev_mode = os.getenv("DEV_ENV") == "1"

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"] if dev_mode else ["https://primer-id.org","https://primer-id.com"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# In-memory submission registry: { id: (email, results_format, job_id) }
submissions = {}

def sanitize(name: str) -> str:
    """Sanitize job_id for safe filenames and paths."""
    return re.sub(r"[^a-zA-Z0-9_\-]", "_", name)

@app.on_event("startup")
async def startup_event():
    asyncio.create_task(worker())

@app.get("/")
async def root():
    return {"message": "✅ Server running"}

@app.post("/submit")
async def submit(
    job_id: str = Form(...),
    email: EmailStr = Form(...),
    results_format: str = Form("zip"),
    files: list[UploadFile] = Form(...)
):
    id = str(uuid.uuid4())

    if job_id == "":
        job_id = f"coreceptor_{id}"

    job_dir = f"./data/{id}"

    if os.path.exists(job_dir):
        shutil.rmtree(job_dir, ignore_errors=True)

    os.makedirs(job_dir, exist_ok=True)

    for file in files:
        with open(os.path.join(job_dir, file.filename), "wb") as f:
            shutil.copyfileobj(file.file, f)

    submissions[id] = (email, results_format, job_id)
    await queue.put(id)

    return JSONResponse({"status": "queued", "id": id, "job_id": job_id})

@app.get("/jobs/{key}")
async def list_jobs(key: str):
    if key != os.getenv("API_KEY"):
        return {"error": "unauthorized"}

    return {
        id_: {
            "email": email,
            "results_format": results_format,
            "job_id": job_id
        }
        for id_, (email, results_format, job_id) in submissions.items()
    }

@app.get("/health", tags=["health"])
async def health_check():
    return {"status": "ok"}

async def worker():
    while True:
        id_ = await queue.get()
        await run_script_once(id_)
        queue.task_done()

async def run_script_once(id_):
    email, results_format, job_id = submissions.get(id_, ("unknown@example.com", "zip", "job"))
    job_dir = f"./data/{id_}"

    try:
        print(f"Starting coreceptor runs for ID {id_} (job_id: {job_id})")

        log_path = os.path.join(job_dir, "processing.log")
        os.makedirs(os.path.dirname(log_path), exist_ok=True)

        with open(log_path, "a") as log_file:
            for filename in os.listdir(job_dir):
                filepath = os.path.join(job_dir, filename)
                if os.path.isfile(filepath) and filename.lower().endswith(accepted_extensions):
                    print(f"Running coreceptor.py on {filename}")
                    subprocess.run(
                        ["python3", "coreceptor.py", filepath],
                        stdout=log_file,
                        stderr=subprocess.STDOUT,
                        check=True
                    )

        print(f"Completed job {job_id} (ID: {id_})")
        safe_job_id = sanitize(job_id)
        await send_confirmation(email, id_, results_format, safe_job_id)
        # shutil.rmtree(job_dir, ignore_errors=True)

    except subprocess.CalledProcessError as e:
        print(f"Failed during processing of job {job_id} (ID: {id_})")
        await send_failure(email, job_id)
