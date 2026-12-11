const $ = id => document.getElementById(id);
const AU = 149597870.7;
const catalog = [
  ["1","Ceres"],["2","Pallas"],["4","Vesta"],["433","Eros"],["719","Albert"],
  ["887","Alinda"],["1036","Ganymed"],["1566","Icarus"],["1862","Apollo"],
  ["2062","Aten"],["25143","Itokawa"],["99942","Apophis"],["101955","Bennu"],
  ["162173","Ryugu"],["65803","Didymos"]
];
const bodies = [
  ["1","Mercury","#a5acba"],["2","Venus","#e2bd83"],["3","Earth–Moon","#70b6ff"],
  ["4","Mars","#e79c85"],["5","Jupiter","#d8b8a2"],["6","Saturn","#e2d5a5"],
  ["7","Uranus","#8ad2dc"],["8","Neptune","#8b9bff"]
];
const format = (v, digits=2) => new Intl.NumberFormat("en-US",{maximumFractionDigits:digits}).format(v);
const state = {result:null, day:0, busy:false, yaw:-0.6, pitch:0.65, zoom:1, fit:1, timer:null};
const canvas = $("orbit"), ctx=canvas.getContext("2d");
const clean = value => String(value).trim().toLowerCase();
function targetNumber(value) {
  const name=clean(value);
  if (/^[1-9][0-9]{0,8}$/.test(name)) return name;
  return catalog.find(([id,label]) => [clean(label),clean(id+" "+label)].includes(name))?.[0] ?? null;
}
for (const [id,label] of catalog) {
  const option=document.createElement("option");option.value=id+" "+label;$("catalog").append(option);
}
function targetLabel(id) {
  const known=catalog.find(([number])=>number===id);
  return known ? id+" "+known[1] : id;
}
function stop() {
  if (state.timer!==null) clearInterval(state.timer);
  state.timer=null;$("play").textContent="Play";$("play").setAttribute("aria-label","Play daily samples");
}
function setDay(day) {
  if (!state.result) return;
  state.day=Math.max(0,Math.min(state.result.horizon_days,Number(day)));
  $("day").value=String(state.day);
  $("day-label").textContent="Day "+state.day;
  updateInspector();drawOrbit();drawChart();
}
function renderLegend() {
  const entries=[["Sun","#f8cf78"],...bodies.filter((_,i)=>$("outer").checked||i<4).map(([,label,color])=>[label,color]),["Asteroid","#77e4c4"]];
  $("legend").replaceChildren(...entries.map(([label,color])=>{
    const span=document.createElement("span"), dot=document.createElement("i");
    dot.style.backgroundColor=color;span.append(dot,document.createTextNode(label));return span;
  }));
}
function visibleBodies() {return bodies.filter((_,i)=>$("outer").checked||i<4);}
function fitView() {
  let extent=1;
  if (state.result) for (const sample of state.result.samples) {
    for (const p of [sample.position_km,...visibleBodies().map(([id])=>sample.planetary_positions_km[id])]) {
      extent=Math.max(extent,Math.hypot(...p)/AU);
    }
  }
  state.fit=extent; state.zoom=1;
}
function resetView() {state.yaw=-0.6;state.pitch=0.65;fitView();drawOrbit();}
function project(point, scale, w, h) {
  const [x,y,z]=point.map(v=>v/AU);
  const a=Math.cos(state.yaw),b=Math.sin(state.yaw),c=Math.cos(state.pitch),d=Math.sin(state.pitch);
  const X=a*x-b*y,Y=b*x+a*y;
  return {x:w/2+X*scale,y:h/2-(c*Y-d*z)*scale,z:d*Y+c*z};
}
function drawOrbit() {
  const rect=canvas.getBoundingClientRect(), w=rect.width,h=rect.height;
  if (!w||!h) return;
  const dpr=Math.min(window.devicePixelRatio||1,2);
  if(canvas.width!==Math.round(w*dpr)||canvas.height!==Math.round(h*dpr)) {
    canvas.width=Math.round(w*dpr);canvas.height=Math.round(h*dpr);
  }
  ctx.setTransform(dpr,0,0,dpr,0,0);ctx.clearRect(0,0,w,h);
  const scale=Math.min(w,h)*0.43/state.fit*state.zoom;
  $("view-scale").textContent=format(scale,1)+" px/AU";
  // Coordinate axes represent ICRF X/Y/Z, with identical world-to-screen scale.
  for(const [axis,color,label] of [[0,"#465e79","X"],[1,"#465e79","Y"],[2,"#745b83","Z"]]){
    const p=[0,0,0],n=[0,0,0];p[axis]=state.fit*AU;n[axis]=-state.fit*AU;
    const a=project(n,scale,w,h),b=project(p,scale,w,h);
    ctx.strokeStyle=color;ctx.lineWidth=1;ctx.setLineDash([3,5]);ctx.beginPath();ctx.moveTo(a.x,a.y);ctx.lineTo(b.x,b.y);ctx.stroke();ctx.setLineDash([]);
    ctx.fillStyle="#91a5bd";ctx.font="11px monospace";ctx.fillText(label,b.x+5,b.y-5);
  }
  if(!state.result)return;
  const tracks=[...visibleBodies().map(([id,label,color])=>({label,color,points:state.result.samples.map(s=>s.planetary_positions_km[id])})),
    {label:"Asteroid "+state.result.target_number,color:"#77e4c4",points:state.result.samples.map(s=>s.position_km),asteroid:true}];
  for(const track of tracks) {
    const points=track.points.map(p=>project(p,scale,w,h));
    ctx.beginPath();points.forEach((p,i)=>i?ctx.lineTo(p.x,p.y):ctx.moveTo(p.x,p.y));ctx.strokeStyle=track.color;ctx.globalAlpha=track.asteroid?0.95:0.52;ctx.lineWidth=track.asteroid?2.5:1.4;ctx.stroke();ctx.globalAlpha=1;
    // Small points denote sampled epochs, not interpolated states.
    if(track.asteroid){for(const p of points){ctx.beginPath();ctx.arc(p.x,p.y,1.7,0,2*Math.PI);ctx.fillStyle=track.color;ctx.fill();}}
  }
  const markers=[{...project([0,0,0],scale,w,h),label:"Sun",color:"#f8cf78",radius:7},...tracks.map(t=>({...project(t.points[state.day],scale,w,h),label:t.label,color:t.color,radius:t.asteroid?5.5:4}))].sort((a,b)=>a.z-b.z);
  for(const p of markers){
    ctx.beginPath();ctx.arc(p.x,p.y,p.radius,0,2*Math.PI);ctx.fillStyle=p.color;ctx.fill();
    ctx.strokeStyle="#09111e";ctx.lineWidth=1.2;ctx.stroke();
    ctx.font="11px system-ui";ctx.fillStyle=p.color;ctx.fillText(p.label,p.x+9,p.y-7);
  }
}
function zoom(factor){state.zoom=Math.max(.35,Math.min(15,state.zoom*factor));drawOrbit();}
let drag=null;
canvas.addEventListener("pointerdown",e=>{drag={id:e.pointerId,x:e.clientX,y:e.clientY};canvas.setPointerCapture(e.pointerId);});
canvas.addEventListener("pointermove",e=>{
  if(!drag||drag.id!==e.pointerId)return;
  state.yaw+=(e.clientX-drag.x)*.008;state.pitch=Math.max(-Math.PI/2,Math.min(Math.PI/2,state.pitch+(e.clientY-drag.y)*.008));
  drag.x=e.clientX;drag.y=e.clientY;drawOrbit();
});
for(const event of ["pointerup","pointercancel","lostpointercapture"])canvas.addEventListener(event,()=>{drag=null;});
canvas.addEventListener("wheel",e=>{e.preventDefault();zoom(Math.exp(-e.deltaY*.001));},{passive:false});
canvas.addEventListener("keydown",e=>{
  const key=e.key;
  if(!["ArrowLeft","ArrowRight","ArrowUp","ArrowDown","+","=","-","Home"].includes(key))return;
  e.preventDefault();
  if(key==="+"||key==="=")zoom(1.2);else if(key==="-")zoom(1/1.2);else if(key==="Home")resetView();
  else{if(key==="ArrowLeft")state.yaw-=.15;if(key==="ArrowRight")state.yaw+=.15;
    if(key==="ArrowUp")state.pitch=Math.max(-Math.PI/2,state.pitch-.15);
    if(key==="ArrowDown")state.pitch=Math.min(Math.PI/2,state.pitch+.15);drawOrbit();}
});
$("zoom-in").addEventListener("click",()=>zoom(1.25));$("zoom-out").addEventListener("click",()=>zoom(.8));$("reset-view").addEventListener("click",resetView);
$("outer").addEventListener("change",()=>{fitView();renderLegend();drawOrbit();});
new ResizeObserver(drawOrbit).observe(canvas);
$("horizon").addEventListener("input",()=>{$("horizon-label").textContent=$("horizon").value+" days";});
$("day").addEventListener("input",()=>{stop();setDay($("day").value);});
$("play").addEventListener("click",()=>{
  if(!state.result)return;
  if(state.timer!==null){stop();return;}
  if(state.day===state.result.horizon_days)setDay(0);
  $("play").textContent="Pause";$("play").setAttribute("aria-label","Pause daily samples");
  state.timer=setInterval(()=>{if(state.day===state.result.horizon_days){stop();return;}setDay(state.day+1);},650);
});
function updateInspector(){
  const s=state.result.samples[state.day];
  $("sample-title").textContent="Day "+s.day+" · State vector";
  $("sample-date").textContent=s.date_tdb;$("sample-jd").textContent=s.jd_tdb;
  $("sample-distance").textContent=format(s.earth_moon_barycenter_distance_km,2);
  $("speed").textContent=format(Math.hypot(...s.velocity_km_s),4);
  const rows=["X","Y","Z"].map((axis,i)=>{
    const tr=document.createElement("tr");for(const value of [axis,format(s.position_km[i],3),format(s.velocity_km_s[i],6)]){
      const td=document.createElement("td");td.textContent=value;tr.append(td);}
    return tr;
  });$("vectors").replaceChildren(...rows);
}
const NS="http://www.w3.org/2000/svg";
function svgElement(tag,attrs={},text){
  const node=document.createElementNS(NS,tag);for(const [k,v] of Object.entries(attrs))node.setAttribute(k,String(v));if(text!==undefined)node.textContent=text;return node;
}
function drawChart(){
  const svg=$("distance-chart");svg.replaceChildren();
  if(!state.result){svg.append(svgElement("text",{x:320,y:115,"text-anchor":"middle",fill:"#9aadc5","font-size":13},"Run a prediction to plot daily distances."));return;}
  const values=state.result.samples.map(s=>s.earth_moon_barycenter_distance_km);
  const min=Math.min(...values),max=Math.max(...values),pad=Math.max((max-min)*.1,1);
  const lo=Math.max(0,min-pad),hi=max+pad,x=i=>100+515*i/(values.length-1),y=v=>190-165*(v-lo)/(hi-lo);
  for(let i=0;i<5;i++){const value=lo+(hi-lo)*i/4,yy=y(value);
    svg.append(svgElement("line",{x1:100,x2:615,y1:yy,y2:yy,stroke:"#27374b","stroke-dasharray":"3 4"}),
      svgElement("text",{x:93,y:yy+4,"text-anchor":"end",fill:"#9aadc5","font-size":11},format(value,0)));
  }
  const ticks=[...new Set([0,Math.round((values.length-1)/2),values.length-1])];
  for(const i of ticks)svg.append(svgElement("text",{x:x(i),y:214,"text-anchor":"middle",fill:"#9aadc5","font-size":11},"Day "+i));
  svg.append(svgElement("polyline",{points:values.map((v,i)=>x(i)+","+y(v)).join(" "),fill:"none",stroke:"#77e4c4","stroke-width":2.5}),
    svgElement("line",{x1:x(state.day),x2:x(state.day),y1:25,y2:190,stroke:"#77b7ff","stroke-dasharray":"4 4"}),
    svgElement("circle",{cx:x(state.day),cy:y(values[state.day]),r:5,fill:"#77b7ff",stroke:"#111a29","stroke-width":2}));
  const minDay=state.result.sampled_minimum.day;
  svg.append(svgElement("circle",{cx:x(minDay),cy:y(values[minDay]),r:4,fill:"#f8cf78"}));
  svg.setAttribute("aria-label","Daily distances in kilometers. Minimum "+format(min,2)+" km, day "+minDay+". Selected day "+state.day+".");
  $("chart-summary").textContent="Day "+state.day+": "+format(values[state.day],2)+" km · Gold point: sampled minimum. Vertical axis is zoomed to the sampled range.";
}
function validateResult(result, request){
  if(result?.schema_version!==1||result.target_number!==request.target_number||
    result.initial_date_tdb!==request.initial_date_tdb||result.horizon_days!==request.horizon_days||
    result.frame!=="ICRF"||result.time_scale!=="TDB"||result.center!=="Sun (10)"||
    !Array.isArray(result.samples)||result.samples.length!==request.horizon_days+1||
    !Array.isArray(result.warnings)||result.model?.steps_per_day!==request.steps_per_day||
    !result.source||!result.sampled_minimum)throw Error("Unexpected prediction response.");
  const validVector=v=>Array.isArray(v)&&v.length===3&&v.every(Number.isFinite);
  for(const [i,s] of result.samples.entries()){
    if(s.day!==i||typeof s.date_tdb!=="string"||!validVector(s.position_km)||!validVector(s.velocity_km_s)||
      !Number.isFinite(s.earth_moon_barycenter_distance_km)||s.earth_moon_barycenter_distance_km<0||
      !bodies.every(([id])=>validVector(s.planetary_positions_km?.[id])))throw Error("Invalid sample in prediction response.");
  }
  const m=result.sampled_minimum, min=result.samples.reduce((a,b)=>a.earth_moon_barycenter_distance_km<=b.earth_moon_barycenter_distance_km?a:b);
  if(m.day!==min.day||m.date_tdb!==min.date_tdb||m.distance_km!==min.earth_moon_barycenter_distance_km||
    m.at_boundary!==(min.day===0||min.day===request.horizon_days))throw Error("Invalid sampled minimum.");
  return result;
}
function showResult(result){
  state.result=result;stop();$("empty-view").hidden=true;
  const minimum=result.sampled_minimum;
  $("viewer-title").textContent=targetLabel(result.target_number)+" · Heliocentric trajectories";
  $("min-distance").textContent=format(minimum.distance_km,2);$("min-date").textContent=minimum.date_tdb;
  $("boundary").textContent=minimum.at_boundary?"Window boundary · actual minimum may lie outside":"Interior daily sample · not continuous";
  $("sample-count").textContent=String(result.samples.length);
  $("method-label").textContent="RK4 · "+result.model.steps_per_day+" steps/day";
  $("day").max=String(result.horizon_days);$("day").disabled=false;$("play").disabled=false;
  $("export-json").disabled=false;$("export-csv").disabled=false;
  $("warnings").replaceChildren(...result.warnings.map(value=>{const li=document.createElement("li");li.textContent=value;return li;}));
  $("provenance").textContent=JSON.stringify({frame:result.frame,time_scale:result.time_scale,center:result.center,model:result.model,source:result.source},null,2);
  resetView();renderLegend();setDay(0);
}
function resetResult(){
  stop();state.result=null;state.day=0;
  $("empty-view").hidden=false;$("viewer-title").textContent="Heliocentric trajectories";
  for(const id of ["day","play","export-json","export-csv"])$(id).disabled=true;
  $("day").max="0";$("day").value="0";$("day-label").textContent="Day —";
  for(const id of ["min-distance","min-date","speed","sample-count","sample-date","sample-jd","sample-distance"])$(id).textContent="—";
  $("boundary").textContent="Daily samples only";$("method-label").textContent="Awaiting prediction";$("sample-title").textContent="Selected sample";
  for(const tr of $("vectors").rows)for(const td of [...tr.cells].slice(1))td.textContent="—";
  $("provenance").textContent="";const li=document.createElement("li");li.textContent="Run a prediction to inspect source details.";$("warnings").replaceChildren(li);
  $("chart-summary").textContent="No samples yet.";$("distance-chart").setAttribute("aria-label","Daily sampled distance chart. No data loaded.");
  resetView();drawChart();renderLegend();
}
$("prediction-form").addEventListener("submit",async e=>{
  e.preventDefault();if(state.busy)return;
  $("error").hidden=true;
  const id=targetNumber($("asteroid").value);
  if(!id){resetResult();$("status").textContent="No prediction loaded. Check the asteroid and retry.";$("error").textContent="Choose a known catalog name or enter a positive numbered asteroid (up to 9 digits).";$("error").hidden=false;return;}
  const request={target_number:id,initial_date_tdb:$("epoch").value,horizon_days:Number($("horizon").value),steps_per_day:Number($("resolution").value)};
  resetResult();state.busy=true;$("run").disabled=true;$("run").textContent="Computing prediction…";
  $("status").textContent="Requesting validated initial states and propagating "+targetLabel(id)+"…";
  try{
    const response=await fetch("/v1/propagate",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(request),signal:AbortSignal.timeout(180000)});
    if(!response.ok){throw Error(({422:"Invalid date, horizon or initial state.",429:"The prediction engine is busy. Try again.",502:"JPL Horizons could not supply validated initial states."})[response.status]||"Prediction request failed (HTTP "+response.status+").");}
    showResult(validateResult(await response.json(),request));
    $("status").textContent="Prediction complete · "+targetLabel(id)+" · "+request.horizon_days+" days.";
  }catch(error){$("error").textContent=error.name==="TimeoutError"?"The request timed out. Try again.":String(error.message||"Unable to load prediction.");$("error").hidden=false;$("status").textContent="No prediction loaded. Check the request and retry.";}
  finally{state.busy=false;$("run").disabled=false;$("run").textContent="Run prediction ↗";}
});
function download(text,type,extension){
  if(!state.result)return;
  const file=new Blob([text],{type}),url=URL.createObjectURL(file),link=document.createElement("a");
  link.href=url;link.download="asteroid-"+state.result.target_number+"-"+state.result.initial_date_tdb+"."+extension;document.body.append(link);link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);
}
$("export-json").addEventListener("click",()=>download(JSON.stringify(state.result,null,2),"application/json","json"));
$("export-csv").addEventListener("click",()=>{
  const header=["day","date_tdb","jd_tdb","x_km","y_km","z_km","vx_km_s","vy_km_s","vz_km_s","earth_moon_barycenter_distance_km"];
  const rows=state.result.samples.map(s=>[s.day,s.date_tdb,s.jd_tdb,...s.position_km,...s.velocity_km_s,s.earth_moon_barycenter_distance_km].join(","));
  download([header.join(","),...rows].join("\n")+"\n","text/csv","csv");
});
renderLegend();drawOrbit();drawChart();
