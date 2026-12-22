"""Install/restart the user service after provisioning its private publish token."""
import os,plistlib,subprocess,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
state=Path.home()/'.local/state/skycom/observatory-publisher'
if not (state/'token').is_file():raise SystemExit('Provision the matching Fly PUBLISH_TOKEN in the private publisher token file first.')
label='com.skycom.observatory-publisher';p=Path.home()/'Library/LaunchAgents'/f'{label}.plist'
p.parent.mkdir(exist_ok=True)
p.write_bytes(plistlib.dumps({'Label':label,'ProgramArguments':[str(ROOT/'.venv/bin/python'),str(ROOT/'scripts/observatory_sync.py')],'WorkingDirectory':str(ROOT),'RunAtLoad':True,'KeepAlive':True,'ThrottleInterval':30,'StandardOutPath':str(state/'publisher.log'),'StandardErrorPath':str(state/'publisher-error.log')}))
subprocess.run(['launchctl','bootout',f'gui/{os.getuid()}/{label}'],capture_output=True)
for attempt in range(10):
 result=subprocess.run(['launchctl','bootstrap',f'gui/{os.getuid()}',str(p)],capture_output=True)
 if result.returncode==0:break
 time.sleep(.5)
else:raise SystemExit('Publisher bootstrap failed; inspect launchctl status before retrying.')
print('Publisher running; reports checked every 15 seconds, connection heartbeat every 60 seconds.')
