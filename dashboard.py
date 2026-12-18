"""Tiny Supervisor Web UI powered by smartturn_simple.py (stdlib only)."""

import argparse
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from smartturn_simple import JOBS, SCENARIOS, SHORTENABLE, make_planes


def trace(late_news, fuel_trucks):
    """Run one scenario and record each minute's board, trucks, DAG, and log."""
    planes, events, frames = make_planes(), [], []

    for now in range(80):
        for t, name, new_t in late_news:
            if t == now:
                next(p for p in planes if p.name == name).arrives = new_t
                events.append([now, f"RADIO: {name} arrives at 10:{new_t:02d}"])

        for p in planes:
            for k, short in SHORTENABLE.items():
                if p.slack(now) < 0 and p.jobs[k]["start"] is None and p.jobs[k]["dur"] > short:
                    p.jobs[k]["dur"] = short
                    events.append([now, f"EXPEDITE: {p.name} shortens {k} -> {short}m"])

        busy = sum(1 for p in planes if p.jobs["fuel"]["start"] is not None and not p.done("fuel", now))
        todo = sorted(((p, k) for p in planes for k in p.ready(now)), key=lambda pk: pk[0].slack(now))
        for p, k in todo:
            if k == "fuel":
                if busy >= fuel_trucks:
                    continue
                busy += 1
                events.append([now, f"TRUCK: {p.name} gets fuel (slack {p.slack(now):+d}m)"])
            p.jobs[k]["start"], p.jobs[k]["end"] = now, now + p.jobs[k]["dur"]
            if k == "reconcile" and p.name == "F":
                p.jobs["offload"] = {"dur": 8, "after": ["reconcile"], "start": None, "end": None}
                p.jobs["clear"]["after"].append("offload")
                events.append([now, "SECURITY: F no-show bag -> offload (8m) added"])

        holders = [p.name for p in planes if p.jobs["fuel"]["start"] is not None and not p.done("fuel", now)]
        waiting = [p.name for p in planes if "fuel" in p.ready(now)]
        rows = []
        for p in planes:
            s, wait_f = p.slack(now), "fuel" in p.ready(now)
            active = [k for k, j in p.jobs.items() if j["start"] is not None and not p.done(k, now)]
            end_t = p.jobs["clear"]["end"]
            if p.done("clear", now):
                st = "RED" if end_t > p.deadline else "GREEN"
                note = f"cleared 10:{end_t:02d} ({'LATE ' + str(end_t - p.deadline) + 'm' if end_t > p.deadline else 'ON TIME'})"
            elif s < 0 or s <= 1 or wait_f:
                st = "RED" if s < 0 else "YELLOW"
                note = (", ".join(active) or "inbound") + (" [WAIT: fuel]" if wait_f else (" [behind]" if s < 0 else " [tight]"))
            else:
                st, note = "GREEN", ", ".join(active) or f"arrives 10:{p.arrives:02d}"

            jobs = {
                k: {
                    "dur": j["dur"],
                    "end": j["end"],
                    "after": j["after"],
                    "state": "done" if p.done(k, now) else ("active" if j["start"] is not None else ("wait_fuel" if k == "fuel" and wait_f else "pending")),
                }
                for k, j in p.jobs.items()
            }
            rows.append({
                "name": p.name, "slack": s, "est": p.finish_estimate(now), "due": p.deadline,
                "status": st, "cleared": p.done("clear", now), "note": note, "jobs": jobs,
                "short": [k for k in SHORTENABLE if p.jobs[k]["dur"] < JOBS[k][0]],
            })

        frames.append({"now": now, "cap": fuel_trucks, "holders": holders, "waiting": waiting, "planes": rows})
        if all(p.done("clear", now) for p in planes):
            break

    return {
        "on_time": sum(1 for p in planes if p.jobs["clear"]["end"] is not None and p.jobs["clear"]["end"] <= p.deadline),
        "total": len(planes),
        "late": sum(max(0, p.jobs["clear"]["end"] - p.deadline) for p in planes if p.jobs["clear"]["end"] is not None),
        "short": sum(1 for p in planes for k in SHORTENABLE if p.jobs[k]["dur"] < JOBS[k][0]),
        "frames": frames,
        "events": events,
    }


HTML = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>SmartTurn UI</title>
<style>
  body { margin:0; font:13px/1.4 system-ui,sans-serif; background:#0b1220; color:#e2e8f0; }
  header,.bar { display:flex; flex-wrap:wrap; gap:10px; align-items:center; justify-content:space-between; padding:12px 18px; background:#111a2e; border-bottom:1px solid #1f2d47; }
  .bar { background:#0e1628; justify-content:flex-start; }
  b.clk { font-size:20px; color:#38bdf8; }
  select,button { background:#17233b; color:#e2e8f0; border:1px solid #304469; border-radius:6px; padding:5px 9px; cursor:pointer; }
  button.pri { background:#0284c7; border-color:#38bdf8; color:#fff; }
  .grid { display:grid; grid-template-columns:1.2fr 1fr; gap:14px; padding:14px 18px; }
  @media (max-width:920px) { .grid { grid-template-columns:1fr; } }
  .card { background:#111a2e; border:1px solid #1f2d47; border-radius:10px; padding:12px; margin-bottom:12px; }
  .card h3 { margin:0 0 8px; font-size:12px; text-transform:uppercase; color:#38bdf8; }
  .kpis { display:grid; grid-template-columns:repeat(4,1fr); gap:10px; padding:12px 18px 0; }
  .kpis div { background:#111a2e; border:1px solid #1f2d47; border-radius:8px; padding:8px 12px; font-size:18px; font-weight:700; }
  .kpis small { display:block; font-size:11px; color:#94a3b8; font-weight:400; }
  table { width:100%; border-collapse:collapse; } th,td { text-align:left; padding:6px; border-bottom:1px solid #16223a; }
  th { font-size:11px; color:#94a3b8; } tr.row { cursor:pointer; } tr.sel { background:#172554; }
  .tag { padding:2px 7px; border-radius:99px; font-size:11px; font-weight:700; }
  .RED { background:#7f1d1d; color:#fca5a5; } .YELLOW { background:#78350f; color:#fcd34d; } .GREEN { background:#064e3b; color:#6ee7b7; }
  .trucks { display:grid; grid-template-columns:repeat(3,1fr); gap:8px; }
  .slot { background:#09101d; border:1px solid #1f2d47; border-radius:8px; padding:8px; font-size:12px; }
  .busy { border-color:#f43f5e; background:#2a121b; } .off { opacity:.45; border-style:dashed; }
  .log { max-height:150px; overflow:auto; font:12px ui-monospace,monospace; background:#09101d; padding:8px; border-radius:6px; }
</style></head><body>
<header>
  <div><b>SmartTurn — Supervisor Board</b> <span style="color:#94a3b8">(Least-Slack First &middot; Minute 0 = 10:00)</span></div>
  <div><b id="clk" class="clk">10:00</b> <span id="min" style="color:#94a3b8">min 0</span>
    <button id="play" class="pri">Play</button> <button onclick="go(now-1)">-1m</button> <button onclick="go(now+1)">+1m</button> <button onclick="go(0)">Reset</button>
  </div>
</header>
<div class="bar">
  Scenario: <select id="scen"></select>
  Timeline: <input id="rng" type="range" min="0" max="40" value="0" style="flex:1;accent-color:#38bdf8">
</div>
<div class="kpis">
  <div><small>On Time</small><span id="kOn">--</span></div>
  <div><small>Total Delay</small><span id="kLate">--</span></div>
  <div><small>Expedited</small><span id="kShort">--</span></div>
  <div><small>Fuel Busy</small><span id="kFuel">--</span></div>
</div>
<div class="grid">
  <div>
    <div class="card"><h3>Supervisor Trouble Board (Worst-First &middot; Click Plane)</h3>
      <table><thead><tr><th>Plane</th><th>Slack</th><th>EstEnd</th><th>Due</th><th>Status</th><th>Active / Reason</th></tr></thead><tbody id="tb"></tbody></table>
    </div>
    <div class="card"><h3>Radio &amp; Dispatch Log</h3><div id="log" class="log"></div></div>
  </div>
  <div>
    <div class="card"><h3 id="dagTitle">Turnaround DAG</h3><div id="dag"></div>
      <div style="color:#94a3b8;font-size:11px;margin-top:6px">Shortenable: clean (8&rarr;4m), load (6&rarr;4m), unload (6&rarr;4m). Others never skipped.</div>
    </div>
    <div class="card"><h3>Fuel Truck Bay</h3><div id="trucks" class="trucks"></div><div id="wait" style="color:#94a3b8;margin-top:6px"></div></div>
  </div>
</div>
<script>
const DATA = __DATA__, $ = id => document.getElementById(id);
let scen = "late6", now = 0, sel = "C", timer = null;
Object.keys(DATA).forEach(s => $("scen").add(new Option(s, s)));
$("scen").value = scen;
$("scen").onchange = () => { scen = $("scen").value; stop(); go(0); };
$("rng").oninput = () => { stop(); go(+$("rng").value); };
$("play").onclick = () => timer ? stop() : (go(now >= DATA[scen].frames.length - 1 ? 0 : now), timer = setInterval(() => now < DATA[scen].frames.length - 1 ? go(now + 1) : stop(), 450), $("play").textContent = "Pause");
const fmt = m => `${10 + Math.floor(m / 60)}:${String(m % 60).padStart(2, "0")}`;
function stop() { clearInterval(timer); timer = null; $("play").textContent = "Play"; }
function go(m) {
  const run = DATA[scen], f = run.frames[now = Math.max(0, Math.min(m, run.frames.length - 1))];
  $("rng").max = run.frames.length - 1; $("rng").value = now;
  $("clk").textContent = fmt(now); $("min").textContent = `min ${now}`;
  $("kOn").textContent = `${run.on_time}/${run.total}`; $("kLate").textContent = `${run.late} min`;
  $("kShort").textContent = `${run.short} jobs`; $("kFuel").textContent = `${f.holders.length}/${f.cap}`;

  const sorted = [...f.planes].sort((a, b) => (a.cleared - b.cleared) || (a.slack - b.slack) || a.name.localeCompare(b.name));
  $("tb").innerHTML = sorted.map(p => `<tr class="row ${p.name === sel ? "sel" : ""}" onclick="sel='${p.name}';go(now)">
    <td><b>${p.name}</b>${p.short.length ? ` <small style="color:#7dd3fc">[short: ${p.short.join(",")}]</small>` : ""}</td>
    <td>${p.slack >= 0 ? "+" : ""}${p.slack}m</td><td>${fmt(p.est)}</td><td>${fmt(p.due)}</td>
    <td><span class="tag ${p.status}">${p.status}</span></td><td>${p.note}</td></tr>`).join("");

  $("trucks").innerHTML = [0, 1, 2].map(i => i >= f.cap ? `<div class="slot off"><b>Truck #${i+1}</b><br>OFFLINE</div>`
    : i < f.holders.length ? `<div class="slot busy"><b>Truck #${i+1}</b> BUSY<br>Fueling <b>${f.holders[i]}</b> (until ${fmt(f.planes.find(x => x.name === f.holders[i]).jobs.fuel.end)})</div>`
    : `<div class="slot"><b>Truck #${i+1}</b> IDLE<br>Ready</div>`).join("");
  $("wait").textContent = "Waiting for fuel: " + (f.waiting.length ? f.waiting.join(", ") : "none");

  const evs = run.events.filter(e => e[0] <= now).reverse();
  $("log").innerHTML = evs.map(e => `<div><span style="color:#38bdf8">[${fmt(e[0])}]</span> ${e[1]}</div>`).join("") || "No events yet.";

  const pl = f.planes.find(x => x.name === sel) || f.planes[0];
  $("dagTitle").textContent = `Turnaround DAG — Plane ${pl.name} (slack ${pl.slack >= 0 ? "+" : ""}${pl.slack}m)`;
  const pos = { deplane:[15,15], clean:[135,15], unload:[15,70], load:[135,70], catering:[75,125], fuel:[195,180], board:[255,70], reconcile:[370,70], offload:[370,135], clear:[485,70] };
  const col = { done:["#064e3b","#10b981"], active:["#0c4a6e","#38bdf8"], wait_fuel:["#7f1d1d","#ef4444"], pending:["#1e293b","#475569"] };
  const lines = Object.entries(pl.jobs).flatMap(([k, j]) => j.after.filter(a => pos[a] && pos[k]).map(a => `<line x1="${pos[a][0]+90}" y1="${pos[a][1]+17}" x2="${pos[k][0]}" y2="${pos[k][1]+17}" stroke="#475569" stroke-width="1.5"/>`)).join("");
  const boxes = Object.entries(pl.jobs).filter(([k]) => pos[k]).map(([k, j]) => {
    const [x, y] = pos[k], [fill, stroke] = col[j.state];
    return `<rect x="${x}" y="${y}" width="90" height="34" rx="5" fill="${fill}" stroke="${stroke}" stroke-width="1.5"/><text x="${x+45}" y="${y+15}" fill="#f8fafc" font-size="11" font-weight="700" text-anchor="middle">${k}</text><text x="${x+45}" y="${y+27}" fill="#cbd5e1" font-size="9.5" text-anchor="middle">${j.state} (${j.dur}m)</text>`;
  }).join("");
  $("dag").innerHTML = `<svg viewBox="0 0 590 225" width="100%" style="background:#09101d;border-radius:8px">${lines}${boxes}</svg>`;
}
go(0);
</script></body></html>"""


def main():
    p = argparse.ArgumentParser(description="SmartTurn Supervisor Web UI")
    p.add_argument("--port", type=int, default=8080)
    p.add_argument("--html", metavar="FILE", help="Write standalone HTML file instead of serving")
    args = p.parse_args()
    data = {name: trace(news, trucks) for name, (news, trucks) in SCENARIOS.items()}
    page = HTML.replace("__DATA__", json.dumps(data)).encode("utf-8")

    if args.html:
        with open(args.html, "wb") as f:
            f.write(page)
        return print(f"Wrote {args.html}")

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a): pass
        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(page)))
            self.end_headers()
            self.wfile.write(page)

    srv = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    print(f"SmartTurn UI: http://127.0.0.1:{args.port}/ (Ctrl+C to stop)")
    try: srv.serve_forever()
    except KeyboardInterrupt: pass
    finally: srv.server_close()


if __name__ == "__main__":
    main()
