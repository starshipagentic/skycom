"""Own one existing Bertha GGUF runtime; never download weights or edit profiles."""
from contextlib import contextmanager
from pathlib import Path
import tempfile
import time
from skycom.benchmark import Remote
from skycom.labs import ROOT,write


@contextmanager
def gemma_route():
    root=ROOT.parent/'skycom-labs/runtime'/('gemma-'+str(time.time_ns()))
    root.mkdir(parents=True,mode=0o700)
    print('Preparing existing Gemma E4B Q4 on Bertha; no model download.',flush=True)
    # Keep upstream production worker immutable; record this neutral context
    # capacity change as a distinct, content-addressed remote worker.
    worker=Path(__file__).with_name('bench_remote.py').read_text()
    old="'-c', '4096'"
    if worker.count(old)!=1:raise ValueError('Remote worker context contract changed; inspect before running')
    worker=worker.replace(old,"'-c', '8192'")
    (root/'bench_remote.py').write_text(worker)
    remote=Remote('bertha',package_root=root)
    model={'id':'gemma-4-E4B-it-Q4_K_M','path':'/Volumes/T7/Model-Library/GGUF/gemma-4-E4B-it-Q4_K_M.gguf'}
    with remote.model(model,root) as (endpoint,status):
        route=root/'routes.json'
        write(route,{'gemma4':{'host':'bertha','gpu_verified':True,'compute_provider':'openai-local','compute_endpoint':endpoint,'compute_model':model['id'],'runtime_evidence':str(root/'runtime.json')}})
        print('Bertha GPU offload verified; runtime lease acquired.',flush=True)
        yield route
    print('Owned Bertha worker and tunnel released.',flush=True)

@contextmanager
def qwen_route():
    """Own the tunnel, reuse an installed Bertha Ollama model, verify inference/GPU."""
    import json
    import socket
    import subprocess
    import urllib.request
    from skycom import cli
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
    tunnel=subprocess.Popen(['ssh','-N','-o','BatchMode=yes','-o','ExitOnForwardFailure=yes',
                             '-L',f'127.0.0.1:{port}:127.0.0.1:11434','bertha'],
                            stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
    endpoint=f'http://127.0.0.1:{port}'
    try:
        for _ in range(40):
            if tunnel.poll() is not None:raise RuntimeError('Qwen tunnel exited')
            try:
                with urllib.request.urlopen(endpoint+'/api/tags',timeout=2) as response:listing=json.load(response)
                break
            except OSError:time.sleep(.25)
        else:raise RuntimeError('Qwen tunnel not ready')
        name='qwen3.6:27b'
        if not any(m['name']==name for m in listing['models']):raise RuntimeError('Qwen not already installed; no download')
        cfg={'compute_provider':'ollama','compute_endpoint':endpoint,'compute_model':name,'judge':'local','use_local':'on','response_tokens':32,
             'response_schema':{'type':'object','properties':{'ready':{'type':'boolean'}},'required':['ready']}}
        answer=cli._chat(cfg,[{'role':'user','content':'Return JSON ready true.'}])
        if json.loads(answer).get('ready') is not True:raise RuntimeError('Qwen inference preflight failed')
        with urllib.request.urlopen(endpoint+'/api/ps',timeout=5) as response:loaded=json.load(response)
        actual=next(m for m in loaded['models'] if m['name']==name)
        if actual.get('size_vram',0)<=0:raise RuntimeError('Qwen GPU allocation not verified')
        yield {'compute_provider':'ollama','compute_endpoint':endpoint,'compute_model':name,'host':'bertha','gpu_verified':True,'digest':actual.get('digest'),'size_vram':actual['size_vram']}
    finally:
        tunnel.terminate()
        try:tunnel.wait(timeout=5)
        except subprocess.TimeoutExpired:tunnel.kill();tunnel.wait()
