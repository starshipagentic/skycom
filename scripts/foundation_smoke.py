import sys,threading,json
from pathlib import Path
from http.server import ThreadingHTTPServer
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
PROOF=ROOT/'evidence/foundation-ui-v1'
PROOF.mkdir(parents=True,exist_ok=True)
from skycom.observatory import handler,RUNS
from playwright.sync_api import sync_playwright, expect
server=ThreadingHTTPServer(('127.0.0.1',0),handler(RUNS))
threading.Thread(target=server.serve_forever,daemon=True).start()
with sync_playwright() as p:
 browser=p.chromium.launch(headless=True)
 page=browser.new_page(viewport={'width':390,'height':844},device_scale_factor=1)
 errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
 page.goto('http://127.0.0.1:'+str(server.server_port)+'/foundation')
 page.wait_for_selector('.rank')
 assert page.locator('#areas .area-row').count()==9
 default_models=page.locator('#ranking .rank').count()
 assert default_models>0
 historical_count=len(page.request.get('http://127.0.0.1:'+str(server.server_port)+'/api/foundation?history=1').json()['configurations'])
 assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
 page.screenshot(path=str(PROOF/'phone.png'),full_page=True)
 page.screenshot(path=str(PROOF/'phone-viewport.png'))
 initial=page.locator('#headline').inner_text()
 page.locator('[data-aspect=execute]').click();expect(page.locator('[data-aspect=execute]')).to_have_attribute('aria-pressed','true')
 expect(page.locator('#ranking-context')).to_contain_text('execute')
 assert float(page.locator('#headline').inner_text())>float(initial)
 page.locator('#areas .cell').nth(1).click();assert page.locator('#detail').is_visible();page.locator('#close').click()
 page.locator('.controls details summary').click()
 page.locator('#area-controls input').nth(0).uncheck();expect(page.locator('#filter-summary')).to_contain_text('8/9')
 assert page.locator('#areas .excluded').count()==1
 page.locator('#reset').click();expect(page.locator('#filter-summary')).to_contain_text('9/9')
 page.set_viewport_size({'width':1440,'height':1000});page.screenshot(path=str(PROOF/'desktop.png'),full_page=True)
 page.locator('#history').check();expect(page.locator('#edition')).to_contain_text(str(historical_count)+' configurations')
 page.locator('#weight-execute').fill('2');page.locator('#weight-execute').dispatch_event('change');expect(page.locator('#ranking-context')).to_contain_text('1:2:1')
 assert not errors,errors
 result={'phone_width':390,'areas':9,'default_models':default_models,'historical_configurations':page.locator('#ranking .rank').count(),'errors':errors,'filter_checks':'passed'}
 (PROOF/'result.json').write_text(json.dumps(result,indent=2)+'\n')
 print(json.dumps(result))
 browser.close()
server.shutdown()
