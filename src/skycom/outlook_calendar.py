"""Retained, profile-bound Outlook calendar; never edits calendar contents."""
import time
from urllib.parse import urlsplit
from skycom import native_chrome as chrome
from skycom.native_app import ui_pid
from skycom.native_chrome_profile import select,selected
from skycom.lanes.realbrowse import focus_tab
from skycom.outcomes import visible_chrome_check

HOSTS={'outlook.office.com','outlook.office365.com','outlook.cloud.microsoft','outlook.live.com'}


def calendar_url(value):
    url=urlsplit(value)
    return url.scheme=='https' and url.netloc in HOSTS and url.path.startswith('/calendar')


def open_calendar(profile):
    pid=ui_pid('Google Chrome');select(profile,pid=pid)
    window=chrome.snapshot(pid)['windows'][0]
    matches=[t for t in window['tabs'] if calendar_url(t['url'])]
    # Search only the selected profile's front window, never other profiles.
    if matches:tab_id=matches[0]['id'];created=False
    else:tab_id=chrome.create_tab(pid,window['id'],'https://outlook.office.com/calendar');created=True
    focus_tab(tab_id)
    deadline=time.monotonic()+25;last='Calendar did not load'
    while time.monotonic()<deadline:
        try:
            if selected(pid)!=profile:raise RuntimeError('Selected profile changed')
            windows=chrome.snapshot(pid)['windows'];w=windows[0];t=w['tabs'][w['active_tab_index']-1]
            if str(t['id'])!=str(tab_id) or not calendar_url(t['url']):raise RuntimeError('Calendar route not active; login may be required')
            url=urlsplit(t['url'])
            visible_chrome_check(dict(profile=profile,origin=url.scheme+'://'+url.netloc,path_prefix='/calendar',labels=['New event','Week']))
            return dict(profile_verified=True,calendar_visible=True,foreground_verified=True,retained_tab=True,created=created)
        except (ValueError,RuntimeError) as exc:last=str(exc)
        time.sleep(.25)
    raise RuntimeError(last)
