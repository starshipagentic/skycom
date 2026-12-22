"""Single-use screenshot-bound coordinate proposals for isolated Playwright tabs."""
import base64
import hashlib
import math
import struct
import uuid
import ipaddress
import json
import urllib.request
from urllib.parse import urlsplit


class TargetNotFound(ValueError):
    """The specialist explicitly declined to propose a target."""


class VisualNotDispatched(ValueError):
    """Validation refused the click before any input event was sent."""


def endpoint(value):
    url=urlsplit(value)
    try:local=ipaddress.ip_address(url.hostname or '').is_loopback
    except ValueError:local=url.hostname=='localhost'
    if url.scheme!='http' or not local or url.username or url.password or url.query or url.fragment or url.path not in ('','/'):
        raise ValueError('visual endpoint requires a loopback HTTP base URL or SSH tunnel')
    return value.rstrip('/')


def locate(address,capture,instruction):
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self,*args,**kwargs):raise ValueError('visual service redirects are refused')
    request=urllib.request.Request(endpoint(address)+'/ground',data=json.dumps({
        'capture_id':capture['id'],'instruction':instruction,'image_base64':capture['image_base64']}).encode(),
        headers={'Content-Type':'application/json'})
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
    with opener.open(request,timeout=90) as response:
        body=response.read(65537)
    if len(body)>65536:raise ValueError('visual response too large')
    result=json.loads(body)
    if not isinstance(result,dict) or any(result.get(k)!=capture[v] for k,v in
        [('capture_id','id'),('sha256','sha256'),('width','width'),('height','height')]):
        raise ValueError('visual prediction does not match the captured image')
    if type(result.get('found')) is not bool:
        raise ValueError('visual service must report whether a target was found')
    if result['found'] is False:
        raise TargetNotFound('visual specialist could not find the requested target; no click proposed')
    x,y=result.get('x'),result.get('y')
    if any(type(v) not in (int,float) or not math.isfinite(v) for v in (x,y)) or not (0<=x<capture['width'] and 0<=y<capture['height']):
        raise ValueError('visual prediction is outside the captured viewport')
    return {k:result[k] for k in ('capture_id','sha256','width','height','x','y')} | {'model':str(result.get('model','unknown'))[:128]}


def capture(page):
    png=page.screenshot(type='png',full_page=False,scale='css')
    width,height=struct.unpack('>II',png[16:24])
    record={'id':uuid.uuid4().hex,'sha256':hashlib.sha256(png).hexdigest(),
            'url':page.url,'width':width,'height':height}
    page._skycom_visual=record
    return dict(record,image_base64=base64.b64encode(png).decode(),format='png',coordinate_space='viewport-css-pixels')


def click(page,proposal):
    if not isinstance(proposal,dict) or set(proposal)!={'capture_id','x','y'}:
        raise VisualNotDispatched('visual click requires capture_id, x and y')
    record=getattr(page,'_skycom_visual',None)
    if not record or proposal['capture_id']!=record['id']:
        raise VisualNotDispatched('visual capture is missing, replaced or already consumed')
    x,y=proposal['x'],proposal['y']
    if any(type(v) not in (int,float) or not math.isfinite(v) for v in (x,y)):
        raise VisualNotDispatched('visual coordinates must be finite numbers')
    if not (0<=x<record['width'] and 0<=y<record['height']):
        raise VisualNotDispatched('visual coordinates are outside the captured viewport')
    if page.url!=record['url']:
        raise VisualNotDispatched('visual page URL changed')
    png=page.screenshot(type='png',full_page=False,scale='css')
    if hashlib.sha256(png).hexdigest()!=record['sha256']:
        raise VisualNotDispatched('visual page changed; capture and locate again')
    # Consume before dispatch, including when the mouse call raises: effect may
    # be uncertain. This is a freshness check, not an atomic page/action lock.
    page._skycom_visual=None
    page.mouse.click(x,y)
    return {'dispatched':True,'capture_id':record['id'],'x':x,'y':y}
