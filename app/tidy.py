"""Tidy Downloads: sort the loose files in your Downloads folder into folders by type, and put duplicates and old
installers aside, only after you say so, with Undo.

Nothing is ever deleted. Duplicates (the same content twice, found by size and then by a checksum) and installers older than
30 days go into a folder named "To delete (Jarvis)" inside Downloads, so you can look and empty it yourself.
Only files directly in Downloads are touched (not the folders in it), and never files changed in the last 10 minutes,
downloads still in progress, or hidden and system files.

    plan(folder, now)                 -> {"id", "folder", "items": [{"name", "to", "why", "group", "size"}], counts...}
    apply(plan, cleanup, log_path)    -> {"moved", "failed"}   (the moves are written to log_path for Undo)
    undo(log_path)                    -> {"moved_back", "failed"}
    command(text)                     -> {"do": "plan" | "undo"} | None
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import shutil
import time
from pathlib import Path

ASIDE = "To delete (Jarvis)"
CATEGORIES = [
    ("Documents", {"pdf", "doc", "docx", "odt", "rtf", "txt", "md", "xls", "xlsx", "csv", "ods", "ppt", "pptx", "odp", "epub", "pages", "key", "numbers"}),
    ("Images", {"jpg", "jpeg", "png", "gif", "webp", "bmp", "heic", "heif", "svg", "ico", "tif", "tiff", "raw", "psd", "avif"}),
    ("Videos", {"mp4", "mov", "mkv", "avi", "webm", "wmv", "m4v", "flv", "3gp"}),
    ("Music", {"mp3", "wav", "flac", "m4a", "ogg", "aac", "wma", "opus", "mid", "midi"}),
    ("Archives", {"zip", "rar", "7z", "tar", "gz", "tgz", "bz2", "xz", "iso", "img"}),
    ("Installers", {"exe", "msi", "msix", "msixbundle", "appx", "appxbundle"}),
    ("Code", {"py", "js", "ts", "html", "htm", "css", "json", "ipynb", "java", "c", "cpp", "h", "cs", "sh", "bat", "ps1", "xml", "yml", "yaml", "sql"}),
    ("3D and models", {"stl", "obj", "3mf", "gcode", "fbx", "blend", "glb", "gltf"}),
]
INSTALLERS = {"exe", "msi", "msix", "msixbundle", "appx", "appxbundle"}
PARTIAL = (".crdownload", ".part", ".partial", ".download", ".opdownload", ".tmp", ".!ut", ".aria2")
SKIP_NAMES = {"desktop.ini", "thumbs.db", ".ds_store"}
MIN_AGE = 600                  # files changed in the last 10 minutes are left alone
OLD_INSTALLER_DAYS = 30
MAX_FILES = 3000
HASH_LIMIT = 2 * 1024 ** 3     # bigger files are not compared
COPY_MARK = re.compile(r"(?:\s*\(\d{1,3}\)|\s*-\s*(?:copy|copie|kopie)(?:\s*\(\d{1,3}\))?|\s+copy(?:\s+\d{1,3})?)$", re.I)


def downloads_folder() -> Path:
    """The Downloads folder, also when it was moved to another drive (Windows knows where)."""
    if os.name == "nt":
        try:
            import ctypes
            from ctypes import wintypes

            class GUID(ctypes.Structure):
                _fields_ = [("a", wintypes.DWORD), ("b", wintypes.WORD), ("c", wintypes.WORD), ("d", ctypes.c_ubyte * 8)]
            guid = GUID(0x374DE290, 0x123F, 0x4565, (ctypes.c_ubyte * 8)(0x91, 0x64, 0x39, 0xC4, 0x92, 0x5E, 0x46, 0x7B))
            out = ctypes.c_wchar_p()
            if ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(guid), 0, None, ctypes.byref(out)) == 0:
                path = Path(out.value)
                ctypes.windll.ole32.CoTaskMemFree(out)
                if path.is_dir():
                    return path
        except Exception:
            pass
    return Path.home() / "Downloads"


def category(name: str) -> str | None:
    ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    return next((folder for folder, exts in CATEGORIES if ext in exts), None)


def _digest(path: Path) -> str | None:
    h = hashlib.sha256()
    try:
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(1024 * 1024), b""):
                h.update(chunk)
    except OSError:
        return None
    return h.hexdigest()


def _base(name: str) -> str:
    stem, dot, ext = name.rpartition(".")
    stem = stem if dot else name
    return COPY_MARK.sub("", stem).strip().lower()


def plan(folder: Path, now: float | None = None) -> dict:
    now = time.time() if now is None else now
    folder = Path(folder)
    files, skipped_new, skipped_busy = [], 0, 0
    try:
        with os.scandir(folder) as it:
            for entry in it:
                if len(files) >= MAX_FILES:
                    break
                name = entry.name
                try:
                    if not entry.is_file(follow_symlinks=False):
                        continue
                    st = entry.stat(follow_symlinks=False)
                except OSError:
                    continue
                if name.lower() in SKIP_NAMES or name.startswith(".") or name.startswith("~$"):
                    continue
                if os.name == "nt" and getattr(st, "st_file_attributes", 0) & 0x6:        # hidden or system
                    continue
                if name.lower().endswith(PARTIAL):
                    skipped_busy += 1
                    continue
                if now - st.st_mtime < MIN_AGE:
                    skipped_new += 1
                    continue
                files.append({"name": name, "size": st.st_size, "mtime": st.st_mtime})
    except OSError as exc:
        raise ValueError(f"I could not read {folder}: {exc.strerror or exc}") from exc
    names = {f["name"].lower() for f in files}
    files = [f for f in files if not any((f["name"] + p).lower() in names for p in PARTIAL)]

    # duplicates: same size, then the same checksum; the copy with the plainest name (then the oldest) is kept
    aside: dict[str, str] = {}
    by_size: dict[int, list[dict]] = {}
    for f in files:
        if 0 < f["size"] <= HASH_LIMIT:
            by_size.setdefault(f["size"], []).append(f)
    for group in by_size.values():
        if len(group) < 2:
            continue
        by_hash: dict[str, list[dict]] = {}
        for f in group:
            d = _digest(folder / f["name"])
            if d:
                by_hash.setdefault(d, []).append(f)
        for same in by_hash.values():
            if len(same) < 2:
                continue
            same.sort(key=lambda f: (bool(COPY_MARK.search(f["name"].rpartition(".")[0] or f["name"])), f["mtime"], len(f["name"])))
            for f in same[1:]:
                aside[f["name"]] = f"a copy of {same[0]['name']}"
    items = []
    for f in sorted(files, key=lambda f: f["name"].lower()):
        ext = f["name"].rsplit(".", 1)[-1].lower() if "." in f["name"] else ""
        if f["name"] in aside:
            items.append({"name": f["name"], "to": ASIDE, "why": aside[f["name"]], "group": "cleanup", "size": f["size"]})
        elif ext in INSTALLERS and now - f["mtime"] > OLD_INSTALLER_DAYS * 86400:
            days = int((now - f["mtime"]) // 86400)
            items.append({"name": f["name"], "to": ASIDE, "why": f"an installer from {days} days ago", "group": "cleanup", "size": f["size"]})
        else:
            to = category(f["name"])
            if to:
                items.append({"name": f["name"], "to": to, "why": "", "group": "sort", "size": f["size"]})
    counts: dict[str, int] = {}
    for i in items:
        if i["group"] == "sort":
            counts[i["to"]] = counts.get(i["to"], 0) + 1
    cleanup = [i for i in items if i["group"] == "cleanup"]
    return {"id": secrets.token_hex(6), "folder": str(folder), "at": now, "items": items, "counts": counts,
            "sort": sum(counts.values()), "cleanup": len(cleanup), "cleanup_bytes": sum(i["size"] for i in cleanup),
            "duplicates": sum(1 for i in cleanup if i["why"].startswith("a copy")), "old_installers": sum(1 for i in cleanup if i["why"].startswith("an installer")),
            "left": len(files) - len(items), "skipped_new": skipped_new, "busy": skipped_busy, "files": len(files)}


def _free_name(folder: Path, name: str) -> Path:
    target = folder / name
    if not target.exists():
        return target
    stem, dot, ext = name.rpartition(".")
    stem, ext = (stem, "." + ext) if dot else (name, "")
    for n in range(2, 1000):
        candidate = folder / f"{stem} ({n}){ext}"
        if not candidate.exists():
            return candidate
    raise OSError("no free name")


def apply(p: dict, cleanup: bool, log_path: Path | None) -> dict:
    folder = Path(p["folder"])
    moves, failed = [], []
    for item in p["items"]:
        if item["group"] == "cleanup" and not cleanup:
            continue
        src = folder / item["name"]
        try:
            st = src.stat()
            if st.st_size != item["size"] or not src.is_file():
                failed.append(item["name"])
                continue
            dest_dir = folder / item["to"]
            dest_dir.mkdir(exist_ok=True)
            dest = _free_name(dest_dir, item["name"])
            os.rename(src, dest)                                   # same folder tree: a rename, nothing is copied
            moves.append({"from": str(src), "to": str(dest)})
        except OSError:
            failed.append(item["name"])                            # open in another program, or gone
    if log_path is not None and moves:
        log_path.parent.mkdir(parents=True, exist_ok=True)
        log_path.write_text(json.dumps({"at": time.time(), "folder": str(folder), "moves": moves}, indent=1, ensure_ascii=False), encoding="utf-8")
    return {"moved": len(moves), "failed": failed, "aside": sum(1 for m in moves if Path(m["to"]).parent.name == ASIDE),
            "folders": sorted({Path(m["to"]).parent.name for m in moves})}


def last_tidy(log_path: Path) -> dict | None:
    try:
        d = json.loads(Path(log_path).read_text(encoding="utf-8"))
        return d if isinstance(d.get("moves"), list) and d["moves"] else None
    except (OSError, ValueError, AttributeError):
        return None


def undo(log_path: Path) -> dict:
    d = last_tidy(log_path)
    if not d:
        return {"moved_back": 0, "failed": [], "none": True}
    back, failed, made = 0, [], set()
    for m in reversed(d["moves"]):
        src, dest = Path(m["to"]), Path(m["from"])
        made.add(src.parent)
        try:
            if not src.is_file():
                failed.append(src.name)
                continue
            target = dest if not dest.exists() else _free_name(dest.parent, dest.name)
            os.rename(src, target)
            back += 1
        except OSError:
            failed.append(src.name)
    for folder in made:                                            # the folders the tidy made, when they are empty again
        try:
            if folder.parent == Path(d["folder"]) and not any(folder.iterdir()):
                folder.rmdir()
        except OSError:
            pass
    try:
        Path(log_path).unlink()
    except OSError:
        pass
    return {"moved_back": back, "failed": failed}


def size_text(n: int) -> str:
    for unit, div in (("GB", 1024 ** 3), ("MB", 1024 ** 2), ("KB", 1024)):
        if n >= div:
            return f"{n / div:.1f} {unit}".replace(".0 ", " ")
    return f"{n} bytes"


def summary(p: dict) -> str:
    if not p["sort"] and not p["cleanup"]:
        extra = f" ({p['skipped_new']} changed in the last 10 minutes are left alone for now)" if p["skipped_new"] else ""
        return f"Your Downloads folder is already tidy, sir: nothing loose to sort{extra}."
    parts = []
    if p["sort"]:
        parts.append(f"{p['sort']} file{'s' if p['sort'] != 1 else ''} to sort into " + ", ".join(f"{k} ({v})" for k, v in sorted(p["counts"].items(), key=lambda kv: -kv[1])))
    aside = []
    if p["duplicates"]:
        aside.append(f"{p['duplicates']} duplicate{'s' if p['duplicates'] != 1 else ''}")
    if p["old_installers"]:
        aside.append(f"{p['old_installers']} old installer{'s' if p['old_installers'] != 1 else ''}")
    if aside:
        parts.append(" and ".join(aside) + f" ({size_text(p['cleanup_bytes'])}) to put in “{ASIDE}”, where you can check them and delete them yourself")
    text = "In your Downloads, sir: " + "; ".join(parts) + "."
    if p["left"]:
        text += f" {p['left']} other file{'s stay where they are' if p['left'] != 1 else ' stays where it is'}."
    return text + " Nothing has moved yet: press Tidy now below if that suits you. Nothing is deleted, and Undo puts everything back."


ASK = re.compile(r"(?:tidy|clean|sort|organi[sz]e|tidy\s+up|clean\s+up|sort\s+out)(?:\s+up)?\s+(?:my\s+|the\s+)?downloads?(?:\s+folder)?(?:\s+up)?"
                 r"|(?:my\s+|the\s+)?downloads?(?:\s+folder)?\s+(?:is\s+(?:a\s+mess|messy|full)|needs\s+(?:a\s+)?(?:tidy|tidying|cleaning|clean(?:ing)?\s+up))"
                 r"|(?:range|trie|nettoie|organise)\s+(?:mes|le\s+dossier(?:\s+des)?)\s+t[ée]l[ée]chargements", re.I)
UNDO = re.compile(r"undo\s+(?:the\s+|my\s+)?(?:downloads?\s+)?(?:tidy|tidying|clean[- ]?up|sorting)(?:\s+of\s+my\s+downloads)?|put\s+my\s+downloads\s+back(?:\s+(?:how|as)\s+(?:they|it)\s+(?:were|was))?"
                  r"|annule\s+le\s+rangement(?:\s+des\s+t[ée]l[ée]chargements)?", re.I)


def command(text: str) -> dict | None:
    t = re.sub(r"^(?:(?:hey\s+)?jarvis[,!.:]?\s+)?(?:(?:can|could|would|will)\s+you\s+(?:please\s+)?|please\s+)?", "", (text or "").strip(), flags=re.I)
    t = re.sub(r"\s+(?:please|for\s+me)$", "", t.rstrip(" ?.!"), flags=re.I).strip()
    if UNDO.fullmatch(t):
        return {"do": "undo"}
    if ASK.fullmatch(t):
        return {"do": "plan"}
    return None
