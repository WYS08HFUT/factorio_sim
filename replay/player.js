window.updateUI=()=>{};
const $=id=>document.getElementById(id);
const embedded=window.offlineReplay;
const params=new URLSearchParams(location.search);
let libraryKey,observer;
function notice(text){$('notice').textContent=text;$('notice').hidden=!text}
async function get(url){
 const res=await fetch(url);
 if(!res.ok)throw Error('读取失败 '+res.status);
 return res.json();
}
let stopPrevious=()=>{};
function mount(data,initial){
 stopPrevious();stopPrevious=()=>pause();
 const frames=data.frames;
 if(!frames?.length||!data.actual||!data.terrain||!data.measurements?.length)throw Error('请选择 scripts/record_replay.py 生成的录制 JSON');
 $('cp').replaceChildren();
const base=frames[0].tick,endTick=frames.at(-1).tick-base,ready=data.measurements[0].tick-base;
const label={coal:'煤矿',iron:'铁矿',copper:'铜矿',grid:'供电',cu_wire:'铜板 · 线缆',cu_body:'铜板 · 低密度结构',cu_cell:'铜板 · 电池',fe_board:'铁板 · 电路',fe_chem:'铁板 · 化工',fe_gear:'铁板 · 齿轮',fe_frame:'铁板 · 框架',fe_body:'铁板 · 结构',steel_body:'钢材 · 结构',steel_frame:'钢材 · 框架',plastic:'塑料',sulfur:'硫磺',acid:'硫酸',cell:'电池',wire:'铜线',board:'电子电路',red:'高级电路',gear:'齿轮',engine:'发动机',motor:'电动机',cpu:'处理器',frame:'机器人框架',body:'低密度结构'};
const fmt=t=>[Math.floor(t/3600),Math.floor(t/60)%60].map(x=>String(x).padStart(2,'0')).join(':');
const points=new Map();
for(const [k,v] of Object.entries(data.actual).sort((a,b)=>a[1].start-b[1].start)){
 if(v.end>v.start)points.set(v.start,[points.get(v.start),label[k]].filter(Boolean).join(' + '));
}
const finals=['黄瓶预热','验收 1','验收 2','验收 3'];
finals.forEach((x,i)=>points.set(ready+i*3600,x));
for(const [t,name] of points)$('cp').add(new Option(fmt(t)+'　'+name,t));
$('meta').textContent='黄瓶　/　'+data.method.toUpperCase().replace('_','-')+'　/　Seed '+data.seed;
$('seek').max=endTick;

waterData=data.terrain.water;
showProductIcons=false;
const ground=new Map();
for(const [name,positions] of Object.entries(data.terrain.resources)){
 for(const [x,y] of positions)ground.set('r'+ground.size,{name,x,y,direction:0});
}
let pos=0,frame=null,units=[],view='full',handle;
const stockNames={'coal':'煤','iron-plate':'铁板','copper-plate':'铜板','steel-plate':'钢材','processing-unit':'处理器','flying-robot-frame':'机器人框架','low-density-structure':'低密度结构'};
function move(target){
 pos=Math.max(0,Math.min(target,endTick));$('seek').value=pos;
 $('clock').textContent=fmt(pos)+' / '+fmt(endTick);
 let lo=0,hi=frames.length;
 while(lo+1<hi){let mid=(lo+hi)>>1;if(frames[mid].tick<=base+pos)lo=mid;else hi=mid}
 if(frame===frames[lo])return;
 frame=frames[lo];world=new Map(ground);units=[];hoveredEntity=null;$('tip').hidden=true;
 for(const [id,idx] of Object.entries(frame.units)){
   const [name,x,y,direction,status,product,finished,progress]=data.pool ? data.pool[idx] : idx;
   const e={name,x,y,direction,status,product,finished,progress,id};
   units.push(e);world.set(id,e);
 }
 rebuildPosLookup();
 const t=frame.tick-base;
 $('sample').textContent='实测 tick '+frame.tick+' · '+(lo+1)+' / '+frames.length;
 $('active').textContent=t>=endTick?'已完成':t>=ready?finals[Math.floor((t-ready)/3600)]:
 Object.entries(data.actual).filter(([k,a])=>a.start<=t&&a.end>t).map(([k])=>label[k]).join(' · ');
 $('made').textContent=frame.made;$('count').textContent=frame.stored;
 $('stocks').innerHTML='<small>中转仓库存</small>'+Object.entries(stockNames).map(([n,k])=>'<div class="line">'+k+'<span>'+(frame.stock[n]||0)+'</span></div>').join('');
 render();
}
window.updateUI=function(){
 for(const e of units){
   const [x,y]=worldToScreen(e.x,e.y);
   if(data.terrain.status[e.status]==='working'&&!['pipe','pipe-to-ground','storage-tank','wooden-chest'].includes(e.name)){
     ctx.fillStyle='#63ffba';ctx.beginPath();ctx.arc(x,e.progress!=null?y-zoom*.65:y,Math.min(4,zoom*.31),0,7);ctx.fill();
   }
   if(e.progress!=null&&zoom>=10){
     const sym={'utility-science-pack':'黄瓶','iron-plate':'铁','steel-plate':'钢','copper-plate':'铜','plastic-bar':'塑料','sulfur':'硫','sulfuric-acid':'硫酸','battery':'电池','electric-engine-unit':'电机','processing-unit':'芯片','lubricant':'润滑','advanced-oil-processing':'炼油','electronic-circuit':'电路','advanced-circuit':'红板','copper-cable':'铜线','low-density-structure':'结构','iron-gear-wheel':'齿轮','engine-unit':'引擎','flying-robot-frame':'框架'}[e.product];
     if(sym&&zoom>11){ctx.fillStyle='#0c1b30';ctx.textBaseline='middle';ctx.textAlign='center';ctx.font='bold '+Math.min(14,zoom*.85)+'px system-ui';ctx.fillText(sym,x,y)}
     ctx.fillStyle='#12151c';ctx.fillRect(x-zoom,y+zoom*.55,2*zoom,3);
     ctx.fillStyle='#ffcf68';ctx.fillRect(x-zoom,y+zoom*.55,2*zoom*e.progress/100,3);
   }
 }
}
function fitMap(mode){
 view=mode;let full=mode==='full',pad=canvas.width>760?210:0;
 zoom=Math.min((canvas.width-pad)/(full?130:70),canvas.height/(full?118:54));
 camX=(full?-15:12)-pad/(2*zoom);camY=full?45:56;render();
}
function resize(){
 canvas.width=canvas.parentElement.clientWidth;canvas.height=canvas.parentElement.clientHeight;
 fitMap(view);
}
$('fit').onclick=()=>fitMap('full');$('focusArea').onclick=()=>fitMap('plant');
canvas.onpointerdown=e=>{canvas.setPointerCapture(e.pointerId);dragging=true;dragStartX=e.clientX;dragStartY=e.clientY;camStartX=camX;camStartY=camY};
canvas.onlostpointercapture=()=>dragging=false;
canvas.onpointerleave=()=>{$('tip').hidden=true;hoveredEntity=null;render()};
canvas.onpointermove=e=>{
 const tip=$('tip');tip.hidden=true;
 if(dragging){camX=camStartX-(e.clientX-dragStartX)/zoom;camY=camStartY-(e.clientY-dragStartY)/zoom;render();return}
 const [x,y]=screenToWorld(e.offsetX,e.offsetY);
 const u=units.find(u=>{let [w,h]=getSize(u.name);return Math.abs(x-u.x)<=w/2&&Math.abs(y-u.y)<=h/2});
 hoveredEntity=u;render();if(!u)return;
 const prod=typeof u.product==='string'?u.product:Object.entries(u.product||{}).map(([k,v])=>k+' × '+Math.round(v)).join(', ');
 tip.textContent=[u.name+'  ('+u.x+', '+u.y+')',data.terrain.status[u.status],prod,u.progress==null?'':'当前进度 '+u.progress+'%'].filter(Boolean).join('\n');
 tip.hidden=false;tip.style.left=Math.max(0,Math.min(e.offsetX+14,canvas.width-tip.offsetWidth))+'px';tip.style.top=Math.max(0,Math.min(e.offsetY+14,canvas.height-tip.offsetHeight))+'px';
};
canvas.onwheel=e=>{e.preventDefault();const [x,y]=screenToWorld(e.offsetX,e.offsetY);zoom=Math.max(1,Math.min(80,zoom*(e.deltaY<0?1.2:1/1.2)));camX=x-(e.offsetX-canvas.width/2)/zoom;camY=y-(e.offsetY-canvas.height/2)/zoom;render()};
function pause(){playing=false;cancelAnimationFrame(handle);$('play').textContent='▶ 播放'}
function loop(now){
 if(!playing)return;
 move(pos+Math.max(0,now-lastFrameTime)*.06*Number($('rate').value));lastFrameTime=now;
 if(pos>=endTick)pause();else handle=requestAnimationFrame(loop);
}
function toggle(){
 if(playing)return pause();
 if(pos>=endTick)move(Number($('cp').value));
 playing=true;$('play').textContent='Ⅱ 暂停';lastFrameTime=performance.now();handle=requestAnimationFrame(loop);
}
$('play').onclick=toggle;

$('seek').oninput=()=>{pause();move(Number($('seek').value))};
window.onkeydown=e=>{if(e.code==='Space'&&e.target===document.body){e.preventDefault();toggle()}};
observer=new ResizeObserver(resize);
observer.observe(canvas.parentElement);
const storeKey='checkpoints:'+libraryKey+':'+data.snapshot;
function addMark(t){
 if(!$('cp').querySelector('option[value="'+t+'"]')){
   $('cp').add(new Option(fmt(t)+'　自定义 · tick '+(t+base),t));
 }
}
function marks(){try{return JSON.parse(localStorage.getItem(storeKey)||'[]')}catch{return []}}
for(const t of marks())if(Number.isInteger(t)&&t>=0&&t<=endTick)addMark(t);
function address(t){
 if(embedded)return;
 const q=new URLSearchParams({run:libraryKey,tick:String(t+base)});
 history.replaceState(null,'','?'+q);
}
function choose(t){
 pause();addMark(t);$('cp').value=String(t);move(t);
 fitMap(t>=ready?'plant':'full');address(t);
}
$('cp').onchange=$('back').onclick=()=>choose(Number($('cp').value));
$('mark').onclick=()=>{
 const t=Math.floor(pos);
 choose(t);
 try{localStorage.setItem(storeKey,JSON.stringify([...new Set([...marks(),t])]))}
 catch{notice('浏览器禁止本地保存，请收藏当前网址');return}
 notice('已保存 '+fmt(t)+' · tick '+(t+base));
 setTimeout(()=>notice(''),1800);
};
resize();
const start=Number(initial)-base;
choose(Number.isInteger(start)&&start>=0&&start<=endTick?start:0);
notice('');
}
let request=0;
async function openRun(key,tick){
 const id=++request;
 playing=false;observer?.disconnect();
 notice('正在读取 '+key+' …');
 try{
  const data=embedded||await get('/api/recordings/'+encodeURIComponent(key));
  if(id!==request)return;
  libraryKey=key;
  mount(data,tick);
 }catch(e){if(id===request)notice(e.message)}
}
async function library(preferred,tick){
 try{
  const keys=await get('/api/recordings');
  if(!keys.length)throw Error('result/replay/ 暂无录制，请先运行 scripts/record_replay.py');
  $('run').replaceChildren(...keys.map(k=>new Option(k.toUpperCase().replace('_','-'),k)));
  const key=keys.includes(preferred)?preferred:keys.includes('milp')?'milp':keys[0];
  $('run').value=key;
  await openRun(key,key===preferred?tick:null);
 }catch(e){notice(e.message)}
}
for(const o of $('rate').options){o.value=o.text;o.text+='×'}
if(embedded){
 $('library').hidden=$('refresh').hidden=true;
 openRun(embedded.method,null);
}else{
 $('run').onchange=()=>openRun($('run').value,null);
 $('refresh').onclick=()=>library($('run').value,new URLSearchParams(location.search).get('tick'));
 library(params.get('run'),params.get('tick'));
}
