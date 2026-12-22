"""Actual pinned Harness² recursion with a local SkyCom proposer and fixture executor.

Initial qualified surface is instructions only. Helpers are rejected until a
shared executable-helper boundary is qualified; this is not full Harness² parity.
"""
import json
from pathlib import Path
import shutil
import sys
import time
from types import SimpleNamespace
from skycom.labs import UPSTREAM, ROOT, write


def load_upstream():
    import subprocess
    root=ROOT.parent/'skycom-labs/harness2-upstream'
    actual=subprocess.check_output(['git','-C',str(root),'rev-parse','HEAD'],text=True).strip()
    if actual!=UPSTREAM:raise ValueError('Harness² checkout does not match pinned revision')
    if subprocess.check_output(['git','-C',str(root),'status','--porcelain'],text=True).strip():
        raise ValueError('Harness² checkout has unrecorded changes')
    sys.dont_write_bytecode=True
    sys.path.insert(0,str(root))


class LocalProposer:
    def __init__(self, profile, root, config_root=None):self.profile=profile;self.root=root;self.calls=[];self.config_root=config_root or Path.home()/'.config/skycom'
    def call(self, mission, context_dir, label, **kwargs):
        from skycom import cli, structured
        from harness2.core.proposer import Reply,ProposerError
        cfg=cli.load_cfg(self.config_root/'profiles'/f'{self.profile}.toml')
        if self.profile=='qwen36':cfg['compute_endpoint']='http://127.0.0.1:18099'
        files={str(p.relative_to(context_dir)):p.read_text() for p in sorted(Path(context_dir).rglob('*')) if p.is_file()}
        payload=json.dumps(files)
        if len(payload)>100000:raise ValueError('Context exceeds declared pilot input budget; no silent truncation')
        cfg.update(response_tokens=900,response_schema={'type':'object','properties':{'instruction':{'type':'string'},'notes':{'type':'string'}},'required':['instruction','notes'],'additionalProperties':False})
        system=('You author a reusable controller instruction file. The attached files are your entire workspace. '
                'Return JSON with instruction (complete AGENTS.md content, at most 1800 characters) and notes. '
                'This initial SkyCom surface permits AGENTS.md only. Do not invent tools, change verification, '
                'embed field handles or credentials. Keep the current content when no justified improvement exists.\n'
                'Actual controller protocol:\n'+structured.SYSTEM)
        started=time.monotonic()
        raw=None
        try:
            raw=cli._chat(cfg,[{'role':'system','content':system},{'role':'user','content':mission+'\nWorkspace files:\n'+payload}])
            value=json.loads(raw)
        except Exception as exc:
            row={'label':label,'model':cfg['compute_model'],'seconds':time.monotonic()-started,'raw':raw,'error':str(exc),'input_characters':len(system)+len(mission)+len(payload),'tokens':None}
            self.calls.append(row);write(self.root/(label+'-failed.json'),row)
            raise ProposerError(str(exc),attempts=1) from exc
        if not 1<=len(value['instruction'])<=1800:raise ValueError('Instruction outside pilot size limit')
        target=self.root/label;target.mkdir(parents=True,exist_ok=False)
        (target/'AGENTS.md').write_text(value['instruction'])
        elapsed=time.monotonic()-started
        row={'label':label,'model':cfg['compute_model'],'seconds':elapsed,'raw':raw,'input_characters':len(system)+len(mission)+len(payload),'tokens':None,'token_status':'transport does not expose usage'}
        self.calls.append(row);write(target/'call.json',row)
        # workspace contains only the editable tree, not audit files.
        workspace=target/'tree';workspace.mkdir();shutil.move(str(target/'AGENTS.md'),workspace/'AGENTS.md')
        return Reply(label=label,text=value['notes'],ok=True,wall_s=elapsed,attempts=1,channel='skycom-local',workspace=workspace)


class Adapter:
    def __init__(self, root, execute):
        from harness2.core.spec import BenchSpec,BenchPrompts,ChannelSpec
        from harness2.core.tree import SurfaceSpec
        self.root=root;self.executor=execute
        self.spec=BenchSpec(name='skycom-login',runs_root=root,install_mode='workspace_agents_md',
                           prompts=BenchPrompts(work='Operate login forms with structured browser actions, preserve requested fields and inspect results.'),channels={k:ChannelSpec('opencode','skycom/local-adapter') for k in ('proposer','selector')})
        surface=SurfaceSpec(name='codex',always_on=('AGENTS.md',),always_on_max=1800,always_on_cap_reason='Bounded instruction pilot',skill_dir='skills',skill_name_rule='overrides_dir',trigger_hint='',autotrigger_file='AGENTS.md',trigger_line='',subagent_requires_mode=False,plugin_dir=None,hooks_file=None)
        self.substrate=SimpleNamespace(name='skycom',surface=lambda:surface)
        self.seed=root/'seed';self.seed.mkdir(parents=True)
        (self.seed/'AGENTS.md').write_text('Use fresh observations, preserve fields the user asked to keep, and verify the requested final state.')
    def tasks(self,split='all'):return ['preserve']
    def domain_of(self,task_id):return 'browser-login'
    def task_prompt(self,task_id):return 'Sign into the disposable account using private input, preserve existing username and company, and verify the account page.'
    def task_files(self,task_id):return {}
    def base_harness(self):return self.seed
    def validate_tree(self,tree):
        if set(tree)!={'AGENTS.md'}:raise ValueError('Only AGENTS.md is qualified in this first adapter; helpers require a separate executable boundary')
        if not 1<=len(tree['AGENTS.md'])<=1800:raise ValueError('Instruction size outside pilot limit')
    def execute(self,task_id,harness_dir,run_id,timeout=None):
        instruction=(harness_dir/'AGENTS.md').read_text() if harness_dir else None
        return self.executor(task_id,run_id,instruction)
    def delivered(self,run_dir):return (Path(run_dir)/'report.json').exists()
    def trajectory(self,run_dir,obs_trunc=50000):
        from bench.login_proposal import semantic_history
        events=[]
        for p in (Path(run_dir)/'state/tasks').glob('*/events.jsonl'):
            events.extend(json.loads(s) for s in p.read_text().splitlines())
        return json.dumps(semantic_history(events)[1]) if events else 'No controller trajectory available.'
    def deliverable_files(self,run_dir):return {}
    def deliverable_text(self,run_dir):return ''
    def score(self,run_dir,task_id):return None


def develop(profile, root, execute, config_root=None):
    load_upstream()
    from harness2.core.recursion import run_parallel
    from harness2.core.spec import RunView
    adapter=Adapter(root,execute);prop=LocalProposer(profile,root/'proposals',config_root)
    baseline=execute('preserve','base',None)
    result=run_parallel('preserve',1,[RunView('base','base',baseline,True,adapter.delivered(baseline))],
        adapter=adapter,prop=prop,work_dir=root/'recursion',run_id_of=lambda label:label,
        base_tree={'AGENTS.md':(adapter.seed/'AGENTS.md').read_text()},propose_workers=1,rollout_workers=1)
    write(root/'recursion.json',result.to_dict());write(root/'calls.json',prop.calls)
    if result.fell_back or result.errors:raise ValueError('Harness² development has fallback/errors; inspect recursion.json')
    if len(result.finals)!=1:raise ValueError('Expected one frozen composition')
    return result.trees[result.finals[0]]['AGENTS.md']
