const $=id=>document.getElementById(id);
let current=null,busy=false;
const fmt=(n,d=6)=>Number(n).toFixed(d);
function error(message){$("obs-error").textContent=message;$("obs-error").hidden=!message;}
function status(message){$("obs-status").textContent=message;}
function setBusy(value){busy=value;for(const id of ["ingest","saved","refresh"])$(id).disabled=value;}
function selectFrame(index){
  if(!current)return;
  const f=current.frames[index];
  if(!f)return;
  $("frame-select").value=String(index);
  const base="/v1/observations/"+current.set_id+"/frames/"+f.frame_id;
  $("frame-preview").src=base+"/preview";$("frame-preview").hidden=false;
  $("preview-empty").hidden=true;$("download-frame").href=base+"/calibrated";$("download-frame").hidden=false;
  $("obs-title").textContent=f.original.original_name;
  $("ra").textContent=fmt(f.center_ra_icrs_deg)+"°";$("dec").textContent=fmt(f.center_dec_icrs_deg)+"°";
  $("jd").textContent=fmt(f.mid_jd_utc,8);$("instrument").textContent=f.instrument||f.telescope||"Unspecified";
  $("frame-wcs").textContent=f.wcs_frame;
}
function show(data){
  current=data;$("frame-select").replaceChildren(...data.frames.map((f,i)=>{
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
