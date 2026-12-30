"""Jackie as a round face (the new look). Same pose names as draw_jackie.py, so the app swaps art without code changes.

Normal mode: bald head with white hair, brows, sunglasses, mustache. Code Mode: the code cap instead of hair and brows,
and while the agent works a flat dark laptop lid with our grey pear, screen light on the face and in the glasses.
Coordinates: a 64x64 face (centre 32,31, radius 24) inside viewBox -10 -8 84 84.

Run: python draw_face.py OUTPUT_DIR          -> SVGs
     python draw_face.py OUTPUT_DIR --png    -> PNGs (needs resvg-py, build-time only)
"""
SKIN, SKIN_D, HAIR, BROW = "#d59163", "#b87749", "#faf4e6", "#b9b6bb"
LENS, RIM, STACHE, MOUTH = "#202025", "#ffe29b", "#292328", "#592a29"
CAP, BRIM, TEAL, GLOW = "#233647", "#39576b", "#70ded2", "#9fe8ff"

FACE = f'<circle cx="32" cy="31" r="24" fill="{SKIN}"/>'
HAIR_TOP = f'<path d="M17 19q2-9 12-11M28 10q7-6 13 1" fill="none" stroke="{HAIR}" stroke-width="3" stroke-linecap="round"/>'
CAP_FRONT = (f'<path d="M10 21C10 10 19 4 32 4s22 6 22 17H10Z" fill="{CAP}"/><path d="M9 20q22-4 42 0l9 3q-10 2-19-1H9Z" fill="{BRIM}"/>'
             f'<path d="m28 10-4 3 4 3m8-6 4 3-4 3" fill="none" stroke="{TEAL}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>')
STACHE_PATH = f'<path d="M32 42c-8-6-14 8-21 1-1 12 12 13 21 5 9 8 22 7 21-5-7 7-13-7-21-1" fill="{STACHE}"/>'


def glasses(dy=0.0):
    return (f'<g transform="translate(0 {dy})"><path d="M12 24h17v5q-1 9-8 9t-9-9zm23 0h17v5q-2 9-9 9t-8-9z" fill="{LENS}" stroke="{RIM}" stroke-width="2"/>'
            f'<path d="M28 27h8" stroke="{LENS}" stroke-width="2"/></g>')


def line(d, w=1.6, color="#8a4a30"):
    return f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{w}" stroke-linecap="round" stroke-linejoin="round"/>'


def talk_mouth(k):
    """Open mouth under the mustache; k 0..1. Closed = hidden by the mustache."""
    if k < 0.15:
        return ""
    h = 3 + 4 * k
    tongue = f'<path d="M29 {47 + h - 1.5} q3 -2 6 0 q-1 1.5 -3 1.5 q-2 0 -3 -1.5Z" fill="#e0776f"/>' if k > 0.7 else ""
    return f'<path d="M26 47q6 2 12 0q-1 {h} -6 {h}q-5 0 -6 -{h}Z" fill="{MOUTH}"/>{tongue}'


NORMAL_BROWS = "M15 19q6-3 12 0M37 19q6-3 12 0"
THUMB = (f'<g stroke="{SKIN_D}" stroke-width=".8" fill="{SKIN}"><rect x="51" y="34" width="4.5" height="11" rx="2.2"/>'
         f'<rect x="49" y="42" width="12" height="11" rx="3.5"/></g>'
         f'<path d="M50 46h10M50 49.5h10" stroke="{SKIN_D}" stroke-width=".8" stroke-linecap="round"/>')
ZZZ = line("M50 6h5l-5 6h5", 1.6, "#6f7ea6") + line("M57 -5h7l-7 8h7", 1.9, "#6f7ea6")

# Sunglasses hide his eyes, so a pose lives in brows, mouth, tilt and small extras.
# brows: path or None, mouth: svg, rot: degrees, dy: glasses slide, extra: inside the head, outside: not rotated
POSES = {
    "idle": dict(),
    "listen": dict(rot=-7, dy=4, brows="M15 16q6-4 12-1M37 15q6-4 12 1",
                   extra=f'<g><circle cx="20" cy="24" r="3.6" fill="#fff"/><circle cx="44" cy="24" r="3.6" fill="#fff"/>'
                         f'<circle cx="21" cy="24.5" r="1.7" fill="#3a2a20"/><circle cx="45" cy="24.5" r="1.7" fill="#3a2a20"/></g>'),
    "think": dict(rot=5, brows="M15 19q6-3 12 0M37 16q6-5 12-1", mouth=line("M29 51.5h6"),
                  outside='<g fill="#d8d6da"><circle cx="54" cy="12" r="1.6"/><circle cx="58.5" cy="6.5" r="2.1"/><circle cx="63.5" cy="0" r="2.7"/></g>'),
    "sleep": dict(rot=9, brows="M15 21q6 2 12 0M37 21q6 2 12 0", mouth=f'<ellipse cx="32" cy="51.5" rx="2.4" ry="2" fill="{MOUTH}"/>',
                  outside=ZZZ),
    "eyeroll": dict(rot=-6, brows="M15 18h12M37 18h12", mouth=line("M28 52h8")),
    "melting": dict(rot=8, brows="M15 21q6-4 12-2M37 19q6-2 12 2", mouth=line("M27 52q1.5-1.5 3 0t3 0t3 0t3 0"),
                    extra='<path d="M52 13q-3 5 0 7q3-2 0-7Z" fill="#7ec8f0"/>'),
    "doubt": dict(rot=-5, brows="M15 20l12-1M37 16q6-6 12-1", mouth=line("M28 52h5q3 0 4-2")),
    "laughing": dict(rot=-9, brows="M15 17q6-5 12-1M37 16q6-4 12 1", mouth=talk_mouth(1),
                     extra=line("M9 31q-2 4 0 8M55 31q2 4 0 8", 2, "#5fb3f0")),
    "king": dict(rot=-4, brows="M15 19q6-2 12 1M37 18q6-4 12 0", mouth=line("M27 51q5 2 10-3"),
                 extra=line("M46 25v5M43.5 27.5h5", 1.2, "#fff"), outside=THUMB),
    "hurt": dict(rot=7, brows="M15 20q6-1 12-4M49 20q-6-1-12-4", mouth=line("M28 53q4-3 8 0"),
                 extra='<ellipse cx="14" cy="40" rx="3.5" ry="1.6" fill="#f08a9a" opacity=".8"/><ellipse cx="50" cy="40" rx="3.5" ry="1.6" fill="#f08a9a" opacity=".8"/>'),
}
MOODS = ("eyeroll", "melting", "doubt", "laughing", "king", "hurt")


def head(pose="idle", talk=0.0, code=False, light=None):
    """One face. talk: mouth opening 0..1 (overrides the pose mouth). light: None or (frame, dim) for the typing look."""
    p = POSES[pose]
    rot, dy = p.get("rot", 0), p.get("dy", 0)
    mouth = talk_mouth(talk) if talk else p.get("mouth", "")
    brows = "" if code else line(p.get("brows", NORMAL_BROWS), 2.6, BROW)
    top = CAP_FRONT if code else HAIR_TOP
    glow = reflections = ""
    if light:
        frame, dim = light
        strength = ".55" if dim else ".8"
        glow = (f'<defs><radialGradient id="face-light" cx="50%" cy="90%" r="76%"><stop stop-color="{GLOW}" stop-opacity="{strength}"/>'
                f'<stop offset="1" stop-color="{GLOW}" stop-opacity="0"/></radialGradient></defs>'
                f'<circle cx="32" cy="31" r="24" fill="url(#face-light)"/>')
        long, short = (12, 7) if frame == "a" else (9, 11)  # the reflected text scrolls
        reflections = (f'<g fill="{GLOW}" opacity="{".7" if dim else "1"}"><rect x="14" y="27" width="{long}" height="1.6" rx=".8" opacity=".75"/>'
                       f'<rect x="38" y="27" width="{long}" height="1.6" rx=".8" opacity=".75"/><rect x="15" y="31" width="{short}" height="1" rx=".5" opacity=".5"/>'
                       f'<rect x="39" y="31" width="{short}" height="1" rx=".5" opacity=".5"/></g>')
    inner = f'{FACE}{glow}{mouth}{STACHE_PATH}{p.get("extra", "") if pose != "listen" else ""}{brows}{top}'
    if pose == "listen":  # glasses slide down and the eyes peek over them
        inner += p["extra"]
    inner += glasses(dy) + reflections
    return f'<g transform="rotate({rot} 32 31)">{inner}</g>{p.get("outside", "")}'


def laptop(dim=False):
    rim = ".45" if dim else ".7"
    return (f'<defs><linearGradient id="lid" x1="0" y1="0" x2="0" y2="1"><stop stop-color="#3a3d42"/><stop offset="1" stop-color="#25272b"/></linearGradient>'
            f'<mask id="pear-bite"><rect x="-30" y="-40" width="60" height="80" fill="#fff"/><circle cx="20" cy="3" r="8" fill="#000"/></mask></defs>'
            f'<g transform="translate(0 1)"><path d="M13 50.6h38" stroke="{GLOW}" stroke-width="1" opacity="{rim}"/>'
            f'<rect x="12" y="51" width="40" height="19" rx="2.5" fill="url(#lid)" stroke="#4a4e55" stroke-width="1"/>'
            f'<g transform="translate(32 60.5) scale(.24)" fill="#8b8f96"><path mask="url(#pear-bite)" d="M0 -24C-7 -24 -9 -16 -9 -11C-9 -6 -17 -1 -17 9C-17 20 -9 25 0 25C9 25 17 20 17 9C17 -1 9 -6 9 -11C9 -16 7 -24 0 -24Z"/>'
            f'<path d="M0 -24Q1 -31 4 -34" stroke="#8b8f96" stroke-width="3" fill="none" stroke-linecap="round"/><path d="M3 -30Q12 -36 16 -28Q8 -24 3 -30Z"/></g></g>')


def back(code=False):
    """The back of his head, for peeking at the screen edge while asleep."""
    ears = f'<circle cx="8.5" cy="32" r="4" fill="{SKIN}"/><circle cx="55.5" cy="32" r="4" fill="{SKIN}"/>'
    arms = line("M12 27H6q-2 3 0 7M52 27h6q2 3 0 7", 1.6, LENS)
    hair = f'<path d="M9.5 33q4 8 10 11q-7-2-10-11ZM54.5 33q-4 8-10 11q7-2 10-11Z" fill="{HAIR}"/>'  # white fringe low on the sides'
    top = (f'<path d="M8 22C8 9 19 3 32 3s24 6 24 19Z" fill="{CAP}"/><path d="M22 20h20" stroke="{BRIM}" stroke-width="2.5" stroke-linecap="round"/>'
           if code else HAIR_TOP)
    return f'{ears}{arms}{FACE}{hair}<path d="M24 52q8 3 16 0" fill="none" stroke="{SKIN_D}" stroke-width="1.2" stroke-linecap="round"/>{top}'


def svg(art):
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="-10 -8 84 84" width="600" height="600">{art}</svg>'


def frames():
    """name -> (folder, svg). Same names as the full-body art, plus the typing frames in code/."""
    out = {}
    for code, folder in ((False, ""), (True, "code")):
        def put(name, art):
            out[f"{folder}/{name}" if folder else name] = svg(art)
        for pose in ("idle", "listen", "think", "sleep"):
            put(pose, head(pose, code=code))
        for i, k in enumerate((0, 0.5, 1)):
            put(f"talk-{i}", head("idle", k, code))
        for mood in MOODS:
            put(mood, head(mood, code=code))
            for i, k in enumerate((0, 0.5, 1)):
                put(f"{mood}-talk-{i}", head(mood, k, code))
        put("back", back(code))
    for f in "ab":
        for dim in (False, True):
            for i, k in enumerate((0, 0.5, 1)):
                name = f"typing-{f}" + ("-dim" if dim else "") + (f"-talk-{i}" if i else "")
                out[f"code/{name}"] = svg(head("idle", k, True, light=(f, dim)) + laptop(dim))
    return out


if __name__ == "__main__":
    import argparse
    import pathlib

    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("output")
    parser.add_argument("--png", action="store_true", help="Render PNGs; requires resvg-py (build-time only)")
    args = parser.parse_args()
    root = pathlib.Path(args.output)
    (root / "code").mkdir(parents=True, exist_ok=True)
    for name, art in frames().items():
        if args.png:
            import resvg_py
            (root / f"{name}.png").write_bytes(resvg_py.svg_to_bytes(svg_string=art))
        else:
            (root / f"{name}.svg").write_text(art, encoding="utf-8")
