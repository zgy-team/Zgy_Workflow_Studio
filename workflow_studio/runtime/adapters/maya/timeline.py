"""Read the saved scene playback range without executing any Maya script node."""
import math
import re
from ...model import ValidationError

FLAGS={"-min":"minTime","-max":"maxTime","-ast":"animationStartTime","-aet":"animationEndTime",
       "-minTime":"minTime","-maxTime":"maxTime","-animationStartTime":"animationStartTime","-animationEndTime":"animationEndTime"}
NUMBER=re.compile(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?\Z")
ORDER=("minTime","maxTime","animationStartTime","animationEndTime")

def parse_playback(text):
    """Only accept a standalone four-flag playbackOptions data record, not MEL."""
    if not isinstance(text,str) or len(text)>2048:return None
    text=text.strip()
    if text.endswith(";"):text=text[:-1].rstrip()
    tokens=text.split()
    if len(tokens)!=9 or tokens[0]!="playbackOptions":return None
    result={}
    for flag,raw in zip(tokens[1::2],tokens[2::2]):
        key=FLAGS.get(flag)
        if key is None or key in result or not NUMBER.fullmatch(raw):return None
        number=float(raw)
        if not math.isfinite(number) or abs(number)>1000000:return None
        result[key]=number
    if set(result)!=set(ORDER) or result["minTime"]>result["maxTime"] or result["animationStartTime"]>result["animationEndTime"]:return None
    return result

def saved_timeline(cmds):
    snapshots=[]
    for node in cmds.ls(type="script") or []:
        # Referenced rigs may own identically named or numerically renamed nodes.
        # Never use their playback options for a parent animation scene.
        if cmds.referenceQuery(node,isNodeReferenced=True):continue
        if cmds.getAttr(node+".scriptType")!=6 or cmds.getAttr(node+".sourceType")!=0:continue
        record=parse_playback(cmds.getAttr(node+".before"))
        if record is not None and record not in snapshots:snapshots.append(record)
    if len(snapshots)!=1:
        raise ValidationError("Cannot uniquely determine the saved animation scene playback range; specify frames explicitly")
    return snapshots[0]
