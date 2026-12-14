"""Run a teacher's test command against a student's files.

docker mode: the files are copied into a fresh container that has no network, limited memory and
CPU, and is removed afterwards. Copying (docker cp) instead of bind-mounting means this also works
when the backend itself runs inside a container that talks to the host's Docker daemon.

local mode: a plain subprocess in a temp copy of the files. Only for development on trusted code.
"""
import os
import shutil
import signal
import subprocess
import tempfile
import uuid
from dataclasses import dataclass
from pathlib import Path

from .. import config

MAX_OUTPUT = 20_000


@dataclass
class RunResult:
    exit_code: int
    output: str
    timed_out: bool


def _trim(text: str) -> str:
    if len(text) <= MAX_OUTPUT:
        return text
    return text[: MAX_OUTPUT // 2] + "\n... [output trimmed] ...\n" + text[-MAX_OUTPUT // 2 :]


def prepare_workdir(submission: Path, resources: Path | None) -> Path:
    """Copy the student's files, then the teacher's resource files on top, into a temp folder."""
    work = Path(tempfile.mkdtemp(prefix="hwcai-"))
    shutil.copytree(submission, work, dirs_exist_ok=True)
    if resources is not None and resources.exists():
        shutil.copytree(resources, work, dirs_exist_ok=True)
    return work


def run(command: str, workdir: Path, image: str | None = None, timeout: int = 60) -> RunResult:
    if config.SANDBOX_MODE == "docker":
        return _run_docker(command, workdir, image or config.SANDBOX_DEFAULT_IMAGE, timeout)
    if config.SANDBOX_MODE == "local":
        return _run_local(command, workdir, timeout)
    raise RuntimeError(f"Unknown SANDBOX_MODE {config.SANDBOX_MODE!r}")


def _kill_tree(proc: subprocess.Popen) -> None:
    """Kill the shell and everything it started, so no child keeps the output pipe open."""
    if os.name == "nt":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True)
    else:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass


def _run_local(command: str, workdir: Path, timeout: int) -> RunResult:
    group = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt" else {"start_new_session": True}
    proc = subprocess.Popen(
        command,
        shell=True,
        cwd=workdir,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        errors="replace",
        **group,
    )
    try:
        out, _ = proc.communicate(timeout=timeout)
        return RunResult(proc.returncode, _trim(out or ""), False)
    except subprocess.TimeoutExpired:
        _kill_tree(proc)
        try:
            out, _ = proc.communicate(timeout=10)
        except subprocess.TimeoutExpired:
            out = ""
        return RunResult(-1, _trim((out or "") + f"\n[timed out after {timeout}s]"), True)


def _docker(*args: str, timeout: int = 120) -> subprocess.CompletedProcess:
    return subprocess.run(["docker", *args], capture_output=True, text=True, timeout=timeout, errors="replace")


def _run_docker(command: str, workdir: Path, image: str, timeout: int) -> RunResult:
    name = f"hwcai-{uuid.uuid4().hex[:12]}"
    create = _docker(
        "create",
        "--name", name,
        "--network", "none",
        "--memory", config.SANDBOX_MEMORY,
        "--cpus", config.SANDBOX_CPUS,
        "--pids-limit", "256",
        "--security-opt", "no-new-privileges",
        "--workdir", "/work",
        image,
        "sh", "-c", command,
    )
    if create.returncode != 0:
        return RunResult(-1, f"Could not create sandbox container:\n{create.stderr}", False)
    try:
        cp = _docker("cp", f"{workdir}/.", f"{name}:/work")
        if cp.returncode != 0:
            return RunResult(-1, f"Could not copy files into sandbox:\n{cp.stderr}", False)
        try:
            proc = _docker("start", "-a", name, timeout=timeout)
            return RunResult(proc.returncode, _trim(proc.stdout + proc.stderr), False)
        except subprocess.TimeoutExpired:
            return RunResult(-1, f"[timed out after {timeout}s]", True)
    finally:
        _docker("rm", "-f", name)
