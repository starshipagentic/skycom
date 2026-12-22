"""Neutral worker instrumentation. Record usage/stop reasons, never prompt or secrets."""
import json
import os
from pathlib import Path
import runpy
import sys
import time


def measured(original, destination):
    def call(url, *args, **kwargs):
        started=time.monotonic();response=None;error=None
        try:
            response=original(url,*args,**kwargs)
            return response
        except BaseException as exc:
            error=type(exc).__name__
            raise
        finally:
            if url.endswith(('/api/chat','/v1/chat/completions')):
                payload=json.loads(kwargs.get('data') or '{}')
                r=response or {};choice=(r.get('choices') or [{}])[0];message=choice.get('message',r.get('message',{}))
                usage=r.get('usage',{})
                row={'seconds':time.monotonic()-started,'model':r.get('model'),'error':error,
                     'requested_output_tokens':payload.get('max_tokens',payload.get('options',{}).get('num_predict')),
                     'thinking_requested':payload.get('chat_template_kwargs',{}).get('enable_thinking',payload.get('think')),
                     'prompt_tokens':usage.get('prompt_tokens',r.get('prompt_eval_count')),
                     'completion_tokens':usage.get('completion_tokens',r.get('eval_count')),
                     'finish_reason':choice.get('finish_reason',r.get('done_reason')),
                     'content_characters':len(message.get('content') or ''),
                     'reasoning_characters':len(message.get('reasoning_content') or message.get('reasoning') or message.get('thinking') or '')}
                with Path(destination).open('a') as stream:stream.write(json.dumps(row)+'\n')
    return call


def main():
    from skycom import cli
    destination=os.environ['SKYCOM_LAB_USAGE']
    cli.http_json=measured(cli.http_json,destination)
    sys.argv=['bench.login_model_run']+sys.argv[1:]
    runpy.run_module('bench.login_model_run',run_name='__main__')


if __name__=='__main__':main()
