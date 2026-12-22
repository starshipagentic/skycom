"""Account-bound Gmail search with owner-private result files; never sends mail."""
import json
import os
from pathlib import Path
import time
from skycom.browser_journey import owned_tab,wait_for,step


def search(profile,account,query,output_path,decider,*,record=None):
    path=Path(output_path).expanduser().absolute()
    # Reserve destination before opening any user app; no overwrites/symlinks.
    path.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    record={} if record is None else record
    record.update(account_verified=False,query_verified=False,results_saved=False,restored=False)
    try:
        with owned_tab(record,'https://mail.google.com/',profile) as js:
            match='location.origin==="https://mail.google.com" && Array.from(document.querySelectorAll("[aria-label]")).some(e=>(e.getAttribute("aria-label")||"").startsWith("Google Account:")&&(e.getAttribute("aria-label")||"").includes('+json.dumps('('+account+')')+'))'
            if not wait_for(js,match):raise RuntimeError('Requested Gmail account was not verified')
            record['account_verified']=True
            step(js,decider,'Type the caller-supplied Gmail search query','Search mail','fill',query,precondition=match)
            step(js,decider,'Submit the Gmail search','Search mail',precondition=match)
            route='location.hash.startsWith("#search/") && decodeURIComponent(location.hash.slice(8).replace(/\\+/g," "))==='+json.dumps(query)
            if not wait_for(js,route):raise RuntimeError('Gmail search route did not settle')
            time.sleep(2)
            if not js(match):raise RuntimeError('Gmail account changed during search')
            query_check='Array.from(document.querySelectorAll("input[aria-label=\\"Search mail\\"]")).some(e=>e.getClientRects().length&&e.value.trim()==='+json.dumps(query)+')'
            record['query_verified']=bool(js(query_check))
            rows=json.loads(js('(()=>{if(!('+match+')||!('+route+')||!('+query_check+'))throw Error("Search binding changed before result read");return '+'''JSON.stringify(Array.from(document.querySelectorAll('tr.zA')).filter(e=>e.getClientRects().length).slice(0,5).map(e=>({sender:e.querySelector('.yW')?.innerText||'',subject:e.querySelector('.bog')?.innerText||'',date:e.querySelector('.xW')?.innerText||''})))'''+'})()'))
            empty=not rows and bool(js('('+match+')&&('+route+')&&('+query_check+')&&document.body.innerText.includes("No conversations found")'))
            if not record['query_verified'] or not (rows or empty):raise RuntimeError('Search result state was not established')
            payload={'query':query,'account':account,'results':rows,'empty_result_verified':empty}
            with os.fdopen(fd,'w') as stream:
                fd=None;json.dump(payload,stream,ensure_ascii=False);stream.flush();os.fsync(stream.fileno())
            record['results_saved']=True;record['result_count']=len(rows)
    finally:
        if fd is not None:os.close(fd)
    return record
