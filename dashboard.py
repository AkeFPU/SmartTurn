"""Lightweight Supervisor Web UI powered directly by smartturn_simple.py."""

import argparse
import html
import json
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from compare_simple import run_policy, summarize
from smartturn_simple import JOBS, SCENARIOS, SHORTENABLE, make_planes


def _trace_run(late_news, fuel_trucks, key_fn, shorten):
    """Capture minute-by-minute snapshots from the exact smartturn_simple rules."""
    planes = make_planes()
    events = []
    frames = []
    max_end = 45

    for now in range(80):
        for t, name, new_time in late_news:
            if t == now:
                p = next(p for p in planes if p.name == name)
                p.arrives = new_time
                events.append((now, f"RADIO: {name} now arrives at 10:{new_time:02d} (min {new_time})"))

        if shorten:
            for p in planes:
                for k, short in SHORTENABLE.items():
                    if p.slack(now) < 0 and p.jobs[k]["start"] is None and p.jobs[k]["dur"] > short:
                        p.jobs[k]["dur"] = short
                        events.append((now, f"EXPEDITE: {p.name} behind -> shortening {k} to {short}m"))

        trucks_busy = sum(1 for p in planes if p.jobs["fuel"]["start"] is not None and not p.done("fuel", now))
        todo = [(p, k) for p in planes for k in p.ready(now)]
        todo.sort(key=lambda pk: key_fn(pk[0], now))

        for p, k in todo:
            if k == "fuel":
                if trucks_busy >= fuel_trucks:
                    continue
                trucks_busy += 1
                events.append((now, f"TRUCK: {p.name} gets a fuel truck (slack {p.slack(now):+d}m)"))
            p.jobs[k]["start"] = now
            p.jobs[k]["end"] = now + p.jobs[k]["dur"]
            if k == "reconcile" and p.name == "F":
                p.jobs["offload"] = {"dur": 8, "after": ["reconcile"], "start": None, "end": None}
                p.jobs["clear"]["after"].append("offload")
                events.append((now, "SECURITY: F bag without passenger -> offload (8m) added"))

        holders = [p.name for p in planes if p.jobs["fuel"]["start"] is not None and not p.done("fuel", now)]
        waiting_fuel = [p.name for p in planes if "fuel" in p.ready(now)]
        rows = []
        for p in planes:
            s = p.slack(now)
            est = p.finish_estimate(now)
            active = [k for k, j in p.jobs.items() if j["start"] is not None and not p.done(k, now)]
            wait_f = "fuel" in p.ready(now)
            shortened = [k for k in SHORTENABLE if p.jobs[k]["dur"] < JOBS[k][0]]
            if p.done("clear", now):
                end_t = p.jobs["clear"]["end"]
                status = "RED" if end_t > p.deadline else "GREEN"
                note = f"cleared at 10:{end_t:02d}" + (f" (LATE {end_t - p.deadline}m)" if end_t > p.deadline else " (ON TIME)")
            elif s < 0:
                status = "RED"
                note = (", ".join(active) or "inbound") + (" [WAIT: fuel]" if wait_f else " [behind deadline]")
            elif s <= 1 or wait_f:
                status = "YELLOW"
                note = (", ".join(active) or "inbound") + (" [WAIT: fuel]" if wait_f else " [tight buffer]")
            else:
                status = "GREEN"
                note = ", ".join(active) if active else f"arrives 10:{p.arrives:02d}"

            jobs_state = {}
            for j_name, j in p.jobs.items():
                st = "done" if p.done(j_name, now) else ("active" if j["start"] is not None else ("wait_fuel" if j_name == "fuel" and wait_f else "pending"))
                jobs_state[j_name] = {"dur": j["dur"], "start": j["start"], "end": j["end"], "after": j["after"], "state": st}

            rows.append({
                "name": p.name,
                "arrives": p.arrives,
                "deadline": p.deadline,
                "est": est,
                "slack": s,
                "status": status,
                "cleared": p.done("clear", now),
                "shortened": shortened,
                "note": note,
                "jobs": jobs_state,
            })

        frames.append({
            "now": now,
            "fuel_busy": len(holders),
            "fuel_cap": fuel_trucks,
            "holders": holders,
            "waiting_fuel": waiting_fuel,
            "planes": rows,
        })
        if all(p.done("clear", now) for p in planes):
            max_end = now
            break

    ok, total, late_min = summarize(planes)
    return {
        "on_time": ok,
        "total": total,
        "total_late": late_min,
        "max_min": max_end,
        "frames": frames,
        "events": [{"min": m, "msg": msg} for m, msg in events],
    }


def build_all_data():
    """Precompute all 4 scenarios across FCFS, EDF, and SmartTurn using smartturn_simple."""
    policy_specs = {
        "SmartTurn": ("SmartTurn (least slack + shorten)", lambda p, now: p.slack(now), True),
        "FCFS":      ("FCFS (arrival order, no shorten)",  lambda p, now: p.arrives,    False),
        "EDF":       ("EDF (earliest deadline, no shorten)", lambda p, now: p.deadline, False),
    }
    data = {"scenarios": {}, "policies": {k: v[0] for k, v in policy_specs.items()}}
    for s_name, (late_news, trucks) in SCENARIOS.items():
        data["scenarios"][s_name] = {"fuel_trucks": trucks, "runs": {}}
        for p_key, (_, key_fn, shorten) in policy_specs.items():
            data["scenarios"][s_name]["runs"][p_key] = _trace_run(late_news, trucks, key_fn, shorten)
    return data


HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>SmartTurn — Supervisor Console</title>
<style>
  :root { --bg:#0b1220; --card:#111a2e; --border:#1f2d47; --text:#e2e8f0; --muted:#94a3b8; --blue:#38bdf8; }
  * { box-sizing:border-box; }
  body { margin:0; font-family:system-ui,-apple-system,sans-serif; background:var(--bg); color:var(--text); }
  header { display:flex; flex-wrap:wrap; justify-content:space-between; align-items:center; gap:12px; padding:14px 20px; background:var(--card); border-bottom:1px solid var(--border); }
  h1 { margin:0; font-size:18px; }
  .sub { font-size:12px; color:var(--muted); }
  .clock { display:flex; align-items:center; gap:10px; background:#09101d; border:1px solid var(--border); padding:8px 12px; border-radius:10px; }
  .clock b { font-size:22px; color:var(--blue); font-variant-numeric:tabular-nums; }
  .bar { display:flex; flex-wrap:wrap; gap:10px; align-items:center; padding:10px 20px; background:#0e1628; border-bottom:1px solid var(--border); font-size:13px; }
  select, button { background:#17233b; color:var(--text); border:1px solid #304469; border-radius:6px; padding:6px 10px; font-size:13px; cursor:pointer; }
  button.primary { background:#0284c7; border-color:#38bdf8; color:#fff; font-weight:600; }
  .scrub { flex:1; min-width:180px; display:flex; align-items:center; gap:8px; }
  .scrub input { width:100%; accent-color:var(--blue); }
  .kpis { display:grid; grid-template-columns:repeat(auto-fit,minmax(170px,1fr)); gap:12px; padding:14px 20px 0; }
  .kpi { background:var(--card); border:1px solid var(--border); border-radius:10px; padding:10px 14px; }
  .kpi small { color:var(--muted); text-transform:uppercase; font-size:11px; }
  .kpi div { font-size:20px; font-weight:700; margin-top:2px; }
  .grid { display:grid; grid-template-columns:1.25fr 1fr; gap:16px; padding:14px 20px 24px; }
  @media (max-width:980px) { .grid { grid-template-columns:1fr; } }
  .panel { background:var(--card); border:1px solid var(--border); border-radius:10px; padding:14px; margin-bottom:14px; }
  .panel h2 { margin:0 0 10px; font-size:13px; text-transform:uppercase; letter-spacing:0.5px; color:var(--blue); }
  table { width:100%; border-collapse:collapse; font-size:13px; }
  th { text-align:left; font-size:11px; color:var(--muted); border-bottom:1px solid var(--border); padding:6px; }
  td { padding:7px 6px; border-bottom:1px solid #16223a; }
  tr.row { cursor:pointer; }
  tr.row:hover { background:#16223a; }
  tr.sel { background:#172554; }
  .badge { padding:2px 8px; border-radius:999px; font-size:11px; font-weight:700; }
  .RED { background:rgba(239,68,68,.2); color:#fca5a5; border:1px solid rgba(239,68,68,.5); }
  .YELLOW { background:rgba(245,158,11,.2); color:#fcd34d; border:1px solid rgba(245,158,11,.5); }
  .GREEN { background:rgba(16,185,129,.18); color:#6ee7b7; border:1px solid rgba(16,185,129,.45); }
  .trucks { display:grid; grid-template-columns:repeat(3,1fr); gap:8px; margin-bottom:8px; }
  .slot { background:#0b1324; border:1px solid var(--border); border-radius:8px; padding:8px; font-size:12px; }
  .slot.busy { border-color:#f43f5e; background:rgba(244,63,94,.12); }
  .slot.off { opacity:.45; border-style:dashed; }
  .log { max-height:170px; overflow-y:auto; font-family:ui-monospace,monospace; font-size:12px; background:#09101d; border:1px solid var(--border); border-radius:8px; padding:8px; }
  .log div { padding:2px 0; border-bottom:1px dashed #16223a; }
</style>
</head>
<body>
<header>
  <div>
    <h1>SmartTurn — Supervisor Operations Board</h1>
    <div class="sub">Powered directly by <code>smartturn_simple.py</code> (Minute 0 = 10:00)</div>
  </div>
  <div class="clock">
    <b id="clk">10:00</b><span id="minLbl" class="sub">min 0</span>
    <button id="playBtn" class="primary">Play</button>
    <button onclick="step(-1)">-1m</button>
    <button onclick="step(1)">+1m</button>
    <button onclick="setNow(0)">Reset</button>
  </div>
</header>
<div class="bar">
  <label>Scenario: <select id="scenSel"></select></label>
  <label>Policy: <select id="polSel"></select></label>
  <div class="scrub"><span>Timeline:</span><input id="rng" type="range" min="0" max="40" value="0"></div>
</div>
<div class="kpis">
  <div class="kpi"><small>On Time</small><div id="kOn">--</div></div>
  <div class="kpi"><small>Total Delay</small><div id="kLate">--</div></div>
  <div class="kpi"><small>FCFS Baseline</small><div id="kFcfs">--</div></div>
  <div class="kpi"><small>Fuel Trucks Busy</small><div id="kFuel">--</div></div>
</div>
<div class="grid">
  <div>
    <div class="panel">
      <h2>Supervisor Trouble Board (Worst-First &mdash; Click Plane for DAG)</h2>
      <table>
        <thead><tr><th>Plane</th><th>Slack</th><th>EstEnd</th><th>Due</th><th>Status</th><th>Active / Reason</th></tr></thead>
        <tbody id="tbody"></tbody>
      </table>
    </div>
    <div class="panel">
      <h2>Radio &amp; Dispatch Log</h2>
      <div id="log" class="log"></div>
    </div>
  </div>
  <div>
    <div class="panel">
      <h2 id="dagTitle">Turnaround DAG</h2>
      <div id="dag"></div>
      <div class="sub" style="margin-top:6px;">Shortenable when behind: <b>clean (8&rarr;4m)</b>, <b>load (6&rarr;4m)</b>. All other jobs never skipped.</div>
    </div>
    <div class="panel">
      <h2>Fuel Truck Bay</h2>
      <div id="trucks" class="trucks"></div>
      <div id="waitQ" class="sub">Waiting for fuel: none</div>
    </div>
  </div>
</div>
<script>
const DATA = __DATA_JSON__;
let scen = "late6", pol = "SmartTurn", now = 0, selPlane = "C", timer = null;
const scenSel = document.getElementById("scenSel"), polSel = document.getElementById("polSel"), rng = document.getElementById("rng");

Object.keys(DATA.scenarios).forEach(s => { const o = document.createElement("option"); o.value = s; o.textContent = s; scenSel.appendChild(o); });
Object.entries(DATA.policies).forEach(([k, v]) => { const o = document.createElement("option"); o.value = k; o.textContent = v; polSel.appendChild(o); });
scenSel.value = scen; polSel.value = pol;
scenSel.onchange = () => { scen = scenSel.value; stop(); setNow(0); };
polSel.onchange = () => { pol = polSel.value; render(); };
rng.oninput = () => { stop(); setNow(+rng.value); };
document.getElementById("playBtn").onclick = () => timer ? stop() : play();

function fmt(m) { return `${10 + Math.floor(m / 60)}:${String(m % 60).padStart(2, "0")}`; }
function setNow(m) {
  const run = DATA.scenarios[scen].runs[pol];
  now = Math.max(0, Math.min(m, run.frames.length - 1));
  rng.max = run.frames.length - 1; rng.value = now;
  render();
}
function step(d) { stop(); setNow(now + d); }
function play() {
  const run = DATA.scenarios[scen].runs[pol];
  if (now >= run.frames.length - 1) now = 0;
  document.getElementById("playBtn").textContent = "Pause";
  timer = setInterval(() => {
    if (now >= DATA.scenarios[scen].runs[pol].frames.length - 1) return stop();
    setNow(now + 1);
  }, 450);
}
function stop() { clearInterval(timer); timer = null; document.getElementById("playBtn").textContent = "Play"; }

function render() {
  const run = DATA.scenarios[scen].runs[pol];
  const fcfs = DATA.scenarios[scen].runs["FCFS"];
  const f = run.frames[now];
  document.getElementById("clk").textContent = fmt(now);
  document.getElementById("minLbl").textContent = `min ${now}`;
  document.getElementById("kOn").textContent = `${run.on_time}/${run.total}`;
  document.getElementById("kLate").textContent = `${run.total_late} min`;
  document.getElementById("kFcfs").textContent = `${fcfs.on_time}/${fcfs.total} (${fcfs.total_late}m late)`;
  document.getElementById("kFuel").textContent = `${f.fuel_busy}/${f.fuel_cap}`;

  const rank = { RED: 0, YELLOW: 1, GREEN: 2 };
  const sorted = [...f.planes].sort((a, b) => (a.cleared - b.cleared) || (a.slack - b.slack) || a.name.localeCompare(b.name));
  const tb = document.getElementById("tbody");
  tb.innerHTML = "";
  sorted.forEach(p => {
    const tr = document.createElement("tr");
    tr.className = "row" + (p.name === selPlane ? " sel" : "");
    tr.onclick = () => { selPlane = p.name; render(); };
    const sh = p.shortened.length ? ` <span style="color:#7dd3fc;font-size:11px;">[short: ${p.shortened.join(",")}]</span>` : "";
    tr.innerHTML = `<td><b>${p.name}</b>${sh}</td><td>${p.slack >= 0 ? "+" : ""}${p.slack}m</td><td>${fmt(p.est)}</td><td>${fmt(p.deadline)}</td><td><span class="badge ${p.status}">${p.status}</span></td><td>${p.note}</td>`;
    tb.appendChild(tr);
  });

  const trBox = document.getElementById("trucks"); trBox.innerHTML = "";
  for (let i = 0; i < 3; i++) {
    const d = document.createElement("div");
    if (i >= f.fuel_cap) { d.className = "slot off"; d.innerHTML = `<b>Truck #${i+1}</b><br>OFFLINE`; }
    else if (i < f.holders.length) {
      const pn = f.holders[i], pr = f.planes.find(x => x.name === pn);
      d.className = "slot busy"; d.innerHTML = `<b>Truck #${i+1}</b> &middot; BUSY<br>Fueling <b>${pn}</b> (until ${fmt(pr.jobs.fuel.end)})`;
    } else { d.className = "slot"; d.innerHTML = `<b>Truck #${i+1}</b> &middot; IDLE<br>Ready`; }
    trBox.appendChild(d);
  }
  document.getElementById("waitQ").textContent = `Waiting for fuel: ${f.waiting_fuel.length ? f.waiting_fuel.join(", ") : "none"}`;

  const evs = run.events.filter(e => e.min <= now).reverse();
  document.getElementById("log").innerHTML = evs.length ? evs.map(e => `<div><span style="color:#38bdf8">[${fmt(e.min)}]</span> ${e.msg}</div>`).join("") : "<span class='sub'>No events yet.</span>";

  const pl = f.planes.find(x => x.name === selPlane) || f.planes[0];
  document.getElementById("dagTitle").textContent = `Turnaround DAG — Plane ${pl.name} (slack ${pl.slack >= 0 ? "+" : ""}${pl.slack}m)`;
  const pos = { deplane:[15,15], clean:[135,15], unload:[15,70], load:[135,70], catering:[75,125], fuel:[195,180], board:[255,70], reconcile:[370,70], offload:[370,135], clear:[485,70] };
  const cols = { done:["#064e3b","#10b981"], active:["#0c4a6e","#38bdf8"], wait_fuel:["#7f1d1d","#ef4444"], pending:["#1e293b","#475569"] };
  let svg = `<svg viewBox="0 0 590 225" width="100%" style="background:#09101d;border-radius:8px;border:1px solid #1f2d47;">`;
  Object.entries(pl.jobs).forEach(([k, j]) => j.after.forEach(a => {
    if (pos[a] && pos[k]) svg += `<line x1="${pos[a][0]+90}" y1="${pos[a][1]+17}" x2="${pos[k][0]}" y2="${pos[k][1]+17}" stroke="#475569" stroke-width="1.5"/>`;
  }));
  Object.entries(pl.jobs).forEach(([k, j]) => {
    if (!pos[k]) return;
    const [x, y] = pos[k], [fill, stroke] = cols[j.state] || cols.pending;
    svg += `<rect x="${x}" y="${y}" width="90" height="34" rx="5" fill="${fill}" stroke="${stroke}" stroke-width="1.5"/>` +
           `<text x="${x+45}" y="${y+15}" fill="#f8fafc" font-size="11" font-weight="700" text-anchor="middle">${k}</text>` +
           `<text x="${x+45}" y="${y+27}" fill="#cbd5e1" font-size="9.5" text-anchor="middle">${j.state} (${j.dur}m)</text>`;
  });
  document.getElementById("dag").innerHTML = svg + "</svg>";
}
setNow(0);
</script>
</body>
</html>
"""


def render_html():
    return HTML_TEMPLATE.replace("__DATA_JSON__", json.dumps(build_all_data()))


def main():
    parser = argparse.ArgumentParser(description="SmartTurn Supervisor Web UI")
    parser.add_argument("--port", type=int, default=8080, help="HTTP port (default: 8080)")
    parser.add_argument("--html", metavar="FILE", help="Write standalone HTML file instead of serving")
    args = parser.parse_args()

    page_bytes = render_html().encode("utf-8")
    if args.html:
        with open(args.html, "wb") as f:
            f.write(page_bytes)
        print(f"Wrote standalone UI to {args.html}")
        return

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):
            return

        def do_GET(self):
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(page_bytes)))
            self.end_headers()
            self.wfile.write(page_bytes)

    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    print(f"SmartTurn UI running at http://127.0.0.1:{args.port}/ (Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
