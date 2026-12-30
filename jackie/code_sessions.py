"""One JSON bookmark, not conversation history. Claude keeps the actual chat."""
import json
import os
import tempfile
import time
from pathlib import Path

FILE = "last-code-session.json"
TTL_S = 6 * 60 * 60


def load(folder, now=None):
    path = Path(folder) / FILE
    try:
        saved = json.loads(path.read_text("utf-8"))
        used = saved["last_used"]
        if (saved["backend"] != "claude" or not isinstance(saved["session"], str) or not saved["session"]
                or not isinstance(saved["project"], str) or not Path(saved["project"]).is_absolute()
                or isinstance(used, bool) or not isinstance(used, (int, float))
                or not 0 <= (time.time() if now is None else now) - used < TTL_S):
            raise ValueError("Invalid or expired bookmark")
        return {"backend": saved["backend"], "session": saved["session"], "project": saved["project"],
                "last_used": used, "expires_at": used + TTL_S}
    except FileNotFoundError:
        return None
    except (ValueError, KeyError, TypeError):
        path.unlink(missing_ok=True)
        return None


def save(folder, backend, project, session, last_used):
    if not session or not 0 <= time.time() - last_used < TTL_S:
        return
    path = Path(folder) / FILE
    saved = {"backend": backend, "session": session, "project": str(Path(project).resolve()), "last_used": last_used}
    # A private, atomic write keeps a crash from truncating the previous bookmark.
    fd, name = tempfile.mkstemp(prefix=f".{FILE}.", dir=path.parent)
    tmp = Path(name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as file:
            json.dump(saved, file, ensure_ascii=False)
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)
