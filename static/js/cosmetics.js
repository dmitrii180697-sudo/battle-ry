(function(global){
  'use strict';
  if(global.BrCosmeticUi) return;

  var users = {}, queued = {}, lastRequest = {}, listeners = [];
  var epoch = Date.now()/1000, started = performance.now(), lastServer = 0;
  var timer = null, flushTimer = null;

  // 1. СЕРВЕРНОЕ ВРЕМЯ
  function now(){
    return epoch + (performance.now() - started)/1000;
  }
  function clock(serverNow){
    serverNow = Number(serverNow);
    if(Number.isFinite(serverNow) && serverNow > 0 && serverNow >= lastServer){
      epoch = serverNow;
      lastServer = serverNow;
      started = performance.now();
    }
  }
  function active(until){
    return until === 0 || (Number.isFinite(until) && until > now());
  }

  // 2. БАТЧИНГ - собираем id 20мс, потом один запрос
  function request(id, force){
    id = String(parseInt(id,10)||0);
    if(id === '0') return;
    if(!force && lastRequest[id] && performance.now() - lastRequest[id] < 30000) return;
    lastRequest[id] = performance.now();
    queued[id] = true;
    if(!flushTimer) flushTimer = setTimeout(flush, 20);
  }

  function flush(){
    flushTimer = null;
    var ids = Object.keys(queued).slice(0,64);
    ids.forEach(function(id){ delete queued[id]; });
    if(!ids.length) return;
    if(Object.keys(queued).length) flushTimer = setTimeout(flush, 30);

    fetch('/cosmetics_map?ids=' + encodeURIComponent(ids.join(',')),
      {credentials:'same-origin', cache:'no-store'})
      .then(function(r){ if(!r.ok) throw Error('cosmetics'); return r.json(); })
      .then(function(data){
        if(!data || typeof data.users !== 'object') return;
        clock(data.now);
        Object.keys(data.users).forEach(function(id){ users[id] = data.users[id]; });
        notify(); schedule();
      }).catch(function(){});
  }

  // 3. ТАЙМЕР РОВНО НА ИСТЕЧЕНИЕ - без setInterval
  function schedule(){
    clearTimeout(timer); timer = null;
    var next = Infinity, t = now();
    Object.keys(users).forEach(function(id){
      Object.keys(users[id]||{}).forEach(function(kind){
        var row = users[id][kind];
        if(row && row.expires_at > t) next = Math.min(next, row.expires_at);
      });
    });
    if(next !== Infinity){
      timer = setTimeout(expire, Math.max(1, Math.ceil((next - t)*1000)));
    }
  }

  function expire(){
    timer = null;
    var t = now();
    Object.keys(users).forEach(function(id){
      Object.keys(users[id]||{}).forEach(function(kind){
        var row = users[id][kind];
        if(row && row.expires_at > 0 && row.expires_at <= t) request(id, true);
      });
    });
    notify(); schedule();
  }

  function notify(){
    listeners.slice().forEach(function(fn){ try{fn();}catch(e){} });
    global.dispatchEvent(new Event('br-cosmetics-changed'));
  }

  global.BrCosmeticUi = {
    now: now,
    syncClock: clock,
    isActive: function(code, id, kind){
      var row = users[String(id||0)];
      if(!row){ request(id, false); return false; }
      var item = row[kind||'premium'];
      return !!(item && item.code === code && active(Number(item.expires_at)));
    },
    refresh: function(id){ request(id, true); },
    onChange: function(cb){
      listeners.push(cb);
      return function(){ listeners = listeners.filter(function(f){ return f !== cb; }); };
    }
  };
})(window);