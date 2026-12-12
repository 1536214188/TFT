"""Windows browser smoke with an isolated Chrome profile; never dumps live names."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import urllib.request

import websocket


def smoke(base, screenshot=None, room_change=None, fixture_search=False, opgg=False, mini_change=None, history_catalog=False):
    chrome = Path(os.environ['ProgramFiles'])/'Google/Chrome/Application/chrome.exe'
    if not chrome.is_file():
        chrome = Path(os.environ['ProgramFiles(x86)'])/'Microsoft/Edge/Application/msedge.exe'
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with tempfile.TemporaryDirectory(prefix='tftdesk-browser-') as directory:
        root = Path(directory)
        p = subprocess.Popen([str(chrome), '--headless=new', '--disable-gpu', '--no-first-run', '--no-default-browser-check',
                              f'--user-data-dir={root}', '--remote-debugging-port=0', '--no-proxy-server', 'about:blank'],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        ws = None
        try:
            portfile = root/'DevToolsActivePort'
            for _ in range(100):
                if portfile.is_file() and portfile.stat().st_size:
                    break
                time.sleep(.1)
            port = int(portfile.read_text().splitlines()[0])
            with opener.open(f'http://127.0.0.1:{port}/json/list', timeout=5) as r:
                target = next(x for x in json.load(r) if x['type'] == 'page')
            ws = websocket.create_connection(target['webSocketDebuggerUrl'], timeout=10, suppress_origin=True)
            counter = 0
            failures = []
            def cdp(method, **params):
                nonlocal counter
                counter += 1
                ws.send(json.dumps({'id':counter, 'method':method, 'params':params}))
                while True:
                    res = json.loads(ws.recv())
                    if res.get('method') == 'Runtime.exceptionThrown':
                        failures.append(1)
                    if res.get('id') == counter:
                        assert not res.get('error'), method
                        return res.get('result', {})
            def evaluate(expression):
                res = cdp('Runtime.evaluate', expression=expression, returnByValue=True)
                assert not res.get('exceptionDetails'), expression
                return res['result'].get('value')
            def wait(expression, attempts=160):
                for _ in range(attempts):
                    if evaluate(expression):
                        return
                    time.sleep(.15)
                raise AssertionError(f'Browser did not reach {expression}')
            cdp('Runtime.enable')
            cdp('Emulation.setFocusEmulationEnabled', enabled=True)
            cdp('Emulation.setDeviceMetricsOverride', width=1280, height=850, deviceScaleFactor=1, mobile=False)
            cdp('Page.navigate', url=base)
            wait('document.querySelectorAll(".match").length > 0')
            if mini_change:
                assert evaluate('document.querySelector("#mini-open").getAttribute("href")') == '/mini'
            count = evaluate('document.querySelectorAll(".match").length')
            assert evaluate('document.querySelector("#status").dataset.connected') == 'true'
            assert evaluate('document.querySelectorAll(".member").length') >= 1
            assert evaluate('document.querySelectorAll(".metric").length') == 4
            def verify_history(surface, suffix):
                scope = f'document.querySelector({json.dumps(surface)})'
                unit = f'{scope}.querySelector(".tft-unit-card")'
                portrait = f'{unit}.querySelector(".portrait")'
                trait = f'{scope}.querySelector(".tft-traits .tft-fact-chip")'
                tip = 'document.getElementById("tft-history-tooltip")'
                wait(f'[{portrait},{trait}].every(n => n?.querySelector("img")?.naturalWidth > 0) && [...{unit}.querySelectorAll(".tft-item-icon")].filter(i=>i.naturalWidth).length===3')
                assert evaluate(f'(() => {{ const u={unit}; const p={portrait}; const r=p.getBoundingClientRect(); const s=u.querySelector(".tft-unit-stars"); const next=u.nextElementSibling; return u.dataset.stars=== "2" && next.dataset.stars === "1" && !next.querySelector(".tft-equipment") && getComputedStyle(p).borderTopColor !== getComputedStyle(next.querySelector(".portrait")).borderTopColor && s.getBoundingClientRect().bottom <= r.top && [...u.querySelectorAll(".tft-item")].every(i=>{{ const a=i.getBoundingClientRect(); return a.left>=r.left && a.right<=r.right && a.bottom<=r.bottom; }}); }})()')
                evaluate(f'{portrait}.dispatchEvent(new PointerEvent("pointerenter"))')
                assert evaluate(f'{tip}.textContent.includes("穿刺之箭")')
                evaluate(f'{portrait}.dispatchEvent(new PointerEvent("pointerleave")); {trait}.focus({{preventScroll:true}})')
                assert evaluate(f'{tip}.textContent.includes("护甲和魔法抗性") && {tip}.querySelectorAll(".tft-tooltip-champion").length > 0')
                if screenshot:
                    import base64
                    output = Path(screenshot)
                    output.with_name(output.stem+suffix+'.png').write_bytes(base64.b64decode(cdp('Page.captureScreenshot',format='png')['data']))
                evaluate(f'{trait}.dispatchEvent(new KeyboardEvent("keydown",{{key:"Escape"}})); {trait}.blur()')
                assert evaluate(f'!{tip}')
            if history_catalog:
                verify_history('.match > summary', '-s18')
                print('S18 history: in-frame items, no empty slots, star borders, skill and trait tooltips verified', flush=True)
            evaluate('document.querySelector(".match > summary").click()')
            wait('document.querySelectorAll(".match[open] .fighter").length > 0')
            players = evaluate('document.querySelectorAll(".match[open] .fighter").length')
            units = evaluate('document.querySelectorAll(".fighter.queried .unit-card").length')
            assert units > 0
            layout = '(()=>{const w=document.querySelector(".workspace");return w.scrollWidth<=w.clientWidth+1})()'
            assert evaluate(layout)
            cdp('Emulation.setDeviceMetricsOverride', width=390, height=844, deviceScaleFactor=1, mobile=False)
            assert evaluate(layout)
            cdp('Emulation.setDeviceMetricsOverride', width=1280, height=850, deviceScaleFactor=1, mobile=False)
            wait('!document.querySelector("#theme").disabled')
            menu = 'document.querySelector("#theme-menu")'
            def choose(id, resolved=None):
                evaluate(f'document.querySelector("#theme").click(); {menu}.querySelector("[data-preset={id}]").click()')
                wait(f'document.documentElement.dataset.themeId === {json.dumps(resolved or id)}')
                # Read-back after the PUT, not just the optimistic DOM update.
                wait('!document.querySelector("#theme").hasAttribute("aria-busy")')
                request = urllib.request.Request(base+'api/appearance',headers={'X-TFT-Desk':'1'})
                with opener.open(request,timeout=5) as reply:
                    assert json.load(reply) == {'theme':id}
            evaluate('document.querySelector("#theme").click()')
            assert evaluate(f'!{menu}.hidden && {menu}.querySelectorAll("[role=menuitemradio]").length === 9 && {menu}.querySelectorAll("[aria-checked=true]").length===1')
            evaluate(f'{menu}.dispatchEvent(new KeyboardEvent("keydown",{{key:"Escape",bubbles:true}}))')
            cdp('Emulation.setEmulatedMedia', features=[{'name':'prefers-color-scheme','value':'light'}])
            choose('default', 'light')
            cdp('Emulation.setEmulatedMedia', features=[{'name':'prefers-color-scheme','value':'dark'}])
            wait('document.documentElement.dataset.themeId === "dark"')
            for theme in ('sakura','butter','mint','dark','graphite','cyber','aurora'):
                choose(theme)
            assert evaluate('getComputedStyle(document.body).backgroundColor') == 'rgb(30, 27, 48)'
            cdp('Page.reload')
            wait('document.documentElement.dataset.themeId === "aurora" && !document.querySelector("#theme").disabled && !!document.querySelector(".match")')
            evaluate('document.querySelector("#theme").click()')
            assert evaluate(f'{menu}.querySelector("[aria-checked=true]").dataset.preset === "aurora"')
            cdp('Emulation.setDeviceMetricsOverride', width=390, height=844, deviceScaleFactor=1, mobile=False)
            assert evaluate(f'(()=>{{const r={menu}.getBoundingClientRect();return r.left>=0 && r.right<=innerWidth}})()')
            if screenshot:
                import base64
                target=Path(screenshot)
                target.with_name(target.stem+'-theme.png').write_bytes(base64.b64decode(cdp('Page.captureScreenshot',format='png')['data']))
            cdp('Emulation.setDeviceMetricsOverride', width=1280, height=850, deviceScaleFactor=1, mobile=False)
            evaluate(f'{menu}.dispatchEvent(new KeyboardEvent("keydown",{{key:"Escape",bubbles:true}}))')
            choose('light')
            evaluate('document.querySelector(".match > summary").click()')
            wait('document.querySelectorAll(".match[open] .fighter").length === 8')
            if fixture_search:
                assert evaluate('document.querySelector(".match[open]").textContent.includes("神赐锻炉") && Array.from(document.querySelectorAll(".match[open] .tft-item")).some(x => x.getAttribute("aria-label")==="无尽之刃")')
                evaluate('document.querySelector("#player-search-open").click()')
                wait('document.querySelector("#player-search").open')
                def search(query):
                    evaluate('(()=>{const i=document.querySelector("#player-query");i.value='+json.dumps(query)+';i.dispatchEvent(new Event("input"));document.querySelector("#player-search-form").requestSubmit()})()')
                search('未找到')
                wait('document.querySelector("#player-search-message").textContent.includes("本机可查范围")')
                search('示例检索#DEMO')
                wait('!document.querySelector("#player-search-result").hidden && document.querySelector("#player-search-result button") !== null')
                if screenshot:
                    target=Path(screenshot)
                    target.with_name(target.stem+'-search.png').write_bytes(base64.b64decode(cdp('Page.captureScreenshot',format='png')['data']))
                evaluate('document.querySelector("#player-search-result button").click()')
                wait('!document.querySelector("#player-search").open && document.querySelector("#history-title").textContent.includes("示例检索")')
                evaluate('document.querySelector(".member").click()')
                evaluate('document.querySelector(".match > summary").click()')
                wait('document.querySelectorAll(".match[open] .fighter").length === 8')
            thumbs = evaluate('document.querySelectorAll(".match > summary .portrait svg image").length')
            if thumbs:
                wait('performance.getEntriesByName(location.origin+"/portraits.webp").length > 0')
            if screenshot:
                import base64
                # Remove live player names before capture; keep the real counts and rendering structure.
                evaluate('document.querySelector("#history-title").textContent="棋手战绩"; document.querySelector("#profile-image").textContent="弈"; document.querySelectorAll(".member-name,.fighter-name").forEach((n,i)=>{n.textContent="棋手 "+(i+1);n.removeAttribute("title")}); document.querySelectorAll(".member .avatar").forEach(n=>n.textContent="弈");')
                time.sleep(.35)
                Path(screenshot).write_bytes(base64.b64decode(cdp('Page.captureScreenshot', format='png')['data']))
            evaluate('document.querySelector("#nav-lobby").click()')
            assert evaluate('!document.querySelector("#view-lobby").hidden && document.querySelector("#view-history").hidden')
            if history_catalog:
                verify_history('.roster-recent-row', '-s18-squad')
                verify_history('.roster-card:nth-child(2) .roster-recent-row', '-s18-teammate')
                print('S18 squad: both members share the same tested history UI', flush=True)
            cards = evaluate('document.querySelectorAll(".roster-card").length')
            assert cards == 2, 'Fixture must show independent cards for both members'
            assert evaluate('Array.from(document.querySelectorAll(".roster-card")).every(c=>c.querySelectorAll(".roster-stat").length===3 && c.querySelectorAll(".roster-recent-row").length===7 && c.querySelectorAll(".roster-common .portrait").length===6)'), 'Room cards lack inline statistics, unit strip or recent matches'
            assert evaluate('Array.from(document.querySelectorAll(".roster-recent-row")).every(row=>row.querySelectorAll(".tft-unit-card").length===8 && row.querySelector(".roster-board-traits").textContent.includes("人口 8"))')
            assert evaluate('document.querySelector(".roster-card .roster-tag").textContent') == '#DEMO'
            assert evaluate('document.querySelector(".roster-card .roster-level").textContent.includes("Lv.78") && !document.querySelectorAll(".roster-card")[1].querySelector(".roster-level")')
            assert evaluate('document.querySelector(".roster-card").getBoundingClientRect().width > 700')
            assert evaluate('document.querySelector(".roster-card .roster-stat strong").textContent') == '60%'
            assert evaluate('document.querySelector(".roster-recent-row").classList.contains("good") && document.querySelectorAll(".roster-recent-row")[1].classList.contains("low") && document.querySelectorAll(".roster-recent-row")[2].classList.contains("win")')
            cdp('Emulation.setDeviceMetricsOverride', width=390, height=844, deviceScaleFactor=1, mobile=False)
            assert evaluate(layout)
            cdp('Emulation.setDeviceMetricsOverride', width=1280, height=850, deviceScaleFactor=1, mobile=False)
            if screenshot:
                time.sleep(.35)
                target=Path(screenshot)
                target.with_name(target.stem+'-lobby.png').write_bytes(base64.b64decode(cdp('Page.captureScreenshot',format='png')['data']))
            evaluate('document.querySelectorAll(".roster-card")[1].querySelector(".roster-recent-row").click()')
            wait('!document.querySelector("#view-history").hidden && document.querySelector(".match[open] .fighter.queried") !== null')
            assert evaluate('document.querySelector(".match[open] .place").firstChild.textContent') == '#7'
            assert evaluate('document.querySelectorAll(".member")[1].getAttribute("aria-pressed")') == 'true'

            evaluate('document.querySelector("#nav-lobby").click(); document.querySelector(".roster-open").click()')
            assert evaluate('!document.querySelector("#view-history").hidden')
            evaluate('document.querySelector(".match[open] > summary")?.click()')
            wait('!document.querySelector(".match[open]")')
            assert evaluate('document.querySelector("#queue").options.length') > 1
            evaluate('const s=document.querySelector("#queue"); s.selectedIndex=1; s.dispatchEvent(new Event("change"));')
            filtered = evaluate('document.querySelectorAll(".match").length')
            assert 0 <= filtered <= count
            evaluate('document.querySelector("#refresh").click()')
            wait('document.querySelector("#refresh").disabled === false && document.querySelector("#status").dataset.connected === "true"')
            switched = evaluate('document.querySelectorAll(".member").length > 1')
            if switched:
                evaluate('document.querySelectorAll(".member")[1].click()')
                assert evaluate('document.querySelectorAll(".member")[1].getAttribute("aria-pressed")') == 'true'
                assert evaluate('document.querySelectorAll(".match").length > 0')
            evaluate('document.querySelector(".match > summary").click()')
            wait('document.querySelector(".match").open')
            evaluate('document.querySelector(".match > summary").click()')
            wait('!document.querySelector(".match").open')
            evaluate('document.querySelector("#collapse").click()')
            wait('Math.round(document.querySelector(".rail").getBoundingClientRect().width)===176')
            evaluate('document.querySelector("#nav-tools").click(); document.querySelector("#tab-lookup").click()')
            wait('document.querySelectorAll(".lookup-unit").length > 0')
            evaluate('(()=>{const i=document.querySelector("#lookup-query");i.value="阿狸";i.dispatchEvent(new Event("input"));})()')
            assert evaluate('document.querySelectorAll(".lookup-unit").length>0 && Array.from(document.querySelectorAll(".lookup-unit")).every(n=>n.textContent.includes("阿狸"))')
            if screenshot:
                time.sleep(.35)
                target=Path(screenshot)
                target.with_name(target.stem+'-tools.png').write_bytes(base64.b64decode(cdp('Page.captureScreenshot',format='png')['data']))
            evaluate('document.querySelector("#tab-review").click()')
            assert evaluate('document.querySelectorAll(".placement-cell").length===8 && !document.querySelector("#export-history").disabled')
            evaluate('document.querySelector("#nav-automation").click()')
            assert evaluate('document.querySelector("#auto-refresh").checked && !document.querySelector("#ready-alert").checked && document.querySelector("#auto-route").disabled')
            evaluate('document.querySelector("#tab-actions").click()')
            assert evaluate('!document.querySelector("#pane-actions").hidden && document.querySelector("#pane-actions").getAnimations().length>0')
            evaluate('document.querySelector("#tab-flow").click(); document.querySelector("#ready-alert").click(); document.querySelector("#auto-route").click()')
            wait('!document.querySelector("#ready-note").hidden && !document.querySelector("#view-lobby").hidden')
            evaluate('document.querySelector("#dismiss-ready").click()')
            assert evaluate('document.querySelector("#ready-note").hidden')
            evaluate('document.querySelector("#nav-automation").click(); document.querySelector("#ready-alert").click()')
            assert evaluate('document.querySelector("#auto-route").disabled && !document.querySelector("#auto-route").checked')
            if screenshot:
                time.sleep(.35)
                target=Path(screenshot)
                target.with_name(target.stem+'-automation.png').write_bytes(base64.b64decode(cdp('Page.captureScreenshot',format='png')['data']))
            if room_change:
                evaluate('document.querySelector("#nav-lobby").click()')
                assert evaluate('document.querySelector("#lobby-mode").textContent') == '匹配'
                wait('!document.querySelector("#refresh").disabled')
                room_change('leave')
                # Explicitly opened searches are independent tabs, not stale roster members.
                expected_tabs = '["#DEMO", "#DEMO"]' if fixture_search else '["#DEMO"]'
                leave_state = ('document.querySelector("#lobby-mode").textContent==="未选择队列" && !document.querySelector(".roster-card") && '
                               'JSON.stringify(Array.from(document.querySelectorAll(".member .tag-line"), n=>n.textContent))==='
                               f'JSON.stringify({expected_tabs})')
                try:
                    wait(leave_state, attempts=27)
                except AssertionError as exc:
                    details = evaluate('JSON.stringify({mode:document.querySelector("#lobby-mode").textContent,phase:document.querySelector("#lobby-phase").textContent,rosterCards:document.querySelectorAll(".roster-card").length,members:document.querySelectorAll(".member").length,roster:document.querySelector("#roster").textContent})')
                    raise AssertionError(f'{exc}; fixtureReads={room_change("read")}; state={details}') from exc
                room_change('ranked')
                wait('document.querySelector("#lobby-mode").textContent==="排位" && document.querySelectorAll(".roster-card").length===1', attempts=27)
                prior = room_change('queue_only')
                wait('document.querySelector("#lobby-mode").textContent==="匹配"', attempts=27)
                assert room_change('read') == prior, 'A queue-only update must not request the match-history snapshot'
            if opgg:
                cdp('Emulation.setDeviceMetricsOverride', width=516, height=655, deviceScaleFactor=1, mobile=False)
                cdp('Page.navigate', url=base+'opgg')
                wait('document.querySelectorAll("#rows .row").length > 1')
                assert evaluate('getComputedStyle(document.querySelector("#rows")).gridTemplateColumns.split(" ").length === 2')
                opgg_count = evaluate('document.querySelectorAll("#rows .row").length')
                assert evaluate('document.documentElement.scrollWidth <= innerWidth && !!document.querySelector(".hero svg image")')
                evaluate('document.querySelector("#details").click()')
                assert evaluate('!!document.querySelector(".rowinfo small")')
                evaluate('document.querySelector("#rows .row:nth-child(2)").click()')
                assert evaluate('document.querySelector("#rows .row:nth-child(2)").getAttribute("aria-pressed") === "true"')
                if not evaluate('!!document.querySelector(".board .cells")'):
                    evaluate('document.querySelector("#rows .row:first-child").click()')
                assert evaluate('!!document.querySelector(".board .cell.filled")')
                evaluate('document.querySelector(".board summary").click()')
                assert evaluate('document.querySelectorAll(".board .cell").length === 28')
                evaluate('document.querySelector(".board summary").click()')
                if screenshot:
                    target=Path(screenshot)
                    target.with_name(target.stem+'-opgg.png').write_bytes(base64.b64decode(cdp('Page.captureScreenshot',format='png')['data']))
                evaluate('(()=>{const i=document.querySelector("#deck-query");i.value="__no_such_deck__";i.dispatchEvent(new Event("input"))})()')
                assert evaluate('!document.querySelector("#rows .row") && document.querySelector("#overview").hidden')
                evaluate('(()=>{const v=document.querySelector("#view");v.value="augments";v.dispatchEvent(new Event("change"))})()')
                wait('document.querySelectorAll("#rows .row").length === 16')
                evaluate('document.querySelector("#augment-tabs [data-tier=prismatic]").click()')
                assert evaluate('document.querySelectorAll(".tier[data-grade=prismatic]").length === 16')
                if screenshot:
                    target.with_name(target.stem+'-opgg-augments.png').write_bytes(base64.b64decode(cdp('Page.captureScreenshot',format='png')['data']))
                evaluate('document.querySelector("#rows .row").click()')
                assert evaluate('document.querySelector("#augment-detail").open && !!document.querySelector("#augment-desc").textContent')
                evaluate('document.querySelector("#augment-close").click()')
                cdp('Emulation.setDeviceMetricsOverride', width=360, height=620, deviceScaleFactor=1, mobile=False)
                assert evaluate('document.documentElement.scrollWidth <= innerWidth')
                print(json.dumps({'opggDecks':opgg_count,'opggPrismatic':True,'opggWidths':[516,360]}))
            if mini_change:
                import base64
                def mini_state(name):
                    wait(f'document.querySelector(".lounge")?.dataset.state === "{name}"', attempts=40)
                mini_change('ready')
                cdp('Emulation.setDeviceMetricsOverride', width=340, height=390, deviceScaleFactor=1, mobile=False)
                cdp('Page.navigate', url=base+'mini')
                mini_state('ready')
                assert evaluate('!document.querySelector("#dismiss").hidden && document.querySelectorAll(".unavailable").length === 2 && !document.querySelector("input")')
                evaluate('document.querySelector("#dismiss").click()')
                mini_state('room')
                assert evaluate('document.querySelector("#phase").textContent.includes("1 人")')
                if screenshot:
                    target=Path(screenshot)
                    target.with_name(target.stem+'-mini.png').write_bytes(base64.b64decode(cdp('Page.captureScreenshot',format='png')['data']))
                mini_change('matching')
                mini_state('matching')
                mini_change('stale')
                mini_state('room')
                assert evaluate('document.querySelector("#dismiss").hidden')
                mini_change('accepted')
                mini_state('accepted')
                mini_change('offline')
                mini_state('offline')
                assert evaluate('document.documentElement.scrollWidth <= innerWidth && document.documentElement.scrollHeight <= innerHeight')
                print(json.dumps({'miniFixture':True,'dismiss':True,'staleIgnored':True,'miniWidth':340}))
            assert not failures, 'uncaught JS error'
            print(json.dumps({'historyRows':count, 'firstMatchPlayers':players, 'firstMatchSelectedUnits':units,
                              'filteredRows':filtered, 'layoutWidths':[1280,390], 'refresh':True,
                              'teammateSwitch':switched, 'portraitThumbs':thumbs, 'themeOptions':9, 'systemThemeFollow':True, 'themeReload':True, 'playerSearchFixture':fixture_search,
                              'lobbyNavigation':True, 'roomCards':cards, 'roomMatchDeepLink':True, 'toolkit':True, 'readyReminderFixture':True,
                              'motion':True, 'roomSwitchFixture':bool(room_change), 'jsExceptions':0}))
        finally:
            if ws:
                try:
                    ws.send(json.dumps({'id':10000,'method':'Browser.close'}))
                    ws.close()
                except Exception:
                    pass
            try:
                p.wait(timeout=8)
            except subprocess.TimeoutExpired:
                p.terminate()
                p.wait(timeout=8)

if __name__ == '__main__':
    smoke(*sys.argv[1:])
