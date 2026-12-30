import importlib.util
from pathlib import Path

ART = Path(__file__).resolve().parent.parent / "content" / "art"


def load_face():
    spec = importlib.util.spec_from_file_location("draw_face", ART / "draw_face.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_face_art_covers_every_pose_the_app_shows():
    old = {p.stem for p in ART.glob("*.png")} | {"code/" + p.stem for p in (ART / "code").glob("*.png")}
    face = load_face().frames()
    assert old <= set(face)
    for name in face:
        assert (ART / "face" / f"{name}.png").is_file()


def test_code_face_has_cap_and_typing_has_laptop():
    face = load_face()
    frames = face.frames()
    assert face.CAP in frames["code/idle"] and face.CAP not in frames["idle"]
    assert "pear-bite" in frames["code/typing-a"] and "face-light" in frames["code/typing-a"]
