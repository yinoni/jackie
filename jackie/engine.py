"""ההחלטות של ג'קי: למי לענות, מה אפשר לענות מיד, ומה עובר למוח."""
import base64
import datetime as dt
import random
import re
import subprocess
import threading
import time

from .addressing import Address, classify, is_name, only_name, strip_name
from . import code_sessions, context
from .brain import COPIED, TRACK, TRACKED, clean, error_code, sentences
from .hebrew import normalize

FOLLOW_UP_S = 8
FILLER_AFTER_S = 2.5  # אם גם אחרי הפתיח עוד אין תשובה
SILENT_OPENER = 0.25   # באיזה חלק מהשאלות הוא רק עושה פרצוף חושב
SLEEP_AFTER_S = 180
LOOK_S = 30  # כמה זמן צילום מסך מחכה לשאלה
LOOK_WAIT_S = 5  # אחרי 👀: כמה זמן מחכים שיתחילו לדבר, לפני שהוא מגיב לבד
LOOK_ASK = "תגיד מה אתה רואה"
FILES_ASK = "תגיד בקצרה מה יש בקבצים"
HISTORY_MAX, HISTORY_KEEP = 20, 8
RESTART_FILE, RESTART_TTL_S = "restart.enc", 120  # מצב שעובר ריסטארט; ישן מזה = התרסקות, לא ריסטארט
MOOD_HOLD_S = 2.5  # כמה הפרצוף נשאר אחרי שסיים לדבר
JOIN_S = 2.5

_LEAD = r"^(?:(?:אז|נו|יאללה|טוב|רגע|אוקיי|אחי|וואלה|בבקשה) )*"
DANGER = re.compile(r"(?:כאב(?:ים)? בחזה|לא יכול(?:ה)? לנשום|(?:אני|אנחנו) (?:מתעלפ|עומדת? להתעלף)|(?:עשיתי|עשינו|הייתה|היתה) תאונה)")
TIRED = re.compile(r"(?<!לא )\b(?:עייף|עייפה|עייפות|נרדם|נרדמת|גמור מעייפות|העיניים (?:שלי )?נעצמות|נעצמות לי)\b")
SMALL = [
    ("not_you", re.compile(_LEAD + r"לא (?:דיברתי|דברתי|דיברנו) (?:איתך|אליך)")),
    ("quiet", re.compile(_LEAD + r"(?:שקט|שתוק|תשתוק|די|מספיק|עצור|תפסיק|סתום)(?: (?:רגע|כבר|לדבר))?$")),
    ("never_mind", re.compile(_LEAD + r"(?:תשכח מזה|עזוב|לא משנה|תעזוב)$")),
    ("whats_up", re.compile(_LEAD + r"(?:מה (?:קורה|נשמע|המצב|שלומך|הולך)|מה איתך)(?: (?:אחי|איתך|היום))?$")),
    ("thanks", re.compile(_LEAD + r"(?:תודה|תודה רבה|תודה אחי|אלוף|מלך)$")),
    ("who_are_you", re.compile(_LEAD + r"מי אתה(?: בכלל)?$")),
    ("good_night", re.compile(_LEAD + r"לילה טוב$")),
    ("bye", re.compile(_LEAD + r"(?:ביי|להתראות|הגענו|יאללה ביי)$")),
]
TIME = re.compile(_LEAD + r"(?:מה השעה|מה השעה עכשיו)$")
RECALL = re.compile(_LEAD + r"מה אתה (?:זוכר|יודע) (?:עליי|עלי)$")
REMEMBER = re.compile(_LEAD + r"תזכור(?: (.*))?$")
FORGET = re.compile(_LEAD + r"(?:תשכח|תמחק)(?: (.*))?$")
UNFINISHED = set("ש של כי אם עם את על אל או אבל וגם כדי בגלל שאני שזה תזכור תשכח תגיד כמו בלי אז לא".split())
YES_DELETE = re.compile(r"^כן\b.*\bתמחק")
PLAY = re.compile(_LEAD + r"(?:בוא|בואו|יאללה) (?:נשחק|לשחק)(?: (?:משהו|קצת|במשחק))?"
                  r"(?: (?:ב|במשחק )?(?P<game>מרוץ(?: מכוניות)?|מכוניות|יריות))?$")
GAMES = {"מרוץ": "race", "מכוניות": "race", "יריות": "shooter"}
STOP_PLAY = re.compile(_LEAD + r"(?:די|מספיק|תעצור|עצור|תפסיק|סיימנו)(?: (?:לשחק|את המשחק|עם המשחק|משחק))$")


class Engine:
    def __init__(self, cfg, memory, metrics, speaker, brain=None, clock=time.monotonic):
        self.cfg, self.memory, self.metrics = cfg, memory, metrics
        self.speaker, self.brain, self.clock = speaker, brain, clock
        self.cancel = threading.Event()
        self.code_mode = False
        self.coding_agent = None
        self._retired_agents = []
        self.code_voice_cancel = threading.Event()
        self._mode_lock = threading.RLock()
        self.busy = False
        self.history: list[dict] = []
        self.guests = False
        self.hearing = False   # מישהו מדבר עכשיו
        self.addressed = False  # ונראה שאל ג'קי
        self.state = "awake"
        self.mood = None
        self.mood_until = 0.0
        self.moods = {f["name"]: key for key, f in cfg.faces["faces"].items()}
        self.cues = [(mood, re.compile(r"(?<!\w)[ולבשמהכ]{0,2}(?:" + "|".join(map(re.escape, words)) + r")(?!\w)"))
                     for mood, words in cfg.faces["cues"].items()]
        self.open_until = 0.0
        self.held = False          # מחזיקים עכשיו את מקש הדיבור
        self.hold_at = 0.0         # מתי התחילה ההחזקה האחרונה, בשעון monotonic
        self.hold_pending = False  # ההחזקה עוד לא נקלטה בלולאת ההאזנה
        self.last_active = clock()
        self.nudge_at = None
        self.confirm_forget_all = False
        self.last_said = ""      # המשפט האחרון שנאמר לג'קי, בשביל "תזכור את זה"
        self.last_saved = None
        self.pending = ("", 0.0)  # משפט שנגמר רגע לפני "ג'קי?". בזיכרון בלבד, לשניות
        self._last_pick: dict[str, str] = {}
        self.seen, self.seen_at = None, 0.0  # צילום מסך או קבצים שמחכים לשאלה הבאה
        self.seen_ask, self.seen_keep = LOOK_ASK, False
        self.clipboard = lambda text: subprocess.run(["pbcopy"], input=text.encode(), check=True)
        self.screenshot = None  # מחזיר jpeg של המסך, או None. מחובר רק כשג'קי רץ על המק
        self.last_code_session()  # discard an expired bookmark on launch
        self.restart_requested = False
        self.restored = False
        self.play = None  # "start" או "stop": מחכה שהחלון של ג'קי יאסוף את הבקשה
        self.game_choice = None  # "race" או "shooter" כשביקשו משחק מסוים, None = לפתוח את תפריט המשחקים

    def enter_code(self, project, backend="claude", resume=None):
        from .coding_agent import create_connector

        with self._mode_lock:
            if self.busy or self.code_mode or self.guests:
                raise RuntimeError("Finish the current turn/session first")
            agent = create_connector(backend)
            agent.on_session = lambda session, used: self._save_code_session(agent, backend, session, used)
            agent.connect(project, resume=resume) if resume else agent.connect(project)
            self.coding_agent, self.code_mode = agent, True
            self.seen = None  # never leak pending normal-mode attachments into a coding session
            self.nudge_at = None
            self.open_until = 0.0

    def _save_code_session(self, agent, backend, session, used):
        with self._mode_lock:
            if agent is self.coding_agent:  # ignore a late callback from a closed/replaced agent
                code_sessions.save(self.cfg.data, backend, agent.project, session, used)

    def last_code_session(self):
        with self._mode_lock:
            return code_sessions.load(self.cfg.data)

    def resume_last_code(self, expected_session=None):
        saved = self.last_code_session()
        if not saved or (expected_session is not None and saved["session"] != expected_session):
            raise ValueError("הסשן הקודם פג תוקף או הוחלף. אפשר להתחיל סשן חדש.")
        self.enter_code(saved["project"], saved["backend"], resume=saved["session"])

    def leave_code(self):
        with self._mode_lock:
            if self.busy:
                raise RuntimeError("Stop the current task before ending the session")
            if self.coding_agent:
                self.coding_agent.close()
                self._retired_agents.append(self.coding_agent)
            self.code_mode = False
            self.seen = None
            self.open_until = 0.0

    def mute_code_voice(self):
        self.code_voice_cancel.set()
        mute = getattr(self.speaker, "mute", None)
        if mute:
            mute()

    def stop_code_task(self):
        self.cancel.set()
        self.mute_code_voice()
        if self.coding_agent:
            self.coding_agent.interrupt()

    def close(self):
        self.stop_code_task()
        agents = self._retired_agents + ([self.coding_agent] if self.coding_agent else [])
        for agent in agents:
            agent.close()
        for agent in agents:
            agent.wait_closed()
        with self._mode_lock:
            self.coding_agent, self.code_mode = None, False
        self._retired_agents.clear()

    def save_for_restart(self) -> None:
        """שומר את השיחה ואת סשן הקוד, כדי שהתהליך הבא ימשיך מאותה נקודה."""
        with self._mode_lock:
            agent = self.coding_agent if self.code_mode else None
            state = {"history": list(self.history), "guests": self.guests,
                     "code": {"project": str(agent.project), "session": agent.session_id} if agent else None}
            self.memory.seal(self.cfg.data / RESTART_FILE, state)
            self.restart_requested = True

    def restore(self) -> bool:
        """אחרי ריסטארט: מחזיר את השיחה וממשיך את סשן הקוד. מצב אוטו לא חוזר, כל סשן מתחיל עם אישורים."""
        state = self.memory.unseal(self.cfg.data / RESTART_FILE, RESTART_TTL_S)
        if not state:
            return False
        self.history = list(state.get("history") or [])
        self.guests = bool(state.get("guests"))
        code = state.get("code")
        if code:
            try:
                self.enter_code(code["project"], resume=code.get("session"))
            except Exception as e:
                print(f"[ריסטארט] לא הצלחתי לחזור למצב קוד: {type(e).__name__}: {e}")
        self.restored = True
        return True

    # --- אירועים מבחוץ ---
    def start(self) -> None:
        if self.restored:  # ריסטארט, לא בוקר חדש: בלי ברכה
            self.restored = False
            return
        h = dt.datetime.now().hour
        part = "morning" if 5 <= h < 12 else "day" if h < 17 else "evening" if h < 22 else "night"
        self._turn("reflex", None, lambda: self._reflex("greet_" + part))
        self.nudge_at = self.clock() + FOLLOW_UP_S

    def button(self) -> None:
        """לחיצה: משתיק אותו אם הוא מדבר או חושב, אחרת פותח הקשבה בלי השם."""
        if self.state in ("speaking", "thinking"):
            if self.code_mode:
                self.mute_code_voice()  # mute only; Stop Task is a separate explicit control
            else:
                self.cancel.set()
        else:
            self.last_active = self.clock()
            self.open_until = self.clock() + FOLLOW_UP_S

    def hold(self, on: bool) -> None:
        """לחיצה ארוכה: כל עוד מחזיקים, מקליטים הכול בלי לחכות לשקט ובלי צורך בשם."""
        if on and not self.held:
            self.hold_at, self.hold_pending = time.monotonic(), True
        self.held = on

    @property
    def can_see(self) -> bool:
        return (self.code_mode or getattr(self.brain, "sees", False)) and not self.guests

    def look(self, jpeg: bytes) -> None:
        """צילום המסך הולך עם השאלה הבאה, וההקשבה נפתחת בלי השם."""
        self.attach([{"type": "input_image", "image_url": "data:image/jpeg;base64," + base64.b64encode(jpeg).decode()}])

    def attach(self, parts: list[dict], ask: str = LOOK_ASK, keep: bool = False) -> None:
        """keep: נשאר בשיחה לשאלות המשך (קבצים). צילום מסך הולך רק עם השאלה הזאת."""
        self.seen, self.seen_at, self.seen_ask, self.seen_keep = parts, self.clock(), ask, keep
        self.last_active = self.clock()
        self.open_until = self.clock() + LOOK_WAIT_S

    def sleep(self) -> None:
        """נשלח לישון: משתיק אותו וסוגר את ההמשך בלי השם. רק השם מעיר אותו."""
        if self.state in ("speaking", "thinking"):
            if self.code_mode:
                self.mute_code_voice()
            else:
                self.cancel.set()
        self.open_until = 0.0

    def tick(self) -> None:
        if (self.seen and self.can_see and self.state == "awake" and not self.hearing
                and self.clock() >= self.open_until and self.clock() - self.seen_at < LOOK_S):
            self.handle(self.seen_ask)  # שתקו אחרי 👀 או קבצים, אז הוא מגיב לבד
        if not self.code_mode and self.nudge_at and self.clock() >= self.nudge_at:
            self.nudge_at = None
            self._turn("reflex", None, lambda: self._reflex("nudge"))

    def heard_voice(self) -> None:
        self.nudge_at = None
        self.hearing = True

    def voice_over(self) -> None:
        self.hearing = self.addressed = False

    def patience_ms(self, text: str, started: float) -> int:
        """כמה שקט לחכות לפני שעונים. משפט שברור שנגמר מקבל תשובה מהר, משפט שנקטע מקבל זמן."""
        words = normalize(text).split()
        guest = normalize(text) == normalize(self.cfg.guest_word)
        address = classify(text)
        self.addressed = bool(words) and (guest or address is Address.TO
                                          or (address is Address.NONE and started < self.open_until))
        if not self.addressed:
            return 600
        self.speaker.prepare()
        if only_name(text):
            return 450
        if words[-1] in UNFINISHED:
            return 1000
        said = strip_name(text)
        short = guest or TIME.search(said) or RECALL.search(said) or any(p.search(said) for _, p in SMALL)
        return 350 if short or is_name(words[-1]) else 500

    @property
    def face(self) -> str:
        if self.state != "awake":
            return self.mood or self.state
        if self.mood and self.clock() < self.mood_until and not self.hearing:
            return self.mood
        if self.addressed or self.clock() < self.open_until:
            return "listening"
        if self.hearing:
            return "noticing"
        return "sleeping" if self.clock() - self.last_active > SLEEP_AFTER_S else "awake"

    def wants(self, text: str, started: float) -> str | None:
        """מחזיר את הטקסט לטיפול, או None אם לא דיברו אליו. שום דבר לא נשמר ולא נשלח במקרה כזה."""
        if normalize(text) == normalize(self.cfg.guest_word):
            return text
        address = classify(text)
        before, ended = self.pending
        self.pending = ("", 0.0)
        if address is Address.TO:
            if only_name(text) and before and started - ended <= JOIN_S:
                return before + " ג'קי"
            return text
        if address is Address.NONE and started < self.open_until:
            return text
        self.pending = (text, self.clock())
        return None

    # --- תור אחד ---
    def handle(self, text: str, spoken_end: float | None = None, stt_ms: int | None = None, stt_usd: float = 0.0) -> None:
        self.nudge_at = None
        self.last_active = self.clock()
        said = strip_name(text)
        if not self.guests and (PLAY.search(said) or STOP_PLAY.search(said)):
            wanted = PLAY.search(said)
            game_name = wanted and wanted.group("game")
            self.game_choice = GAMES[game_name.split()[0]] if game_name else None
            self.play = "start" if wanted else "stop"  # עובד גם במצב קוד וגם כשהוא באמצע משימה
            with self._mode_lock:
                if self.busy:
                    return
                self.busy = True
            try:
                self._turn("reflex", spoken_end, lambda: self._reflex("play_" + self.play), stt_ms, stt_usd)
            finally:
                with self._mode_lock:
                    self.busy = False
            return
        with self._mode_lock:
            if self.busy:
                return
            self.busy = True
            coding = self.code_mode
        try:
            route, action = ("code", lambda: self._code(said)) if coding else self._route(said, text)
            if route != "memory" and not coding:
                self.last_said = said
            self._turn(route, spoken_end, action, stt_ms, stt_usd)
        finally:
            with self._mode_lock:
                self.busy = False

    def _turn(self, route, spoken_end, action, stt_ms=None, stt_usd=0.0) -> None:
        self.cancel.clear()
        self.speaker.begin()
        self._brain_usd, self._answer_at, self._error, self.mood = 0.0, None, None, None
        begun = spoken_end if spoken_end is not None else time.monotonic()
        self.state = "thinking" if route in ("brain", "code") else "speaking"
        try:
            action()
            self.speaker.wait(self.code_voice_cancel if route == "code" else self.cancel)
        finally:
            self.mood_until = self.clock() + MOOD_HOLD_S
            self.state = "awake"
        self.last_active = self.clock()
        self.open_until = 0.0  # אחרי תשובה שוב צריך את השם: אחרת רעש או ההד שלו פותחים סבב חדש בלי סוף
        ms = lambda at: round((at - begun) * 1000) if at else None
        extra = {"error": self._error} if self._error else {}
        if route == "brain" and self.brain and self.brain.tokens:
            extra["tokens"] = self.brain.tokens
        if self.speaker.usd:
            extra["voice_usd"] = round(self.speaker.usd, 6)
        if self.speaker.last_error:
            extra["voice_error"] = self.speaker.last_error
        self.metrics.log(**extra, route=route, wait_ms=ms(self.speaker.first_audio), answer_ms=ms(self._answer_at),
                         stt_ms=stt_ms, usd=round(stt_usd + self._brain_usd + self.speaker.usd, 6))

    def _route(self, said: str, original: str):
        if self.confirm_forget_all:
            self.confirm_forget_all = False
            if YES_DELETE.search(said):
                return "memory", self._forget_everything
            return "memory", lambda: self._reflex("forget_all_cancel")
        if normalize(original) == normalize(self.cfg.guest_word):
            return "reflex", self._toggle_guests
        if DANGER.search(said):
            return "reflex", lambda: self._reflex("danger")
        if TIRED.search(said):
            return "reflex", lambda: self._reflex("tired")
        if not said:
            return "reflex", lambda: self._reflex("just_name")
        for name, pattern in SMALL:
            if pattern.search(said):
                return "reflex", lambda: self._reflex(name)
        if TIME.search(said):
            return "reflex", lambda: self._say(f"{dt.datetime.now():%H:%M}. ועדיין לא הגענו.")
        if RECALL.search(said):
            return "memory", self._recall
        if m := REMEMBER.search(said):
            return "memory", lambda: self._remember(m.group(1) or "")
        if m := FORGET.search(said):
            return "memory", lambda: self._forget(m.group(1) or "")
        return "brain", lambda: self._think(said)

    # --- דיבור ---
    def _pick(self, name: str) -> str:
        lines = self.cfg.reflexes[name]
        fresh = [x for x in lines if x != self._last_pick.get(name)] or lines
        self._last_pick[name] = pick = random.choice(fresh)
        return pick

    def _reflex(self, name: str) -> None:
        self.mood = self.cfg.faces["reflexes"].get(name)
        self._say(self._pick(name), fixed=True)

    def _say(self, text: str, fixed: bool = False) -> None:
        self.speaker.say(text, self.cancel, fixed)

    # --- זיכרון ---
    def _remember(self, what: str) -> None:
        what = re.sub(r"^(?:בבקשה )?(?:את זה|את זה בבקשה)$", "", what)
        what = re.sub(r"^ש(?=\w)", "", what) or self.last_said
        if not what:
            return self._reflex("remember_what")
        self.memory.add(what, "תזכור")
        self.last_saved = what
        self._reflex("remembered")

    def _forget(self, what: str) -> None:
        if re.fullmatch(r"(?:את )?(?:הכל|הכול)|מהכל|מהכול", what):
            self.confirm_forget_all = True
            return self._reflex("forget_all_ask")
        if what in ("", "את זה", "מה שאמרתי"):
            found = [f for f in self.memory.facts if f["text"] == self.last_saved]
        else:
            found = self.memory.find(re.sub(r"^(?:את |מ|ש)(?=\w)", "", what)) or self.memory.find(what)
        if not found:
            return self._reflex("guest_private" if self.guests else "forget_nothing")
        if len(found) > 1:
            if self.guests:
                return self._reflex("guest_private")
            return self._say("יש לי כמה כאלה: " + ", ".join(f["text"] for f in found[:4]) + ". איזה מהם למחוק?")
        self.memory.remove(found)
        self._wipe_ram()
        self._reflex("forgot")

    def _forget_everything(self) -> None:
        self.memory.clear()
        self._wipe_ram()
        self._reflex("forget_all_done")

    def _wipe_ram(self) -> None:
        self.history.clear()
        self.last_said, self.last_saved, self.pending = "", None, ("", 0.0)

    def _recall(self) -> None:
        if self.guests:
            return self._reflex("guest_private")
        if not self.memory.facts:
            return self._reflex("memory_empty")
        self._say("זוכר ש" + ". ".join(f["text"] for f in self.memory.facts[-6:]) + ".")

    def _toggle_guests(self) -> None:
        self.guests = not self.guests
        self.history.clear()  # שמה שנאמר לפני האורחים לא יצוץ לידם, וגם להפך
        self._reflex("guest_on" if self.guests else "guest_off")

    def _code(self, said):
        """Direct agent routing: no brain, normal history, personal memory or reflex tools."""
        self.code_voice_cancel.clear()
        self._answering = False
        agent = self.coding_agent
        attachments = self.seen if self.can_see and self.clock() - self.seen_at < LOOK_S else []
        self.seen = None
        if self.guests:
            return self._say("צריך לצאת ממצב אורחים לפני שמשתמשים בפרויקט.")
        if not agent or agent.status != "ready":
            return self._say("החיבור לקלוד עדיין לא מוכן. בדוק את מצב החיבור בכפתור הקוד.")
        # Existing pre-recorded Hebrew cue: immediate feedback, no model/TTS round-trip.
        self.speaker.filler(self._pick("thinking"))
        wait_cues = 0
        try:
            for event in agent.send(said, attachments or [], self.cancel):
                if self.cancel.is_set():
                    break
                if event.kind == "text":
                    # Defensive speech filtering; detailed tool output stays in the session panel.
                    spoken = re.sub(r"```.*?(?:```|$)", "", event.text, flags=re.S)
                    for sentence in sentences(iter([spoken])):
                        text, face, _ = clean(sentence)
                        if face:
                            self.mood = self.moods.get(face, self.mood)
                        if text and not self.code_voice_cancel.is_set():
                            self._speak_answer(text, self.code_voice_cancel)
                elif event.kind == "waiting":
                    if wait_cues < 1 and not self.code_voice_cancel.is_set():
                        self.speaker.filler(self._pick("thinking"))
                        wait_cues += 1
                elif event.kind == "tool":
                    self.state = "thinking"
                elif event.kind == "error":
                    self._error = "coding_agent_error"
                    if not self.code_voice_cancel.is_set():
                        self._speak_answer("קלוד החזיר שגיאה. הפרטים בחלון המשימה.", self.code_voice_cancel)
        except Exception:
            self._error = "coding_agent_disconnected"
            if not self.cancel.is_set():
                self._say("החיבור לקלוד נעצר. אפשר לבדוק פרטים ולפתוח חיבור חדש מכפתור הקוד.")

    # --- מוח ---
    def _think(self, said: str) -> None:
        if self.brain is None:
            return self._reflex("no_key")
        if not self.brain.free and self.metrics.today_usd() >= self.cfg.daily_limit_usd:
            return self._reflex("budget")
        if len(self.history) >= HISTORY_MAX:
            # חותכים בבת אחת ולא הודעה בכל תור: כך תחילת השיחה נשארת זהה והספק מחייב עליה מחיר מוזל
            del self.history[:-HISTORY_KEEP]
        self.history.append({"role": "user", "content": said})
        fresh = self.seen and self.clock() - self.seen_at < LOOK_S
        if TRACK.search(said) and not fresh and self.can_see and self.screenshot:
            jpeg = self.screenshot()  # "תעקוב אחריו" בלי ⌥⇧רווח: הפרופיל כנראה פתוח מולו
            if jpeg:
                self.look(jpeg)
        screen = self.seen if self.can_see and self.clock() - self.seen_at < LOOK_S else None
        self.seen = None
        asked = list(self.history)
        if screen:
            asked[-1] = {"role": "user", "content": [{"type": "input_text", "text": said}, *screen]}
            if self.seen_keep:  # קבצים נשארים בהיסטוריה, ובמקומם הקבוע הספק מחייב עליהם מחיר מוזל
                self.history[-1] = asked[-1]
        # ניחוש מיידי לפי מילים, עד שהמוח בוחר פרצוף בעצמו
        self.mood = next((mood for mood, cue in self.cues if cue.search(said)), None)
        # צליל בלי מילים, כדי שיתאים לכל שאלה. לפעמים רק הפרצוף, כדי שלא יימאס
        if random.random() >= SILENT_OPENER:
            self.speaker.filler(self._pick("openers"))
        filler = threading.Timer(FILLER_AFTER_S, self._fill)
        filler.start()
        spoken, notes = [], []
        self._answering = False
        stream = self.brain.reply(asked, [] if self.guests else self.memory.relevant(said),
                                  self.guests)
        try:
            for sentence in stream:
                if self.cancel.is_set():
                    break
                text, face, keep = clean(sentence)
                notes += keep
                if face:  # מגיע לפני המילים, אז הפרצוף מקדים את הקול בלי להאריך את ההמתנה
                    self.mood = self.moods.get(face, self.mood)
                if not text:
                    continue
                self._speak_answer(text)
                spoken.append(text)
        except Exception as e:
            self._error = error_code(e)
            if not spoken:
                self.history.pop()
                self._answering = True
                self.state = "speaking"
                return self._reflex("offline")
        finally:
            filler.cancel()
            stream.close()
            self._brain_usd = self.brain.last_usd
            self._error = self.brain.last_error or self._error
        copied = getattr(self.brain, "copied", None)
        if copied and not self.cancel.is_set():  # טיוטה: להעתקה, לא להקראה
            self.clipboard(copied)
            self._answering, self.state = True, "speaking"
            self._reflex("copied")
            spoken.append(f"{COPIED}\n{copied}")  # כדי ש"תקצר את זה" יידע על מה מדובר
        tracked = getattr(self.brain, "tracked", None)
        if tracked and not self.cancel.is_set() and self._track(tracked):
            self._answering, self.state = True, "speaking"
            self._reflex("tracked")
            spoken.append(f"{TRACKED} {tracked['name']}, {tracked.get('role', '')}")
        if not spoken:
            self.history.pop()
            if not self.cancel.is_set():
                self._reflex("not_understood")
            return
        self.history.append({"role": "assistant", "content": " ".join(spoken)})
        if not self.guests and not screen:  # לא זוכרים דברים שראו על המסך או בקבצים
            for note in notes[:2]:
                self.memory.add_automatic(note)

    def _track(self, developer: dict) -> bool:
        """בלי לשבור את התור: אם הכתיבה נכשלה הוא לא אומר שרשם."""
        try:
            context.track_developer(self.cfg.context, developer)
            return True
        except OSError as e:
            print(f"[מעקב] {type(e).__name__}: {e}")
            return False

    def _fill(self) -> None:
        if not self._answering and not self.cancel.is_set():
            self.speaker.filler(random.choice(self.cfg.reflexes["thinking"]))

    def _speak_answer(self, text: str, cancel=None) -> None:
        def on_first():
            self._answering = True
            self._answer_at = self._answer_at or time.monotonic()
            self.state = "speaking"

        self.speaker.on_answer = on_first
        try:
            self.speaker.say(text, self.cancel if cancel is None else cancel)
        finally:
            self.speaker.on_answer = None
