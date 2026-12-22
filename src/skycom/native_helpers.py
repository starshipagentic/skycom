"""Compile source-pinned native helpers shared by product code and benchmarks."""
import hashlib
import subprocess
from pathlib import Path

def binary(source,name):
    digest=hashlib.sha256(source.encode()).hexdigest()
    root=Path.home()/'.local/state/skycom/native-helpers'/digest
    root.mkdir(parents=True,exist_ok=True,mode=0o700)
    exe=root/name
    if not exe.exists():
        src=root/'fixture.swift';src.write_text(source)
        subprocess.run(['swiftc',str(src),'-o',str(exe)],check=True,capture_output=True,timeout=60)
    return exe,digest

