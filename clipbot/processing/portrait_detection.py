"""Find a stable streamer overlay using local vision, never a fixed corner."""
from __future__ import annotations

import base64
import math

from .vertical_layout import validated_rect, _region_crop
from .visual import frame_jpeg, _run


def parse_detection(reply, kind):
    """Qwen returns normalized corner coordinates in [0,1000], not pixels."""
    if reply.get("found") is not True:
        return None
    box=reply.get("bbox_2d")
    if not isinstance(box,list) or len(box)!=4 or any(type(v) not in (int,float) or not math.isfinite(v) or not 0<=v<=1000 for v in box):
        return None
    try:
        x1,y1,x2,y2=[round(v/10) for v in box]
        rect=list(validated_rect([x1,y1,x2-x1,y2-y1]))
        x,y,w,h=rect
        if w<7 or h<7 or w*h>4500:
            return None
        # A webcam inset is near an edge/corner, not a person in the main scene.
        if kind=="webcam" and not ((x<=25 or x+w>=75) and (y<=25 or y+h>=75)):
            return None
        return rect
    except (ValueError,TypeError):
        return None


def iou(a,b):
    x,y,w,h=a; X,Y,W,H=b
    overlap=max(0,min(x+w,X+W)-max(x,X))*max(0,min(y+h,Y+H)-max(y,Y))
    return overlap/(w*h+W*H-overlap)


def stable_region(observations):
    """At least two independent frames must agree substantially."""
    groups=[[obs for obs in observations if iou(seed[1],obs[1])>=.55] for seed in observations]
    if not groups: return None
    best=max(groups,key=len)
    if len(best)<2: return None
    # Use union of agreeing boxes within modest margin to preserve the model.
    x=min(o[1][0] for o in best); y=min(o[1][1] for o in best)
    right=max(o[1][0]+o[1][2] for o in best); bottom=max(o[1][1]+o[1][3] for o in best)
    rect=[x,y,right-x,bottom-y]
    if rect[2]*rect[3]>4500: return None
    return rect,best[0][0]


def locate_portrait(ai, ffmpeg, source, times, kind, reference, check):
    """Each image is evaluated separately to reduce coordinate confusion."""
    observations=[]
    ref=reference.get("image","") if kind=="vtuber" else ""
    target=("the streamer's animated 2D/3D VTuber model or persistent illustrated avatar overlay, including visible hair/body; NOT game characters, HUD portraits, logos, or emotes"
            if kind=="vtuber" else "the complete rectangular webcam inset showing a real human streamer; NOT faces in the main video, game characters or video content being watched")
    prompt=f"""Locate {target} in the CURRENT stream frame. Search all corners and edges, do not assume a location. The overlay should be distinct from main content. If no clear streamer overlay, return found:false. Return JSON only: {{"found":true,"bbox_2d":[x_min,y_min,x_max,y_max]}}. Coordinates normalized 0..1000 relative to the CURRENT frame, not pixels; include the entire visible overlay. Do not invent a box."""
    if ref:
        prompt+=" First image is a saved reference of this channel's avatar appearance; match the character design in the SECOND image (current frame), not its old position."
    for second in times:
        check()
        image=frame_jpeg(ffmpeg,source,second,check,width=960)
        reply=ai.ask(prompt,([ref,image] if ref else [image]),max_tokens=150)
        rect=parse_detection(reply,kind)
        if rect: observations.append((second,rect))
    result=stable_region(observations)
    if not result: return None,{}
    rect,second=result
    new_ref={}
    if kind=="vtuber" and not ref:
        # Store only a small crop of the animated model, not the whole stream.
        jpeg=_run([ffmpeg,"-nostdin","-v","error","-ss",f"{second:.3f}","-i",str(source),"-frames:v","1","-vf",
            _region_crop(rect)+",scale=320:320:force_original_aspect_ratio=decrease:force_divisible_by=2",
            "-an","-c:v","mjpeg","-threads","1","-f","image2pipe","pipe:1"],check)
        if jpeg and len(jpeg)<250000:
            new_ref={"kind":kind,"image":base64.b64encode(jpeg).decode("ascii")}
    return rect,new_ref
