"""Bound-destination postconditions. Never infer TUI completion from a live PID."""
import re,time

def recent_view(text):
    """Match the rendered list contract, not its menu label on the dashboard."""
    if 'esc back' not in text:return None
    if re.search(r'(?m)^\s*RECENT CONVERSATIONS\s*$',text) and re.search(r'(?m)^\s*Recent families · \d+ families · \d+ visible\s*$',text) and ('h expand/collapse' in text or 'h children' in text):
        return 'conversation-families'
    if re.search(r'(?m)^\s*RECENT SESSIONS\s*$',text) and 'parents only' in text and 'navcom --sessions' in text:
        return 'legacy-session-list'
    return None

def wait_screen(client,binding,predicate,timeout=20):
    deadline=time.monotonic()+timeout
    while time.monotonic()<deadline:
        text=client.call('surface.read_text',dict(binding,lines=80)).get('text','')
        if predicate(text):return text
        time.sleep(.2)
    raise RuntimeError('Requested terminal view was not observed before timeout')

def finish_cmux(client,binding,plan):
    evidence={}
    if plan.get('workspace_title'):
        rows=client.call('workspace.list',{}).get('workspaces',[])
        row=next((r for r in rows if str(r.get('id') or r.get('workspace_id')).lower()==binding['workspace_id'].lower()),{})
        if row.get('title')!=plan['workspace_title']:raise RuntimeError('Workspace title readback did not match')
        evidence['workspace_title']=row['title']
    if plan.get('tab_title'):
        rows=client.call('surface.list',{'workspace_id':binding['workspace_id']}).get('surfaces',[])
        row=next((r for r in rows if str(r.get('id') or r.get('surface_id')).lower()==binding['surface_id'].lower()),{})
        if row.get('title')!=plan['tab_title']:raise RuntimeError('Tab title readback did not match')
        evidence['tab_title']=row['title']
    if plan.get('interaction')=='navcom_recent':
        # A freshly launched NavCom starts with SEARCH selected. Wait for its
        # dashboard, then use documented j/Enter navigation in that surface only.
        screen=wait_screen(client,binding,lambda s:recent_view(s) or ('RECENT SESSIONS' in s and 'LEARN NAVCOM' in s))
        if not recent_view(screen):
            client.call('surface.send_text',dict(binding,text='j\r'))
            screen=wait_screen(client,binding,recent_view)
        evidence['interaction']='NavCom recent-conversation list observed; left open'
        evidence['view_contract']=recent_view(screen)
    return evidence
