from pathlib import Path
from playwright.sync_api import sync_playwright
import os
with sync_playwright() as p:
    b=p.chromium.launch(executable_path=os.getenv('CHROME') or None,args=['--no-sandbox'])
    page=b.new_page()
    errors=[]
    page.on('pageerror',lambda e:errors.append(str(e)))
    page.goto(Path(__file__).with_name('Astra.html').resolve().as_uri())
    assert page.evaluate('scenes.map(x=>x.k)')==[4]
    page.click('#add')
    page.select_option('#styleId',label='Ocean')
    page.click('#left')
    page.click('#remove')
    assert page.evaluate('total()')==6
    with page.expect_download() as dl: page.click('#save')
    dl.value.save_as('astra.json')
    page.set_input_files('#file','astra.json')
    page.wait_for_timeout(300)
    with page.expect_download(timeout=30000) as dl: page.click('#render')
    dl.value.save_as('demo.webm')
    page.set_input_files('#videoFile','demo.webm')
    page.wait_for_function('scenes[i].video?.readyState>=2')
    assert not errors,errors
    b.close()
