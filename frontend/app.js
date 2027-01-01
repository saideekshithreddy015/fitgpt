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
async function loadDashboard(){
 const [me,profile,foods,workouts,dash]=await Promise.all([api('/api/users/me'),api('/api/profile'),api('/api/foods/today'),api('/api/workouts'),api('/api/dashboard')]);
 showApp(true);$('welcome-name').textContent=me.name;
 const todayDate=foods.date?new Date(foods.date+'T12:00:00+05:30'):new Date();
 $('today').textContent=todayDate.toLocaleDateString('en-IN',{weekday:'short',month:'short',day:'numeric',timeZone:'Asia/Kolkata'});
 const dateHost=$('today-food-date');if(dateHost)dateHost.textContent=todayDate.toLocaleDateString('en-IN',{weekday:'long',day:'numeric',month:'long',year:'numeric',timeZone:'Asia/Kolkata'});
 const t=dash.targets||{},n=foods.totals||{};
 $('stats').innerHTML=[['Calories',(n.calories||0)+' kcal',t.calorie_target?'Target '+t.calorie_target:'Add profile'],['Protein',(n.protein_g||0)+' g',t.protein_target_g?'Target '+t.protein_target_g+' g':'Add profile'],['BMI',t.bmi??'—','Estimate'],['BMR',t.bmr?t.bmr+' kcal':'—','Daily resting estimate']].map(x=>'<div class="stat"><small>'+x[0]+'</small><strong>'+x[1]+'</strong><small>'+x[2]+'</small></div>').join('');
 const totalsHost=$('food-day-total');if(totalsHost)totalsHost.textContent=foods.entries.length?'Day total: '+Math.round(n.calories||0)+' kcal · Protein '+Number(n.protein_g||0).toFixed(1)+' g · Carbs '+Number(n.carbs_g||0).toFixed(1)+' g · Fat '+Number(n.fat_g||0).toFixed(1)+' g':'Nothing logged yet';
 $('food-list').innerHTML=foods.entries.length?foods.entries.map(f=>{
  const logged=f.logged_at?new Date(/Z$|[+-]\d\d:\d\d$/.test(f.logged_at)?f.logged_at:f.logged_at+'Z').toLocaleTimeString('en-IN',{hour:'2-digit',minute:'2-digit',timeZone:'Asia/Kolkata'}):'';
  return '<div class="food-log-entry"><div class="food-log-entry-top"><strong>'+escapeHtml(f.food_name)+'</strong><b>'+Math.round(f.calories)+' kcal</b></div><div class="food-log-entry-meta">'+(f.portion_label?f.portion_label+' · ':'')+Number(f.quantity_g).toFixed(0)+' g · P '+Number(f.protein_g).toFixed(1)+' g · C '+Number(f.carbs_g).toFixed(1)+' g · F '+Number(f.fat_g).toFixed(1)+' g · Fibre '+(f.fibre_g==null?'—':Number(f.fibre_g).toFixed(1)+' g')+(logged?' · '+logged:'')+'</div></div>';
 }).join(''):'<p class="muted">No food logged today yet. Calculate a food, then tap Add to today\'s log.</p>';
 $('workout-list').innerHTML=workouts.length?workouts.slice(0,8).map(w=>'<div class="list-item"><span>'+escapeHtml(w.activity)+' · '+w.duration_min+' min</span><b>'+w.calories_burned+' kcal</b></div>').join(''):'<p class="muted">No workouts logged yet.</p>';
 if(profile.profile){const p=profile.profile;$('age').value=p.age;$('sex').value=p.sex;$('height').value=p.height_cm;$('weight').value=p.weight_kg;$('activity').value=p.activity_level;$('goal').value=p.goal;}
 await refreshDailyLogs();
}
$("profile-form").onsubmit=async e=>{e.preventDefault();try{const data={age:+$("age").value,sex:$("sex").value,height_cm:+$("height").value,weight_kg:+$("weight").value,activity_level:$("activity").value,goal:$("goal").value};const out=await api("/api/profile",{method:"PUT",body:JSON.stringify(data)});$("profile-message").textContent=`Saved. Estimated maintenance: ${out.targets.tdee} kcal/day.`;await loadDashboard();}catch(err){$("profile-message").textContent=err.message;}};
let currentFoodEstimate=null;
function foodQuantityInGrams(match, food){
 const amount=Number($("food-amount").value),unit=$("food-unit").value,query=(food||$("food-text").value).toLowerCase();
 if(!Number.isFinite(amount)||amount<=0)throw new Error("Enter a valid food quantity.");
 if(unit==="g")return {grams:amount,label:null};
 if(unit==="lb")return {grams:amount*453.59237,label:null};
 if(unit==="count"){
  const requested=($("count-unit-name").value||"").trim().toLowerCase();
  const portions=(match&&match.food_portions)||[];
  const chosen=portions.filter(p=>Number(p.gram_weight)>0).find(p=>{
   const label=((p.modifier||"")+" "+(p.unit||"")).toLowerCase();
   return requested?label.includes(requested):/(slice|piece|egg)/.test(label);
  });
  if(!chosen)throw new Error("No reliable piece-size reference was found for this food. Enter grams or cups, or choose a more specific food match.");
  const gramsPerUnit=Number(chosen.gram_weight)/Math.max(Number(chosen.amount)||1,0.0001);
  let unitName=(requested||chosen.modifier||chosen.unit||"piece").replace(/^\\d+(?:\\.\\d+)?\\s*/,"").trim()||"piece";
  return {grams:amount*gramsPerUnit,label:amount+" "+(amount===1?unitName:(unitName.endsWith("s")?unitName:unitName+"s"))};
 }
 const fraction=Number($("cup-fraction").value);let perCup=120;
 if(/rice/.test(query))perCup=/cooked|boiled/.test(query)?158:185;
 else if(/chicken|meat|fish/.test(query))perCup=140;
 else if(/paneer|cheese/.test(query))perCup=150;
 else if(/milk|water|juice/.test(query))perCup=240;
 else if(/oat/.test(query))perCup=80;
 else if(/dal|lentil|beans/.test(query))perCup=190;
 return {grams:perCup*fraction,label:null};
}
$("food-unit").addEventListener("change",()=>{const unit=$("food-unit").value;$("cup-fraction-label").classList.toggle("hidden",unit!=="cup");$("count-unit-label").classList.toggle("hidden",unit!=="count");$("food-amount-label").firstChild.textContent=unit==="count"?"Number of pieces":unit==="lb"?"Amount (pounds) ":unit==="cup"?"Amount (cups) ":"Amount (grams) ";currentFoodEstimate=null;$("save-food-button").disabled=true;});
$("food-text").addEventListener("input",()=>{currentFoodEstimate=null;$("save-food-button").disabled=true;});
$("food-amount").addEventListener("input",()=>{currentFoodEstimate=null;$("save-food-button").disabled=true;});
$("count-unit-name").addEventListener("input",()=>{currentFoodEstimate=null;$("save-food-button").disabled=true;});

function scoreFoodMatch(query, match){
 const norm=v=>String(v||"").toLowerCase().replace(/[^a-z0-9 ]/g," ").replace(/\\s+/g," ").trim();
 const q=norm(query), d=norm(match.description), tokens=q.split(" ").filter(t=>t.length>1);
 let score=0;
 if(d===q)score+=100;
 if(q&&d.includes(q))score+=45;
 for(const t of tokens) if(d.split(" ").includes(t))score+=12;
 if(/\\b(cooked|boiled)\\b/.test(q)) score+=/\\b(cooked|boiled)\\b/.test(d)?24:-28;
 if(/\\b(raw|uncooked)\\b/.test(q)) score+=/\\b(raw|uncooked)\\b/.test(d)?24:-28;
 if(/\\b(white|brown|whole|skim|low fat|full fat|boneless|skinless)\\b/.test(q)){
  for(const t of q.split(" ")) if(["white","brown","whole","skim","boneless","skinless"].includes(t)) score+=d.includes(t)?10:-8;
 }
 score+=match.data_type==="Foundation"?5:match.data_type==="SR Legacy"?4:match.data_type==="Survey (FNDDS)"?2:0;
 if(match.data_type==="Branded")score-=2;
 return score;
}
async function calculateFood(){
 try{
  const rawFood=$("food-text").value.trim();if(!rawFood)throw new Error("Enter a food name first.");
  const leading=rawFood.match(/^([0-9]+(?:\\.[0-9]+)?)\\s*(kg|g|grams?)\\s+(?:of\\s+)?(.+)$/i);
  const trailing=rawFood.match(/^(.+?)\\s+([0-9]+(?:\\.[0-9]+)?)\\s*(kg|g|grams?)$/i);
  let food=rawFood, grams=null, portionLabel=null, hasInlineWeight=false;
  if(leading){hasInlineWeight=true;food=leading[3].trim();grams=Number(leading[1])*(leading[2].toLowerCase()==="kg"?1000:1);}
  else if(trailing){hasInlineWeight=true;food=trailing[1].trim();grams=Number(trailing[2])*(trailing[3].toLowerCase()==="kg"?1000:1);}
  if(!food)throw new Error("Enter a food name after the quantity.");
  const recipe=$("food-recipe").value.trim();
  $("estimate-food").disabled=true;$("estimate-food").textContent="Calculating…";$("food-note").textContent="Finding the closest food match and calculating your portion…";
  $("food-search-results").classList.add("hidden");$("food-search-results").innerHTML="";
  $("food-preview").classList.add("hidden");$("save-food-button").disabled=true;currentFoodEstimate=null;
  let detail, match=null, matches=[];
  try{
   const found=await api("/api/foods/search?q="+encodeURIComponent(food));matches=found.foods||[];
  }catch(searchErr){$("food-note").textContent="USDA is unavailable; trying MacroFit reference foods…";}
  if(matches.length){
   matches.sort((a,b)=>scoreFoodMatch(food,b)-scoreFoodMatch(food,a));
   match=matches[0];
   if(!hasInlineWeight){const portion=foodQuantityInGrams(match,food);grams=portion.grams;portionLabel=portion.label;}
   detail=await api("/api/foods/estimate",{method:"POST",body:JSON.stringify({text:food+" "+grams.toFixed(1)+" g",fdc_id:match.fdc_id,recipe_details:recipe,cooked_weight_g:recipe?(Number($("food-cooked-weight").value)||null):null})});
  }else{
   if($("food-unit").value==="count")throw new Error("No reliable piece-size match was found. Choose a more specific food or enter grams.");
   if(!hasInlineWeight){const portion=foodQuantityInGrams(null,food);grams=portion.grams;portionLabel=portion.label;}
   detail=await api("/api/foods/estimate",{method:"POST",body:JSON.stringify({text:food+" "+grams.toFixed(1)+" g",recipe_details:recipe,cooked_weight_g:recipe?(Number($("food-cooked-weight").value)||null):null})});
   if(detail.source==="No match")throw new Error("I couldn't find a reliable match. Try adding the preparation, such as cooked rice or boiled egg.");
  }
  currentFoodEstimate={...detail,quantity_g:grams,portion_label:portionLabel,food_name:detail.food_name||(match&&match.description)||food,recipe_details:recipe||null};
  $("food-preview").classList.remove("hidden");$("food-preview-name").textContent=currentFoodEstimate.food_name+" · "+(portionLabel||grams.toFixed(1)+" g")+" ("+grams.toFixed(1)+" g)";
  $("food-preview-cal").textContent=Number(detail.calories).toFixed(1)+" kcal";$("food-preview-pro").textContent=Number(detail.protein_g).toFixed(1)+" g";
  $("food-preview-carb").textContent=Number(detail.carbs_g).toFixed(1)+" g";$("food-preview-fat").textContent=Number(detail.fat_g).toFixed(1)+" g";
  $("food-preview-fibre").textContent=detail.fibre_g==null?"Not reported":Number(detail.fibre_g).toFixed(1)+" g";
  const micros=detail.micronutrients||{},names=Object.keys(micros);
  $("food-micros-list").innerHTML=names.length?names.map(k=>'<span class="micro-chip">'+escapeHtml(k.replaceAll("_"," "))+': '+escapeHtml(micros[k])+'</span>').join(""):"<p class='muted'>Micronutrients are not available for this food match.</p>";
  $("food-note").textContent=(match?"Automatically selected: "+match.description+". ":"")+(detail.note||detail.basis||"Estimate ready.")+" Review, then add to today's log.";
  if(match&&matches.length>1){
   $("food-search-results").classList.remove("hidden");
   $("food-search-results").innerHTML="<details><summary>Wrong food? Change the match</summary>"+matches.slice(0,8).map((m,i)=>'<button type="button" class="food-match-option" data-match-index="'+i+'"><strong>'+escapeHtml(m.description)+'</strong><small>'+escapeHtml(m.data_type||"")+'</small></button>').join("")+"</details>";
   $("food-search-results").querySelectorAll("[data-match-index]").forEach(btn=>btn.addEventListener("click",async()=>{
    const selected=matches[Number(btn.dataset.matchIndex)];
    try{
     $("food-note").textContent="Updating nutrition…";$("save-food-button").disabled=true;
     const changed=await api("/api/foods/estimate",{method:"POST",body:JSON.stringify({text:food+" "+grams.toFixed(1)+" g",fdc_id:selected.fdc_id,recipe_details:recipe,cooked_weight_g:recipe?(Number($("food-cooked-weight").value)||null):null})});
     currentFoodEstimate={...changed,quantity_g:grams,portion_label:portionLabel,food_name:changed.food_name||selected.description,recipe_details:recipe||null};
     $("food-preview-name").textContent=currentFoodEstimate.food_name+" · "+grams.toFixed(1)+" g";
     $("food-preview-cal").textContent=Number(changed.calories).toFixed(1)+" kcal";$("food-preview-pro").textContent=Number(changed.protein_g).toFixed(1)+" g";
     $("food-preview-carb").textContent=Number(changed.carbs_g).toFixed(1)+" g";$("food-preview-fat").textContent=Number(changed.fat_g).toFixed(1)+" g";
     $("food-preview-fibre").textContent=changed.fibre_g==null?"Not reported":Number(changed.fibre_g).toFixed(1)+" g";
     const cm=changed.micronutrients||{},ck=Object.keys(cm);
     $("food-micros-list").innerHTML=ck.length?ck.map(k=>'<span class="micro-chip">'+escapeHtml(k.replaceAll("_"," "))+': '+escapeHtml(cm[k])+'</span>').join(""):"<p class='muted'>Micronutrients are not available for this food match.</p>";
     $("food-note").textContent="Selected: "+selected.description+". "+(changed.note||changed.basis||"Review before saving.");
     $("save-food-button").disabled=false;
    }catch(err){$("food-note").textContent=err.message;}
   }));
  }
  $("save-food-button").disabled=false;
 }catch(err){$("food-note").textContent=err.message;$("food-search-results").classList.add("hidden");}
 finally{$("estimate-food").disabled=false;$("estimate-food").textContent="Calculate nutrition";}
}
$("estimate-food").onclick=calculateFood;
$("food-text").addEventListener("keydown",e=>{if(e.key==="Enter"){e.preventDefault();calculateFood();}});
$("food-amount").addEventListener("keydown",e=>{if(e.key==="Enter"){e.preventDefault();calculateFood();}});
$("food-form").onsubmit=async e=>{
 e.preventDefault();
 if(!currentFoodEstimate){await calculateFood();return;}
 try{
  const out=currentFoodEstimate;
  await api("/api/foods",{method:"POST",body:JSON.stringify({food_name:out.food_name,quantity_g:out.quantity_g,calories:out.calories,protein_g:out.protein_g,carbs_g:out.carbs_g,fat_g:out.fat_g,fibre_g:out.fibre_g??0,fibre_reported:out.fibre_g!=null,portion_label:out.portion_label||null})});
  $("food-note").textContent="✓ Added to today's food log.";
  $("food-form").reset();$("food-preview").classList.add("hidden");$("cup-fraction-label").classList.add("hidden");$("count-unit-label").classList.add("hidden");$("save-food-button").disabled=true;currentFoodEstimate=null;
  await loadDashboard();
 }catch(err){$("food-note").textContent=err.message;}
};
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
