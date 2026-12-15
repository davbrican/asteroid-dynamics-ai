const $=id=>document.getElementById(id);
let current=null,busy=false,detection=null,selectedCandidate=null;
const fmt=(n,d=6)=>Number(n).toFixed(d);
function error(message){$("obs-error").textContent=message;$("obs-error").hidden=!message;}
function status(message){$("obs-status").textContent=message;}
function setBusy(value){busy=value;for(const id of ["ingest","saved","refresh"])$(id).disabled=value;$("detect").disabled=value||!current||current.frames.length<3;}
function selectFrame(index){
  if(!current)return;
  const f=current.frames[index];
  if(!f)return;
  $("frame-select").value=String(index);
  const base="/v1/observations/"+current.set_id+"/frames/"+f.frame_id;
  $("frame-preview").src=base+"/preview";$("frame-preview").hidden=false;$("preview-layer").hidden=false;
  $("preview-empty").hidden=true;$("download-frame").href=base+"/calibrated";$("download-frame").hidden=false;
  $("obs-title").textContent=f.original.original_name;
  $("ra").textContent=fmt(f.center_ra_icrs_deg)+"°";$("dec").textContent=fmt(f.center_dec_icrs_deg)+"°";
  $("jd").textContent=fmt(f.mid_jd_utc,8);$("instrument").textContent=f.instrument||f.telescope||"Unspecified";
  $("frame-wcs").textContent=f.wcs_frame;$("invalid-pixels").textContent=String(f.mask?.invalid??0);drawOverlay(f);
}
function show(data){
  current=data;clearDetection();$("frame-select").replaceChildren(...data.frames.map((f,i)=>{
    const option=document.createElement("option");option.value=String(i);option.textContent=(i+1)+" · "+f.original.original_name;return option;
  }));
  $("frame-select").disabled=false;
  $("sequence").replaceChildren(...data.frames.map((f,i)=>{
    const tr=document.createElement("tr");const td=document.createElement("td"),button=document.createElement("button");
    button.type="button";button.textContent=String(i+1);button.setAttribute("aria-label","Inspect frame "+(i+1));
    button.onclick=()=>selectFrame(i);td.append(button);tr.append(td);
    for(const text of [f.mid_utc,String(f.exposure_seconds),f.width+" × "+f.height]){
      const cell=document.createElement("td");cell.textContent=text;tr.append(cell);
    }return tr;
  }));
  $("obs-warnings").replaceChildren(...data.warnings.map(w=>{const li=document.createElement("li");li.textContent=w;return li;}));
  $("obs-manifest").textContent=JSON.stringify(data,null,2);selectFrame(0);
}
async function request(path,options){
  const res=await fetch(path,options);
  if(!res.ok){const data=await res.json().catch(()=>({}));throw Error(typeof data.detail==="string"?data.detail:"Request failed (HTTP "+res.status+").");}
  return res.json();
}
async function refresh(){
  const data=await request("/v1/observations");
  const defaultOption=document.createElement("option");defaultOption.value="";defaultOption.textContent="Select a set";
  $("saved").replaceChildren(defaultOption,...data.sets.map(s=>{
    const option=document.createElement("option");option.value=s.set_id;option.textContent=s.first_mid_utc+" · "+s.frames+" frame(s) · "+s.mode;return option;
  }));
  if(current)$("saved").value=current.set_id;
}
$("mode").onchange=()=>{
  const raw=$("mode").value==="raw";$("masters").hidden=!raw;
  for(const id of ["bias","dark","flat"])$(id).required=raw;
};
$("frame-select").onchange=()=>selectFrame(Number($("frame-select").value));
$("refresh").onclick=()=>refresh().catch(e=>error(e.message));
$("saved").onchange=async()=>{
  if(busy||!$("saved").value)return;
  setBusy(true);error("");try{show(await request("/v1/observations/"+$("saved").value));status("Observation set loaded.");}
  catch(e){error(e.message);}finally{setBusy(false);}
};
$("observation-form").onsubmit=async e=>{
  e.preventDefault();if(busy)return;error("");
  const files=[...$("science").files],mode=$("mode").value;
  const masters=mode==="raw"?["bias","dark","flat"].map(k=>[k,$(k).files[0]]):[];
  const all=[...files,...masters.map(([,f])=>f)];
  if(files.length<1||files.length>12||all.some(f=>!f||f.size>16*1024**2)||all.reduce((a,f)=>a+f.size,0)>64*1024**2){error("Select valid bounded FITS inputs.");return;}
  const form=new FormData();for(const f of files)form.append("science",f);
  form.append("mode",mode);if($("hdu").value!=="")form.append("hdu",$("hdu").value);
  for(const [role,file] of masters)form.append(role,file);
  setBusy(true);status("Validating and processing science exposures…");
  try{const data=await request("/v1/observations",{method:"POST",body:form});show(data);await refresh();status("Observation set saved · "+data.frames.length+" frame(s).");}
  catch(e){error(e.message);status("No new observation set saved.");}finally{setBusy(false);}
};
refresh().catch(e=>error(e.message));

function drawOverlay(f){
  const svg=$("candidate-overlay");svg.replaceChildren();
  svg.setAttribute("viewBox","0 0 "+f.width+" "+f.height);
  svg.setAttribute("preserveAspectRatio","none");
  const point=selectedCandidate?.detections.find(d=>d.frame_id===f.frame_id);
  if(!point)return;
  const circle=document.createElementNS("http://www.w3.org/2000/svg","circle");
  circle.setAttribute("cx",String(point.x_px+.5));circle.setAttribute("cy",String(f.height-point.y_px-.5));
  circle.setAttribute("r",String(Math.max(5,f.width*.018)));
  circle.setAttribute("fill","none");circle.setAttribute("stroke","#77e4c4");
  circle.setAttribute("stroke-width","2");circle.setAttribute("vector-effect","non-scaling-stroke");svg.append(circle);
}
function clearDetection(){
  detection=null;selectedCandidate=null;
  $("candidate-table").replaceChildren();$("track-table").replaceChildren();
  $("detection-diagnostics").replaceChildren();$("candidate-overlay").replaceChildren();
  $("export-detection").disabled=true;$("detect-error").hidden=true;
  $("detect-status").textContent=current?.frames.length>=3?"Ready to detect moving sources.":"Detection requires at least three exposures.";
}
function showCandidate(candidate){
  selectedCandidate=candidate;
  $("track-table").replaceChildren(...candidate.detections.map(d=>{
    const row=document.createElement("tr"),first=document.createElement("td"),button=document.createElement("button");
    button.type="button";button.textContent=d.mid_utc;button.onclick=()=>selectFrame(d.frame_index);
    first.append(button);row.append(first);
    for(const text of [fmt(d.ra_icrs_deg),fmt(d.dec_icrs_deg),fmt(d.snr_proxy,1)]){
      const cell=document.createElement("td");cell.textContent=text;row.append(cell);
    }return row;
  }));
  selectFrame(candidate.detections[0].frame_index);
}
$("detect").onclick=async()=>{
  if(busy||!current||current.frames.length<3)return;
  clearDetection();setBusy(true);$("detect-status").textContent="Extracting compact sources and associating tracklets…";
  try{
    detection=await request("/v1/observations/"+current.set_id+"/detect",{method:"POST",
      headers:{"Content-Type":"application/json"},body:"{}"});
    const report=detection.report;
    $("candidate-table").replaceChildren(...report.candidates.map(c=>{
      const row=document.createElement("tr"),first=document.createElement("td"),button=document.createElement("button");
      button.type="button";button.textContent=c.candidate_id;button.onclick=()=>showCandidate(c);first.append(button);row.append(first);
      for(const text of [c.detections.length,fmt(c.rate_arcsec_min,3),fmt(c.rms_arcsec,3)]){
        const td=document.createElement("td");td.textContent=String(text);row.append(td);
      }return row;
    }));
    $("detection-diagnostics").replaceChildren(...report.frames.map(f=>{
      const p=document.createElement("p");p.textContent=f.mid_utc+": "+f.source_count+" compact sources, "+f.stationary_count+" stationary-like";return p;
    }));
    const summary=document.createElement("p");summary.textContent="Ambiguous seeds: "+report.diagnostics.ambiguous_seeds+" · Conflicts rejected: "+report.diagnostics.conflicting_hypotheses;
    $("detection-diagnostics").append(summary);
    if(report.diagnostics.search_work){const work=document.createElement("p");work.textContent="Search: "+report.diagnostics.search_mode+" · Endpoint evaluations: "+report.diagnostics.search_work.endpoint_evaluations+" / "+report.diagnostics.work_limit;$("detection-diagnostics").append(work);}
    $("detect-status").textContent=report.candidates.length+" unverified candidate(s).";
    $("export-detection").disabled=false;
    if(report.candidates.length)showCandidate(report.candidates[0]);
  }catch(e){$("detect-error").textContent=e.message;$("detect-error").hidden=false;$("detect-status").textContent="Detection failed; no report loaded.";}
  finally{setBusy(false);}
};
$("export-detection").onclick=()=>{
  if(!detection)return;
  const url=URL.createObjectURL(new Blob([JSON.stringify(detection.report,null,2)],{type:"application/json"}));
  const a=document.createElement("a");a.href=url;a.download="detection-"+detection.report.set_id+".json";
  document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);
};
