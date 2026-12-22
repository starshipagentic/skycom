import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from skycom.terminal_recipe import match,execute

class TerminalRecipeTests(unittest.TestCase):
 def test_exact_user_request(self):
  self.assertEqual(match('in a new cmux terminal tab, cd to my ~/clients/syra folder'),{'kind':'tab','directory':str(Path.home()/'clients/syra')})
 def test_unrelated_and_current_are_not_new_tabs(self):
  for task in ['in the current cmux tab, cd to ~/clients/syra','open Calculator','in a new cmux tab, cd to ~/foo; touch /tmp/no','in a new cmux tab, cd to ~/foo && delete it']:
   result=match(task)
   self.assertIsNone(result)
 def test_spaces_are_quoted_and_only_new_surface_receives_input(self):
  with tempfile.TemporaryDirectory(prefix='skycom test ') as folder:
   class Fake:
    def __init__(self):self.calls=[];self.command=''
    def call(self,method,params):
     self.calls.append((method,params))
     if method=='surface.list':return {'surfaces':[{'id':'s'},{'id':'original'}]+([{'id':'new'}] if getattr(self,'created',False) else [])}
     if method=='surface.focus':self.focused=params['surface_id'];return {}
     if method=='surface.read_text' and params['surface_id']!='new':return {'text':''}
     if method=='system.identify':return {'focused':{'workspace_id':'w','surface_id':getattr(self,'focused','original')}}
     if method=='surface.create':self.created=True;return {'workspace_id':'w','surface_id':'new'}
     if method=='surface.send_text':self.command=params['text'];return {}
     if method=='surface.read_text':
      import re
      marker=re.search(r'SKYCOM_CWD_[0-9a-f]+',self.command)[0]
      return {'text':marker+':'+folder+'\n'}
   fake=Fake()
   with patch.dict('os.environ',{},clear=True):row=execute({'kind':'tab','directory':folder},fake,record=False)
   self.assertTrue(row['complete']);self.assertEqual(row['model_calls'],0)
   sends=[p for m,p in fake.calls if m=='surface.send_text'];self.assertEqual(sends[0]['surface_id'],'new');self.assertIn("cd -- '",sends[0]['text'])
 def test_socket_failure_sends_nothing(self):
  class Fake:
   def call(self,method,params):raise RuntimeError('Broken pipe')
  row=execute({'kind':'tab','directory':'/tmp'},Fake(),record=False)
  self.assertFalse(row['execute']);self.assertFalse(row['complete']);self.assertEqual(row['status'],'blocked')
 def test_echoed_command_is_not_proof(self):
  class Fake:
   def call(self,method,params):
    if method=='surface.list':return {'surfaces':[{'id':'s'},{'id':'original'}]+([{'id':'new'}] if getattr(self,'created',False) else [])}
    if method=='surface.focus':self.focused=params['surface_id'];return {}
    if method=='surface.read_text' and params['surface_id']!='new':return {'text':''}
    if method=='system.identify':return {'focused':{'workspace_id':'w','surface_id':getattr(self,'focused','s')}}
    if method=='surface.create':self.created=True;return {'workspace_id':'w','surface_id':'new'}
    if method=='surface.send_text':self.command=params['text'];return {}
    return {'text':self.command}
  with patch.dict('os.environ',{},clear=True):row=execute({'kind':'tab','directory':'/tmp'},Fake(),timeout=.01,record=False)
  self.assertFalse(row['complete'])

class CompoundTerminalTests(unittest.TestCase):
 def test_exact_ls_request(self):
  r=match('in a new cmux terminal tab, cd to my ~/clients/syra folder and run ls')
  self.assertEqual(r['directory'],str(Path.home()/'clients/syra'));self.assertEqual(r['argv'],['ls'])
 def test_variants_share_same_recipe(self):
  for suffix,argv in [(' and ls',['ls']),(' then run ls -la',['ls','-la']),(' and then run pwd',['pwd'])]:
   r=match('open a new cmux tab in /tmp'+suffix);self.assertEqual(r['directory'],'/private/tmp');self.assertEqual(r['argv'],argv)
 def test_quoted_path_does_not_split_at_and(self):
  r=match('open a new cmux tab in "/tmp/research and run ls" and run pwd')
  self.assertEqual(r['directory'],'/private/tmp/research and run ls');self.assertEqual(r['argv'],['pwd'])
 def test_unsupported_action_not_swallowed_as_directory(self):
  r=match('in a new cmux tab, cd to ~/clients/syra folder and run npm test')
  self.assertEqual(r['directory'],str(Path.home()/'clients/syra'));self.assertIn('error',r)
 def test_real_shell_execution_and_return_code(self):
  import subprocess
  from skycom.terminal_recipe import shell_command
  with tempfile.TemporaryDirectory(prefix='skycom shell ') as folder:
   Path(folder,'proof-file').write_text('test')
   request={'directory':folder,'argv':['ls']}
   for shell in ['/bin/bash','/bin/zsh']:
    r=subprocess.run([shell,'-c',shell_command(request,'PROOF')],capture_output=True,text=True)
    self.assertEqual(r.returncode,0);self.assertIn('proof-file',r.stdout);self.assertIn('PROOF:'+folder+':0',r.stdout)
 def test_nonzero_command_cannot_pass_whole_recipe(self):
  import subprocess
  class ShellTransport:
   def call(self,method,params):
    if method=='surface.list':return {'surfaces':[{'id':'s'},{'id':'original'}]+([{'id':'new'}] if getattr(self,'created',False) else [])}
    if method=='surface.focus':self.focused=params['surface_id'];return {}
    if method=='surface.read_text' and params['surface_id']!='new':return {'text':''}
    if method=='system.identify':return {'focused':{'workspace_id':'w','surface_id':getattr(self,'focused','s')}}
    if method=='surface.create':self.created=True;return {'workspace_id':'w','surface_id':'new'}
    if method=='surface.send_text':self.output=subprocess.run(['/bin/bash','-c',params['text']],capture_output=True,text=True).stdout;return {}
    return {'text':self.output}
  with tempfile.TemporaryDirectory() as folder,patch.dict('os.environ',{},clear=True):
   row=execute({'kind':'tab','directory':folder,'argv':['ls','missing-file']},ShellTransport(),record=False)
   self.assertFalse(row['complete']);self.assertIn('exited with status',row['reason'])
   row=execute({'kind':'tab','directory':folder,'argv':['ls']},ShellTransport(),record=False)
   self.assertTrue(row['complete']);self.assertEqual(row['command_exit_code'],0)

class NewTabProofTests(unittest.TestCase):
 def run_case(self,mode):
  import re
  class Transport:
   def __init__(self):self.created=False;self.focused='source';self.sent=False;self.text=''
   def call(self,method,params):
    if method=='system.identify':return {'focused':{'workspace_id':'w','surface_id':self.focused}}
    if method=='surface.list':return {'surfaces':[{'id':'source'}]+([{'id':'new'}] if self.created and mode!='no-new-tab' else [])}
    if method=='surface.create':self.created=True;return {'workspace_id':'w','surface_id':'new'}
    if method=='surface.send_text':
     self.sent=True;marker=re.search(r'SKYCOM_CWD_[0-9a-f]+',params['text'])[0];self.text=marker+':/tmp:0';return {}
    if method=='surface.read_text':return {'text':self.text if params['surface_id']=='new' or mode=='mirrored-input' else ''}
    if method=='surface.focus':
     if mode!='focus-failed':self.focused='new'
     return {}
  transport=Transport()
  with patch.dict('os.environ',{},clear=True):row=execute({'kind':'tab','directory':'/tmp','argv':['pwd']},transport,record=False)
  return row,transport
 def test_creation_response_alone_is_not_enough(self):
  row,t=self.run_case('no-new-tab');self.assertFalse(row['complete']);self.assertFalse(t.sent)
 def test_input_in_original_tab_invalidates_success(self):
  row,t=self.run_case('mirrored-input');self.assertFalse(row['complete']);self.assertIn('original terminal',row['reason'])
 def test_destination_must_be_focused(self):
  row,t=self.run_case('focus-failed');self.assertFalse(row['complete']);self.assertIn('focused',row['reason'])
 def test_all_new_tab_proofs_required(self):
  row,t=self.run_case('ok');self.assertTrue(row['complete']);self.assertTrue(row['new_terminal_verified']);self.assertTrue(row['original_terminal_isolated']);self.assertTrue(row['focused_terminal_verified'])
