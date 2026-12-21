"""Isolated Config navigation smoke test; every API request is mocked."""
import json
from pathlib import Path
from urllib.parse import urlsplit

ROOT=Path(__file__).resolve().parents[2]


def main():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        browser=p.chromium.launch(executable_path='/usr/bin/chromium',headless=True,args=['--no-sandbox'])
        page=browser.new_page()
        errors=[]; saved_settings=[]; page.on('pageerror',lambda error:errors.append(str(error)))
        def route(request):
            path=urlsplit(request.request.url).path
            if path.startswith('/api/'):
                data={}
                if path=='/api/accounts':
                    if request.request.method=='PATCH': saved_settings.append(json.loads(request.request.post_data))
                    data={'settings':{'googleAccount':'fixture@example.org','weatherLatitude':'-23','weatherLongitude':'-46','technologyPublicSource':'off','newsPublicSource':'bbc_news','newsWeightPreferences':30,'newsWeightContext':25,'newsWeightFreshness':20,'newsWeightSource':15,'newsWeightNovelty':10},'providers':[{'name':'Spotify','status':'unavailable'}]}
                elif path=='/api/intelligence/providers': data={'providers':[]}
                elif path=='/api/spector/config': data={'config':{'enabled':False,'enabled_sources':[]}}
                elif path=='/api/spector/google-places/quota': data={'config':{},'quota':{'skus':[]}}
                request.fulfill(content_type='application/json',body=json.dumps(data)); return
            if path=='/':
                request.fulfill(content_type='text/html',body='''<div id="config"></div><script type="module">
                  import {render} from '/frontend/js/views/config.js';
                  import {store} from '/frontend/js/store.js';
                  render(document.querySelector('#config'),{store,shell:{pendingConfigTab:'contas',notifyUser(){}},esc:(s)=>String(s).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('"','&quot;')});
                  window.configReady=true;</script>'''); return
            file=(ROOT/path.lstrip('/')).resolve()
            if file.is_relative_to(ROOT) and file.is_file():
                request.fulfill(content_type='text/javascript' if file.suffix=='.js' else 'text/plain',body=file.read_bytes())
            else: request.abort()
        page.route('**/*',route)
        page.goto('http://oros.test/')
        page.wait_for_function('window.configReady===true')
        page.wait_for_function("document.querySelector('#cfg-gp-save')?.disabled===false")
        assert page.locator('#accounts-integrations').count()==1
        assert page.locator('#cfg-gp-apikey').count()==1
        assert page.locator('#intel-providers').count()==1
        page.locator('#intel-add-provider-btn').click()
        page.wait_for_function("document.querySelector('#intel-provider-catalog').hidden===false")
        page.get_by_role('button',name='Salvar integrações',exact=True).click()
        page.wait_for_function("document.body.textContent.includes('Configurações salvas')")
        assert saved_settings and saved_settings[-1]['googleAccount']=='fixture@example.org'
        assert saved_settings[-1]['weatherLatitude']=='-23'
        page.locator('[data-studio-sec="spector"]').first.click()
        assert page.locator('#cfg-gp-apikey').count()==0
        page.locator('[data-studio-sec="contas"]').first.click()
        assert page.locator('#cfg-gp-apikey').count()==1
        page.locator('[data-studio-sec="inteligencia"]').first.click()
        assert page.locator('#intel-providers').count()==0
        assert page.locator('#accounts-integrations').count()==0
        page.locator('[data-studio-sec="sistema"]').first.click()
        page.locator('#cfg-open-intel-center').click()
        assert page.locator('#accounts-integrations').count()==1
        assert not errors, errors
        browser.close()
    print('Config Contas navigation and credential centralization: passed')


if __name__=='__main__': main()
