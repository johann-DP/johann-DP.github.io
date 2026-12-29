"""Exercise the actual weekly sidecar, controls and Plotly hover in Chromium."""
import asyncio
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile
import unittest
from urllib.request import urlopen

sys.path.insert(0, str(Path(__file__).resolve().parent))
from restart_scenarios import two_more_restarts  # noqa: E402

try:
    import websockets
except ImportError:
    websockets = None


CHROME = next((p for name in ("chromium-browser", "chromium", "google-chrome") if (p := shutil.which(name))), None)
FIGURE = Path(__file__).resolve().parents[1] / "assets/figures/demo-2/retaining-wall-sensor-processed-v2.html"


@unittest.skipUnless(CHROME and websockets, "Chromium and Python websockets required for rendered chart verification")
class RestartBrowserTest(unittest.IsolatedAsyncioTestCase):
    async def test_desktop_and_mobile(self):
        for width, height in ((1280, 850), (390, 844)):
            with self.subTest(width=width), tempfile.TemporaryDirectory() as profile:
                proc = subprocess.Popen([CHROME, "--headless", "--no-sandbox", "--disable-gpu",
                    "--disable-dev-shm-usage", "--disable-background-networking", "--no-first-run",
                    "--remote-debugging-port=0", "--user-data-dir="+profile, "about:blank"],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
                try:
                    await asyncio.wait_for(self.check_chart(width, height, Path(profile)), 50)
                finally:
                    os.killpg(proc.pid, signal.SIGTERM)
                    await asyncio.to_thread(proc.wait, timeout=10)

    async def check_chart(self, width, height, profile):
        port_file = profile / "DevToolsActivePort"
        while not port_file.exists():
            await asyncio.sleep(.1)
        port = port_file.read_text().splitlines()[0]
        with urlopen(f"http://127.0.0.1:{port}/json/list", timeout=5) as response:
            page = next(p for p in json.load(response) if p["type"]=="page")
        async with websockets.connect(page["webSocketDebuggerUrl"]) as socket:
            sequence = 0

            async def call(method, params):
                nonlocal sequence
                sequence += 1
                await socket.send(json.dumps(dict(id=sequence, method=method, params=params)))
                while True:
                    message = json.loads(await socket.recv())
                    if message.get("id") == sequence:
                        self.assertNotIn("error", message)
                        return message["result"]

            async def js(expression):
                out = await call("Runtime.evaluate", dict(expression=expression, returnByValue=True))
                self.assertNotIn("exceptionDetails", out)
                return out["result"].get("value")

            async def ready(view, origin):
                for _ in range(100):
                    if await js(f"""document.querySelector('[data-active-view="{view}"][data-active-origin="{origin}"]')?.getAttribute("aria-busy")==="false" """):
                        return
                    await asyncio.sleep(.1)
                self.fail(f"Completed chart unavailable on {width}px: {view}/{origin}")

            await call("Emulation.setDeviceMetricsOverride", dict(width=width,height=height,deviceScaleFactor=1,mobile=width<500))
            await call("Page.navigate", dict(url=FIGURE.as_uri()))
            await ready("sequence", "all")
            async def check_timestamp_label(plot_id):
                info=await js(f"""(() => {{
                  const p=document.getElementById("{plot_id}"), annotation=p.querySelector(".annotation-text");
                  const rect=annotation.getBoundingClientRect(), box=p.getBoundingClientRect(), layout=p._fullLayout;
                  const marker=p.data.find(t=>t.name==="Dernière lecture du capteur").x[0], axis=layout.xaxis;
                  return {{label:annotation.textContent, fits:rect.left>=box.left && rect.right<=box.right && rect.top>=box.top,
                    above:rect.bottom<=box.top+layout._size.t, padding:axis._length-axis.l2p(marker)}};
                }})()""")
                stamp=await js("retainingWallRestart.coverage.raw_last_local")
                day,month,year=stamp[8:10],stamp[5:7],stamp[:4]
                self.assertIn(f"{day}/{month}/{year} à {stamp[11:13]} h {stamp[14:16]}",info["label"])
                self.assertTrue(info["fits"] and info["above"],info)
                self.assertGreaterEqual(info["padding"],7,info)
            await check_timestamp_label("sequence-plot")
            result = await js("""(() => {
              const data=window.retainingWallRestart, c=data.coverage;
              const origin=(data.restarts?.at(-1)||data).boundary.new_origin;
              const plot=document.getElementById("sequence-plot"), trace=plot.data.find(t=>t.name==="Dernière lecture du capteur");
              const latest=trace.x[0], inAxis=(v,r)=>v>=r[0]&&v<=r[1];
              Plotly.Fx.hover(plot,[{curveNumber:plot.data.indexOf(trace),pointNumber:0}]);
              const daily=plot.data.find(t=>t.name==="Médiane quotidienne"), partial=plot.data.find(t=>t.name==="Jour incomplet");
              const dates=trace=>(trace.customdata||[]).filter(r=>r&&r[1]>=data.boundary.new_origin).map(r=>r[0]);
              const split=daily.customdata.every((r,i,a)=>!i||!r||!a[i-1]||r[1]===a[i-1][1]);
              return {day:c.raw_last_local.slice(0,10),lastComplete:c.last_complete_day,raw:c.raw_last_measured_mm,
                inspectable:trace.customdata[0][2],dateInHeader:document.querySelector("time").dateTime,
                latest:latest,visible:inAxis(latest,plot._fullLayout.xaxis.range)&&inAxis(trace.y[0],plot._fullLayout.yaxis.range),
                daily:dates(daily),partial:dates(partial),split,hover:plot.querySelector(".hoverlayer")?.textContent,
                native:origin,rawTime:c.raw_last_local.slice(11,19),snapshotWidth:innerWidth};
            })()""")
            self.assertEqual(result["snapshotWidth"],width)
            self.assertEqual(result["dateInHeader"][:10], result["day"])
            self.assertTrue(result["visible"],result)
            self.assertEqual(result["inspectable"],result["raw"])
            self.assertTrue(result["split"])
            self.assertIn(result["rawTime"],result["hover"])
            self.assertIn(result["lastComplete"],result["daily"])
            if result["day"] > result["lastComplete"]:
                self.assertIn(result["day"],result["partial"])
            await js("""(() => {const p=document.getElementById('sequence-plot'),[a,b]=p._fullLayout.xaxis.range;
                      Plotly.relayout(p,{'xaxis.range':[a,a+(b-a)*.5]}); return true;})()""")
            for _ in range(50):
                if not await js('!!document.querySelector("#sequence-plot .annotation-text")'):
                    break
                await asyncio.sleep(.05)
            self.assertFalse(await js('!!document.querySelector("#sequence-plot .annotation-text")'))
            await js('document.getElementById("tab-overview").click()')
            await ready("overview","all")
            self.assertTrue(await js(f'!!document.querySelector("#sequence-list [data-origin=\'{result["native"]}\']")'))
            await js('document.getElementById("tab-thermal").click()')
            await ready("thermal","all")
            await check_timestamp_label("thermal-plot")
            if result["day"] > result["lastComplete"]:
                self.assertTrue(await js('document.getElementById("thermal-plot").data.find(t=>t.name==="Mesure quotidienne partielle").customdata.some(r=>r[0]===retainingWallRestart.coverage.raw_last_local.slice(0,10))'))
            await js('document.getElementById("latest-origin").click()')
            await ready("thermal",str(result["native"]))

            checks=await js("""(() => {
              const p=document.getElementById("thermal-plot"),c=retainingWallRestart.coverage;
              const grey=p.data.find(t=>t.name==="Mesure horaire");
              const green=p.data.find(t=>t.name==="Normalisation quotidienne");
              const days=green.customdata.filter(Boolean);
              return [grey.customdata.filter(Boolean).at(-1)?.[0],c.last_closed_local,
                days.every(d=>d[0]<=c.last_complete_day&&d[2]>=20&&d[8]>=1&&d[8]<=7),
                p.data.some(t=>t.name==="Reconstitution horaire"),days.length];
            })()""")
            self.assertEqual(checks[0], checks[1])
            self.assertEqual(checks[2:4], [True,False])
            if checks[4]:
                await js('document.getElementById("show-projection").click()')
                await ready("thermal",str(result["native"]))
                error=await js("""(() => {
                    const trace=n=>document.getElementById("thermal-plot").data.find(t=>t.name===n);
                    const h=trace("Reconstitution horaire"), d=trace("Normalisation quotidienne");
                    const days=new Map();
                    h.customdata.forEach((v,i)=>{if(v){
                      const key=v[0].slice(0,10);
                      if(!days.has(key))days.set(key,[]);
                      days.get(key).push(h.y[i]);
                    }});
                    const errors=d.customdata.map((v,i)=>{
                      if(!v)return 0;
                      const xs=days.get(v[0]).sort((a,b)=>a-b);
                      if(xs.length!==v[2])return 1;
                      const n=xs.length;
                      return Math.abs(d.y[i]-(xs[Math.floor(n/2)]+xs[Math.floor((n-1)/2)])/2);
                    });
                    return Math.max(...errors);
                })()""")
                self.assertLess(error,1e-9)

            # Test a long gap followed by a second clock regression on a temporary copy.
            demo=profile / "next"
            demo.mkdir()
            shutil.copyfile(FIGURE,demo/FIGURE.name)
            script=FIGURE.with_name("retaining-wall-restart.js")
            series=two_more_restarts(json.loads(script.read_text().split(" = ",1)[1][:-2]))
            (demo/script.name).write_text("window.retainingWallRestart = "+
                json.dumps(series,sort_keys=True,separators=(",",":"))+";\n")
            await call("Page.navigate", dict(url=(demo/FIGURE.name).as_uri()))
            await ready("sequence","all")
            await check_timestamp_label("sequence-plot")
            chain=await js("""(() => {
              const p=document.getElementById("sequence-plot"), trace=n=>p.data.find(t=>t.name===n);
              const offsets=window.__processedSignalReady.testHooks.effectiveOffsets().values;
              const delta=retainingWallRestart.restarts.map(({boundary:b,anchors:a})=>
                 a.first_measured_mm+offsets[b.new_origin]-(a.previous_measured_mm+offsets[b.previous_origin]));
              const latest=trace("Dernière lecture du capteur");
              return {delta, origin:latest.customdata[0][1], native:latest.y[0]-offsets[39],
                text:document.getElementById("restart-coverage").textContent,
                partial:trace("Jour incomplet").customdata.filter(r=>r[0]==="2026-12-29").map(r=>r[1]),
                boundaries:trace("Frontières").text.slice(-2),
                complete:trace("Médiane quotidienne").customdata.filter(Boolean).at(-1).slice(0,2)};
            })()""")
            self.assertTrue(all(abs(v)<1e-8 for v in chain["delta"]),chain)
            self.assertEqual(chain["origin"],39)
            self.assertAlmostEqual(chain["native"],-3.96)
            self.assertIn("29/12/2026",chain["text"])
            self.assertEqual(chain["partial"],[38,39])
            self.assertEqual(chain["complete"],["2026-12-28",38])
            for pair, text in zip(["37 → 38","38 → 39"],chain["boundaries"],strict=True):
                self.assertIn(pair,text)
                self.assertIn("Changement de repère",text)
            await js('document.getElementById("tab-overview").click()')
            await ready("overview","all")
            await js('document.querySelector("#sequence-list [data-origin=\'38\']").click()')
            await ready("sequence","38")
            self.assertFalse(await js('document.getElementById("sequence-plot").data.some(t=>t.name==="Dernière lecture du capteur")'))
            await js('document.getElementById("tab-thermal").click()')
            await ready("thermal","all")
            await check_timestamp_label("thermal-plot")
            mixed=await js("""(() => {
              const rows=name=>document.getElementById("thermal-plot").data.find(t=>t.name===name)
                .customdata.filter(r=>r&&r[0]==="2026-12-29").map(r=>r.slice(1,3));
              return [rows("Mesure quotidienne"),rows("Normalisation quotidienne"),
                rows("Mesure quotidienne partielle"),document.getElementById("thermal-plot").data.some(t=>t.name==="Normalisation quotidienne partielle")];
            })()""")
            self.assertEqual(mixed,[[],[],[[38,21],[39,2]],False])
            await js('document.getElementById("latest-origin").click()')
            await ready("thermal","39")
            self.assertEqual(await js('document.getElementById("origin-select").value'), "39")
            self.assertEqual(await js("""document.getElementById("thermal-plot").data
                .find(t=>t.name==="Mesure horaire").customdata.filter(Boolean).map(r=>r[0])"""),
                [row[0] for row in series["rows"] if row[2]==39])

            self.assertTrue(await js('document.getElementById("mix-hourly").hidden'))
            self.assertFalse(await js('document.getElementById("thermal-unavailable").hidden'))
            if width == 1280:
                # Simulate receiving the updated HTML and a stale adjacent data file.
                stale_page=profile / FIGURE.name
                shutil.copyfile(FIGURE,stale_page)
                sidecar=FIGURE.with_name("retaining-wall-restart.js")
                stale_script=sidecar.read_text().replace('"sensor_snapshot_sha256":"','"sensor_snapshot_sha256":"incompatible-',1)
                self.assertNotEqual(stale_script,sidecar.read_text())
                (profile/sidecar.name).write_text(stale_script)
                await call("Page.navigate", dict(url=stale_page.as_uri()))
                await ready("sequence", "all")
                fallback = await js("""(() => {
                  const p=document.getElementById("sequence-plot"), txt=document.getElementById("restart-coverage");
                  return [txt.textContent, document.getElementById("latest-origin").hidden,
                    p.data.some(t=>t.name==="Dernière lecture du capteur"), document.querySelector("time").dateTime];
                })()""")
                self.assertIn("synchronisation",fallback[0])
                self.assertTrue(fallback[1])
                self.assertFalse(fallback[2])
                self.assertLess(fallback[3],result["dateInHeader"])


if __name__ == "__main__":
    unittest.main()
