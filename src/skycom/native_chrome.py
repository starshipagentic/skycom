"""Exact-PID Chrome Apple Events, avoiding bundle-name/headless ambiguity.

Dictionary codes come from the installed Chrome scripting.sdef. Snapshot values
are private browser data: callers must not print them or publish them.
"""
from Foundation import NSAppleEventDescriptor as D
from Foundation import NSAppleEventSendWaitForReply, NSAppleEventSendNeverInteract, NSAppleEventSendCanInteract


def code(value):
    if len(value)!=4:raise ValueError('Apple Event codes have four characters')
    return int.from_bytes(value.encode('ascii'),'big')


def spec(want, form, selector, container=None):
    record=D.recordDescriptor()
    for key,value in [('want',D.descriptorWithTypeCode_(code(want))),
                      ('form',D.descriptorWithEnumCode_(code(form))),
                      ('seld',selector),('from',container or D.nullDescriptor())]:
        record.setDescriptor_forKeyword_(value,code(key))
    return record.coerceToDescriptorType_(code('obj '))


def all_objects(want, container=None):
    # OSType is host-endian in an AEDesc, unlike its textual four-byte spelling.
    ordinal=D.descriptorWithDescriptorType_data_(code('abso'),D.descriptorWithEnumCode_(code('all ')).data())
    return spec(want,'indx',ordinal,container)


def indexed(want,index,container=None):
    return spec(want,'indx',D.descriptorWithInt32_(index),container)


def prop(name,container=None):
    return spec('prop','prop',D.descriptorWithTypeCode_(code(name)),container)


def value(descriptor):
    if descriptor is None:return None
    kind=descriptor.descriptorType()
    if kind==code('list'):return [value(descriptor.descriptorAtIndex_(i)) for i in range(1,descriptor.numberOfItems()+1)]
    if kind in (code('long'),code('shor')):return descriptor.int32Value()
    if kind==code('bool'):return bool(descriptor.booleanValue())
    text=descriptor.stringValue()
    if text is None:raise ValueError('unsupported Apple Event result type '+int(kind).to_bytes(4,'big').decode('ascii',errors='replace'))
    return str(text)


def event(pid, event_class, event_id, params=None, *, interact=False):
    target=D.descriptorWithProcessIdentifier_(pid)
    request=D.appleEventWithEventClass_eventID_targetDescriptor_returnID_transactionID_(
        code(event_class),code(event_id),target,-1,0)
    for key,descriptor in (params or {}).items():request.setParamDescriptor_forKeyword_(descriptor,code(key))
    reply,error=request.sendEventWithOptions_timeout_error_(
        NSAppleEventSendWaitForReply|(NSAppleEventSendCanInteract if interact else NSAppleEventSendNeverInteract),10,None)
    if error is not None or reply is None:raise RuntimeError('exact-PID Apple Event failed: '+str(error))
    err=reply.paramDescriptorForKeyword_(code('errn'))
    if err is not None and err.int32Value():raise RuntimeError('Chrome Apple Event error '+str(err.int32Value()))
    return reply.paramDescriptorForKeyword_(code('----'))


def get(pid,object_specifier):return value(event(pid,'core','getd',{'----':object_specifier}))


def by_id(want,identifier,container=None):
    return spec(want,'ID  ',D.descriptorWithInt32_(int(identifier)),container)


def front_window(pid,identifier):
    event(pid,'core','setd',{'----':prop('pidx',by_id('cwin',identifier)),'data':D.descriptorWithInt32_(1)})


def snapshot(pid):
    ids=get(pid,prop('ID  ',all_objects('cwin'))) or []
    windows=[]
    for index,window_id in enumerate(ids,1):
        window=indexed('cwin',index)
        tabs=all_objects('CrTb',window)
        urls=get(pid,prop('URL ',tabs)) or []
        titles=get(pid,prop('pnam',tabs)) or []
        tab_ids=get(pid,prop('ID  ',tabs)) or []
        if len(urls)!=len(titles) or len(titles)!=len(tab_ids):raise RuntimeError('Chrome tabs changed during snapshot')
        windows.append({'id':window_id,'title':get(pid,prop('pnam',window)),
                        'mode':get(pid,prop('mode',window)),'active_tab_index':get(pid,prop('acTI',window)),
                        'tabs':[{'id':i,'url':u,'title':t} for i,u,t in zip(tab_ids,urls,titles)]})
    if get(pid,prop('ID  ',all_objects('cwin')))!=ids:
        raise RuntimeError('Chrome windows changed during snapshot')
    return {'pid':pid,'windows':windows}


def identities(pid):
    """Read stable window/tab IDs only; no URLs, titles, page content or credentials."""
    ids=get(pid,prop('ID  ',all_objects('cwin'))) or []
    windows={int(ident):set(get(pid,prop('ID  ',all_objects('CrTb',by_id('cwin',ident)))) or []) for ident in ids}
    if get(pid,prop('ID  ',all_objects('cwin')))!=ids:
        raise RuntimeError('Chrome windows changed during identity inventory')
    return windows


def identities_preserved(before,after):
    return all(window in after and tabs.issubset(after[window]) for window,tabs in before.items())


def tab_spec(window_id,tab_id):
    return by_id('CrTb',tab_id,by_id('cwin',window_id))


def execute(pid,window_id,tab_id,javascript):
    """Exact-PID/tab JavaScript; Chrome's existing permission remains authoritative."""
    return value(event(pid,'CrSu','ExJa',{'----':tab_spec(window_id,tab_id),
                                        'JvSc':D.descriptorWithString_(javascript)}))


def create_tab(pid,window_id,url='about:blank'):
    properties=D.recordDescriptor();properties.setDescriptor_forKeyword_(D.descriptorWithString_(url),code('URL '))
    created=event(pid,'core','crel',{'kocl':D.descriptorWithTypeCode_(code('CrTb')),
                 'insh':by_id('cwin',window_id),'prdt':properties})
    return get(pid,prop('ID  ',created))


def close_tab(pid,window_id,tab_id):
    event(pid,'core','clos',{'----':tab_spec(window_id,tab_id)})
