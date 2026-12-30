"""Jackie the character. man(state, mouth_open 0..1, shadow) returns SVG, feet at (0,0).
Run: python draw_jackie.py OUTPUT_DIR"""
SK,SD,SH="#d99a6c","#c07f52","#b87749"
HAIR,TA="#d8d8dc","#2f2a2b"
def talk_mouth(k):
    if k < .15: return '<path d="M-13 46 Q2 51 15 42" stroke="#8a4a30" stroke-width="4" fill="none" stroke-linecap="round"/>'
    b=44+18*k
    t=f'<path d="M-9 {b-7} Q0 {b-14} 9 {b-7} Q4 {b} 0 {b} Q-5 {b} -9 {b-7}Z" fill="#e0776f"/>' if k>.7 else ''
    return f'<path d="M-15 41 Q0 36 15 41 Q14 {b} 0 {b} Q-14 {b} -15 41Z" fill="#7a2f2c"/>'+t

def man(st, mouth_open=1.0, shadow=True, mood=None, developer=False, arms=None):
    # origin: feet at y=0, height ~ 330. mood: one of MOODS, drawn over idle or talk
    legs=f'''<path d="M-44 -78 L-40 -14 M44 -78 L40 -14" stroke="{SK}" stroke-width="24" stroke-linecap="round"/>
<path d="M-42 -40 l-5 4 M-36 -30 l5 4 M42 -40 l5 4 M36 -30 l-5 4" stroke="{SH}" stroke-width="2.5" stroke-linecap="round"/>
<ellipse cx="-48" cy="-9" rx="27" ry="10" fill="{SK}"/><ellipse cx="48" cy="-9" rx="27" ry="10" fill="{SK}"/>
<path d="M-76 -2 h56 M20 -2 h56" stroke="#2f7fb5" stroke-width="7" stroke-linecap="round"/><path d="M-62 -5 Q-52 -24 -38 -5 M62 -5 Q52 -24 38 -5" stroke="#2f7fb5" stroke-width="5" fill="none"/>
<path d="M-74 -112 H74 L68 -58 H8 L0 -78 L-8 -58 H-68Z" fill="#3f6ea3"/><path d="M-66 -108 L-62 -58 M66 -108 L62 -58" stroke="#fff" stroke-width="5"/>'''
    # belly: skin first, then vest riding up
    body=f'''<path d="M-58 -206 Q-92 -150 -84 -118 Q-70 -84 0 -82 Q70 -84 84 -118 Q92 -150 58 -206Z" fill="{SK}"/>
<path d="M-76 -106 Q-40 -86 0 -85 Q40 -86 76 -106" stroke="{SD}" stroke-width="4" fill="none" stroke-linecap="round"/>
<path d="M-3 -98 q4 7 8 0" stroke="#8f5733" stroke-width="4" fill="none" stroke-linecap="round"/><path d="M-9 -101 l-5 -2 M13 -101 l5 -2" stroke="#6b4a38" stroke-width="2" stroke-linecap="round"/>
<path d="M-50 -210 L-30 -210 Q-26 -176 0 -174 Q26 -176 30 -210 L50 -210 Q54 -184 72 -172 Q92 -140 88 -120 Q40 -102 0 -111 Q-40 -102 -88 -120 Q-92 -140 -72 -172 Q-54 -184 -50 -210Z" fill="#fbfaf6" stroke="#dcd8cd" stroke-width="3" stroke-linejoin="round"/>
<path d="M-50 -160 Q-54 -146 -50 -132 M-26 -160 Q-28 -144 -26 -128 M0 -160 V-130 M26 -160 Q28 -144 26 -128 M50 -160 Q54 -146 50 -132" stroke="#e6e2d8" stroke-width="3" fill="none" stroke-linecap="round"/>
<path d="M-10 -190 l4 6 M0 -188 l-2 7 M9 -191 l-3 7 M-16 -197 l5 5 M16 -197 l-5 5" stroke="#8d8a8c" stroke-width="2.6" stroke-linecap="round"/>
<path d="M-26 -208 Q0 -172 26 -208" stroke="#e8b93c" stroke-width="4.5" fill="none"/>'''
    def arm(d,w=22): return f'<path d="{d}" stroke="{SK}" stroke-width="{w}" fill="none" stroke-linecap="round" stroke-linejoin="round"/>'
    L=arm("M-62 -190 Q-108 -164 -100 -134 Q-94 -118 -74 -122")
    R=arm("M62 -190 Q108 -164 100 -134 Q94 -118 74 -122")
    if st=="listen": R=arm("M62 -190 Q122 -176 112 -222 Q106 -248 84 -258")+f'<path d="M78 -274 Q98 -270 92 -246" stroke="{SK}" stroke-width="13" fill="none" stroke-linecap="round"/>'
    if st=="talk": R=arm("M62 -190 Q112 -160 126 -204")+f'<path d="M126 -204 l-10 -18 M126 -206 l2 -20 M126 -204 l12 -16" stroke="{SK}" stroke-width="9" stroke-linecap="round"/>'
    if st=="think": R=arm("M62 -190 Q92 -172 104 -146 L52 -212",20)
    if st=="sleep":
        L=arm("M-62 -190 Q-104 -156 -60 -140 L-16 -142");R=arm("M62 -190 Q104 -156 60 -138 L10 -134")
    mouth={"talk":talk_mouth(mouth_open),
           "sleep":'<ellipse cx="0" cy="46" rx="7" ry="6" fill="#7a2f2c"/>'}.get(st,'<path d="M-13 46 Q2 51 15 42" stroke="#8a4a30" stroke-width="4" fill="none" stroke-linecap="round"/>')
    gy=6 if st=="listen" else 0
    peek=''
    if st=="listen": peek='<g><circle cx="-26" cy="-17" r="11" fill="#fff"/><circle cx="26" cy="-17" r="11" fill="#fff"/><circle cx="-23" cy="-17" r="5" fill="#3a2a20"/><circle cx="29" cy="-17" r="5" fill="#3a2a20"/></g>'
    by=-38 if st=="listen" else -25
    by2=-37 if st=="think" else by
    glasses=f'''<g transform="translate(0 {gy})"><path d="M-70 -12 H70" stroke="#1c1b20" stroke-width="6"/><path d="M-54 -16 H-6 Q-4 14 -28 15 Q-54 14 -54 -16Z M6 -16 H54 Q54 14 28 15 Q4 14 6 -16Z" fill="#1c1b20" stroke="#d6a73a" stroke-width="3.5"/><path d="M-6 -12 Q0 -17 6 -12" stroke="#d6a73a" stroke-width="4" fill="none"/><path d="M-44 -9 l-4 11 M-34 -9 l-7 18 M16 -9 l-4 11 M26 -9 l-7 18" stroke="#fff" stroke-width="3" opacity=".4" stroke-linecap="round"/></g>'''

    brows=f'M-48 {by} Q-28 {by-11} -10 {by+1} M48 {by2} Q28 {by2-11} 10 {by2+1}'
    rot={"sleep":9,"listen":-7,"think":5}.get(st,0); hy={"sleep":-262}.get(st,-272)
    extra=''
    if mood:
        m=MOODS[mood](arm)
        brows,rot,hy,extra=m["brows"],m["rot"],m.get("hy",hy),m.get("extra","")
        L,R=m.get("L",L),m.get("R",R)
        if st!="talk": mouth=m["mouth"]
    head=f'''<path d="M-20 40 h40 v32 h-40z" fill="{SD}"/><circle cx="-70" cy="0" r="15" fill="{SK}"/><circle cx="70" cy="0" r="15" fill="{SK}"/><path d="M-74 -5 q8 4 2 11 M74 -5 q-8 4 -2 11" stroke="{SD}" stroke-width="3" fill="none"/>
<path d="M-68 4 C-72 -62 -38 -82 0 -82 C38 -82 72 -62 68 4 C68 44 40 66 0 66 C-40 66 -68 44 -68 4Z" fill="{SK}"/>
<path d="M-67 0 Q-82 -20 -72 -40 Q-66 -54 -54 -52 Q-60 -26 -60 -4Z M67 0 Q82 -20 72 -40 Q66 -54 54 -52 Q60 -26 60 -4Z" fill="{HAIR}"/>
<path d="M-14 -80 Q-4 -98 12 -88 M-4 -81 Q8 -94 22 -80" stroke="{HAIR}" stroke-width="3.5" fill="none" stroke-linecap="round"/>
<path d="M-24 -60 Q0 -66 24 -60 M-18 -50 Q0 -55 18 -50" stroke="{SD}" stroke-width="3" fill="none" stroke-linecap="round"/><ellipse cx="-30" cy="-66" rx="10" ry="5" fill="#fff" opacity=".3" transform="rotate(-28 -30 -66)"/>
<path d="M-52 40 Q-30 66 0 66 Q30 66 52 40 Q30 54 0 54 Q-30 54 -52 40Z" fill="#8f8a8c" opacity=".35"/>
{mouth}{peek}<path d="{brows}" stroke="#a9a7ac" stroke-width="9" fill="none" stroke-linecap="round"/>{glasses}
<path d="M0 -4 Q-20 12 -15 22 Q0 32 15 22 Q20 12 0 -4Z" fill="{SD}"/>
<path d="M0 24 C-14 16 -34 22 -46 32 C-58 41 -70 38 -72 22 C-84 38 -72 56 -52 54 C-32 53 -14 46 0 36 C14 46 32 53 52 54 C72 56 84 38 72 22 C70 38 58 41 46 32 C34 22 14 16 0 24Z" fill="{TA}"/><path d="M-10 29 Q-30 30 -48 43 M10 29 Q30 30 48 43" stroke="#57504f" stroke-width="2.5" fill="none" stroke-linecap="round"/>{extra}'''
    z='<g font-family="DejaVu Sans" font-weight="bold" fill="#6f7ea6"><text x="80" y="-318" font-size="26">z</text><text x="100" y="-344" font-size="34">Z</text></g>' if st=="sleep" else ''
    if developer:
        body = '''<path d="M-52 -212 Q-75 -205 -83 -176 L-90 -108 Q0 -82 90 -108 L83 -176 Q75 -205 52 -212 L24 -212 Q0 -182 -24 -212Z" fill="#233647" stroke="#142533" stroke-width="3"/>
<path d="M-25 -211 Q0 -174 25 -211 M0 -189 V-108 M-53 -131 Q0 -111 53 -131" fill="none" stroke="#426278" stroke-width="3"/>
<path d="M-20 -199 L-21 -171 M20 -199 L21 -171" stroke="#70ded2" stroke-width="3"/>
<text x="-45" y="-143" font-family="monospace" font-size="25" fill="#70ded2">&lt;/&gt;</text>'''
        # Keep a coffee in the left hand; right arm still follows the expression.
        L = arm("M-62 -190 Q-112 -183 -102 -148 L-86 -154")
        L += '''<path d="M-110 -180 H-76 L-80 -146 H-106Z" fill="#f5eee0" stroke="#9b7950" stroke-width="2"/>
<path d="M-76 -175 Q-60 -179 -65 -162 Q-68 -156 -79 -158" fill="none" stroke="#f5eee0" stroke-width="5"/>
<ellipse cx="-93" cy="-180" rx="17" ry="4" fill="#6c432b"/>
<path d="M-98 -190 Q-107 -198 -98 -207 M-86 -190 Q-94 -198 -86 -207" fill="none" stroke="#b5d5df" stroke-width="2" opacity=".65"/>'''
        head += '''<path d="M-72 -51 Q-70 -91 0 -91 Q64 -91 72 -53 L-72 -51Z" fill="#233647" stroke="#142533" stroke-width="3"/>
<path d="M-72 -53 Q-28 -64 31 -52 L84 -43 Q43 -36 5 -45 L-72 -45Z" fill="#39576b"/>
<path d="M-8 -81 l-8 8 8 6 M9 -81 l8 8 -8 6" fill="none" stroke="#70ded2" stroke-width="3"/>'''
    arms=L+R if arms is None else arms
    finger=f'<path d="M52 -212 L38 -222" stroke="{SK}" stroke-width="15" stroke-linecap="round"/><path d="M46 -214 L30 -226" stroke="{SD}" stroke-width="2"/>'
    base='<ellipse cx="0" cy="2" rx="100" ry="9" opacity=".14"/>' if shadow else ''
    return f'{base}{legs}'+(body+arms if st!="listen" else body+arms)+f'<g transform="translate(0 {hy}) rotate({rot})">{head}</g>{z}'+(finger if st=="think" else '')

def back(shadow=True):
    """From behind, for peeking at the screen edge: vest rides up, shorts sag, a bit of crack."""
    legs=f'''<path d="M-44 -78 L-40 -14 M44 -78 L40 -14" stroke="{SK}" stroke-width="24" stroke-linecap="round"/>
<ellipse cx="-44" cy="-9" rx="18" ry="9" fill="{SK}"/><ellipse cx="44" cy="-9" rx="18" ry="9" fill="{SK}"/>
<path d="M-70 -2 h50 M20 -2 h50" stroke="#2f7fb5" stroke-width="7" stroke-linecap="round"/>'''
    torso=f'''<path d="M-58 -206 Q-92 -150 -84 -118 Q-70 -84 0 -82 Q70 -84 84 -118 Q92 -150 58 -206Z" fill="{SK}"/>
<path d="M-80 -124 Q-70 -118 -62 -122 M80 -124 Q70 -118 62 -122" stroke="{SD}" stroke-width="3.5" fill="none" stroke-linecap="round"/>
<path d="M0 -103 Q-3 -116 0 -128" stroke="{SH}" stroke-width="4.5" fill="none" stroke-linecap="round"/>
<path d="M-74 -116 Q0 -96 74 -116 L68 -58 H8 L0 -70 L-8 -58 H-68Z" fill="#3f6ea3"/><path d="M-66 -112 L-62 -58 M66 -112 L62 -58" stroke="#fff" stroke-width="5"/>
<path d="M-50 -210 L-30 -210 Q-26 -198 0 -197 Q26 -198 30 -210 L50 -210 Q54 -184 72 -172 Q92 -150 88 -138 Q40 -128 0 -134 Q-40 -128 -88 -138 Q-92 -150 -72 -172 Q-54 -184 -50 -210Z" fill="#fbfaf6" stroke="#dcd8cd" stroke-width="3" stroke-linejoin="round"/>
<path d="M-26 -208 Q0 -194 26 -208" stroke="#e8b93c" stroke-width="4.5" fill="none"/>'''
    arms=''.join(f'<path d="{d}" stroke="{SK}" stroke-width="22" fill="none" stroke-linecap="round" stroke-linejoin="round"/>'
                 for d in ("M-62 -190 Q-104 -164 -98 -132","M62 -190 Q104 -164 98 -132"))
    head=f'''<path d="M0 24 C-14 16 -34 22 -46 32 C-58 41 -70 38 -72 22 C-84 38 -72 56 -52 54 C-32 53 -14 46 0 36 C14 46 32 53 52 54 C72 56 84 38 72 22 C70 38 58 41 46 32 C34 22 14 16 0 24Z" fill="{TA}"/>
<path d="M-20 40 h40 v32 h-40z" fill="{SD}"/><circle cx="-70" cy="0" r="15" fill="{SK}"/><circle cx="70" cy="0" r="15" fill="{SK}"/>
<path d="M-62 -12 H-80 Q-86 -4 -80 6 M62 -12 H80 Q86 -4 80 6" stroke="#1c1b20" stroke-width="4" fill="none" stroke-linecap="round"/>
<path d="M-68 4 C-72 -62 -38 -82 0 -82 C38 -82 72 -62 68 4 C68 44 40 66 0 66 C-40 66 -68 44 -68 4Z" fill="{SK}"/>
<path d="M-68 -34 Q-66 20 0 24 Q66 20 68 -34 Q60 2 0 6 Q-60 2 -68 -34Z" fill="{HAIR}"/>
<path d="M-28 56 Q0 64 28 56" stroke="{SD}" stroke-width="3" fill="none" stroke-linecap="round"/>
<path d="M-14 -80 Q-4 -98 12 -88 M-4 -81 Q8 -94 22 -80" stroke="{HAIR}" stroke-width="3.5" fill="none" stroke-linecap="round"/>
<ellipse cx="22" cy="-56" rx="12" ry="6" fill="#fff" opacity=".3" transform="rotate(24 22 -56)"/>'''
    base='<ellipse cx="0" cy="2" rx="100" ry="9" opacity=".14"/>' if shadow else ''
    return f'{base}{legs}{torso}{arms}<g transform="translate(0 -272)">{head}</g>'

def _line(d): return f'<path d="{d}" stroke="#8a4a30" stroke-width="4" fill="none" stroke-linecap="round"/>'
# Sunglasses hide his eyes, so a mood lives in brows, mouth, head tilt, arms and small extras. Head coords: glasses y -16..15
MOODS={
 "eyeroll":lambda arm:{"brows":"M-48 -31 L-10 -31 M10 -31 L48 -31","mouth":_line("M-12 46 H12"),"rot":-6},
 "melting":lambda arm:{"brows":"M-48 -18 Q-30 -30 -10 -28 M10 -28 Q30 -30 48 -18","mouth":_line("M-15 47 q4 -4 7.5 0 t7.5 0 t7.5 0 t7.5 0"),
                       "rot":8,"hy":-264,"extra":'<path d="M52 -64 Q43 -49 52 -44 Q61 -49 52 -64Z" fill="#7ec8f0"/>'},
 "doubt":lambda arm:{"brows":"M-48 -22 L-10 -25 M10 -36 Q30 -54 50 -40","mouth":_line("M-12 46 H6 Q12 46 16 40"),"rot":-5},
 "laughing":lambda arm:{"brows":"M-48 -34 Q-28 -48 -10 -36 M48 -34 Q28 -48 10 -36","mouth":talk_mouth(1),"rot":-9,
                        "extra":'<path d="M-58 12 q-5 10 0 20 M58 12 q5 10 0 20" stroke="#5fb3f0" stroke-width="5" fill="none" stroke-linecap="round"/>',
                        "R":arm("M62 -190 Q104 -156 60 -138 L10 -134")},
 "king":lambda arm:{"brows":"M-48 -28 Q-28 -36 -10 -26 M48 -32 Q28 -42 10 -28","mouth":_line("M-13 45 Q2 50 18 37"),"rot":-4,
                    "extra":'<path d="M38 -22 v18 M29 -13 h18" stroke="#fff" stroke-width="3" stroke-linecap="round"/>',
                    "R":arm("M62 -190 Q112 -168 118 -200")+f'<path d="M110 -212 L104 -236" stroke="{SK}" stroke-width="11" stroke-linecap="round"/><rect x="104" y="-216" width="30" height="26" rx="9" fill="{SK}"/>'
                         f'<path d="M114 -208 H132 M114 -200 H132" stroke="{SD}" stroke-width="2.5" stroke-linecap="round"/>'},
 "hurt":lambda arm:{"brows":"M-48 -20 Q-30 -24 -10 -34 M48 -20 Q30 -24 10 -34","mouth":_line("M-12 50 Q0 41 12 50"),"rot":7,
                    "extra":'<ellipse cx="-58" cy="22" rx="9" ry="4" fill="#f08a9a" opacity=".8"/><ellipse cx="58" cy="22" rx="9" ry="4" fill="#f08a9a" opacity=".8"/>',
                    "L":arm("M-62 -190 Q-104 -156 -60 -140 L-16 -142"),"R":arm("M62 -190 Q104 -156 60 -138 L10 -134")},
}
POSES={"idle":("idle",0),"listen":("listen",0),"think":("think",0),"talk-0":("talk",0),"talk-1":("talk",.5),"talk-2":("talk",1),"sleep":("sleep",0),"back":("back",0)}
for mood in MOODS:  # each mood also talks: same face, moving mouth
    POSES[mood]=("idle",0,mood)
    for i,k in enumerate((0,.5,1)): POSES[f"{mood}-talk-{i}"]=("talk",k,mood)
def _arm(d): return f'<path d="{d}" stroke="{SK}" stroke-width="22" fill="none" stroke-linecap="round" stroke-linejoin="round"/>'
# Typing at a desk while the coding agent works: elbows out, hands hidden behind the lid. Two frames alternate.
TYPING_ARMS={"a":_arm("M-62 -190 Q-104 -168 -92 -138 L-46 -126")+_arm("M62 -190 Q104 -168 92 -140 L44 -132"),
             "b":_arm("M-62 -190 Q-104 -168 -92 -142 L-46 -132")+_arm("M62 -190 Q104 -168 92 -136 L44 -126")}
DESK='''<rect x="-140" y="-112" width="280" height="12" rx="4" fill="#6b4a36"/><rect x="-132" y="-100" width="264" height="8" fill="#563a2a"/>
<path d="M-128 -92 V-6 M128 -92 V-6" stroke="#563a2a" stroke-width="9" stroke-linecap="round"/>
<g transform="translate(-118 -112)"><path d="M-12 -26 H10 L8 0 H-10Z" fill="#f5eee0" stroke="#9b7950" stroke-width="2"/>
<path d="M10 -21 Q20 -22 17 -11 Q15 -7 8 -8" fill="none" stroke="#f5eee0" stroke-width="4"/>
<path d="M-4 -32 Q-10 -38 -4 -45 M4 -32 Q-2 -38 4 -45" fill="none" stroke="#b5d5df" stroke-width="2" opacity=".6"/></g>'''
# Laptop seen from behind: dark grey lid with our own grey pear (a round bite on the right), not anyone's logo.
LAPTOP='''<defs><linearGradient id="lid" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#3a3d42"/><stop offset="1" stop-color="#25272b"/></linearGradient>
<radialGradient id="glow" cx="50%" cy="70%" r="60%"><stop offset="0" stop-color="#9fe8ff" stop-opacity=".55"/><stop offset="1" stop-color="#9fe8ff" stop-opacity="0"/></radialGradient>
<mask id="bite"><rect x="-40" y="-60" width="80" height="120" fill="#fff"/><circle cx="20" cy="3" r="8" fill="#000"/></mask></defs>
<path d="M-84 -112 L-80 -200 Q-80 -204 -76 -204 H76 Q80 -204 80 -200 L84 -112Z" fill="url(#lid)" stroke="#4a4e55" stroke-width="2"/>
<g transform="translate(0 -158)" fill="#8b8f96"><path mask="url(#bite)" d="M0 -24 C-7 -24 -9 -16 -9 -11 C-9 -6 -17 -1 -17 9 C-17 20 -9 25 0 25 C9 25 17 20 17 9 C17 -1 9 -6 9 -11 C9 -16 7 -24 0 -24Z"/>
<path d="M0 -24 Q1 -31 4 -34" stroke="#8b8f96" stroke-width="2.5" fill="none" stroke-linecap="round"/><path d="M3 -30 Q12 -36 16 -28 Q8 -24 3 -30Z"/></g>
<rect x="-92" y="-114" width="184" height="6" rx="3" fill="#2e3034"/>'''
def screen_light(level):
    """Light from the screen on his face, the hoodie and a reflection in the sunglasses. level 0..1."""
    return f'''<g opacity="{level}"><path d="M-82 -206 H82" stroke="#9fe8ff" stroke-width="2" opacity=".5"/>
<ellipse cx="0" cy="-262" rx="78" ry="70" fill="url(#glow)"/>
<path d="M-50 -276 h40 v6 h-40z M10 -276 h40 v6 h-40z" fill="#9fe8ff" opacity=".55"/>
<path d="M-46 -266 h22 v3 h-22z M14 -266 h26 v3 h-26z" fill="#c8f3ff" opacity=".45"/>
<path d="M-60 -206 Q0 -196 60 -206" stroke="#9fe8ff" stroke-width="8" opacity=".25" fill="none"/></g>'''
def typing(frame="a", dim=False, mouth_open=0.0):
    art = man("talk" if mouth_open else "idle", mouth_open, True, None, True, arms=TYPING_ARMS[frame])
    return art + DESK + LAPTOP + screen_light(.6 if dim else 1)
TYPING={}  # code/typing-a.png ... code/typing-b-dim-talk-2.png
for f in "ab":
    for dim in (False, True):
        for i,k in enumerate((0,.5,1)):
            TYPING[f"typing-{f}"+("-dim" if dim else "")+(f"-talk-{i}" if i else "")]=(f,dim,k)

def svg(st,k=1.0,mood=None,shadow=True,developer=False):
    if st=="typing":
        return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="-150 -385 300 400" width="600" height="800">{typing(*k)}</svg>'
    art = back(shadow) if st=="back" else man(st,k,shadow,mood,developer)
    if developer and st == "back":
        art = art.replace('#fbfaf6', '#233647').replace('#dcd8cd', '#142533')
        art += '<path d="M-72 -323 Q-70 -363 0 -363 Q64 -363 72 -325Z" fill="#233647" stroke="#142533" stroke-width="3"/>'
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="-150 -385 300 400" width="600" height="800">{art}</svg>'
if __name__=="__main__":
    import argparse,pathlib
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output")
    parser.add_argument("--developer-png",action="store_true",help="Render developer PNGs; requires resvg-py (build-time only)")
    args=parser.parse_args()
    d=pathlib.Path(args.output);d.mkdir(parents=True,exist_ok=True)
    (d/"code").mkdir(exist_ok=True)
    for n,pose in POSES.items():
        if args.developer_png:
            import resvg_py
            (d/"code"/f"{n}.png").write_bytes(resvg_py.svg_to_bytes(svg_string=svg(*pose,developer=True)))
        else:
            (d/f"{n}.svg").write_text(svg(*pose),encoding="utf-8")
            (d/"code"/f"{n}.svg").write_text(svg(*pose,developer=True),encoding="utf-8")
    for n,frame in TYPING.items():  # only in Code Mode, while the agent works
        art=svg("typing",frame)
        if args.developer_png:
            import resvg_py
            (d/"code"/f"{n}.png").write_bytes(resvg_py.svg_to_bytes(svg_string=art))
        else:
            (d/"code"/f"{n}.svg").write_text(art,encoding="utf-8")
