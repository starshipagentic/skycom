"""Owner-bound real journeys. Credentials never enter model inputs or receipts."""
import contextlib
import json
from pathlib import Path
import time
from skycom import native_chrome as chrome
from skycom.benchmark import write_json
from skycom.bench_errors import WrongSelection

CONFIG = Path.home()/'.config/skycom/bench-private.json'

def bindings(options=None):
    path=Path((options or {}).get('_bindings_path',CONFIG))
    data=json.loads(path.read_text())
    if path.stat().st_mode & 0o077:
        raise RuntimeError('Private benchmark bindings must have mode 0600')
    return data

from skycom.browser_journey import tab_identity,wait_for_restoration,owned_tab,wait_for,controls,step

def gmail(options,record,decider):
    cfg=bindings(options);email=cfg['gmail_account'];query=cfg['gmail_query']
    if options['case']=='gmail-search':
        from skycom.gmail_search import search
        record.update(search(cfg['chrome_profile'],email,query,str(Path(options['directory'])/'private-mail-results.json'),decider,record=record))
        record['verified']=all(record.get(k) is True for k in ('account_verified','query_verified','results_saved','restored')) and record.get('result_count',0)>0
        return
    if options['case']=='gmail-draft':
        from skycom.gmail_draft import draft
        subject='Skycom benchmark — unsent test draft '+Path(options['directory']).parent.parent.name+' '+options['key']
        body='This is an unsent Skycom computer-control benchmark draft. No recipient has been added and no message should be sent.'
        record.update(draft(cfg['chrome_profile'],email,subject,body,decider,record=record))
        record['content_verified']=record.get('saved_content_verified') is True
        record['verified']=all(record.get(k) is True for k in ('account_verified','saved_content_verified','recipient_empty','composer_closed','draft_left_unsent','restored'))
        return
    with owned_tab(record,'https://mail.google.com/',cfg['chrome_profile']) as js:
        account='Array.from(document.querySelectorAll("[aria-label]")).some(e=>(e.getAttribute("aria-label")||"").startsWith("Google Account:")&&(e.getAttribute("aria-label")||"").includes('+json.dumps(email)+'))'
        if not wait_for(js,account):
            record.update(status='account_mismatch',verified=False);return
        record['account_verified']=True
        if options['case']=='gmail-open':record['verified']=True;return
