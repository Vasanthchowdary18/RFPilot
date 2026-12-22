"""Run against a disposable local database with no hosted LLM calls."""
import os
import subprocess
import sys
import time
from pathlib import Path

import httpx

root = Path(__file__).resolve().parents[1]
port = int(os.getenv("EVAL_MONGO_PORT", "27017"))
url = "http://127.0.0.1:18081"
env = dict(os.environ, APP_ENV="evaluation", MONGODB_URL=f"mongodb://127.0.0.1:{port}/?directConnection=true",
           MONGODB_DB_NAME="rfpilot_eval", REDIS_URL="redis://127.0.0.1:6379/14",
           JWT_SECRET_KEY=os.urandom(32).hex(), GEMINI_API_KEY="", GROQ_API_KEY="", API_BASE=url)
subprocess.run([sys.executable, "scripts/create_indexes.py"], cwd=root, env=env, check=True)
api = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app", "--port", "18081"],
                       cwd=root / "backend", env=env)
try:
    for _ in range(90):
        if api.poll() is not None:
            raise RuntimeError("API startup failed")
        try:
            if httpx.get(url + "/api/v1/health").is_success:
                break
        except httpx.ConnectError:
            pass
        time.sleep(1)
    else:
        raise TimeoutError("API not ready")
    subprocess.run([sys.executable, "eval/run_eval.py"], cwd=root, env=env, check=True)
finally:
    api.terminate()
    api.wait()
