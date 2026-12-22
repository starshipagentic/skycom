from pathlib import Path
import os,sys
r=Path(__file__).resolve().parent
os.environ.update(HOME=str(r/'.starship/runtime/home'),SKYCOM_CONFIG=str(r/'.starship/secrets/configuration/skycom/config.toml'),PYTHONPATH=str(r/'projects/skycom/src'),PYTHONDONTWRITEBYTECODE='1')
os.chdir(r/'projects/skycom');os.execv(sys.executable,[sys.executable,'-B','-m','skycom',*sys.argv[1:]])
