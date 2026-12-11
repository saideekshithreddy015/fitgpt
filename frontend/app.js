const $ = (id) => document.getElementById(id);
const oauthHash = new URLSearchParams(window.location.hash.slice(1));
const oauthToken = oauthHash.get("access_token");
if (oauthToken) { localStorage.setItem("fitgpt_token", oauthToken); history.replaceState(null, "", window.location.pathname + window.location.search); }
let token = oauthToken || localStorage.getItem("fitgpt_token");
let pendingAiLog = null;
const api = async (path, options={}) => {
  const headers = {"Content-Type":"application/json", ...(options.headers||{})};
  if (token) headers.Authorization = `Bearer ${token}`;
  const res = await fetch(path,{...options,headers});
  const data = await res.json().catch(()=>({}));
  if (!res.ok) throw new Error(data.detail || "Something went wrong");
  return data;
};
function showApp(on){$("auth-view").classList.toggle("hidden",on);$("app-view").classList.toggle("hidden",!on);$("logout").classList.toggle("hidden",!on);}
$("google-login").onclick=()=>{window.location.assign("/api/auth/google");};
$("logout").onclick=()=>{token=null;localStorage.removeItem("fitgpt_token");showApp(false);};
async function loadDashboard(){const [me,profile,foods,workouts,dash]=await Promise.all([api("/api/users/me"),api("/api/profile"),api("/api/foods/today"),api("/api/workouts"),api("/api/dashboard")]);showApp(true);$("welcome-name").textContent=me.name;$("today").textContent=new Date().toLocaleDateString(undefined,{weekday:"short",month:"short",day:"numeric"});const t=dash.targets||{};const n=foods.totals||{};$("stats").innerHTML=[["Calories",`${n.calories||0} kcal`,t.calorie_target?`Target ${t.calorie_target}`:"Add profile"],["Protein",`${n.protein_g||0} g`,t.protein_target_g?`Target ${t.protein_target_g} g`:"Add profile"],["BMI",t.bmi??"—","Estimate"],["BMR",t.bmr?`${t.bmr} kcal`:"—","Daily resting estimate"]].map(x=>`<div class="stat"><small>${x[0]}</small><strong>${x[1]}</strong><small>${x[2]}</small></div>`).join("");$("food-list").innerHTML=foods.entries.length?foods.entries.map(f=>`<div class="list-item"><span>${f.food_name} · ${f.quantity_g} g</span><b>${f.calories} kcal</b></div>`).join(""):"<p class='muted'>No food logged today yet.</p>";$("workout-list").innerHTML=workouts.length?workouts.slice(0,8).map(w=>`<div class="list-item"><span>${w.activity} · ${w.duration_min} min</span><b>${w.calories_burned} kcal</b></div>`).join(""):"<p class='muted'>No workouts logged yet.</p>";if(profile.profile){const p=profile.profile;$("age").value=p.age;$("sex").value=p.sex;$("height").value=p.height_cm;$("weight").value=p.weight_kg;$("activity").value=p.activity_level;$("goal").value=p.goal;}await refreshDailyLogs();}
$("profile-form").onsubmit=async e=>{e.preventDefault();try{const data={age:+$("age").value,sex:$("sex").value,height_cm:+$("height").value,weight_kg:+$("weight").value,activity_level:$("activity").value,goal:$("goal").value};const out=await api("/api/profile",{method:"PUT",body:JSON.stringify(data)});$("profile-message").textContent=`Saved. Estimated maintenance: ${out.targets.tdee} kcal/day.`;await loadDashboard();}catch(err){$("profile-message").textContent=err.message;}};
$("estimate-food").onclick=async()=>{try{const out=await api("/api/foods/estimate",{method:"POST",body:JSON.stringify({text:$("food-text").value})});$("food-note").textContent=out.note||"Review this estimate before saving.";if(out.calories!==undefined){$("food-qty").value=out.quantity_g;$("food-cal").value=out.calories;$("food-pro").value=out.protein_g;$("food-carb").value=out.carbs_g;$("food-fat").value=out.fat_g;$("food-fibre").value=out.fibre_g;}}catch(err){$("food-note").textContent=err.message;}};
$("food-form").onsubmit=async e=>{e.preventDefault();try{await api("/api/foods",{method:"POST",body:JSON.stringify({food_name:$("food-text").value,quantity_g:+$("food-qty").value,calories:+$("food-cal").value,protein_g:+$("food-pro").value,carbs_g:+$("food-carb").value,fat_g:+$("food-fat").value,fibre_g:+$("food-fibre").value})});$("food-note").textContent="Food saved.";await loadDashboard();}catch(err){$("food-note").textContent=err.message;}};
$("workout-form").onsubmit=async e=>{e.preventDefault();try{const out=await api("/api/workouts",{method:"POST",body:JSON.stringify({activity:$("workout-name").value,duration_min:+$("workout-duration").value,intensity:$("workout-intensity").value})});$("workout-message").textContent=`Saved. Estimated ${out.calories_burned} kcal burned.`;await loadDashboard();}catch(err){$("workout-message").textContent=err.message;}};
if(token)loadDashboard().then(()=>showPage("dashboard")).catch(()=>{token=null;localStorage.removeItem("fitgpt_token");showApp(false);});else showApp(false);


async function refreshDailyLogs(){
  const host=$("daily-log-list"); if(!host || !token) return;
  try{
    const rows=await api("/api/logs/today");
    host.innerHTML=rows.length?rows.map(r=>`<div class="list-item"><span><small class="log-category">${r.category}</small><br>${r.summary}</span><time>${new Date(r.logged_at).toLocaleTimeString([], {hour:"2-digit",minute:"2-digit"})}</time></div>`).join(""):"<p class='muted'>Your confirmed daily logs will appear here.</p>";
    const water=rows.filter(r=>r.category==="water").reduce((sum,r)=>sum+(Number(r.data.amount_ml)||0),0);
    const latestSteps=rows.find(r=>r.category==="steps");
    const sleep=rows.filter(r=>r.category==="sleep").reduce((sum,r)=>sum+(Number(r.data.duration_min)||0),0)/60;
    $("stats").insertAdjacentHTML("beforeend",[
      ["Water",water?Math.round(water)+" ml":"—","Logged today"],
      ["Steps",latestSteps?Number(latestSteps.data.steps||0).toLocaleString():"—",latestSteps?"Latest manual log":"No step log"],
      ["Sleep",sleep?sleep.toFixed(1)+" h":"—","Logged today"]
    ].map(x=>`<div class="stat"><small>${x[0]}</small><strong>${x[1]}</strong><small>${x[2]}</small></div>`).join(""));
  }catch(e){host.innerHTML="<p class='muted'>Daily logbook is unavailable right now.</p>";}
}
async function quickLog(category,summary,data){
  const out=await api("/api/logs/confirm",{method:"POST",body:JSON.stringify({category,summary,data})});
  $("quick-message").textContent="✓ "+out.summary; await loadDashboard();
}
$("water-form").onsubmit=async e=>{e.preventDefault();try{const ml=+$("water-amount").value;await quickLog("water",`Water intake: ${ml} ml`,{amount_ml:ml});e.target.reset();}catch(err){$("quick-message").textContent=err.message;}};
$("steps-form").onsubmit=async e=>{e.preventDefault();try{const steps=+$("steps-count").value;await quickLog("steps",`Walking: ${steps.toLocaleString()} steps (manual log)`,{steps,source:"manual"});e.target.reset();}catch(err){$("quick-message").textContent=err.message;}};
$("sleep-form").onsubmit=async e=>{e.preventDefault();try{const hours=+$("sleep-hours").value;await quickLog("sleep",`Sleep: ${hours} hours`,{duration_min:hours*60});e.target.reset();}catch(err){$("quick-message").textContent=err.message;}};


let historyOffset = 0;
let historyHasMore = false;
function showPage(page){
  const titles={dashboard:"Overview",library:"Training library",food:"Nutrition",workout:"Training",train:"Train Workout",history:"Progress & history"};
  const title=$("workspace-page-title"); if(title) title.textContent=titles[page]||"MacroFitGPT";
  document.querySelectorAll("[data-page-section]").forEach(section=>{
    section.classList.toggle("hidden",section.dataset.pageSection!==page);
  });
  document.querySelectorAll("[data-page]").forEach(button=>{
    button.classList.toggle("active",button.dataset.page===page);
  });
  document.querySelectorAll(".grid, .lower").forEach(container=>{
    const visibleChild=Array.from(container.children).some(child=>!child.classList.contains("hidden"));
    container.classList.toggle("hidden",!visibleChild);
  });
  if(page==="history") loadHistory(true);
  if(page==="train") loadTrainSessions();
  if(page==="ai") loadCoachHistory();
  if(page==="faq") loadFaqHistory();
}
document.querySelectorAll("[data-page]").forEach(button=>{
  button.addEventListener("click",()=>showPage(button.dataset.page));
});
function escapeHtml(value){
  return String(value??"").replace(/[&<>"']/g,char=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[char]));
}
async function loadHistory(reset=false){
  const host=$("history-list");
  if(!host||!token)return;
  if(reset){historyOffset=0;host.innerHTML="";}
  try{
    const result=await api("/api/history?limit=100&offset="+historyOffset);
    const rows=result.items||[];
    const html=rows.map(item=>{
      const when=new Date(item.logged_at+"Z").toLocaleString("en-IN",{dateStyle:"medium",timeStyle:"short",timeZone:"Asia/Kolkata"});
      const details=item.type==="food"&&item.data?.calories!==undefined
        ? " · "+Math.round(item.data.calories)+" kcal"
        : item.type==="workout"&&item.data?.calories_burned!==undefined
          ? " · "+Math.round(item.data.calories_burned)+" kcal burned" : "";
      return '<div class="list-item"><span><small class="log-category">'+escapeHtml(item.type)+'</small><br>'+escapeHtml(item.summary)+escapeHtml(details)+'</span><time>'+escapeHtml(when)+'</time></div>';
    }).join("");
    if(reset) host.innerHTML=html||"<p class='muted'>Your saved history will appear here.</p>";
    else if(html) host.insertAdjacentHTML("beforeend",html);
    historyOffset+=rows.length;
    historyHasMore=Boolean(result.has_more);
    $("history-more").classList.toggle("hidden",!historyHasMore);
  }catch(err){
    if(reset)host.innerHTML='<p class="error">'+escapeHtml(err.message)+'</p>';
  }
}
$("history-refresh")?.addEventListener("click",()=>loadHistory(true));
$("history-more")?.addEventListener("click",()=>loadHistory(false));

const $ = (id) => document.getElementById(id);
const oauthHash = new URLSearchParams(window.location.hash.slice(1));
const oauthToken = oauthHash.get("access_token");
if (oauthToken) { localStorage.setItem("fitgpt_token", oauthToken); history.replaceState(null, "", window.location.pathname + window.location.search); }
let token = oauthToken || localStorage.getItem("fitgpt_token");
let pendingAiLog = null;
const api = async (path, options={}) => {
  const headers = {"Content-Type":"application/json", ...(options.headers||{})};
  if (token) headers.Authorization = `Bearer ${token}`;
  const res = await fetch(path,{...options,headers});
  const data = await res.json().catch(()=>({}));
  if (!res.ok) throw new Error(data.detail || "Something went wrong");
  return data;
};
function showApp(on){$("auth-view").classList.toggle("hidden",on);$("app-view").classList.toggle("hidden",!on);$("logout").classList.toggle("hidden",!on);}
$("google-login").onclick=()=>{window.location.assign("/api/auth/google");};
$("logout").onclick=()=>{token=null;localStorage.removeItem("fitgpt_token");showApp(false);};
async function loadDashboard(){const [me,profile,foods,workouts,dash]=await Promise.all([api("/api/users/me"),api("/api/profile"),api("/api/foods/today"),api("/api/workouts"),api("/api/dashboard")]);showApp(true);$("welcome-name").textContent=me.name;$("today").textContent=new Date().toLocaleDateString(undefined,{weekday:"short",month:"short",day:"numeric"});const t=dash.targets||{};const n=foods.totals||{};$("stats").innerHTML=[["Calories",`${n.calories||0} kcal`,t.calorie_target?`Target ${t.calorie_target}`:"Add profile"],["Protein",`${n.protein_g||0} g`,t.protein_target_g?`Target ${t.protein_target_g} g`:"Add profile"],["BMI",t.bmi??"—","Estimate"],["BMR",t.bmr?`${t.bmr} kcal`:"—","Daily resting estimate"]].map(x=>`<div class="stat"><small>${x[0]}</small><strong>${x[1]}</strong><small>${x[2]}</small></div>`).join("");$("food-list").innerHTML=foods.entries.length?foods.entries.map(f=>`<div class="list-item"><span>${f.food_name} · ${f.quantity_g} g</span><b>${f.calories} kcal</b></div>`).join(""):"<p class='muted'>No food logged today yet.</p>";$("workout-list").innerHTML=workouts.length?workouts.slice(0,8).map(w=>`<div class="list-item"><span>${w.activity} · ${w.duration_min} min</span><b>${w.calories_burned} kcal</b></div>`).join(""):"<p class='muted'>No workouts logged yet.</p>";if(profile.profile){const p=profile.profile;$("age").value=p.age;$("sex").value=p.sex;$("height").value=p.height_cm;$("weight").value=p.weight_kg;$("activity").value=p.activity_level;$("goal").value=p.goal;}await refreshDailyLogs();}
$("profile-form").onsubmit=async e=>{e.preventDefault();try{const data={age:+$("age").value,sex:$("sex").value,height_cm:+$("height").value,weight_kg:+$("weight").value,activity_level:$("activity").value,goal:$("goal").value};const out=await api("/api/profile",{method:"PUT",body:JSON.stringify(data)});$("profile-message").textContent=`Saved. Estimated maintenance: ${out.targets.tdee} kcal/day.`;await loadDashboard();}catch(err){$("profile-message").textContent=err.message;}};
$("estimate-food").onclick=async()=>{try{const out=await api("/api/foods/estimate",{method:"POST",body:JSON.stringify({text:$("food-text").value})});$("food-note").textContent=out.note||"Review this estimate before saving.";if(out.calories!==undefined){$("food-qty").value=out.quantity_g;$("food-cal").value=out.calories;$("food-pro").value=out.protein_g;$("food-carb").value=out.carbs_g;$("food-fat").value=out.fat_g;$("food-fibre").value=out.fibre_g;}}catch(err){$("food-note").textContent=err.message;}};
$("food-form").onsubmit=async e=>{e.preventDefault();try{await api("/api/foods",{method:"POST",body:JSON.stringify({food_name:$("food-text").value,quantity_g:+$("food-qty").value,calories:+$("food-cal").value,protein_g:+$("food-pro").value,carbs_g:+$("food-carb").value,fat_g:+$("food-fat").value,fibre_g:+$("food-fibre").value})});$("food-note").textContent="Food saved.";await loadDashboard();}catch(err){$("food-note").textContent=err.message;}};
$("workout-form").onsubmit=async e=>{e.preventDefault();try{const out=await api("/api/workouts",{method:"POST",body:JSON.stringify({activity:$("workout-name").value,duration_min:+$("workout-duration").value,intensity:$("workout-intensity").value})});$("workout-message").textContent=`Saved. Estimated ${out.calories_burned} kcal burned.`;await loadDashboard();}catch(err){$("workout-message").textContent=err.message;}};
if(token)loadDashboard().then(()=>showPage("dashboard")).catch(()=>{token=null;localStorage.removeItem("fitgpt_token");showApp(false);});else showApp(false);


async function refreshDailyLogs(){
  const host=$("daily-log-list"); if(!host || !token) return;
  try{
    const rows=await api("/api/logs/today");
    host.innerHTML=rows.length?rows.map(r=>`<div class="list-item"><span><small class="log-category">${r.category}</small><br>${r.summary}</span><time>${new Date(r.logged_at).toLocaleTimeString([], {hour:"2-digit",minute:"2-digit"})}</time></div>`).join(""):"<p class='muted'>Your confirmed daily logs will appear here.</p>";
    const water=rows.filter(r=>r.category==="water").reduce((sum,r)=>sum+(Number(r.data.amount_ml)||0),0);
    const latestSteps=rows.find(r=>r.category==="steps");
    const sleep=rows.filter(r=>r.category==="sleep").reduce((sum,r)=>sum+(Number(r.data.duration_min)||0),0)/60;
    $("stats").insertAdjacentHTML("beforeend",[
      ["Water",water?Math.round(water)+" ml":"—","Logged today"],
      ["Steps",latestSteps?Number(latestSteps.data.steps||0).toLocaleString():"—",latestSteps?"Latest manual log":"No step log"],
      ["Sleep",sleep?sleep.toFixed(1)+" h":"—","Logged today"]
    ].map(x=>`<div class="stat"><small>${x[0]}</small><strong>${x[1]}</strong><small>${x[2]}</small></div>`).join(""));
  }catch(e){host.innerHTML="<p class='muted'>Daily logbook is unavailable right now.</p>";}
}
async function quickLog(category,summary,data){
  const out=await api("/api/logs/confirm",{method:"POST",body:JSON.stringify({category,summary,data})});
  $("quick-message").textContent="✓ "+out.summary; await loadDashboard();
}
$("water-form").onsubmit=async e=>{e.preventDefault();try{const ml=+$("water-amount").value;await quickLog("water",`Water intake: ${ml} ml`,{amount_ml:ml});e.target.reset();}catch(err){$("quick-message").textContent=err.message;}};
$("steps-form").onsubmit=async e=>{e.preventDefault();try{const steps=+$("steps-count").value;await quickLog("steps",`Walking: ${steps.toLocaleString()} steps (manual log)`,{steps,source:"manual"});e.target.reset();}catch(err){$("quick-message").textContent=err.message;}};
$("sleep-form").onsubmit=async e=>{e.preventDefault();try{const hours=+$("sleep-hours").value;await quickLog("sleep",`Sleep: ${hours} hours`,{duration_min:hours*60});e.target.reset();}catch(err){$("quick-message").textContent=err.message;}};


let historyOffset = 0;
let historyHasMore = false;
function showPage(page){
  const titles={dashboard:"Overview",library:"Training library",food:"Nutrition",workout:"Training",train:"Train Workout",history:"Progress & history"};
  const title=$("workspace-page-title"); if(title) title.textContent=titles[page]||"MacroFitGPT";
  document.querySelectorAll("[data-page-section]").forEach(section=>{
    section.classList.toggle("hidden",section.dataset.pageSection!==page);
  });
  document.querySelectorAll("[data-page]").forEach(button=>{
    button.classList.toggle("active",button.dataset.page===page);
  });
  document.querySelectorAll(".grid, .lower").forEach(container=>{
    const visibleChild=Array.from(container.children).some(child=>!child.classList.contains("hidden"));
    container.classList.toggle("hidden",!visibleChild);
  });
  if(page==="history") loadHistory(true);
  if(page==="train") loadTrainSessions();
  if(page==="ai") loadCoachHistory();
  if(page==="faq") loadFaqHistory();
}
document.querySelectorAll("[data-page]").forEach(button=>{
  button.addEventListener("click",()=>showPage(button.dataset.page));
});
function escapeHtml(value){
  return String(value??"").replace(/[&<>"']/g,char=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[char]));
}
async function loadHistory(reset=false){
  const host=$("history-list");
  if(!host||!token)return;
  if(reset){historyOffset=0;host.innerHTML="";}
  try{
    const result=await api("/api/history?limit=100&offset="+historyOffset);
    const rows=result.items||[];
    const html=rows.map(item=>{
      const when=new Date(item.logged_at+"Z").toLocaleString("en-IN",{dateStyle:"medium",timeStyle:"short",timeZone:"Asia/Kolkata"});
      const details=item.type==="food"&&item.data?.calories!==undefined
        ? " · "+Math.round(item.data.calories)+" kcal"
        : item.type==="workout"&&item.data?.calories_burned!==undefined
          ? " · "+Math.round(item.data.calories_burned)+" kcal burned" : "";
      return '<div class="list-item"><span><small class="log-category">'+escapeHtml(item.type)+'</small><br>'+escapeHtml(item.summary)+escapeHtml(details)+'</span><time>'+escapeHtml(when)+'</time></div>';
    }).join("");
    if(reset) host.innerHTML=html||"<p class='muted'>Your saved history will appear here.</p>";
    else if(html) host.insertAdjacentHTML("beforeend",html);
    historyOffset+=rows.length;
    historyHasMore=Boolean(result.has_more);
    $("history-more").classList.toggle("hidden",!historyHasMore);
  }catch(err){
    if(reset)host.innerHTML='<p class="error">'+escapeHtml(err.message)+'</p>';
  }
}
$("history-refresh")?.addEventListener("click",()=>loadHistory(true));
$("history-more")?.addEventListener("click",()=>loadHistory(false));

$("unified-message")?.addEventListener("keydown",event=>{if(event.key==="Enter"&&!event.shiftKey){event.preventDefault();$("unified-ai-form").requestSubmit($("unified-ai-form").querySelector('button[type="submit"]'));}});

let activeTrainSession=null, trainWatchId=null, trainTimerId=null, trainRoute=[], trainExercises=[];
function trainElapsed(){return activeTrainSession?Math.max(0,Math.floor((Date.now()-new Date(activeTrainSession.started_at+"Z").getTime())/1000)):0;}
function trainClock(n){const h=Math.floor(n/3600),m=Math.floor(n%3600/60),s=n%60;return [h,m,s].map(v=>String(v).padStart(2,"0")).join(":");}
function updateTrainTimer(){
 if(!activeTrainSession)return;
 $("train-timer").textContent=trainClock(trainElapsed());
 if(trainRoute.length>1){let meters=0;const rad=x=>x*Math.PI/180;for(let i=1;i<trainRoute.length;i++){const a=trainRoute[i-1],b=trainRoute[i],dl=rad(b.lat-a.lat),dn=rad(b.lng-a.lng),q=Math.sin(dl/2)**2+Math.cos(rad(a.lat))*Math.cos(rad(b.lat))*Math.sin(dn/2)**2;meters+=6371000*2*Math.asin(Math.sqrt(q));}
 $("train-distance").textContent=(meters/1000).toFixed(2)+" km";$("train-pace").textContent=meters>=50?((trainElapsed()/60)/(meters/1000)).toFixed(1)+" min/km":"—";}
}
function renderTrainExercises(){
 $("train-exercise-list").innerHTML=trainExercises.length?trainExercises.map((x,i)=>"<div class='list-item'><span>"+escapeHtml(x.exercise)+" · "+x.sets+" × "+x.reps+(x.weight_kg?" · "+x.weight_kg+" kg":"")+"</span><button type='button' class='secondary' data-remove-exercise='"+i+"'>Remove</button></div>").join(""):"<p class='muted'>Add push-ups, pull-ups, squats or any exercise performed during this session.</p>";
 document.querySelectorAll("[data-remove-exercise]").forEach(b=>b.onclick=()=>{trainExercises.splice(Number(b.dataset.removeExercise),1);renderTrainExercises();});
}
async function loadTrainSessions(){
 try{
  const active=await api("/api/train/active");
  if(active&&!activeTrainSession){activeTrainSession=active;trainRoute=[];trainExercises=active.exercises||[];renderTrainExercises();$("train-start").disabled=true;$("train-end").disabled=false;$("train-activity").disabled=true;$("train-activity").value=active.activity;startTrainGps();updateTrainTimer();trainTimerId=setInterval(updateTrainTimer,1000);$("train-message").textContent="Active workout restored. End it when you're finished.";}
  const rows=await api("/api/train/sessions");$("train-session-list").innerHTML=rows.length?rows.map(x=>"<div class='list-item'><span><b>"+escapeHtml(x.activity)+"</b><br><small>"+(x.duration_min?x.duration_min.toFixed(1)+" min":"In progress")+(x.distance_m?" · "+(x.distance_m/1000).toFixed(2)+" km":"")+(x.exercises&&x.exercises.length?" · "+x.exercises.length+" exercises":"")+"</small></span><b>"+(x.calories_burned?Math.round(x.calories_burned)+" kcal":x.status)+"</b></div>").join(""):"<p class='muted'>Your completed sessions will appear here.</p>";}catch(e){$("train-session-list").textContent=e.message;}
}
function startTrainGps(){
 const activity=$("train-activity").value.toLowerCase();
 if(!["walking","running","cycling"].includes(activity)){$("gps-status").textContent="GPS not required for this activity";return;}
 if(!navigator.geolocation){$("gps-status").textContent="GPS unavailable in this browser";return;}
 $("gps-status").textContent="Waiting for GPS permission…";
 trainWatchId=navigator.geolocation.watchPosition(pos=>{trainRoute.push({lat:pos.coords.latitude,lng:pos.coords.longitude,at:new Date(pos.timestamp).toISOString()});$("gps-status").textContent="GPS tracking · accuracy "+Math.round(pos.coords.accuracy)+" m";updateTrainTimer();},err=>{$("gps-status").textContent=err.code===1?"Location permission denied":"GPS signal unavailable";},{enableHighAccuracy:true,maximumAge:3000,timeout:15000});
}
$("train-start")?.addEventListener("click",async()=>{
 try{const out=await api("/api/train/start",{method:"POST",body:JSON.stringify({activity:$("train-activity").value,intensity:$("train-intensity").value})});activeTrainSession=out;trainRoute=[];trainExercises=[];renderTrainExercises();$("train-start").disabled=true;$("train-end").disabled=false;$("train-activity").disabled=true;$("train-message").textContent="Workout started. Finish when you're done.";startTrainGps();updateTrainTimer();trainTimerId=setInterval(updateTrainTimer,1000);await loadTrainSessions();}catch(e){$("train-message").textContent=e.message;}
});
$("train-end")?.addEventListener("click",async()=>{
 if(!activeTrainSession)return;$("train-end").disabled=true;
 try{const out=await api("/api/train/"+activeTrainSession.id+"/finish",{method:"POST",body:JSON.stringify({route:trainRoute,exercises:trainExercises})});$("train-message").textContent="Session saved · "+out.duration_min+" min · "+(out.distance_m?(out.distance_m/1000).toFixed(2)+" km · ":"")+out.calories_burned+" estimated kcal";activeTrainSession=null;clearInterval(trainTimerId);trainTimerId=null;if(trainWatchId!==null)navigator.geolocation.clearWatch(trainWatchId);trainWatchId=null;$("train-start").disabled=false;$("train-end").disabled=true;$("train-activity").disabled=false;$("train-timer").textContent="00:00:00";$("train-distance").textContent="—";$("train-pace").textContent="—";await loadDashboard();await loadTrainSessions();}catch(e){$("train-message").textContent=e.message;$("train-end").disabled=false;}
});
$("train-add-exercise")?.addEventListener("click",async()=>{const exercise=$("train-exercise").value.trim();if(!exercise)return;if(!activeTrainSession){$("train-message").textContent="Start a workout before adding exercises.";return;}const item={exercise:exercise,sets:+$("train-sets").value,reps:+$("train-reps").value,weight_kg:+$("train-weight").value||0};try{const saved=await api("/api/train/"+activeTrainSession.id+"/exercises",{method:"POST",body:JSON.stringify(item)});trainExercises.push(saved);$("train-exercise").value="";renderTrainExercises();$("train-message").textContent="Exercise saved to this workout."; }catch(e){$("train-message").textContent=e.message;}});
$("train-refresh")?.addEventListener("click",loadTrainSessions);

/* ChatGPT-style workspace chrome */
const sidebarToggle=$("sidebar-toggle");
if(sidebarToggle){
  const saved=localStorage.getItem("macrofit_sidebar_collapsed")==="1";
  document.body.classList.toggle("sidebar-collapsed",saved);
  sidebarToggle.addEventListener("click",()=>{
    document.body.classList.toggle("sidebar-collapsed");
    localStorage.setItem("macrofit_sidebar_collapsed",document.body.classList.contains("sidebar-collapsed")?"1":"0");
  });
}
const toolsToggle=$("chat-tools-toggle"),toolsMenu=$("chat-tools-menu");
if(toolsToggle&&toolsMenu){
  toolsToggle.addEventListener("click",()=>toolsMenu.classList.toggle("hidden"));
  document.addEventListener("click",e=>{
    if(!toolsMenu.contains(e.target)&&e.target!==toolsToggle)toolsMenu.classList.add("hidden");
  });
  toolsMenu.querySelectorAll("[data-page]").forEach(button=>button.addEventListener("click",()=>{
    toolsMenu.classList.add("hidden");showPage(button.dataset.page);
  }));
}
const composerField=$("unified-message");
if(composerField){
  composerField.addEventListener("input",()=>{
    composerField.style.height="auto";
    composerField.style.height=Math.min(composerField.scrollHeight,160)+"px";
  });
}

$("faq-ai-form")?.addEventListener("submit",async e=>{
  e.preventDefault();
  const field=$("faq-message"),button=e.submitter||$("faq-ai-form").querySelector('button[type="submit"]'),message=field.value.trim();
  if(!message||!faqConversationId||faqSending)return;
  faqSending=true;
  button.disabled=true;button.textContent="…";appendFaqMessage("user",message);field.value="";
  try{
    const answer=await api("/api/coach?conversation_id="+encodeURIComponent(faqConversationId),{
      method:"POST",
      body:JSON.stringify({message:"Answer in MacroFit FAQ mode. This is an informational question about nutrition, food, calories, macros, diet, training, recovery or general fitness. Give a clear evidence-aware answer. Do not interpret this message as a request to log food, water, steps, sleep or workouts. Question: "+message})
    });
    appendFaqMessage("assistant",answer.reply);
  }catch(err){appendFaqMessage("assistant","I couldn't answer that just now: "+err.message);}
  finally{faqSending=false;button.disabled=false;button.textContent="↑";field.focus();}
});
$("faq-message")?.addEventListener("keydown",event=>{if(event.key==="Enter"&&!event.shiftKey){event.preventDefault();$("faq-ai-form").requestSubmit($("faq-ai-form").querySelector('button[type="submit"]'));}});
