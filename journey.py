from pathlib import Path
import os,sys,subprocess,json,time
r=Path(__file__).resolve().parent;out=r/'.starship/runtime/core-journey';out.mkdir(parents=True,exist_ok=False)
env=dict(os.environ,HOME=str(r/'.starship/runtime/home'),SKYCOM_CONFIG=str(r/'.starship/secrets/configuration/skycom/config.toml'),PYTHONPATH=str(r/'projects/skycom/src'),PYTHONDONTWRITEBYTECODE='1',TMPDIR=str(out))
start=time.time();command=[sys.executable,'-B','-m','unittest','tests.test_storage.StorageTests.test_archive_restore_verified_and_original_preserved','tests.test_process.BoundedOutputTests.test_unicode_and_binary_output_do_not_crash_capture','tests.test_tools.PackagedToolsTests.test_explicit_packaged_tool_resolves_through_current_python']
p=subprocess.run(command,cwd=r/'projects/skycom',env=env,capture_output=True,text=True,timeout=90)
(out/'stdout.txt').write_text(p.stdout);(out/'stderr.txt').write_text(p.stderr)
d={'exit':p.returncode,'seconds':time.time()-start,'command':command,'scope':'Original synthetic storage archive/restore/reuse, real bounded subprocess Unicode/binary handling, packaged tool dispatch; no providers or live computer control'};(out/'receipt.json').write_text(json.dumps(d,indent=2));print(json.dumps(d));raise SystemExit(p.returncode)
