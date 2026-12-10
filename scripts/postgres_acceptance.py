"""Real PostgreSQL-only acceptance; credentials never passed on CLI or printed.

Run from the repo with its Python 3.12 environment. Owns only its API subprocess,
unique QA schemas and the explicitly configured portable PostgreSQL cluster.
"""
import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
import uuid
import xml.etree.ElementTree as ET
from datetime import datetime

import httpx
import psycopg
from sqlalchemy.engine import make_url

ROOT = Path(__file__).resolve().parents[1]
TOOLS = Path(os.environ.get('PORTFOLIO_TOOLS', 'D:/HermesWorkspace/tools'))
DATA = TOOLS / 'pgdata'
BIN = TOOLS / 'pgsql' / 'bin'
RUNTIME = ROOT / '.qa-runtime'
RUNTIME.mkdir(exist_ok=True)
LOG = ROOT / 'docs' / 'test-output.txt'
values = dict(line.split('=', 1) for line in (ROOT / '.env.local').read_text().splitlines() if '=' in line and not line.startswith('#'))
url = make_url(values['DATABASE_URL'])
if (url.drivername, url.host, url.port, url.database, url.username) != ('postgresql+psycopg', '127.0.0.1', 5433, 'portfolio_test', 'portfolio_user'):
    raise SystemExit('Refusing any target other than the dedicated portfolio_test local instance')
secrets = [url.password, values.get('PG_ADMIN_PASSWORD')]
env = {**os.environ, 'TEMP': str(RUNTIME), 'TMP': str(RUNTIME), 'TMPDIR': str(RUNTIME), 'PYTHONDONTWRITEBYTECODE': '1', 'PGSYSCONFDIR': str(TOOLS)}
base_url = url.render_as_string(hide_password=False)
env.update(DATABASE_URL=base_url, TEST_DATABASE_URL=base_url)
# Do not inherit provider settings into acceptance processes.
for key in list(env):
    if key.startswith('EXTRACT_'):
        env.pop(key)
lines = []
checks = 0
requests = 0
server = None
schema = 'qa_http_' + uuid.uuid4().hex
schema_created = False

def record(message):
    message = str(message)
    for secret in secrets:
        if secret:
            message = message.replace(secret, '[REDACTED]')
    lines.append(message)
    LOG.parent.mkdir(exist_ok=True)
    LOG.write_text('\n'.join(lines) + '\n', encoding='utf-8')
    print(message, flush=True)

def check(condition, label):
    global checks
    if not condition:
        raise AssertionError(label)
    checks += 1

def connect():
    return psycopg.connect(host=url.host, port=url.port, dbname=url.database, user=url.username, password=url.password, connect_timeout=5, autocommit=True)

def pg_ctl(action):
    args = [str(BIN / 'pg_ctl.exe'), '-D', str(DATA), '-w', '-t', '25']
    if action == 'stop':
        args += ['-m', 'fast', 'stop']
    else:
        args += ['-l', str(TOOLS / 'postgres-server.log'), 'start']
    # Regular file, not PIPE: descendants must not retain a capture pipe on Windows.
    with (RUNTIME / f'pg-{action}.log').open('w') as out:
        r = subprocess.run(args, env=env, cwd=ROOT, stdout=out, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, timeout=40)
    record(f'pg_ctl {action}: exit={r.returncode}\n' + (RUNTIME / f'pg-{action}.log').read_text(errors='replace'))
    if r.returncode:
        raise RuntimeError(f'pg_ctl {action} failed')

def port_open():
    try:
        with socket.create_connection(('127.0.0.1', 5433), timeout=1):
            return True
    except OSError:
        return False

def command(args, label, command_env=env):
    r = subprocess.run([sys.executable, '-B', *args], cwd=ROOT, env=command_env, capture_output=True, text=True, timeout=240)
    record(f'COMMAND {label}; exit={r.returncode}\n{r.stdout}{r.stderr}')
    if r.returncode:
        raise RuntimeError(f'{label} failed')

def stop_api():
    if server is not None and server.poll() is None:
        server.terminate()
        try:
            server.wait(timeout=10)
        except subprocess.TimeoutExpired:
            server.kill()
            server.wait(timeout=5)

try:
    record('POSTGRESQL ACCEPTANCE ' + datetime.now().astimezone().isoformat())
    record('All results below are newly executed against PostgreSQL, not inherited SQLite results. Password substitutions are labeled [REDACTED].')
    record('BASELINE ' + subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip())
    record('Python ' + sys.version.split()[0])
    if not port_open():
        pg_ctl('start')
    with connect() as c:
        identity = c.execute('SELECT version(), current_database(), current_user, inet_server_addr()::text, inet_server_port()').fetchone()
        record('DATABASE IDENTITY ' + json.dumps(identity))
        check(identity[1:3] == ('portfolio_test', 'portfolio_user') and identity[4] == 5433, 'correct DB/user/port')
        flags = c.execute('SELECT rolsuper,rolcreatedb,rolcreaterole,rolreplication FROM pg_roles WHERE rolname=current_user').fetchone()
        check(flags == (False, False, False, False), 'least-privilege application role')
        record('Application superuser/createdb/createrole/replication flags: ' + json.dumps(flags))
    check(subprocess.run(['git','check-ignore','-q','.env.local'], cwd=ROOT).returncode == 0, '.env.local ignored')
    check(not subprocess.check_output(['git','ls-files','.env.local'], cwd=ROOT).strip(), '.env.local untracked')
    # Normal public schema migration, empty database on first run; idempotent on repeats.
    command(['-m', 'alembic', 'upgrade', 'head'], 'public schema upgrade head')
    command(['-m', 'alembic', 'current'], 'public schema current revision')
    with connect() as c:
        check(c.execute('SELECT version_num FROM public.alembic_version').fetchone()[0] == '002', 'public schema at 002')
    command(['-m','pytest','-q','--tb=short','--basetemp',str(RUNTIME/'pytest-temp'),'--junitxml',str(RUNTIME/'pytest.xml')], 'FULL SUITE with TEST_DATABASE_URL on PostgreSQL')
    suites = ET.parse(RUNTIME/'pytest.xml').getroot().findall('testsuite')
    totals = {name: sum(int(s.attrib.get(name, 0)) for s in suites) for name in ('tests','failures','errors','skipped')}
    record('PYTEST VERIFIED COUNTS ' + json.dumps(totals))
    check(totals['tests'] >= 75 and all(totals[k] == 0 for k in ('failures','errors','skipped')), 'full suite, no failures/errors/skips')
    # API uses a separate schema; never delete public/demo records.
    with connect() as c:
        c.execute(f'CREATE SCHEMA "{schema}"')
        schema_created = True
    http_env = {**env, 'DATABASE_URL': url.update_query_dict({'options':f'-csearch_path={schema}'}).render_as_string(hide_password=False)}
    command(['-m','alembic','upgrade','head'], 'empty HTTP schema upgrade 001 + 002', http_env)
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        api_port = sock.getsockname()[1]
    base = f'http://127.0.0.1:{api_port}'
    def start_api():
        global server
        with (RUNTIME/'api-server.log').open('a') as out:
            server = subprocess.Popen([sys.executable,'-B','-m','uvicorn','operations.app:app','--host','127.0.0.1','--port',str(api_port)], cwd=ROOT, env=http_env, stdout=out, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
        for _ in range(100):
            if server.poll() is not None:
                raise RuntimeError('Owned API exited')
            try:
                if httpx.get(base+'/ready', timeout=1, trust_env=False).status_code == 200:
                    record('Owned HTTP server ready')
                    return
            except httpx.TransportError:
                pass
            time.sleep(.1)
        raise RuntimeError('HTTP readiness timeout')
    def request(method, path, expected=200, **kwargs):
        global requests
        r = httpx.request(method, base+path, timeout=10, trust_env=False, follow_redirects=False, **kwargs)
        requests += 1
        body = r.json() if r.content else None
        record(f'HTTP {method} {path} -> {r.status_code}: ' + json.dumps(body, ensure_ascii=True))
        check(r.status_code == expected, f'{method} {path} expected {expected}')
        return body
    start_api()
    check(request('GET','/health') == {'status':'alive'}, 'liveness body')
    check(request('GET','/ready') == {'status':'ready','revision':'002'}, 'readiness body')
    contract = request('GET','/openapi.json')
    check(all(p in contract['paths'] for p in ('/assets','/work-orders','/ready')), 'OpenAPI routes')
    a = request('POST','/assets',201,json={'asset_key':'PG-01','name':'Pump','location':'Plant A'})
    aid = a['id']
    check(a == {'id':aid,'asset_key':'PG-01','name':'Pump','location':'Plant A'}, 'asset round trip')
    b = request('POST','/assets',201,json={'asset_key':'PG-02','name':'Meter','location':'Plant B'})
    order = request('POST','/work-orders',201,json={'asset_id':aid,'title':'Inspect seal','priority':'high'})
    oid = order['id']
    check(order['status']=='open' and order['notes']=='', 'order defaults')
    request('POST','/assets',409,json={'asset_key':'PG-01','name':'Duplicate'})
    request('DELETE',f'/assets/{aid}',409)
    request('POST','/work-orders',409,json={'asset_id':2147483647,'title':'Orphan'})
    request('PATCH',f'/work-orders/{oid}',409,json={'asset_id':2147483647})
    check(request('GET',f'/work-orders/{oid}') == order, 'foreign-key rollback retains full row')
    request('PATCH',f'/work-orders/{oid}',422,json={'status':'invalid'})
    request('PATCH',f'/assets/{aid}',422,json={'name':'   '})
    request('PATCH',f'/assets/{aid}',422,json={'unknown':True})
    request('PATCH',f'/assets/{aid}',422,json={'name':None})
    request('PATCH',f'/assets/{aid}',json={'name':'Pump rebuilt'})
    request('PATCH',f'/work-orders/{oid}',json={'status':'in_progress','notes':'Persist across DB restart'})
    check(request('GET','/assets?q=Pump&location=Plant%20A&limit=1&offset=0')['total']==1, 'asset combined filters')
    check(request('GET',f'/work-orders?asset_id={aid}&status=in_progress&priority=high')['total']==1, 'order combined filters')
    check(request('GET','/assets?limit=1&offset=1')['items'][0]['id']==b['id'], 'stable pagination')
    before = (request('GET','/assets'), request('GET','/work-orders'))
    for value in (-1,0,2147483648,9223372036854775808):
        for resource in ('assets','work-orders'):
            for method in ('GET','PATCH','DELETE'):
                request(method,f'/{resource}/{value}',422,**({'json':{}} if method=='PATCH' else {}))
        request('GET',f'/work-orders?asset_id={value}',422)
        request('POST','/work-orders',422,json={'asset_id':value,'title':'Rejected'})
        request('PATCH',f'/work-orders/{oid}',422,json={'asset_id':value})
    check((request('GET','/assets'),request('GET','/work-orders'))==before, 'invalid requests do not mutate either collection')
    for resource in ('assets','work-orders'):
        request('GET',f'/{resource}?limit=0',422)
        request('GET',f'/{resource}?limit=101',422)
        request('GET',f'/{resource}?offset=-1',422)
        request('GET',f'/{resource}?offset=2147483648',422)
        check(request('GET',f'/{resource}?offset=2147483647')['items']==[], 'max valid pagination')
        for method in ('GET','PATCH','DELETE'):
            request(method,f'/{resource}/2147483647',404,**({'json':{}} if method=='PATCH' else {}))
    stop_api()
    record('API process stopped; starting fresh API with same PostgreSQL schema')
    start_api()
    check((request('GET','/assets'),request('GET','/work-orders'))==before, 'records persist across API restart')
    # Real database outage while API stays alive, then full DB restart persistence.
    pg_ctl('stop')
    check(not port_open(), 'database port closed during outage')
    request('GET','/health')
    request('GET','/ready',503)
    outage = request('POST','/assets',503,json={'asset_key':'NO-WRITE','name':'Should fail'})
    check(outage=={'detail':'Database unavailable'}, 'sanitized outage response')
    pg_ctl('start')
    check(request('GET','/ready')=={'status':'ready','revision':'002'}, 'recovery after actual DB restart')
    check((request('GET','/assets'),request('GET','/work-orders'))==before, 'records persist across PostgreSQL stop/start')
    request('PATCH',f'/work-orders/{oid}',json={'status':'done'})
    request('DELETE',f'/work-orders/{oid}',204)
    request('DELETE',f'/assets/{aid}',204)
    request('DELETE',f'/assets/{b["id"]}',204)
    request('GET',f'/work-orders/{oid}',404)
    check(request('GET','/assets')['total']==0 and request('GET','/work-orders')['total']==0, 'HTTP cleanup complete')
    record(f'HTTP SUMMARY: {requests} actual HTTP requests; checks so far={checks}; all passed')
    record('PostgreSQL gates: empty/public migrations PASS; populated 001 -> 002 and idempotent upgrade PASS (full-suite migration case); full suite PASS; HTTP CRUD/errors/bounds/rollback/pagination PASS; API + actual PostgreSQL restart persistence PASS.')
    record('Docker image/Compose/volume acceptance: UNVERIFIED; native PostgreSQL is not Docker evidence. Full historical acceptance remains pending this separate gate.')
except Exception as exc:
    record('FAIL ' + type(exc).__name__ + ': ' + str(exc))
    raise SystemExit(1)
finally:
    stop_api()
    if schema_created and port_open():
        with connect() as c:
            c.execute(f'DROP SCHEMA "{schema}" CASCADE')
        record('Owned HTTP QA schema removed')
    if port_open():
        pg_ctl('stop')
    stopped = not port_open() and not (DATA/'postmaster.pid').exists()
    record(f'FINAL PostgreSQL stopped, port 5433 closed, postmaster.pid absent: {stopped}')
    if not stopped:
        raise SystemExit('PostgreSQL cleanup failed')
