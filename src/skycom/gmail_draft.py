"""Create one recipient-free Gmail draft and verify its persisted contents."""
import json
from skycom.browser_journey import owned_tab,wait_for,step
from skycom.procedure_trace import call,require


def recipient_guard():
    return r'''(()=>{
      const subjects=Array.from(document.querySelectorAll('input[name=subjectbox]')).filter(e=>e.getClientRects().length);
      if(subjects.length!==1)return false;
      const form=subjects[0].closest('form');if(!form)return false;
      const fields=Array.from(form.querySelectorAll('[aria-label="To recipients"],[aria-label="Cc recipients"],[aria-label="Bcc recipients"]'));
      return fields.filter(e=>e.getAttribute('aria-label')==='To recipients').length===1
        && fields.every(e=>!e.value) && !form.querySelector('[email],[data-hovercard-id]');
    })()'''


def draft(profile,account,subject,body,decider,*,record=None):
    record={} if record is None else record
    with owned_tab(record,'https://mail.google.com/',profile) as js:
        account_check='location.origin==="https://mail.google.com" && Array.from(document.querySelectorAll("[aria-label]")).some(e=>(e.getAttribute("aria-label")||"").startsWith("Google Account:")&&(e.getAttribute("aria-label")||"").includes('+json.dumps('('+account+')')+'))'
        require('verify_account','Requested Gmail account not verified',wait_for,js,account_check)
        record['account_verified']=True
        no_composer='!Array.from(document.querySelectorAll("input[name=subjectbox]")).some(e=>e.getClientRects().length)'
        require('composer_available','An existing composer is open; it will not be modified',js,no_composer)
        call('open_composer',step,js,decider,'Compose an unsent draft','Compose',precondition=account_check+' && '+no_composer)
        require('wait_composer','A unique draft composer did not appear',wait_for,js,'Array.from(document.querySelectorAll("input[name=subjectbox]")).filter(e=>e.getClientRects().length).length===1')
        recipient_empty=recipient_guard()
        bound=account_check+' && '+recipient_empty
        require('recipient_ready','Recipient controls did not become ready and empty',wait_for,js,bound,10)
        call('fill_subject',step,js,decider,'Fill the draft subject','Subject','fill',subject,precondition=bound)
        require('recipient_ready','Recipient controls did not settle after subject entry',wait_for,js,bound,10)
        call('fill_body',step,js,decider,'Fill the draft message body','Message Body','fill',body,precondition=bound)
        content='Array.from(document.querySelectorAll("input[name=subjectbox]")).some(e=>e.getClientRects().length&&e.value==='+json.dumps(subject)+') && Array.from(document.querySelectorAll("[aria-label=\\"Message Body\\"]")).some(e=>e.getClientRects().length&&e.innerText==='+json.dumps(body)+')'
        require('verify_draft_contents','Draft contents or recipient state did not verify',js,bound+' && '+content)
        call('save_draft',step,js,decider,'Save and close the unsent draft','Save & close',precondition=bound+' && '+content)
        require('wait_composer_closed','Draft composer did not close',wait_for,js,no_composer,5)
        call('open_drafts',js,'(()=>{if(!('+account_check+'))throw Error("Gmail account changed");location.hash="#drafts";return true})()')
        targets='Array.from(document.querySelectorAll("tr.zA")).filter(e=>e.getClientRects().length&&e.querySelector(".bog")?.innerText==='+json.dumps(subject)+')'
        require('find_saved_draft','Saved draft subject missing or ambiguous',wait_for,js,'('+targets+').length===1')
        choice=call('select_saved_draft',decider.select,[{'node':'draft','label':'The unique saved draft for this task','kind':'click','role':'row'}],
                              'Reopen the saved draft to verify persistence',direct='CLICK:draft')
        if choice!='CLICK:draft':raise RuntimeError('Saved draft was not selected')
        call('reopen_draft',js,'(()=>{if(!('+account_check+'))throw Error("Gmail account changed");const rows='+targets+';if(rows.length!==1)throw Error("Draft changed");rows[0].click();return true})()')
        record['saved_content_verified']=require('verify_saved_draft','Saved draft readback did not verify',wait_for,js,bound+' && '+content,10)
        if not record['saved_content_verified']:raise RuntimeError('Saved draft readback did not verify')
        record['recipient_empty']=True
        call('close_draft',step,js,decider,'Save and close the verified unsent draft','Save & close',precondition=bound+' && '+content)
        record['composer_closed']=require('wait_composer_closed','Draft composer did not close',wait_for,js,no_composer,5)
        record['draft_left_unsent']=True
    return record
