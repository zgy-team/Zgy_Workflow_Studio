
"use strict";
// Only receives the owner's narrow view, not the private envelope.
const rows=document.getElementById("view");
const exact=(obj,keys)=>obj && typeof obj === "object" && !Array.isArray(obj) &&
  Object.keys(obj).sort().join(",")===keys.slice().sort().join(",");
const host=v=>v==="blender"||v==="maya";
const num=v=>typeof v==="number"&&Number.isFinite(v);
const int=v=>Number.isSafeInteger(v)&&v>=0;
const flag=v=>typeof v==="boolean";
const text=(parts)=>parts.forEach(item=>{const li=document.createElement("li");li.textContent=item;rows.append(li);});
window.projectHostView=function(value) {
  rows.replaceChildren();document.getElementById("empty").hidden=Boolean(value); // Never keep old data on unsupported/stale responses.
  if(!value||typeof value.kind!=="string")return false;
  if(value.kind==="disconnected"&&exact(value,["kind"])){text(["已断开连接"]);return true;}
  if(value.kind==="paired"&&exact(value,["kind","host","report","targets"])&&host(value.host)&&flag(value.report)&&flag(value.targets)){
    text([value.host==="blender"?"Blender":"Maya","配对已确认 · 只读（读取时再核对）"]);return true;
  }
  if(value.kind==="snapshot"&&exact(value,["kind","host","mode","saved","dirty","frame","playback","fps","selection_count","selection_truncated"])&&
      host(value.host)&&["object","other"].includes(value.mode)&&flag(value.saved)&&(value.dirty===null||flag(value.dirty))&&
      num(value.frame)&&Array.isArray(value.playback)&&value.playback.length===2&&value.playback.every(num)&&value.playback[0]<=value.playback[1]&&
      num(value.fps)&&value.fps>0&&value.fps<=1000000&&int(value.selection_count)&&value.selection_count<=100000000&&flag(value.selection_truncated)){
    text([value.host==="blender"?"Blender":"Maya","当前帧："+value.frame,
          "播放范围："+value.playback[0]+" – "+value.playback[1],"FPS："+value.fps,
          "选择对象："+value.selection_count+(value.selection_truncated?"（部分名称）":""),
          "模式："+(value.mode==="object"?"物体模式":"其他模式"),
          value.saved?"已保存场景":"未保存场景",value.dirty===null?"修改状态未知":value.dirty?"有未保存修改":"无未保存修改"]);return true;
  }
  if(value.kind==="report"&&exact(value,["kind","host","meshes","cameras","armatures","libraries"])&&value.host==="blender"&&
      [value.meshes,value.cameras,value.armatures,value.libraries].every(n=>int(n)&&n<=100000)){
    text(["Blender","网格："+value.meshes,"相机："+value.cameras,"骨架："+value.armatures,"文件外部库："+value.libraries]);return true;
  }
  if(value.kind==="targets"&&exact(value,["kind","host","checks"])&&value.host==="blender"&&Array.isArray(value.checks)&&
      value.checks.length>0&&value.checks.length<=128){
    const labels={eligible:"当前资格通过",missing:"视图层不存在",hidden:"不可见",unselectable:"禁止选择",not_mesh:"不是网格"};
    if(value.checks.every((r,i)=>exact(r,["index","format","status"])&&r.index===i+1&&["fbx","obj-snapshot"].includes(r.format)&&
         Object.hasOwn(labels,r.status)&&(r.status!=="not_mesh"||r.format==="obj-snapshot"))){
      text(["Blender",...value.checks.map(r=>"目标 "+r.index+" · "+(r.format==="fbx"?"FBX":"OBJ")+"："+labels[r.status])]);return true;
    }
  }
  text(["结果不可用，请重新读取。"]);return false;
};

// Fixed safe projection proof: compare all intended text rows, not raw/private
// names or string needles. Independent DOM check used by both native/Chromium.
window.proveHostView=function(v){
  if(window.projectHostView(v)!==(v!==null))return false;
  let expected=[];
  if(v!==null){
    if(v.kind==="paired")expected=[v.host==="blender"?"Blender":"Maya","配对已确认 · 只读（读取时再核对）"];
    else if(v.kind==="snapshot")expected=[v.host==="blender"?"Blender":"Maya",
      "当前帧："+String(v.frame),"播放范围："+String(v.playback[0])+" – "+String(v.playback[1]),"FPS："+String(v.fps),
      "选择对象："+String(v.selection_count)+(v.selection_truncated?"（部分名称）":""),
      "模式："+(v.mode==="object"?"物体模式":"其他模式"),
      v.saved?"已保存场景":"未保存场景",v.dirty===null?"修改状态未知":v.dirty?"有未保存修改":"无未保存修改"];
    else if(v.kind==="report")expected=["Blender","网格："+String(v.meshes),"相机："+String(v.cameras),
      "骨架："+String(v.armatures),"文件外部库："+String(v.libraries)];
    else if(v.kind==="targets"){
      const labels={eligible:"当前资格通过",missing:"视图层不存在",hidden:"不可见",unselectable:"禁止选择",not_mesh:"不是网格"};
      expected=["Blender",...v.checks.map(r=>"目标 "+String(r.index)+" · "+(r.format==="fbx"?"FBX":"OBJ")+"："+labels[r.status])];
    } else if(v.kind==="disconnected")expected=["已断开连接"];
    else return false;
  }
  return rows.children.length===expected.length&&Array.from(rows.children).every((r,i)=>r.tagName==="LI"&&r.textContent===expected[i]);
};
