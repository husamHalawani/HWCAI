"""Saving uploaded files safely: folders keep their relative paths, zips are extracted, no path escapes."""
import shutil
import zipfile
from pathlib import Path, PurePosixPath

from fastapi import HTTPException, UploadFile

from . import config

_SKIP_PARTS = {"__MACOSX", ".git", "node_modules", "__pycache__", ".venv", "venv"}


def safe_relpath(name: str) -> Path | None:
    """Turn a client-supplied path into a safe relative path, or None if it should be skipped."""
    parts = [p for p in PurePosixPath(name.replace("\\", "/")).parts if p not in ("", ".", "/")]
    if not parts or any(p == ".." for p in parts) or any(p in _SKIP_PARTS for p in parts):
        return None
    if ":" in parts[0]:  # drive letters
        return None
    return Path(*parts)


def _check_size(total: int) -> None:
    if total > config.MAX_UPLOAD_MB * 1024 * 1024:
        raise HTTPException(413, f"Upload is larger than {config.MAX_UPLOAD_MB} MB")


def save_uploads(files: list[UploadFile], dest: Path) -> int:
    """Write uploads under dest. Zip files are extracted in place. Returns the number of files saved."""
    dest.mkdir(parents=True, exist_ok=True)
    total = 0
    for upload in files:
        rel = safe_relpath(upload.filename or "")
        if rel is None:
            continue
        target = dest / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("wb") as out:
            while chunk := upload.file.read(1024 * 1024):
                total += len(chunk)
                _check_size(total)
                out.write(chunk)
        if target.suffix.lower() == ".zip":
            total += _extract_zip(target, target.parent)
            target.unlink()
    return sum(1 for p in dest.rglob("*") if p.is_file())


def _wrapper_dir(names: list[Path], stem: str) -> str | None:
    """The folder to strip when every entry sits inside one folder named like the zip ("hw.zip" -> "hw/")."""
    tops = {p.parts[0] for p in names if len(p.parts) > 1}
    if len(tops) == 1 and all(len(p.parts) > 1 for p in names):
        top = tops.pop()
        if top.lower() == stem.lower():
            return top
    return None


def _extract_zip(archive: Path, dest: Path) -> int:
    total = 0
    try:
        with zipfile.ZipFile(archive) as zf:
            entries = [(info, safe_relpath(info.filename)) for info in zf.infolist() if not info.is_dir()]
            entries = [(info, rel) for info, rel in entries if rel is not None]
            wrapper = _wrapper_dir([rel for _, rel in entries], archive.stem)
            for info, rel in entries:
                if wrapper is not None:
                    rel = Path(*rel.parts[1:])
                total += info.file_size
                _check_size(total)
                target = dest / rel
                target.parent.mkdir(parents=True, exist_ok=True)
                with zf.open(info) as src, target.open("wb") as out:
                    shutil.copyfileobj(src, out)
    except zipfile.BadZipFile:
        raise HTTPException(400, f"{archive.name} is not a valid zip file")
    return total


def list_files(root: Path) -> list[str]:
    if not root.exists():
        return []
    return sorted(p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file())


def submission_dir(submission_id: int) -> Path:
    return config.UPLOAD_DIR / str(submission_id)


def resource_dir(assignment_id: int) -> Path:
    return config.RESOURCE_DIR / str(assignment_id)
