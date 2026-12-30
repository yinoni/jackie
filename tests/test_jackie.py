import json
import threading
import wave

import numpy as np
import pytest
from cryptography.fernet import Fernet

from jackie.addressing import Address, classify
from jackie.audio import Segmenter
from jackie.brain import COPIED, clean, sentences, speakable, wants_copy
from jackie.config import Config
from jackie.engine import Engine
from jackie.face import MOODS, STATES, Fader, render
from jackie.memory import Memory
from jackie.metrics import Metrics
from jackie.speaker import Speaker
from jackie.voice import Cache


@pytest.mark.parametrize("text", [
    "מה אומר ג'קי", "מה אומר, ג'קי?", "מה אתה חושב ג'קי", "ג'קי", "ג׳קי?", "גקי.", "אז מה אומר ג'קי?",
    "ג'קי, מה השעה", "ג'קי תזכור שאני שותה שחור", "לאן ניסע היום ג'קי?", "מה נראה לך ג'קי לעצור פה?",
    "ג'קי אתה יודע מה קרה לי היום?", "תגיד ג'קי",
])
def test_to(text):
    assert classify(text) is Address.TO


@pytest.mark.parametrize("text", [
    "דיברתי אתמול עם ג'קי", "ג'קי אמר לי משהו מצחיק", "המכשיר הזה של ג'קי", "קוראים לו ג'קי",
    "שמעת מה אומר ג'קי?", "אמרתי לג'קי לשתוק", "ג'קי הזה קורע אותי", "ראית מה עשה ג'קי",
    "ראיתי סרט של ג'קי צ'אן", "אני חושב שג'קי נרדם",
])
def test_about(text):
    assert classify(text) is Address.ABOUT


@pytest.mark.parametrize("text", ["מה אתה חושב?", "יאללה ניסע", "תביא ג'קט", ""])
def test_none(text):
    assert classify(text) is Address.NONE


class Out:
    """רמקול מזויף שזוכר מה נאמר."""

    def __init__(self):
        self.lines, self.first_audio, self.usd, self.on_answer, self.last_error = [], None, 0.0, None, None

    def begin(self): self.first_audio = None
    def filler(self, text): return False
    def prepare(self): ...
    def wait(self, cancel): ...
    def say(self, text, cancel, fixed=False):
        if self.on_answer:
            self.on_answer()
        self.first_audio = 1.0
        self.lines.append(text)


class Brain:
    last_usd, last_error, tokens, free = 0.001, None, None, False

    def __init__(self, *answer): self.answer, self.calls = answer, []
    def reply(self, history, facts, guests):
        self.calls.append((list(history), facts, guests))
        yield from self.answer


@pytest.fixture
def make(tmp_path):
    def _make(brain=None):
        cfg = Config(api_key="x", data=tmp_path, context=tmp_path / "context")
        now = [100.0]
        e = Engine(cfg, Memory(tmp_path, Fernet.generate_key()), Metrics(tmp_path, cfg.prices), Out(), brain, lambda: now[0])
        e.now = now
        return e
    return _make


def test_remember_forget_really_deletes(make, tmp_path):
    e = make()
    e.handle("ג'קי תזכור שאני אוהב קפה שחור")
    assert [f["text"] for f in e.memory.facts] == ["אני אוהב קפה שחור"]
    assert "קפה".encode() not in (tmp_path / "memory.enc").read_bytes()
    e.history.append({"role": "user", "content": "קפה"})
    e.handle("ג'קי תשכח את הקפה")
    assert e.memory.facts == [] and e.history == []
    assert json.loads(e.memory._box.decrypt((tmp_path / "memory.enc").read_bytes())) == []


def test_idiom_never_mind_deletes_nothing(make):
    e = make()
    e.handle("ג'קי תזכור שיש לי אימון ביום שני")
    e.handle("תשכח מזה")
    assert len(e.memory.facts) == 1


def test_ambiguous_forget_asks(make):
    e = make()
    e.handle("תזכור שאני אוהב קפה שחור")
    e.handle("תזכור שדנה אוהבת קפה הפוך")
    e.handle("תשכח את הקפה")
    assert len(e.memory.facts) == 2 and "איזה מהם" in e.speaker.lines[-1]


def test_forget_all_needs_confirmation(make):
    e = make()
    e.handle("תזכור שאני אוהב חומוס")
    e.handle("תשכח הכל")
    e.handle("לא עזוב")
    assert e.memory.facts
    e.handle("תשכח הכל")
    e.handle("כן, תמחק")
    assert not e.memory.facts


def test_remember_this_uses_previous_sentence(make):
    e = make(Brain("יפה."))
    e.handle("אני חונה בקומה שלוש")
    e.handle("תזכור את זה")
    assert e.memory.facts[0]["text"] == "אני חונה בקומה שלוש"


def test_sensitive_only_when_asked(make):
    e = make(Brain("אוקיי.", "[[זכור: לוקח תרופות ללחץ דם]]", "[[זכור: אוהב רוק ישראלי]]"))
    e.handle("סתם מספר לך")
    assert [f["text"] for f in e.memory.facts] == ["אוהב רוק ישראלי"]
    e.handle("תזכור שאני לוקח תרופות בבוקר")
    assert len(e.memory.facts) == 2
    assert "אני לוקח תרופות בבוקר" not in e.memory.relevant("מה לשמוע עכשיו")
    assert "אני לוקח תרופות בבוקר" in e.memory.relevant("מה עם התרופות שלי")


def test_guest_mode_hides_personal(make):
    b = Brain("סבבה.", "[[זכור: אוהב רוק]]")
    e = make(b)
    e.handle("תזכור שאני אוהב חומוס")
    assert e.wants("שקשוקה.", 100) == "שקשוקה."
    e.handle("שקשוקה.")
    e.handle("ג'קי מה לאכול חומוס")
    assert b.calls[-1][1:] == ([], True) and len(e.memory.facts) == 1
    e.handle("מה אתה זוכר עליי")
    assert "חומוס" not in e.speaker.lines[-1]


def test_wants_follow_up_and_join(make):
    e = make()
    assert e.wants("יאללה ניסע", 100) is None
    assert e.wants("מה אתה חושב", 100) is None
    e.now[0] = 101
    assert e.wants("ג'קי?", 101) == "מה אתה חושב ג'קי"
    e.handle("ג'קי")
    e.now[0] = 105
    assert e.wants("מה השעה", 105) is None      # אחרי תשובה שוב צריך את השם
    e.button()                                   # ⌥רווח או לחיצה עליו
    assert e.wants("מה השעה", 105) == "מה השעה"


def test_sleep_needs_the_name(make):
    e = make()
    e.handle("ג'קי")
    e.sleep()   # מיד אחרי תשובה, כשבדרך כלל אפשר להמשיך בלי השם
    assert e.wants("מה השעה", 105) is None
    assert e.wants("ג'קי מה השעה", 106) == "ג'קי מה השעה"


def test_nudge_once_and_not_when_people_talk(make):
    e = make()
    e.start()
    e.now[0] += 9
    e.tick(); e.tick()
    assert e.speaker.lines[1:] == ["הכל טוב בויה?"]
    e.start()
    e.heard_voice()
    e.now[0] += 9
    e.tick()
    assert len(e.speaker.lines) == 3


def test_tired_never_reaches_brain(make):
    b = Brain("חחח")
    e = make(b)
    e.handle("ג'קי אני עייף מת")
    assert not b.calls and "לעצור" in e.speaker.lines[-1]
    e.handle("ג'קי אני לא עייף בכלל")
    assert b.calls


def test_brain_failure_and_budget(make):
    class Broken(Brain):
        def reply(self, *a):
            raise ConnectionError
            yield
    e = make(Broken())
    e.handle("ספר לי משהו")
    assert e.speaker.lines[-1] in e.cfg.reflexes["offline"] and e.history == []
    e.brain = Brain("היי.")
    e.metrics.log(route="brain", usd=5)
    e.handle("ספר לי משהו")
    assert e.speaker.lines[-1] in e.cfg.reflexes["budget"] and not e.brain.calls


def test_log_has_no_words(make, tmp_path):
    e = make(Brain("תשובה סודית."))
    e.handle("שאלה סודית")
    raw = (tmp_path / "turns.jsonl").read_text("utf-8")
    assert "סודית" not in raw and json.loads(raw)["route"] == "brain"


def test_sentences_and_tags():
    chunks = ["[פרצוף: נו", " באמת] פק", "ק. אי", "זו הפתעה! [[זכור: עובד ב", "חיפה. כל יום]]"]
    out = [clean(s) for s in sentences(iter(chunks))]
    assert out[:3] == [("", "נו באמת", []), ("פקק.", None, []), ("איזו הפתעה!", None, [])]
    assert out[3] == ("", None, ["עובד בחיפה. כל יום"])
    assert clean("סבבה [[זכור: קט")[0] == "סבבה"


ON, OFF = np.ones(320, np.int16), np.zeros(320, np.int16)


def test_segmenter():
    s = Segmenter(is_speech=lambda f: f[0] > 0)
    feed = lambda *frames: [(i, e) for i, e in enumerate(s.push(f) for f in frames) if e]
    assert feed(*[OFF] * 20, *[ON] * 40) == [(23, "start")]
    assert feed(*[OFF] * 10) == [(9, "pause")]          # 200 מ"ש
    assert feed(ON, OFF) == []                           # רעש בודד
    assert feed(ON, ON) == [(1, "resume")]
    assert feed(*[OFF] * 10) == [(9, "pause")]
    s.limit_ms = 350
    assert feed(*[OFF] * 8) == [(7, "end")]              # 360 מ"ש
    s.reset()
    assert [e for _, e in feed(*[ON] * 5, *[OFF] * 60)] == ["start", "drop"]  # טריקת דלת


def test_patience(make):
    e = make()
    p = lambda t: e.patience_ms(t, 100)
    assert p("מה אתה חושב ג'קי") == p("מה אומר ג'קי?") == p("ג'קי מה השעה") == 350
    assert p("ג'קי") == 450
    assert p("ג'קי תכין לי מסלול לחיפה") == 500
    assert p("ג'קי תזכור") == 1000 and e.addressed
    assert p("דיברתי עם ג'קי") == 600 and not e.addressed


def test_face_reacts_before_knowing(make):
    e = make()
    assert e.face == "awake"
    e.heard_voice()
    assert e.face == "noticing"
    e.patience_ms("דיברתי עם ג'קי", 100)
    assert e.face == "noticing"
    e.patience_ms("מה אומר ג'קי", 100)
    assert e.face == "listening"
    e.voice_over()
    assert e.face == "awake"


def test_opener_is_a_sound_and_sometimes_silence(make, monkeypatch):
    e = make(Brain("רעיון גרוע."))
    e.speaker.filler = lambda t: e.speaker.lines.append(t) or True
    monkeypatch.setattr("jackie.engine.random.random", lambda: 0.9)
    e.handle("ג'קי לעבור דירה?")
    assert e.speaker.lines[0] in e.cfg.reflexes["openers"] and e.speaker.lines[1] == "רעיון גרוע."
    e.speaker.lines.clear()
    monkeypatch.setattr("jackie.engine.random.random", lambda: 0.1)
    e.handle("ג'קי לעבור דירה?")
    assert e.speaker.lines == ["רעיון גרוע."]


def test_opener_sounds_ship_with_built_in_voice(tmp_path):
    from jackie.local import SmokyVoice
    from jackie.voice import Cache

    cfg = Config(data=tmp_path)
    for text in cfg.reflexes["openers"]:
        pcm = Cache(tmp_path).get(SmokyVoice(cfg).id, text)
        assert pcm and 0.2 < len(pcm) / 48000 < 2.5, text
        Cache(tmp_path).put(SmokyVoice(cfg).id, text, b"old")   # הקלטה ישנה של המודל לא מסתירה את הצליל שנבחר
        assert Cache(tmp_path).get(SmokyVoice(cfg).id, text) == pcm


class FakePlayer:
    def __init__(self): self.data = b""
    def play(self, pcm): self.data += pcm
    def wait(self, c): ...


class FakeVoice:
    last_usd, free = 0.01, False

    def __init__(self, vid, chunks, fail=False): self.id, self.chunks, self.fail, self.n = vid, chunks, fail, 0
    def stream(self, text):
        self.n += 1
        if self.fail:
            raise ConnectionError
        yield from self.chunks


def test_speaker_cache_and_fallback(tmp_path):
    go, player = threading.Event(), FakePlayer()
    main, backup = FakeVoice("a", [b"11", b"22"]), FakeVoice("b", [b"33"])
    main.warm = lambda: (_ for _ in ()).throw(ConnectionError()) if main.fail else None
    s = Speaker(main, backup, Cache(tmp_path), player, lambda: False)
    s.begin(); s.say("נו?", go, fixed=True); s.say("נו?", go, fixed=True)
    assert main.n == 1 and player.data == b"11221122" and s.usd == 0.01
    main.fail = True
    s.say("חדש", go)
    assert player.data.endswith(b"33") and s.down and "ConnectionError" in s.last_error
    s.say("עוד", go); s.say("נו?", go, fixed=True); s.say("נו?", go, fixed=True)
    assert main.n == 2 and backup.n == 3      # לא מנסים שוב את הקול שנפל, והגיבוי מוקלט פעם אחת
    assert s.filler("נו?") and s.active is backup
    main.fail = False
    s.connect()
    s.say("חזרתי", go)
    assert main.n == 3 and not s.down


def test_no_access_retries_same_model_first(tmp_path):
    from types import SimpleNamespace as N

    from jackie.brain import BrainError, OpenAIBrain

    class Stream(list):
        def __enter__(self): return self
        def __exit__(self, *a): ...

    script, models = [], []

    def create(model, **k):
        models.append(model)
        if script.pop(0):
            return Stream([N(type="response.output_text.delta", delta="סבבה.")])
        raise BrainError("model_not_found")

    cfg = Config(api_key="x")
    b = OpenAIBrain(cfg, Metrics(tmp_path, cfg.prices))
    b.client = N(responses=N(create=create))
    ask = lambda: list(b.reply([{"role": "user", "content": "היי"}], [], False))
    script[:] = [0, 1]
    assert ask() == ["סבבה."] and models == ["gpt-6.1-terra"] * 2
    models.clear(); script[:] = [0] * 6
    with pytest.raises(BrainError):
        ask()
    assert models == ["gpt-6.1-terra"] * 3 + ["gpt-6-luna"] * 3


def test_voice_access_error_is_named_and_not_repeated(tmp_path):
    from unittest.mock import patch

    from websockets.sync import client, server

    from jackie.voice import OpenAIVoice, VoiceError

    hits = []

    def handler(ws):
        hits.append(1)
        ws.close(3003, "invalid_request_error.model_not_found")

    real = client.connect
    with server.serve(handler, "127.0.0.1", 0) as srv:
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        port = srv.socket.getsockname()[1]
        with patch("websockets.sync.client.connect", lambda url, **k: real(f"ws://127.0.0.1:{port}", proxy=None, legacy=True)):
            v = OpenAIVoice(Config(api_key="x"), Metrics(tmp_path, Config().prices))
            for _ in range(2):
                with pytest.raises(VoiceError, match="^model_not_found$"):
                    list(v.stream("נו?"))
        srv.shutdown()
    assert len(hits) == 1


def test_doctor_never_shows_key(tmp_path, capsys, monkeypatch):
    from types import SimpleNamespace as N

    import openai

    from jackie import doctor

    class Denied(Exception):
        code, status_code = "model_not_found", 403

    n = [0]

    def create(**k):
        n[0] += 1
        if n[0] % 2:
            raise Denied("Project `proj_abc` does not have access; key sk-secret")

    monkeypatch.setattr(openai, "OpenAI", lambda **k: N(models=N(list=lambda: [N(id="gpt-6-luna")]), responses=N(create=create)))
    monkeypatch.setattr(doctor.OpenAIVoice, "warm", lambda self: None)
    monkeypatch.setattr(doctor.MacVoice, "stream", lambda self, t: iter([b""]))
    doctor.run(Config(api_key="sk-secret", data=tmp_path))
    out, saved = capsys.readouterr().out, (tmp_path / "doctor.json").read_text("utf-8")
    assert "3 מתוך 6" in out and "לסירוגין" in out and "proj_abc" in out
    assert "sk-secret" not in out + saved and "proj_abc" not in saved


def test_costs(tmp_path):
    m = Metrics(tmp_path, Config().prices)
    assert m.text_cost("gpt-6.1-terra", 1000, 500, 100) == pytest.approx(0.001025)
    assert m.voice_cost("gpt-realtime-2.1-mini", {"output_token_details": {"audio_tokens": 1200}}) == pytest.approx(0.024)


def test_faces_valid_and_calm():
    for s in STATES + MOODS:
        for level in (0, 1):
            frames = [render(s, i / 20, level) for i in range(200)]
            assert all(f.shape == (32, 64, 3) and f.any() for f in frames)
            lit = [(f.any(axis=2)).mean() for f in frames]
            assert max(abs(a - b) for a, b in zip(lit, lit[1:])) < 0.06  # בלי הבהובים


def test_voice_protocol(tmp_path):
    """OpenAIVoice מול שרת מקומי שמדבר את אותו פרוטוקול, כולל חיבור שנסגר בין משפטים."""
    import base64
    from unittest.mock import patch

    from websockets.sync import client, server

    from jackie.voice import OpenAIVoice

    def handler(ws):
        assert json.loads(ws.recv())["session"]["audio"]["output"]["voice"] == "cedar"
        ws.send(json.dumps({"type": "session.created"}))
        ws.send(json.dumps({"type": "session.updated"}))
        body = json.loads(ws.recv())["response"]["input"][0]["content"][0]["text"]
        assert json.loads(body)["response_text"] == "נו?"
        ws.send(json.dumps({"type": "response.output_audio.delta", "delta": base64.b64encode(b"1234").decode()}))
        ws.send(json.dumps({"type": "response.done", "response": {"status": "completed", "usage": {
            "output_token_details": {"audio_tokens": 1200}}}}))

    real = client.connect
    with server.serve(handler, "127.0.0.1", 0) as srv:
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        port = srv.socket.getsockname()[1]
        with patch("websockets.sync.client.connect", lambda url, **k: real(f"ws://127.0.0.1:{port}", proxy=None, legacy=True)):
            v = OpenAIVoice(Config(api_key="x"), Metrics(tmp_path, Config().prices))
            for _ in range(2):
                assert b"".join(v.stream("נו?")) == b"1234"
                assert v.last_usd == pytest.approx(0.024)
        srv.shutdown()


def test_face_change_is_gradual():
    f = Fader()
    frames = [f.frame("awake" if i < 20 else "king", i / 20, 0, 1).astype(int) for i in range(40)][10:]  # אחרי המצמוץ
    assert max(np.abs(a - b).max() for a, b in zip(frames, frames[1:])) < 90
    assert (frames[-1] == render("king", 0)).all()


def test_face_fits_the_moment(make):
    seen = []

    class Watching(Brain):
        def reply(self, *a, **k):
            seen.append(e.face)          # לפני שהמוח ענה: לפי מילים
            for s in super().reply(*a, **k):
                yield s
                seen.append(e.face)

    e = make(Watching("[פרצוף: גבה]", "שעה? בטוח?"))
    e.handle("ג'קי אני שעה בפקק")
    assert seen[:2] == ["melting", "doubt"]  # הפרצוף התחלף לפני המשפט
    assert e.face == "doubt"
    e.now[0] += 3
    assert e.face == "awake"                 # אחרי תשובה לא מקשיב בלי השם
    e.handle("שקט")
    assert e.face == "hurt"
    e.handle("אני עייף, איזה פקק")
    assert e.face not in MOODS               # בטיחות בלי פרצופים
    e.brain = Brain("[פרצוף: משהו שהמצאתי]", "סבבה.")
    e.handle("מה דעתך על חיפה")
    assert e.face not in MOODS


def test_faces_file_matches_code():
    f = Config().faces
    assert set(f["faces"]) == set(MOODS)
    assert set(f["reflexes"].values()) | set(f["cues"]) <= set(MOODS)
    assert set(f["reflexes"]) <= set(Config().reflexes)


def test_brain_falls_back_and_reports(tmp_path):
    from types import SimpleNamespace as N

    from jackie.brain import BrainError, OpenAIBrain

    class Stream(list):
        def __enter__(self): return self
        def __exit__(self, *a): ...

    models = []

    def create(model, **k):
        models.append(model)
        if model == "gpt-6.1-terra":
            return Stream([N(type="response.failed", response=N(error=N(code="rate_limit_exceeded")))])
        return Stream([N(type="response.output_text.delta", delta="סבבה.")])

    cfg = Config(api_key="x")
    b = OpenAIBrain(cfg, Metrics(tmp_path, cfg.prices))
    b.client = N(responses=N(create=create))
    ask = lambda: list(b.reply([{"role": "user", "content": "היי"}], [], False))
    assert ask() == ["סבבה."] and models == ["gpt-6.1-terra", "gpt-6-luna"]
    assert b.last_error == "gpt-6.1-terra: BrainError rate_limit_exceeded"
    assert "נו באמת" in b.prompt.base and "{faces}" not in b.prompt.base
    cfg.backup_brain_model = cfg.brain_model
    with pytest.raises(BrainError):
        ask()


def test_history_start_stays_stable_for_caching(make):
    b = Brain("סבבה.")
    e = make(b)
    for i in range(30):
        e.handle(f"משפט מספר {i} על חיפה")
    sent = [h for h, *_ in b.calls]
    assert max(map(len, sent)) <= 20
    same = sum(a == b[:len(a)] for a, b in zip(sent, sent[1:]))
    assert same >= 24                       # ברוב התורים הבקשה רק מתארכת


def test_local_brain_talks_to_ollama(tmp_path):
    import http.server

    from jackie.local import LocalBrain, choose_brain

    seen = []

    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a): ...
        def do_POST(self):
            seen.append(json.loads(self.rfile.read(int(self.headers["content-length"]))))
            self.send_response(200); self.end_headers()
            for t in ("[פרצוף: נו באמת] פק", "ק. מי היה", " מאמין."):
                self.wfile.write(json.dumps({"message": {"content": t}, "done": False}).encode() + b"\n")
            self.wfile.write(json.dumps({"message": {"content": ""}, "done": True, "prompt_eval_count": 9, "eval_count": 5}).encode() + b"\n")

    import httpx

    srv = http.server.HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    b = LocalBrain(Config(local_brain_model="gemma4:12b"))
    b.http = httpx.Client(base_url=f"http://127.0.0.1:{srv.server_port}", trust_env=False)
    out = list(b.reply([{"role": "user", "content": "פקק"}], ["אוהב רוק"], False))
    srv.shutdown()
    assert out == ["[פרצוף: נו באמת]", "פקק.", "מי היה מאמין."] and b.tokens["out"] == 5
    assert seen[0]["think"] is False and seen[0]["messages"][0]["role"] == "system"
    assert "אוהב רוק" in seen[0]["messages"][-1]["content"]
    assert [choose_brain(g)[0] for g in (64, 24, 16, 8)] == ["gemma4:26b", "gemma4:12b", "gemma4:12b", "gemma4:e4b"]


def test_free_brain_ignores_budget(make):
    b = Brain("סבבה.")
    b.free = True
    e = make(b)
    e.metrics.log(route="brain", usd=5)
    e.handle("ספר לי משהו")
    assert b.calls


def test_kokoro_voice_makes_audio():
    pytest.importorskip("phonikud")
    from types import SimpleNamespace as N

    from jackie.local import KokoroVoice

    heard = []
    v = KokoroVoice()
    v.nikud = N(add_diacritics=lambda t: t)
    v.model = N(create=lambda p, **k: heard.append(p) or (np.full(24000, 0.1, np.float32), 24000),
                tokenizer=N(phonemize=lambda w, lang: "x"))
    pcm = b"".join(v.stream("גָּ'קִי, הַשָּׁעָה 8:30"))
    assert len(pcm) == 48000 and abs(np.frombuffer(pcm, np.int16).max() - 26213) < 3
    assert "8" not in heard[0] and "ʃmˈone" in heard[0] and "dʒˈeki" in heard[0]


def test_smoky_voice(tmp_path):
    from types import SimpleNamespace as N

    from jackie.local import SmokyVoice, clauses

    assert clauses("יאללה, סע סע! מה אתה מחכה, שהרמזור יתחתן?") == ["יאללה, סע סע!", "מה אתה מחכה, שהרמזור יתחתן?"]
    assert clauses("נו?") == ["נו?"]
    cfg = Config(data=tmp_path)
    built_in = SmokyVoice(cfg)
    said = []
    built_in.model = N(generate=lambda text, **k: said.append(text) or iter([N(audio=np.full(48000, .1, np.float32), sample_rate=48000)]))
    pcm = b"".join(built_in.stream("(וואלה) רעיון גרוע ביותר, אני בפנים."))
    assert len(pcm) == 48000 * len(said) and "(" not in "".join(said)
    assert not any(s.endswith((",", ".")) for s in said)   # פיסוק בסוף קטע גורם למלמול
    said.clear()
    b"".join(built_in.stream("מה אתה מחכה, שהרמזור יתחתן?"))
    assert said[-1].endswith("?")   # שאלה נשארת בשביל האינטונציה
    tries = []
    def babble(text, max_tokens, **k):   # פעם ראשונה לא עוצר, פעם שנייה תקין
        tries.append(max_tokens)
        seconds = max_tokens * .16 if len(tries) == 1 else 1
        return iter([N(audio=np.full(int(48000 * seconds), .1, np.float32), sample_rate=48000)])
    built_in.model = N(generate=babble)
    assert len(b"".join(built_in.stream("נו?"))) == 48000 and len(tries) == 2
    (tmp_path / "voice.wav").write_bytes(b"other")
    assert SmokyVoice(cfg).id != built_in.id   # קול חדש מקליט רפלקסים מחדש


def test_sprite_pose():
    from jackie.sprite import ART, pose
    assert pose("listening", "awake", 0) == "listen" and pose("sleeping", "awake", 0) == "sleep"
    assert pose("eyeroll", "speaking", 0.9) == "eyeroll-talk-2"   # מצב רוח בזמן דיבור: אותו פרצוף, והפה זז
    assert pose("eyeroll", "thinking", 0) == "think" and pose("eyeroll", "awake", 0) == "eyeroll"
    faces = ("awake", "noticing", "sleeping", *MOODS)
    drawn = {pose(f, "awake", 0) for f in faces} | {pose(f, "speaking", v) for f in faces for v in (0, .2, .9)}
    assert drawn | {"think", "back"} == {p.stem for p in ART.glob("*.png")}   # לכל מה שמוחזר יש ציור, ואין ציור מיותם


def test_screen_goes_with_one_question_only(make):
    b = Brain("יפה.", "[[זכור: יש לו מייל מהבנק]]")
    b.sees = True
    e = make(b)
    e.look(b"jpeg")
    e.handle("מה אתה אומר על זה")
    sent = b.calls[-1][0][-1]["content"]
    assert sent[0]["text"] == "מה אתה אומר על זה" and sent[1]["image_url"].endswith("anBlZw==")
    assert all(isinstance(m["content"], str) for m in e.history)   # ההיסטוריה בלי התמונה
    assert e.memory.facts == []                                    # לא זוכרים מה היה על המסך
    e.handle("ועוד משהו")
    assert isinstance(b.calls[-1][0][-1]["content"], str)          # צילום אחד, שאלה אחת
    e.look(b"jpeg")
    e.now[0] += 31
    e.handle("ג'קי מה זה")
    assert isinstance(b.calls[-1][0][-1]["content"], str)          # צילום ישן לא נשלח
    e.guests = True
    assert not e.can_see


def test_look_waits_then_comments_alone(make):
    b = Brain("יפה.")
    b.sees = True
    e = make(b)
    e.look(b"jpeg")
    e.now[0] += 4
    e.tick()
    assert b.calls == []                       # עוד מחכה שידברו
    e.heard_voice(); e.now[0] += 2; e.tick()
    assert b.calls == []                       # מדברים עכשיו, לא קוטעים
    e.voice_over(); e.tick()
    assert b.calls[-1][0][-1]["content"][0]["text"] == "תגיד מה אתה רואה"
    e.now[0] += 10; e.tick()
    assert len(b.calls) == 1                   # פעם אחת בלבד
    e.look(b"jpeg")
    e.handle("מה זה")                          # שאלו בזמן
    e.now[0] += 10; e.tick()
    assert len(b.calls) == 2


def test_files_become_parts_with_a_ceiling(tmp_path, monkeypatch):
    from jackie import files
    (tmp_path / "a.png").write_bytes(b"png")
    (tmp_path / "b.pdf").write_bytes(b"%PDF")
    (tmp_path / "c.txt").write_text("שלום")
    (tmp_path / "d.bin").write_bytes(b"\xff\xfe\x00")
    (tmp_path / "long.txt").write_text("x" * (files.MAX_CHARS + 1))
    names = ["a.png", "b.pdf", "c.txt", "d.bin", "long.txt", "missing"]
    sent, refused = files.parts([tmp_path / n for n in names] + [tmp_path])
    assert [part["type"] for part in sent] == ["input_image", "input_file", "input_text"]
    assert sent[0]["image_url"].startswith("data:image/png;base64,") and sent[1]["filename"] == "b.pdf"
    assert len(refused) == 4                                       # בינארי, ארוך, חסר, תיקייה
    monkeypatch.setattr(files, "MAX_MB", 6 / 2**20)                # תקרה של 6 בתים לכל הזריקה
    sent, refused = files.parts([tmp_path / "a.png", tmp_path / "b.pdf", tmp_path / "c.txt"])
    assert [part["type"] for part in sent] == ["input_image"] and len(refused) == 2


def test_files_stay_for_follow_up_and_comment_alone(make):
    b = Brain("יפה.", "[[זכור: יש לו חוזה]]")
    b.sees = True
    e = make(b)
    pdf = {"type": "input_file", "filename": "x.pdf", "file_data": "data:application/pdf;base64,"}
    e.attach([pdf], "תגיד בקצרה מה יש בקבצים", keep=True)
    e.now[0] += 6; e.tick()
    sent = b.calls[-1][0][-1]["content"]
    assert sent[0]["text"] == "תגיד בקצרה מה יש בקבצים" and sent[1] == pdf
    assert e.memory.facts == []
    e.handle("ומה התאריך שם")
    assert b.calls[-1][0][-3]["content"][1] == pdf                 # הקובץ עדיין בשיחה
    assert isinstance(b.calls[-1][0][-1]["content"], str)          # ונשלח פעם אחת, לא עם כל שאלה


def test_whisper_noise_thanks_is_dropped(monkeypatch):
    import sys
    from types import SimpleNamespace as N
    from jackie.stt import LocalSTT
    heard = []
    monkeypatch.setitem(sys.modules, "mlx_whisper", N(transcribe=lambda *a, **k: {"segments": [{"text": heard[-1], "no_speech_prob": 0}]}))
    stt = LocalSTT("x")
    for text, out in ((" תודה רבה.", ""), ("תודה שצפיתם!", ""), ("תודה רבה ג'קי", "תודה רבה ג'קי"), ("תודה", "תודה")):
        heard.append(text)
        assert stt.transcribe(np.zeros(10, np.int16)) == out


@pytest.mark.parametrize("text, said", [
    ("50% הנחה – לא רע 🙂", "50 אחוז הנחה, לא רע"),
    ("נו... באמת/בערך", "נו, באמת בערך"),
    ("בשעה 16:30: יוצאים!", "בשעה 16:30, יוצאים!"),
    ("ג'קי וג׳קי, תל-אביב", "ג'קי וג׳קי, תל-אביב"),
    ("(בקטנה) → סבבה", "בקטנה סבבה"),
    ("הנה: . , - ; : ! ? \" ' ( ) ...", "הנה."),
    (". , - ; : ! ?", ""),
    ("אמרתי \"שלום\" לצה\"ל?!", "אמרתי שלום לצה\"ל?"),
    ("מה?! באמת...", "מה? באמת"),
])
def test_speakable(text, said):
    assert speakable(text) == said


def test_draft_goes_to_clipboard_not_out_loud(make):
    class Drafting(Brain):
        def reply(self, *a, **k):
            self.copied = None
            yield from super().reply(*a, **k)
            self.copied = "Hi Dana,\nRunning 10 min late.\nYinon"
    e = make(Drafting())
    pasted = []
    e.clipboard = pasted.append
    e.handle("ג'קי תנסח לדנה שאני מאחר")
    assert pasted == ["Hi Dana,\nRunning 10 min late.\nYinon"]
    assert e.speaker.lines[-1] == "התשובה אצלך נשמה." and "Dana" not in " ".join(e.speaker.lines)
    assert "Running 10 min late" in e.history[-1]["content"]     # בשביל "תקצר את זה"


def test_copy_tool_only_for_drafts():
    user = lambda text: {"role": "user", "content": text}
    assert wants_copy([user("תנסח לי הודעה לבוס")])
    assert wants_copy([user("תתרגם לאנגלית: אני בדרך")])
    assert wants_copy([{"role": "user", "content": [{"type": "input_text", "text": "תסכם את המייל"}]}])
    assert not wants_copy([user("בוקר טוב")])
    assert not wants_copy([user("לאן אנחנו נוסעים היום?")])
    copied = [user("תנסח הודעה"), {"role": "assistant", "content": f"{COPIED}\nהיי"}]
    assert wants_copy(copied + [user("תקצר את זה")])
    assert not wants_copy(copied + [user("בוקר טוב")])


def test_track_developer_writes_a_row(make, tmp_path):
    import csv
    class Tracking(Brain):
        def reply(self, *a, **k):
            self.tracked = None
            yield from super().reply(*a, **k)
            self.tracked = {"name": "Dana Levi", "role": "Backend Engineer", "company": "Wix",
                            "location": "Tel Aviv", "platform": "", "notes": "Go, Kubernetes"}
    e = make(Tracking())
    e.handle("ג'קי תעקוב אחרי הבחורה הזאת")
    e.handle("ג'קי תעקוב גם אחריה")
    with open(tmp_path / "context" / "developers.csv", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 2                                          # כותרת אחת, שורה לכל פעם
    assert rows[0]["name"] == "Dana Levi" and rows[0]["company"] == "Wix" and rows[0]["platform"] == "LinkedIn"
    assert rows[0]["sent_at"][:4].isdigit()                       # הזמן מהשעון, לא מהמודל
    assert e.speaker.lines[-1] == "רשמתי אותו במעקב." and "Dana Levi" in e.history[-1]["content"]


def test_track_takes_its_own_screenshot_only_when_needed(make):
    b = Brain("יפה.")
    b.sees = True
    e = make(b)
    shots = []
    e.screenshot = lambda: shots.append(1) or b"jpeg"
    e.handle("ג'קי תעקוב אחריו בבקשה")
    assert len(shots) == 1 and b.calls[-1][0][-1]["content"][1]["type"] == "input_image"
    e.handle("ג'קי מה השעה")
    assert len(shots) == 1                                         # רק כשמבקשים לעקוב
    e.look(b"mine")
    e.handle("ג'קי תוסיף אותו לרשימת מעקב")
    assert len(shots) == 1 and b.calls[-1][0][-1]["content"][1]["image_url"].endswith("bWluZQ==")   # ⌥⇧רווח קודם
    e.guests = True
    e.handle("ג'קי תעקוב אחריו")
    assert len(shots) == 1


def test_track_tool_only_when_asked_and_never_for_guests():
    from jackie.brain import TRACK_TOOL, tools
    user = lambda text: [{"role": "user", "content": text}]
    assert TRACK_TOOL in tools(user("ג'קי תעקוב אחרי הבחור הזה"), guests=False)
    assert TRACK_TOOL in tools([{"role": "user", "content": [{"type": "input_text", "text": "תוסיף אותו למעקב"}]}], False)
    assert tools(user("מה אתה רואה פה?"), guests=False) == []
    assert tools(user("תעקוב אחריו"), guests=True) == []


def test_brain_reads_track_tool_and_drops_nameless(tmp_path):
    from types import SimpleNamespace as N
    from jackie.brain import OpenAIBrain
    b = OpenAIBrain.__new__(OpenAIBrain)
    call = lambda args: N(type="response.output_item.done", item=N(type="function_call", name="track_developer", arguments=args))
    b.tracked, b.last_usd = None, 0.0
    list(b._text(iter([call('{"name": "Avi", "role": "CTO", "company": "", "location": "", "platform": "", "notes": ""}')]), "m"))
    assert b.tracked["role"] == "CTO"
    b.tracked = None
    list(b._text(iter([call('{"name": " ", "role": "CTO"}'), call("not json")]), "m"))
    assert b.tracked is None                                       # בלי שם אין מה לרשום


def test_brain_reads_copy_tool_from_stream(tmp_path):
    from types import SimpleNamespace as N
    from jackie.brain import OpenAIBrain
    b = OpenAIBrain.__new__(OpenAIBrain)
    b.copied, b.last_usd = None, 0.0
    events = [N(type="response.output_text.delta", delta="רגע. "),
              N(type="response.output_item.done", item=N(type="function_call", name="copy_to_clipboard",
                                                          arguments='{"text": "שלום דנה,\\nמאחר."}'))]
    assert "".join(b._text(iter(events), "m")) == "רגע. " and b.copied == "שלום דנה,\nמאחר."


def test_voice_line_drops_trailing_punctuation():
    from jackie.voice import _line

    assert _line("בוקר טוב.") == "בוקר טוב"
    assert _line("רגע, אבדוק,") == "רגע, אבדוק"
    assert _line("מה קורה?") == "מה קורה?"
    assert _line("יאללה!") == "יאללה!"
    assert _line("...") == "..."


def test_play_voice_command_skips_brain_and_code(make):
    b = Brain("חחח")
    e = make(b)
    e.handle("ג'קי בוא נשחק")
    assert e.play == "start" and not b.calls and e.speaker.lines
    e.play = None
    e.handle("ג'קי די לשחק")
    assert e.play == "stop" and not b.calls
    e.play = None
    e.busy = True  # באמצע משימה: הבקשה עדיין נקלטת, רק בלי תשובה בקול
    said = len(e.speaker.lines)
    e.handle("ג'קי יאללה נשחק")
    assert e.play == "start" and len(e.speaker.lines) == said
    e.busy, e.play = False, None
    e.handle("ג'קי בוא נשחק כדורגל ביום שישי")
    assert e.play is None and b.calls


def test_play_voice_command_can_name_the_game(make):
    e = make(Brain("חחח"))
    e.handle("ג'קי בוא נשחק")
    assert e.play == "start" and e.game_choice is None
    for said, game in (("ג'קי בוא נשחק מרוץ", "race"), ("ג'קי בוא נשחק במרוץ מכוניות", "race"),
                       ("ג'קי יאללה נשחק יריות", "shooter")):
        e.play = None
        e.handle(said)
        assert e.play == "start" and e.game_choice == game


class FixedRng:
    def __init__(self, value): self.value = value
    def random(self): return self.value


def test_game_bullets_hit_cursor_but_stop_at_windows():
    from jackie.game import HEARTS, Game

    g = Game((1000, 800), now=0.0, rng=FixedRng(0.5))
    gun, mouse = (900, 700), (100, 700)
    events = []
    t = 0.0
    while t < 6 and "hit" not in events:
        t += 1 / 60
        events += g.step(t, 1 / 60, mouse, gun, covers=[])
    assert "shot" in events and "hit" in events and g.hearts == HEARTS - 1

    g = Game((1000, 800), now=0.0, rng=FixedRng(0.5))
    wall = [(400, 600, 100, 200)]  # חלון בין ג'קי לסמן
    events = []
    t = 0.0
    while t < 5:
        t += 1 / 60
        events += g.step(t, 1 / 60, mouse, gun, covers=wall)
    assert "block" in events and "hit" not in events and g.hearts == HEARTS


def test_game_bugs_spawn_in_the_open_and_squash():
    from jackie.game import Game, inside

    g = Game((1000, 800), now=0.0)
    wall = [(0, 0, 500, 800)]
    for i in range(1, 400):
        g.step(i / 60, 1 / 60, (-500, -500), (950, 750), covers=wall)
        for x, y, _ in g.bugs:
            assert not inside(x, y, wall)
    assert g.bugs
    x, y, _ = g.bugs[0]
    assert "squash" in g.step(400 / 60, 1 / 60, (x, y), (950, 750), covers=wall) and g.score == 1


def test_game_waits_before_first_shot():
    from jackie.game import START_DELAY, Game

    g = Game((1000, 800), now=0.0, rng=FixedRng(0.5))
    t, events = 0.0, []
    while t < START_DELAY - 0.05:
        t += 1 / 60
        events += g.step(t, 1 / 60, (100, 700), (900, 700))
    assert "shot" not in events
    while t < START_DELAY + 0.1:
        t += 1 / 60
        events += g.step(t, 1 / 60, (100, 700), (900, 700))
    assert "shot" in events


def test_game_ends_after_last_heart():
    from jackie.game import HEARTS, Game

    g = Game((1000, 800), now=0.0, rng=FixedRng(0.5))
    t, events = 0.0, []
    while not g.over and t < 30:
        t += 1 / 60
        events += g.step(t, 1 / 60, (100, 700), (900, 700), covers=[])
    assert g.over and events.count("hit") == HEARTS and "נפגעת" in g.summary(t)
    assert g.step(t + 1, 1 / 60, (100, 700), (900, 700), covers=[]) == []
