#!/bin/bash
# לחיצה כפולה: מתקין בפעם הראשונה, ואז מפעיל. עם פרמטר, למשל: ./start.command text
set -e
cd "$(dirname "$0")"
export PATH="/opt/homebrew/bin:$HOME/.homebrew/bin:/usr/local/bin:$PATH"
if [ ! -f .venv/ready ]; then
  PY=""
  for v in 3.12 3.11 3.13; do command -v "python$v" >/dev/null && PY="python$v" && break; done
  if [ -z "$PY" ]; then echo "צריך Python 3.11 עד 3.13. להתקנה: brew install python@3.12"; exit 1; fi
  echo "התקנה ראשונה, זה לוקח כמה דקות"
  "$PY" -m venv .venv
  .venv/bin/pip install --upgrade pip -q
  .venv/bin/pip install -r requirements.txt
  touch .venv/ready
fi
if [ ! -f .venv/ready-mac-1 ]; then  # הדמות בפינת המסך צריכה את PyObjC
  .venv/bin/pip install -q -r requirements.txt
  touch .venv/ready-mac-1
fi
if [ "$(uname -s)" = Darwin ] && ! .venv/bin/python -c 'import Quartz' >/dev/null 2>&1; then
  echo "מתקין תמיכה בצבעים ואנימציה של macOS"
  .venv/bin/pip install pyobjc-framework-Quartz
fi
if [ "$(uname -s)" = Darwin ] && ! .venv/bin/python -c 'import ApplicationServices' >/dev/null 2>&1; then
  echo "מתקין את הגישה לאלמנטים על המסך בשביל המשחק"
  .venv/bin/pip install pyobjc-framework-ApplicationServices
fi
if ! .venv/bin/python -c 'import claude_agent_sdk' >/dev/null 2>&1; then
  echo "מתקין את החיבור למצב קוד"
  .venv/bin/pip install 'claude-agent-sdk==0.2.205'
fi
case "$1" in free|cheap|voices) NEED_FREE=1;; esac
grep -qE '^VOICE=(kokoro|smoky)' .env 2>/dev/null && NEED_FREE=1
if [ -n "$NEED_FREE" ] && [ ! -f .venv/ready-free-2 ]; then
  echo "מתקין את הקול החינמי"
  .venv/bin/pip install -q -r requirements-free.txt
  touch .venv/ready-free-2
fi
[ -f .env ] || { cp .env.example .env; chmod 600 .env; echo "נוצר קובץ .env. שם מדביקים את המפתח של OpenAI"; }
exec .venv/bin/python -m jackie "$@"
