const slider = document.querySelector('#seek'), play = document.querySelector('#play');
const boards = [...document.querySelectorAll('section')].map(section => ({
  section, blocks: [...section.querySelectorAll('.bar')], status: section.querySelector('.status')
}));
let running=false, last=0, tick=0;
function paint(t){
  tick=Math.max(0, Math.min(t, Number(slider.max)));
  slider.value=Math.floor(tick);
  const sec=Math.floor(tick/60);
  document.querySelector('#time').textContent=[Math.floor(sec/60),sec%60].map(x=>String(x).padStart(2,'0')).join(':');
  document.documentElement.style.setProperty('--cursor',100*tick/216000+'%');
  for(const {section,blocks,status} of boards){
    const active=[];
    for(const b of blocks){
      const on=tick>=+b.dataset.a && tick<+b.dataset.b;
      b.classList.toggle('future',tick<b.dataset.a);
      b.classList.toggle('current',on);
      if(on) active.push(b.dataset.label);
    }
    const i=Math.max(0,Math.min(4,Math.floor((tick-section.dataset.setup)/3600)));
    status.textContent=(i===4?'已完成':active.join(' · '))+'　｜　最近采样入箱 '+section.dataset.stored.split(',')[i]+' 个';
  }
}
function pause(){running=false;play.textContent='▶ 播放'}
function frame(now){
  if(!running)return;
  paint(tick+(now-last)*.06*Number(document.querySelector('#speed').value));
  last=now;
  if(tick>=+slider.max)pause();else requestAnimationFrame(frame);
}
play.onclick=()=>{
  if(running)return pause();
  if(tick>=+slider.max)paint(0);
  running=true;play.textContent='Ⅱ 暂停';last=performance.now();requestAnimationFrame(frame);
};
function jump(t){pause();paint(+t)}
slider.oninput=()=>jump(slider.value);
document.querySelector('#reset').onclick=()=>jump(0);
document.querySelector('#finish').onclick=()=>jump(Math.min(...boards.map(b=>+b.section.dataset.setup)));
for(const {blocks} of boards)for(const b of blocks){
  b.onclick=()=>jump(b.dataset.a);
  b.onkeydown=e=>{if(e.key==='Enter')b.click()};
}
paint(0);
