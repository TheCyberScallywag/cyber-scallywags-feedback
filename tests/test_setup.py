import os, stat, subprocess, sys
from pathlib import Path
SCRIPT=Path(__file__).resolve().parents[1]/'scripts/setup_env.py'

def test_secure_import_and_no_overwrite(tmp_path):
    source=tmp_path/'aura.txt'
    source.write_text('NEO4J_URI=neo4j+s://example.databases.neo4j.io\nNEO4J_USERNAME=neo4j\nNEO4J_PASSWORD=example$with#symbols\nNEO4J_DATABASE=neo4j\n')
    run=subprocess.run([sys.executable,str(SCRIPT),'--credentials',str(source)],cwd=tmp_path,capture_output=True,text=True)
    assert run.returncode==0
    assert 'example$with#symbols' not in run.stdout+run.stderr
    env=tmp_path/'.env'
    assert stat.S_IMODE(env.stat().st_mode)==0o600
    assert "NEO4J_PASSWORD='example$with#symbols'" in env.read_text()
    old=env.read_bytes()
    again=subprocess.run([sys.executable,str(SCRIPT),'--local'],cwd=tmp_path,capture_output=True)
    assert again.returncode!=0 and env.read_bytes()==old

def test_aura_insecure_uri_rejected(tmp_path):
    source=tmp_path/'aura.txt'
    source.write_text('NEO4J_URI=bolt://example.com\nNEO4J_USERNAME=neo4j\nNEO4J_PASSWORD=example\n')
    run=subprocess.run([sys.executable,str(SCRIPT),'--credentials',str(source)],cwd=tmp_path,capture_output=True)
    assert run.returncode!=0 and not (tmp_path/'.env').exists()
