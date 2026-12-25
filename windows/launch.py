"""Private portable desktop launcher. Run from the extracted package."""
from __future__ import annotations

import getpass
import json
import http.cookiejar
import urllib.error
import os
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
URL = "http://localhost:8000"
HEALTH = "http://127.0.0.1:8000/api/health"
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def local_health() -> bool:
    try:
        with OPENER.open(HEALTH, timeout=1) as response:
            return response.status == 200 and json.load(response) == {"status": "ok"}
    except (OSError, ValueError):
        return False


def port_available() -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as server:
        try:
            if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
                server.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            server.bind(("127.0.0.1", 8000))
            return True
        except OSError:
            return False


def validate_local_settings():
    # Prevent a reused developer config from connecting this package to a VPS/database.
    from friday.config import settings
    if settings.database_url != "sqlite:///./friday.db" or settings.origin != URL:
        raise RuntimeError("This portable launcher requires its own local SQLite database and localhost origin.")
    if settings.secure_cookie or settings.registration_open:
        raise RuntimeError("Use the private desktop configuration: public registration off, local cookies.")
    return settings


def set_up_owner(settings, *, smoke_test: bool = False) -> tuple[str, str] | None:
    from sqlalchemy import select
    from pwdlib import PasswordHash
    from friday import db
    email = settings.owner_email.strip().lower()
    with db.Session() as session:
        if session.scalar(select(db.User).where(db.User.email == email)):
            return
        print(f"Create the local FRIDAY owner account: {email}")
        if smoke_test:
            # Only used in the automated isolated smoke test; never in a user's package.
            import secrets
            password = secrets.token_urlsafe(24)
        else:
            password = getpass.getpass("Choose a NEW local password (12+ characters): ")
            repeated = getpass.getpass("Repeat password: ")
            if password != repeated or not 12 <= len(password) <= 128:
                raise RuntimeError("Passwords must match and be 12–128 characters.")
        session.add(db.User(email=email, password=PasswordHash.recommended().hash(password)))
        session.commit()
        print("Local owner created. This account is separate from the hosted FRIDAY account.")
    return (email, password) if smoke_test else None


def open_app() -> None:
    # Use the existing, installed Edge/Chrome in standalone window mode.
    if os.name == "nt":
        for base in (os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramFiles"),
                     os.environ.get("LOCALAPPDATA")):
            if not base:
                continue
            for relative in ("Microsoft/Edge/Application/msedge.exe", "Google/Chrome/Application/chrome.exe"):
                candidate = Path(base) / relative
                if candidate.is_file():
                    subprocess.Popen([str(candidate), "--app=" + URL])
                    return
    webbrowser.open(URL)


def stop(process: subprocess.Popen | None) -> None:
    if process is not None and process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=8)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


def main(*, smoke_test: bool = False) -> int:
    os.chdir(BACKEND)
    sys.path.insert(0, str(BACKEND))
    if not (ROOT / "frontend" / "dist" / "index.html").is_file():
        raise RuntimeError("Missing built FRIDAY interface. Extract the full package.")
    if not port_available():
        raise RuntimeError("Local port 8000 is already in use. Close the other server before starting FRIDAY.")
    config = BACKEND / ".env"
    if not config.exists():
        shutil.copyfile(ROOT / "windows" / "desktop.env.example", config)
    settings = validate_local_settings()
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], check=True)
    test_credentials = set_up_owner(settings, smoke_test=smoke_test)
    server = worker = None
    try:
        server = subprocess.Popen([sys.executable, "-m", "uvicorn", "friday.api:app",
                                   "--host", "127.0.0.1", "--port", "8000", "--no-access-log"])
        deadline = time.monotonic() + 45
        while time.monotonic() < deadline:
            if server.poll() is not None:
                raise RuntimeError("FRIDAY server exited during startup.")
            if local_health():
                break
            time.sleep(.25)
        else:
            raise RuntimeError("FRIDAY did not become ready within 45 seconds.")
        worker = subprocess.Popen([sys.executable, "-m", "friday.execution"])
        print("FRIDAY ready at " + URL, flush=True)
        if smoke_test:
            with OPENER.open(URL, timeout=5) as response:
                assert response.status == 200 and b"FRIDAY" in response.read()
            # Reject a missing owner session and do not issue any model request.
            try:
                OPENER.open(URL + "/api/me", timeout=5)
            except urllib.error.HTTPError as error:
                assert error.code == 401
            else:
                raise AssertionError("Unauthenticated owner endpoint did not reject request.")
            assert test_credentials is not None, "Smoke test requires a fresh disposable database."
            email, password = test_credentials
            jar = http.cookiejar.CookieJar()
            client = urllib.request.build_opener(urllib.request.ProxyHandler({}),
                                                  urllib.request.HTTPCookieProcessor(jar))
            headers = {"Content-Type": "application/json", "Origin": URL, "X-Friday-Request": "1"}
            login = urllib.request.Request(URL + "/api/auth/login",
                                             data=json.dumps({"email": email, "password": password}).encode(),
                                             headers=headers, method="POST")
            with client.open(login, timeout=5) as response:
                assert response.status == 200
                assert json.load(response)["email"] == email
            with client.open(URL + "/api/me", timeout=5) as response:
                assert json.load(response)["is_owner"] is True
            time.sleep(0.5)
            assert worker.poll() is None
            print("Health, frontend, authentication, protected endpoint and worker smoke checks passed.")
            return 0
        print("Keep this console open; press Ctrl+C to stop FRIDAY and its worker.")
        print("AI chat needs Ollama running locally with qwen2.5:1.5b. No model is bundled.")
        open_app()
        while server.poll() is None and worker.poll() is None:
            time.sleep(.5)
        raise RuntimeError("FRIDAY server or worker stopped. Close this console and restart.")
    except KeyboardInterrupt:
        print("\nStopping FRIDAY.")
        return 0
    finally:
        stop(worker)
        stop(server)


if __name__ == "__main__":
    try:
        # The test switch is intentionally not accessible from the user launcher.
        sys.exit(main())
    except (OSError, RuntimeError, subprocess.CalledProcessError) as error:
        print(f"FRIDAY: {error}", file=sys.stderr)
        sys.exit(1)
