"""Word-timed ASS captions, rendered by FFmpeg/libass after final crop."""
from __future__ import annotations
import re
from pathlib import Path

STYLES = {"pop": ("&H00FFFFFF", "&H0000E5FF"), "turquoise": ("&H00FFFFFF", "&H00D6D908"),
          "minimal": ("&H00FFFFFF", "&H00FFFFFF")}


def _stamp(t):
    cs = max(0, round(t*100))
    h, cs = divmod(cs,360000)
    m, cs = divmod(cs,6000)
    s, cs = divmod(cs,100)
    return f"{h}:{m:02}:{s:02}.{cs:02}"


def _safe(text):
    return re.sub(r"[{}\\\r\n]", " ", str(text)).strip()


def word_groups(segments, start, end):
    words=[]
    for s in segments:
        for w in s.get("words", []):
            a,b=float(w["start"]),float(w["end"])
            text=_safe(w["word"])
            if b>start and a<end and text:
                words.append((max(0,a-start),min(end-start,b-start),text))
    words.sort()
    group=[]
    for word in words:
        if group and (len(group)>=4 or sum(len(w[2])+1 for w in group)+len(word[2])>30
                      or word[0]-group[-1][1]>.55 or word[1]-group[0][0]>2.5):
            yield group
            group=[]
        group.append(word)
    if group:
        yield group


def write_ass(path: Path, segments, start, end, width, height, style="pop", avatar_height=0):
    primary, accent = STYLES.get(style,STYLES["pop"])
    fontsize=round(width*(.065 if height>width else .043))
    margin=round(height*max(.13, avatar_height/100+.045))
    header=f"""[Script Info]
ScriptType: v4.00+
PlayResX: {width}
PlayResY: {height}
WrapStyle: 0
ScaledBorderAndShadow: yes
[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Caption,Arial,{fontsize},{primary},{accent},&H00101010,&H80000000,-1,0,0,0,100,100,0,0,1,{max(2,round(fontsize*.085))},2,2,35,35,{margin},1
[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines=[]
    for group in word_groups(segments,start,end):
        for i,(a,b,_) in enumerate(group):
            stop=min(group[i+1][0] if i+1<len(group) else b+.12,end-start)
            if stop<=a: continue
            text=" ".join((r"{\c&H"+accent[-6:]+r"&\fscx108\fscy108}"+w[2]+r"{\rCaption}") if j==i else w[2] for j,w in enumerate(group))
            lines.append(f"Dialogue: 0,{_stamp(a)},{_stamp(stop)},Caption,,0,0,0,,{text}")
    path.write_text(header+"\n".join(lines)+"\n",encoding="utf-8-sig")
    return len(lines)
