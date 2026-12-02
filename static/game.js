let canAttack = true;
let timeLeft = 20;
let timerInt = null;
let battleFinished = false;

let raid = {
  enabled: false,
  monsterHp: 0,
  monsterMaxHp: 0,
  turnOrder: [],
  currentTargetId: 0,
  myId: 0,
  myTurn: false,
  currentName: ''
};
let raidPollInt = null;

const ATTACK_COOLDOWN = 1100;
let lastAttackTime = 0;
let shieldActive = false;

function startTimer(){
  clearInterval(timerInt);
  timeLeft = 20;
  updateTimerUI();
  timerInt = setInterval(()=>{
    timeLeft--;
    updateTimerUI();
    if(timeLeft <= 0){
      clearInterval(timerInt);
      let txt = document.getElementById('turnText');
      if(txt) txt.innerText = 'Ты замешкался! Враг бьёт!';
      makeAction('enemy_auto');
    }
  }, 1000);
}

function updateTimerUI(){
  let bar = document.getElementById('timerBar');
  let txt = document.getElementById('turnText');
  let big = document.getElementById('battle-timer');
  if(bar) bar.style.width = Math.max(0, timeLeft*5) + '%';
  if(bar) bar.style.background = timeLeft <= 5 ? '#ff4444' : '#ffcc00';
  if(raid.enabled && !raid.myTurn){
    if(txt) txt.innerText = 'Ход: ' + (raid.currentName || 'другой игрок') + ' — жди...';
    if(big) big.innerText = '⏳';
    return;
  }
  if(txt && timeLeft > 0) txt.innerText = 'Твой ход! ' + timeLeft + ' сек';
  if(big) big.innerText = Math.max(0, timeLeft);
}

function resetTimer(){ if(!battleFinished) startTimer(); }

function shakeScreen(){
  let w = document.getElementById('fightWrap');
  if(!w) return;
  w.style.animation = 'none'; void w.offsetWidth;
  w.style.animation = 'shakeScreen .35s ease';
}

// --- Зелья / Свитки ---
function usePotion(n){
  let slots = document.querySelectorAll('.potion-slot');
  if(slots[n-1]){ slots[n-1].style.background = '#2e7d32'; setTimeout(()=>{ slots[n-1].style.background=''; }, 300); }
  // Реальное использование - через сервер, как раньше
  makeAction('potion_' + n);
}
function usePotionReal(n){ usePotion(n); }
window.usePotionReal = usePotionReal;

function useScroll(n){
  let slots = document.querySelectorAll('.scroll-slot');
  if(slots[n-1]){ slots[n-1].style.background = '#3a3a7a'; setTimeout(()=>{ slots[n-1].style.background=''; }, 300); }
  makeAction('scroll_' + n);
}

function updateRaidButtons(){
  if(!raid.enabled) return;
  let hitBtn = document.getElementById('hitBtn');
  let superBtn = document.getElementById('superBtn');
  let shieldBtn = document.getElementById('shieldBtn');
  let disabled = !raid.myTurn;
  [hitBtn, superBtn, shieldBtn].forEach(b => {
    if(b){ b.disabled = disabled; b.classList.toggle('cooldown', disabled); }
  });
  updateTimerUI();
}

async function pollRaid(){
  if(!raid.enabled) return;
  try{
    let resp = await fetch('/raid_state');
    let data = await resp.json();
    if(data.monster_hp !== undefined) raid.monsterHp = data.monster_hp;
    if(data.monster_max !== undefined) raid.monsterMaxHp = data.monster_max;
    if(data.current_target_id !== undefined) raid.currentTargetId = data.current_target_id;
    if(data.current_name !== undefined) raid.currentName = data.current_name;
    if(data.my_id !== undefined) raid.myId = data.my_id;
    let wasMyTurn = raid.myTurn;
    raid.myTurn = !!data.my_turn;
    if(document.getElementById('enHp')) document.getElementById('enHp').innerText = raid.monsterHp;
    if(document.getElementById('enBar') && raid.monsterMaxHp > 0)
      document.getElementById('enBar').style.width = Math.max(0, (raid.monsterHp*100/raid.monsterMaxHp)) + '%';
    if(raid.myTurn && !wasMyTurn){
      updateRaidButtons();
      resetTimer();
    }
    if(!raid.myTurn && wasMyTurn){
      clearInterval(timerInt);
      updateRaidButtons();
    }
    if(!raid.myTurn) updateRaidButtons();
    if(data.finished){
      clearInterval(raidPollInt);
      clearInterval(timerInt);
      battleFinished = true;
      let ov = document.getElementById('endOverlay');
      if(ov) ov.style.display = 'flex';
      let t = document.getElementById('endTitle');
      if(t){ t.innerText = data.is_win ? '🏆 ПОБЕДА РЕЙДА!' : '💀 РЕЙД ПРОВАЛЕН!'; t.style.color = data.is_win ? 'gold' : '#ff4d4d'; }
    }
  }catch(e){ console.error(e); }
}

function startRaid(myId){
  raid.enabled = true;
  raid.myId = myId || 0;
  pollRaid();
  if(raidPollInt) clearInterval(raidPollInt);
  raidPollInt = setInterval(pollRaid, 2000);
}

function showEndOverlay(data){
  battleFinished = true;
  clearInterval(timerInt);
  if(raidPollInt) clearInterval(raidPollInt);
  let ov = document.getElementById('endOverlay');
  if(ov) ov.style.display = 'flex';
  let title = document.getElementById('endTitle');
  let box = document.getElementById('trophyBox');
  if(data.is_win){
    if(title){ title.innerText = '🏆 ПОБЕДА!'; title.style.color = 'gold'; }
    if(box) box.innerHTML = `<b>Получено:</b><br>🪙 Золото:+${data.reward_g ?? 0}<br>⚪ Серебро:+${data.reward_s ?? 0}<br>💎 Рубины:+${data.reward_r ?? 0}`;
  } else {
    if(title){ title.innerText = '💀 ПОРАЖЕНИЕ!'; title.style.color = '#ff4d4d'; }
    if(box) box.innerHTML = 'Вы пали в бою...';
  }
}

async function makeAction(type){
  if(battleFinished && type !== 'enemy_turn' && type !== 'enemy_auto') return;
  if(type == 'enemy_auto') type = 'enemy_turn';
  if(raid.enabled && !raid.myTurn && (type === 'hit' || type === 'super' || type === 'shield')){
    let txt = document.getElementById('turnText');
    if(txt) txt.innerText = 'Не твой ход! Сейчас ходит: ' + raid.currentName;
    return;
  }
  if(type === 'hit' || type === 'super' || type === 'shield'){
    let now = Date.now();
    if(now - lastAttackTime < ATTACK_COOLDOWN) return;
    lastAttackTime = now;
  }
  if(type === 'shield' && shieldActive) return;
  if(type !== 'run') canAttack = false;
  clearInterval(timerInt);

  const hero = document.getElementById('heroImg');
  const enemy = document.getElementById('enemyImg');
  const hitBtn = document.getElementById('hitBtn');
  const superBtn = document.getElementById('superBtn');
  const shieldBtn = document.getElementById('shieldBtn');
  if(hitBtn) { hitBtn.disabled = true; hitBtn.classList.add('cooldown'); }
  if(superBtn) { superBtn.disabled = true; superBtn.classList.add('cooldown'); }
  if(shieldBtn) { shieldBtn.disabled = true; shieldBtn.classList.add('cooldown'); }

  if(hero && (type === 'hit' || type === 'super')){
    hero.style.animation = 'none'; void hero.offsetWidth;
    hero.style.animation = 'attackLeft 0.45s ease';
  }
  if(enemy && (type === 'hit' || type === 'super')){
    setTimeout(()=>{
      enemy.style.animation = 'none'; void enemy.offsetWidth;
      enemy.style.animation = 'shakeRight 0.45s ease';
    }, 220);
  }
  if(type === 'super') shakeScreen();
  if(type === 'shield'){
    shieldActive = true;
    let st = document.getElementById('shieldState');
    if(st) st.innerText = 'активен!';
    if(hero) hero.style.filter = 'drop-shadow(0 0 12px #7ab8ff) brightness(1.2)';
  }

  try{
    let resp = await fetch('/fight_battle', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({m: type})
    });
    let data = await resp.json();
    if(data.status === 'redirect'){ window.location.href = data.url; return; }

    // FIX: сервер говорит что боя нет - не пишем undefined в HP и УДАР
    if(data.error || data.status === 'no_battle'){
      console.log('Нет боя:', data);
      if(data.message && window.showInfo) window.showInfo(data.message);
      // Если бой реально кончился - показать конец, а не долбить дальше
      if(data.finished) showEndOverlay(data);
      return;
    }

    // В рейде enemy_turn НЕ вызываем сами
    if(!raid.enabled && (type == 'hit' || type == 'super' || type == 'shield') && !data.finished){
      setTimeout(() => makeAction('enemy_turn'), 800);
    }

    // FIX: обновляем только если сервер прислал значения
    if(data.enemy_hp !== undefined && document.getElementById('enHp')) document.getElementById('enHp').innerText = data.enemy_hp;
    if(data.enemy_hp !== undefined && data.enemy_max !== undefined && document.getElementById('enBar')) document.getElementById('enBar').style.width = Math.max(0, (data.enemy_hp*100/data.enemy_max)) + '%';
    if(data.my_hp !== undefined && document.getElementById('myHp')) document.getElementById('myHp').innerText = data.my_hp;
    if(data.my_hp !== undefined && data.my_max !== undefined && document.getElementById('myBar')) document.getElementById('myBar').style.width = Math.max(0, (data.my_hp*100/data.my_max)) + '%';
    if(data.hit_cnt !== undefined && document.getElementById('hitCnt')) document.getElementById('hitCnt').innerText = data.hit_cnt;

    if(data.super_used !== undefined){
      if(document.getElementById('superCnt')) document.getElementById('superCnt').innerText = data.super_used + '/4';
      if(document.getElementById('superInfo')) document.getElementById('superInfo').innerText = 'Супер ' + data.super_used + '/4 • Нужно ударов для следующего: ' + (data.need_for_next ?? '');
      if(document.getElementById('superNeed')) document.getElementById('superNeed').innerText = data.super_used >= 4 ? 'всё!' : 'нужно ' + (data.need_for_next ?? '');
    }

    if(shieldActive && data.edmg === 0){
      shieldActive = false;
      let st = document.getElementById('shieldState');
      if(st) st.innerText = 'готов';
      if(hero) hero.style.filter = 'drop-shadow(0 6px 10px rgba(0,0,0,.8))';
    }

    let isCrit = (data.last_dmg ?? 0) >= 7;
    if((data.last_dmg ?? 0) > 0) showDamage('-' + data.last_dmg, 'enemy', isCrit);
    if((data.edmg ?? 0) > 0) showDamage('-' + data.edmg, 'hero', false);

    if(data.finished){
      showEndOverlay(data);
      return;
    }

    if(!raid.enabled) resetTimer();
    else pollRaid();
  } catch(e){ console.error(e); }
  finally {
    setTimeout(()=>{
      canAttack = true;
      if(battleFinished) return;
      if(!raid.enabled || raid.myTurn){
        if(hitBtn){ hitBtn.disabled = false; hitBtn.classList.remove('cooldown'); }
        if(superBtn){ superBtn.disabled = false; superBtn.classList.remove('cooldown'); }
        if(shieldBtn){ shieldBtn.disabled = false; shieldBtn.classList.remove('cooldown'); }
      }
      if(raid.enabled) updateRaidButtons();
    }, ATTACK_COOLDOWN);
  }
}

function showDamage(text, who, isCrit){
  const target = who === 'enemy' ? document.getElementById('enemyImg') : document.getElementById('heroImg');
  if(!target) return;
  const el = document.createElement('div');
  el.innerText = text;
  el.style.cssText = `position:absolute;top:20px;left:50%;transform:translateX(-50%);color:${isCrit ? '#ffd700' : '#ff3b30'};font-size:${isCrit ? '38px' : '28px'};font-weight:900;text-shadow:2px 2px 0 #000;z-index:99;pointer-events:none;`;
  target.parentElement.style.position = 'relative';
  target.parentElement.appendChild(el);
  let y = 20, op = 1;
  let timer = setInterval(()=>{
    y -= 3; op -= 0.05;
    el.style.top = y + 'px'; el.style.opacity = op;
    if(op <= 0){ clearInterval(timer); el.remove(); }
  }, 20);
}

document.addEventListener("DOMContentLoaded", ()=>{ startTimer(); });