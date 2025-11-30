import solara

HTML = r'''
<!doctype html>
<html>
<head>
<meta charset="utf-8"/>
<title>Robotic Arm — Utility Debug</title>
<style>
html,body{height:100%;margin:0;background:#08121a;color:#eee;font-family:Inter,Arial}
.wrap{display:flex;gap:20px;padding:14px;box-sizing:border-box}
.panel{background:#0f1720;padding:12px;border-radius:8px;box-shadow:0 6px 18px rgba(0,0,0,0.6)}
canvas{display:block;border-radius:6px;background:linear-gradient(#071019,#041018);box-shadow:0 10px 30px rgba(0,0,0,0.6)}
.controls{display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin-top:8px}
button{padding:8px 12px;border-radius:6px;border:none;background:#1f6feb;color:white;cursor:pointer;font-size:14px}
button.secondary{background:#16a34a}
label{font-size:14px;color:#cbd5e1}
.range{vertical-align:middle}
.legend{line-height:1.6;color:#d1d5db}
.alert{padding:8px;background:#dc2626;color:white;border-radius:6px;margin-top:8px;text-align:center;font-weight:bold}
.small-muted{color:#9ca3af;font-size:13px}
.util-text{font:11px/1 Inter, Arial; text-align:center; pointer-events:none; }
.chosen-ring{stroke:#ffd166; stroke-width:3; fill:none}
</style>
</head>
<body>

<div class="wrap">
  <div class="panel" style="flex:2">
    <canvas id="cv" width="760" height="420"></canvas>

    <div class="controls">
      <button id="start">Start</button>
      <button id="stop">Stop</button>
      <button id="reset" class="secondary">Reset</button>

      <label style="margin-left:10px">Speed</label>
      <input id="speed" class="range" type="range" min="50" max="500" value="160"/>

      <label style="margin-left:10px">Iterations</label>
      <input id="iterations" class="range" type="range" min="1" max="20" value="3"/>

      <div style="flex:1"></div>
      <div class="small-muted">Garbage: <span id="gcount">0</span></div>
      <div style="width:12px"></div>
      <div class="small-muted">Collected: <span id="collected">0</span></div>
    </div>
  </div>

  <div class="panel" style="width:320px">
    <h3 style="margin:6px 0 10px 0">Legend / Debug</h3>
    <div class="legend">
      <b style="color:#d97706">Robot</b><br/>
      <b style="color:#00aaff">Dry waste</b><br/>
      <b style="color:#55ff55">Wet waste</b><br/>
      <b style="color:#0b74ff">Dry bin</b><br/>
      <b style="color:#16a34a">Wet bin</b>
    </div>

    <hr style="margin:12px 0;border-color:#222" />

    <div style="display:flex;gap:8px;margin-bottom:8px">
      <button id="add">Add item</button>
      <button id="addmany">Add 5</button>
      <button id="debugToggle" style="margin-left:auto;background:#374151">Toggle Utils</button>
    </div>

    <div style="margin-top:8px" class="small-muted">
      <div>Dry Bin Level: <span id="dryLevel">0</span> / 12</div>
      <div>Wet Bin Level: <span id="wetLevel">0</span> / 12</div>
      <div id="overflowBox"></div>
    </div>

    <div style="margin-top:10px">
      <button id="clearDry" style="display:none;margin-top:8px;background:#dc2626">Clear Dry Bin</button>
      <button id="clearWet" style="display:none;margin-top:8px;background:#dc2626">Clear Wet Bin</button>
    </div>

    <hr style="margin:12px 0;border-color:#222" />
    <div class="small-muted">
      <div>Debug shows U(g) above items when enabled.</div>
      <div style="margin-top:6px">Formula: U = 0.5·Ds + 0.3·Bs + 0.2·Cs − 0.4·O</div>
    </div>
  </div>
</div>

<script>
(() => {
  // Canvas & geometry
  const cv = document.getElementById('cv');
  const ctx = cv.getContext('2d');
  const W = cv.width, H = cv.height;
  const base = { x: 120, y: H - 80 };
  const L1 = 140, L2 = 120;

  // Simulation state
  let garbage = [];          // {x,y,type:'dry'|'wet', picked:false}
  let collected = 0;
  let congestion = 0;

  const dryCap = 12, wetCap = 12;
  let dryLevel = 0, wetLevel = 0;

  // robot
  const robot = {
    x: base.x + L1 + L2 - 20,
    y: base.y - 10,
    phase: 'idle',
    target: null,
    holding: null
  };

  const dryBin = { x: 260, y: H - 70, w: 120, h: 60, type: 'dry' };
  const wetBin = { x: 420, y: H - 70, w: 120, h: 60, type: 'wet' };

  // timing & stepping
  let speedMs = 160;
  let stepPx = 6;
  let iterCount = 3;
  let tickHandle = null;
  let running = false;

  // debug
  let debugOn = true;

  // blocking after clearing: ensure cleared bin doesn't get refilled immediately
  // blocked = {type:'dry'|'wet'|null, cooldown:int}
  let blocked = { type: null, cooldown: 0 };

  // utility overflow flag O
  function overflowFlag() {
    return (dryLevel >= dryCap || wetLevel >= wetCap) ? 1 : 0;
  }

  // helpers
  function randInt(a,b){ return Math.floor(Math.random()*(b-a+1))+a; }

  function addRandom(n=1){
    congestion += n;
    for(let i=0;i<n;i++){
      const t = Math.random() < 0.5 ? 'dry' : 'wet';
      garbage.push({ x: randInt(220, W-60), y: randInt(40, H-140), type: t, picked: false });
    }
    document.getElementById('gcount').textContent = garbage.length;
  }

  function resetSim(){
    garbage = [];
    collected = 0;
    congestion = 0;
    dryLevel = 0; wetLevel = 0;
    robot.phase='idle'; robot.target=null; robot.holding=null;
    blocked.type = null; blocked.cooldown = 0;
    clearAlerts();
    updateBinUI();
    draw();
    document.getElementById('gcount').textContent = 0;
    document.getElementById('collected').textContent = 0;
  }

  // drawing
  function roundRect(x,y,w,h,r,fillStyle){
    ctx.beginPath();
    ctx.moveTo(x+r,y);
    ctx.arcTo(x+w,y,x+w,y+h,r);
    ctx.arcTo(x+w,y+h,x,y+h,r);
    ctx.arcTo(x,y+h,x,y,r);
    ctx.arcTo(x,y,x+w,y,r);
    ctx.closePath();
    if(fillStyle){ ctx.fillStyle = fillStyle; ctx.fill(); }
    else ctx.fill();
  }

  function draw(){
    ctx.clearRect(0,0,W,H);

    // background
    const g = ctx.createLinearGradient(0,0,0,H);
    g.addColorStop(0, '#071019'); g.addColorStop(1, '#031217');
    ctx.fillStyle = g; ctx.fillRect(0,0,W,H);

    // bins
    // dry bin
    roundRect(dryBin.x, dryBin.y, dryBin.w, dryBin.h, 8, '#0b74ff');
    ctx.fillStyle = '#fff'; ctx.font = '14px Inter, Arial'; ctx.fillText('DRY', dryBin.x + 12, dryBin.y + 24);
    // draw fill level inside bin as a small bar
    const dryFillH = Math.round((dryLevel / dryCap) * (dryBin.h - 12));
    if(dryFillH > 0){
      ctx.fillStyle = 'rgba(255,255,255,0.12)';
      ctx.fillRect(dryBin.x+8, dryBin.y + dryBin.h - 8 - dryFillH, dryBin.w-16, dryFillH);
    }
    if(blocked.type === 'dry' && blocked.cooldown > 0){
      // tint to indicate blocked
      ctx.fillStyle = 'rgba(255,0,0,0.18)';
      ctx.fillRect(dryBin.x, dryBin.y, dryBin.w, dryBin.h);
    }

    // wet bin
    roundRect(wetBin.x, wetBin.y, wetBin.w, wetBin.h, 8, '#16a34a');
    ctx.fillStyle = '#fff'; ctx.fillText('WET', wetBin.x + 12, wetBin.y + 24);
    const wetFillH = Math.round((wetLevel / wetCap) * (wetBin.h - 12));
    if(wetFillH > 0){
      ctx.fillStyle = 'rgba(255,255,255,0.12)';
      ctx.fillRect(wetBin.x+8, wetBin.y + wetBin.h - 8 - wetFillH, wetBin.w-16, wetFillH);
    }
    if(blocked.type === 'wet' && blocked.cooldown > 0){
      ctx.fillStyle = 'rgba(255,0,0,0.18)'; ctx.fillRect(wetBin.x, wetBin.y, wetBin.w, wetBin.h);
    }

    // garbage items
    for(const gobj of garbage){
      ctx.beginPath();
      ctx.fillStyle = (gobj.type === 'dry') ? '#00aaff' : '#55ff55';
      ctx.arc(gobj.x, gobj.y, 11, 0, Math.PI*2); ctx.fill();

      // debug: utility text
      if(debugOn){
        const u = computeUtility(gobj);
        ctx.font = '11px Inter, Arial';
        ctx.fillStyle = 'rgba(255,255,255,0.9)';
        const txt = u.toFixed(2);
        ctx.fillText(txt, gobj.x - (ctx.measureText(txt).width/2), gobj.y - 16);
      }
    }

    // highlight chosen target (small ring)
    if(robot.target && !robot.target.picked){
      ctx.beginPath();
      ctx.lineWidth = 2.5;
      ctx.strokeStyle = '#ffd166';
      ctx.arc(robot.target.x, robot.target.y, 16, 0, Math.PI*2);
      ctx.stroke();
    }

    // arm curve
    const hand = { x: robot.x, y: robot.y };
    const midx = (base.x + hand.x)/2, midy = (base.y + hand.y)/2 - 18;
    ctx.lineWidth = 10; ctx.strokeStyle = '#9ca3af55';
    ctx.beginPath(); ctx.moveTo(base.x, base.y); ctx.quadraticCurveTo(midx, midy, hand.x, hand.y); ctx.stroke();

    // hand & base
    ctx.fillStyle = '#d97706'; ctx.beginPath(); ctx.arc(hand.x, hand.y, 10, 0, Math.PI*2); ctx.fill();
    ctx.fillStyle = '#666'; ctx.beginPath(); ctx.arc(base.x, base.y, 12, 0, Math.PI*2); ctx.fill();

    // holding indicator
    if(robot.holding){
      ctx.beginPath();
      ctx.fillStyle = (robot.holding.type === 'dry') ? '#00aaff' : '#55ff55';
      ctx.arc(hand.x, hand.y - 12, 9, 0, Math.PI*2); ctx.fill();
    }

    // UI text
    ctx.fillStyle = '#cbd5e1'; ctx.font = '13px Inter, Arial';
    ctx.fillText('Phase: ' + robot.phase, 10, 18);
    ctx.fillText('Holding: ' + (robot.holding ? robot.holding.type : 'none'), 10, 36);
  }

  // ------------------------------
  // Utility components per spec
  // ------------------------------
  function Ds(g){
    const dist = Math.hypot(g.x - robot.x, g.y - robot.y);
    return 1 / (dist + 1);
  }

  function Bs(g){
    if(g.type === 'dry') return 1 - (dryLevel / dryCap);
    return 1 - (wetLevel / wetCap);
  }

  function Cs(){
    return 1 / (congestion + 1);
  }

  function O(){
    return (dryLevel >= dryCap || wetLevel >= wetCap) ? 1 : 0;
  }

  // penalty for blocked type (after clearing) — strong negative so choice avoids it
  function blockedPenalty(g){
    if(blocked.type && blocked.cooldown > 0 && g.type === blocked.type){
      // large penalty; tuned so blocked items are not chosen unless no other options exist
      return 0.9;
    }
    return 0.0;
  }

  // the exact formula requested
  function computeUtility(g){
    const u = 0.5 * Ds(g) + 0.3 * Bs(g) + 0.2 * Cs() - 0.4 * O();
    return Math.max(-5, u - blockedPenalty(g)); // clamp lower to avoid NaNs
  }

  // choose best by utility; tie-breaker: smaller distance
  function chooseBest(){
    if(garbage.length === 0) return null;
    let best = null;
    let bestU = -Infinity;
    for(const g of garbage){
      if(g.picked) continue;
      const u = computeUtility(g);
      if(u > bestU + 1e-9){
        bestU = u; best = g;
      } else if(Math.abs(u - bestU) < 1e-9){
        // tie-breaker: prefer closer
        const dcur = Math.hypot(g.x - robot.x, g.y - robot.y);
        const dbest = Math.hypot(best.x - robot.x, best.y - robot.y);
        if(dcur < dbest) best = g;
      }
    }
    return best;
  }

  // ------------------------------
  // Movement (hill-climb microsteps)
  // ------------------------------
  function hillStep(tx, ty, step){
    const dx = tx - robot.x, dy = ty - robot.y;
    const d = Math.hypot(dx, dy) || 1;
    const s = Math.min(step, d);
    robot.x += (dx/d) * s;
    robot.y += (dy/d) * s;
  }

  function stepOnce(){
    // blocked cooldown reduces each tick
    if(blocked.cooldown > 0) blocked.cooldown--;

    // If any bin is full, robot stops; we still allow UI clearing
    if(dryLevel >= dryCap || wetLevel >= wetCap){
      // stop running automatically
      if(running){ stopRunning(); }
      // draw to show full state
      draw();
      return;
    }

    if(robot.phase === 'idle'){
      const tgt = chooseBest();
      if(tgt){ robot.target = tgt; robot.phase = 'to_garbage'; }
      draw(); return;
    }

    if(robot.phase === 'to_garbage'){
      if(!robot.target || robot.target.picked){ robot.phase = 'idle'; robot.target = null; draw(); return; }
      for(let i=0;i<iterCount;i++){
        hillStep(robot.target.x, robot.target.y - 6, stepPx);
      }
      const dist = Math.hypot(robot.x - robot.target.x, robot.y - robot.target.y);
      if(dist < 14){
        robot.holding = robot.target;
        robot.target.picked = true;
        // remove from list (visual/selection)
        garbage = garbage.filter(g => g !== robot.holding);
        congestion = Math.max(0, congestion - 1);
        document.getElementById('gcount').textContent = garbage.length;
        robot.phase = 'to_bin';
        robot.target = (robot.holding.type === 'dry') ? dryBin : wetBin;
      }
    } else if(robot.phase === 'to_bin'){
      const bx = robot.target.x + robot.target.w/2;
      const by = robot.target.y + 18;
      for(let i=0;i<iterCount;i++){
        hillStep(bx, by, stepPx);
      }
      const dist = Math.hypot(robot.x - bx, robot.y - by);
      if(dist < 14){
        // drop
        if(robot.holding.type === 'dry') dryLevel++; else wetLevel++;
        document.getElementById('dryLevel').textContent = dryLevel;
        document.getElementById('wetLevel').textContent = wetLevel;

        // collected increment
        collected++;
        document.getElementById('collected').textContent = collected;

        // AFTER DROP: if bin reached cap, stop and show clear button
        if(dryLevel >= dryCap){
          showOverflow('dry');
        }
        if(wetLevel >= wetCap){
          showOverflow('wet');
        }

        // reset holding/target
        robot.holding = null;
        robot.target = null;
        robot.phase = 'idle';
      }
    }

    draw();
  }

  // ------------------------------
  // Overflow & blocking behavior
  // ------------------------------
  function showOverflow(which){
    // show UI controls
    if(which === 'dry') document.getElementById('clearDry').style.display = 'block';
    if(which === 'wet') document.getElementById('clearWet').style.display = 'block';
    document.getElementById('overflowBox').innerHTML = '<div class="alert">BIN FULL — clear to continue</div>';
    // stop running
    stopRunning();
    // set an overflow flag (O is computed from levels directly)
  }

  function clearAlerts(){
    document.getElementById('overflowBox').innerHTML = '';
    document.getElementById('clearDry').style.display = 'none';
    document.getElementById('clearWet').style.display = 'none';
  }

  // When clearing a bin we set a strong temporary block on that type
  // The specification requested: after clearing a full bin, do not immediately
  // refill that same bin until normal logic allows it. We implement this by
  // setting blocked.type and blocked.cooldown (ticks). During cooldown computeUtility subtracts a big penalty.
  function clearDryBin(){
    dryLevel = 0;
    document.getElementById('dryLevel').textContent = dryLevel;
    // block dry picks strongly for a while (cooldown ticks)
    blocked.type = 'dry';
    blocked.cooldown = 40; // tunable; prevents immediate refilling
    clearAlerts();
    // resume running
    startRunning();
  }

  function clearWetBin(){
    wetLevel = 0;
    document.getElementById('wetLevel').textContent = wetLevel;
    blocked.type = 'wet';
    blocked.cooldown = 40;
    clearAlerts();
    startRunning();
  }

  // ------------------------------
  // runners / UI controls
  // ------------------------------
  function startRunning(){
    if(running) return;
    running = true;
    if(tickHandle) clearInterval(tickHandle);
    tickHandle = setInterval(stepOnce, speedMs);
  }

  function stopRunning(){
    running = false;
    if(tickHandle){ clearInterval(tickHandle); tickHandle = null; }
  }

  // UI wiring
  document.getElementById('start').addEventListener('click', ()=>{ startRunning(); document.getElementById('debugToggle').textContent = debugOn ? 'Hide Utils' : 'Show Utils'; });
  document.getElementById('stop').addEventListener('click', ()=>{ stopRunning(); });
  document.getElementById('reset').addEventListener('click', ()=>{ resetSim(); });

  document.getElementById('add').addEventListener('click', ()=>{ addRandom(1); draw(); });
  document.getElementById('addmany').addEventListener('click', ()=>{ addRandom(5); draw(); });

  document.getElementById('clearDry').addEventListener('click', ()=>{ clearDryBin(); });
  document.getElementById('clearWet').addEventListener('click', ()=>{ clearWetBin(); });

  document.getElementById('speed').addEventListener('input', (e)=>{
    speedMs = parseInt(e.target.value,10);
    stepPx = Math.max(3, Math.floor(30 * 160 / speedMs));
    if(running){ stopRunning(); startRunning(); }
  });

  document.getElementById('iterations').addEventListener('input', (e)=>{
    iterCount = parseInt(e.target.value,10);
  });

  document.getElementById('debugToggle').addEventListener('click', ()=>{
    debugOn = !debugOn;
    document.getElementById('debugToggle').textContent = debugOn ? 'Hide Utils' : 'Show Utils';
    draw();
  });

  // ------------------------------
  // init: add some garbage and draw
  // ------------------------------
  addRandom(18);
  draw();

  // Expose some debugging helpers to console if you want to inspect
  window._sim = {
    getState: ()=>({dryLevel,wetLevel,garbage,robot,blocked,congestion}),
    computeUtility: computeUtility,
    chooseBest: chooseBest
  };

})();
</script>
</body>
</html>
'''

@solara.component
def Page():
    solara.Markdown(
        '<iframe srcdoc="' + HTML.replace('"','&quot;') + '" style="width:100%;height:100vh;border:0;border-radius:6px"></iframe>'
    )
