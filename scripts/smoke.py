"""Real loopback HTTP, owned server restart, durable database, optional headless docs demo."""
import argparse
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
import httpx

ROOT = Path(__file__).resolve().parents[1]

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--browser', action='store_true')
    args = parser.parse_args()
    runtime = ROOT / 'evidence' / 'smoke-runtime'
    runtime.mkdir(parents=True, exist_ok=True)
    db = runtime / f'smoke-{time.time_ns()}.db'
    env = {**os.environ, 'DATABASE_URL': 'sqlite:///' + db.as_posix()}
    result = subprocess.run([sys.executable, '-m', 'alembic', 'upgrade', 'head'], cwd=ROOT, env=env, capture_output=True, text=True)
    print(json.dumps({'command': [sys.executable,'-m','alembic','upgrade','head'], 'exit_code': result.returncode, 'output': result.stdout + result.stderr}))
    result.check_returncode()
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        port = sock.getsockname()[1]
    base = f'http://127.0.0.1:{port}'
    server = None
    logfile = (runtime / 'server.log').open('w', encoding='utf-8')
    events = []
    def start():
        nonlocal server
        cmd = [sys.executable, '-m', 'uvicorn', 'operations.app:app', '--host', '127.0.0.1', '--port', str(port)]
        server = subprocess.Popen(cmd, cwd=ROOT, env=env, stdout=logfile, stderr=subprocess.STDOUT)
        for _ in range(80):
            if server.poll() is not None: raise RuntimeError('Owned server exited')
            try:
                if httpx.get(base + '/ready', timeout=1).status_code == 200:
                    events.append({'event':'server_ready', 'pid':server.pid, 'command':cmd})
                    return
            except httpx.TransportError: pass
            time.sleep(.1)
        raise RuntimeError('Readiness deadline exceeded')
    def stop():
        if server is not None and server.poll() is None:
            server.terminate()
            try: server.wait(timeout=10)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait(timeout=5)
    def request(method, path, expected=200, **kwargs):
        r = httpx.request(method, base + path, timeout=5, **kwargs)
        body = r.json() if r.content else None
        events.append({'method':method, 'path':path, 'status':r.status_code, 'response':body})
        assert r.status_code == expected, (path, r.status_code, body)
        print(method, path, r.status_code, json.dumps(body))
        return body
    try:
        start()
        asset = request('POST','/assets',201,json={'asset_key':'PUMP-01','name':'Feed pump','location':'Plant A'})
        aid = asset['id']
        order = request('POST','/work-orders',201,json={'asset_id':aid,'title':'Replace seal','priority':'high'})
        oid = order['id']
        request('PATCH',f'/work-orders/{oid}',json={'status':'in_progress','notes':'Isolate pump before servicing'})
        request('PATCH',f'/assets/{aid}',json={'name':'Feed pump / line 2'})
        request('GET',f'/work-orders?asset_id={aid}&status=in_progress&limit=3')
        request('POST','/assets',409,json={'asset_key':'PUMP-01','name':'Duplicate'})
        request('DELETE',f'/assets/{aid}',409)
        request('POST','/work-orders',409,json={'asset_id':99999,'title':'Invalid parent'})
        request('PATCH',f'/work-orders/{oid}',422,json={'status':'unknown'})
        stop()
        events.append({'event':'app_stopped_without_db_changes'})
        start()
        assert request('GET',f'/assets/{aid}')['name'] == 'Feed pump / line 2'
        assert request('GET',f'/work-orders/{oid}')['status'] == 'in_progress'
        if args.browser:
            from playwright.sync_api import sync_playwright
            with sync_playwright() as pw:
                browser = pw.chromium.launch(headless=True)
                page = browser.new_page(viewport={'width':1440,'height':1100}, device_scale_factor=1)
                errors = []
                page.on('pageerror', lambda e: errors.append(str(e)))
                page.goto(base + '/docs', wait_until='networkidle', timeout=45000)
                page.locator('#operations-default-list_orders_work_orders_get .opblock-summary').click()
                page.get_by_role('button', name='Try it out').click()
                page.get_by_role('button', name='Execute', exact=True).click()
                page.locator('.responses-inner .response-col_status').filter(has_text='200').first.wait_for()
                page.get_by_text('Replace seal', exact=False).first.wait_for(timeout=15000)
                page.screenshot(path=str(ROOT/'evidence'/'api-docs-demo.png'), full_page=True)
                assert not errors, errors
                events.append({'event':'headless_browser_docs_get_executed','browser':browser.version,'page_errors':errors,'screenshot':'evidence/api-docs-demo.png'})
                browser.close()
        request('PATCH',f'/work-orders/{oid}',json={'status':'done'})
        request('DELETE',f'/work-orders/{oid}',204)
        request('DELETE',f'/assets/{aid}',204)
        request('GET',f'/work-orders/{oid}',404)
        assert request('GET','/assets')['total'] == 0
        assert request('GET','/work-orders')['total'] == 0
        print('PASS: loopback HTTP persistence across process restart; safe conflicts and cleanup')
    finally:
        stop()
        logfile.close()
        (ROOT/'evidence'/'http-smoke.json').write_text(json.dumps(events,indent=2),encoding='utf-8')

if __name__ == '__main__': main()
