"""Import an Aura credentials export locally. Never prints credentials."""
import argparse, getpass, os, re, secrets
from pathlib import Path
from urllib.parse import urlparse

parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--credentials',type=Path,help='Path to the original Aura .txt export (never copied)')
parser.add_argument('--local',action='store_true',help='Configure disposable local Neo4j instead of Aura')
args=parser.parse_args()
if args.local and args.credentials:
    parser.error('Choose --local or --credentials')
if args.local:
    values={'NEO4J_URI':'bolt://neo4j:7687','NEO4J_USERNAME':'neo4j','NEO4J_PASSWORD':secrets.token_hex(24),'NEO4J_DATABASE':'neo4j'}
else:
    values={}
    if args.credentials:
        for line in args.credentials.read_text().splitlines():
            match=re.match(r'^\s*(NEO4J_(?:URI|USERNAME|PASSWORD|DATABASE))\s*=\s*(.*?)\s*$',line)
            if match:
                values[match[1]]=match[2].strip('"\'')
    for name in ['NEO4J_URI','NEO4J_USERNAME','NEO4J_PASSWORD']:
        if not values.get(name):
            values[name]=getpass.getpass(name+': ') if name.endswith('PASSWORD') else input(name+': ').strip()
    values.setdefault('NEO4J_DATABASE','neo4j')
    if urlparse(values['NEO4J_URI']).scheme != 'neo4j+s':
        parser.error('Aura requires a verified TLS neo4j+s:// URI')
values['ADMIN_TOKEN']=secrets.token_urlsafe(48)
values['NEO4J_AUTH']=values['NEO4J_USERNAME']+'/'+values['NEO4J_PASSWORD']
# Single-quoted dotenv values prevent Compose interpolation of $ and #.
if any(any(c in v for c in "\r\n'\\") for v in values.values()):
    parser.error('Unsupported newline, quote or backslash in configuration; use a runtime secret manager')
target=Path('.env')
try:
    fd=os.open(target,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
except FileExistsError:
    parser.error('.env exists; move it aside explicitly before creating new configuration')
with os.fdopen(fd,'w') as f:
    for k,v in values.items():
        f.write(f"{k}='{v}'\n")
print('Created private .env (mode 0600). No database connection was made.')
