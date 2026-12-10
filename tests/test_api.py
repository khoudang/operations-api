from fastapi.testclient import TestClient
from operations.app import create_app
import pytest
from alembic.config import Config
from alembic import command

@pytest.fixture
def client(database_url, monkeypatch):
    url = database_url
    monkeypatch.setenv('DATABASE_URL', url)
    cfg = Config('alembic.ini')
    command.upgrade(cfg, 'head')
    app = create_app(url)
    with TestClient(app) as c:
        yield c
    app.state.engine.dispose()

def test_asset_create_read(client):
    r = client.post('/assets', json={'asset_key': 'PUMP-01', 'name': 'Feed pump'})
    assert r.status_code == 201
    assert r.json() == {'id': 1, 'asset_key': 'PUMP-01', 'name': 'Feed pump', 'location': ''}
    assert client.get('/assets/1').json() == r.json()


def test_asset_mutation_conflict_and_pagination(client):
    for i in range(7):
        assert client.post('/assets', json={'asset_key': f'A-{i}', 'name': f'Pump {i}', 'location': 'Plant A'}).status_code == 201
    assert client.post('/assets', json={'asset_key': 'A-0', 'name': 'Duplicate'}).status_code == 409
    pages = [client.get('/assets', params={'limit': 3, 'offset': n, 'location': 'Plant A', 'q': 'Pump'}).json() for n in (0,3,6)]
    assert [p['total'] for p in pages] == [7,7,7]
    assert [v['id'] for p in pages for v in p['items']] == list(range(1,8))
    assert client.patch('/assets/1', json={'name': 'Rebuilt'}).json()['name'] == 'Rebuilt'
    assert client.patch('/assets/1', json={'asset_key': 'A-1'}).status_code == 409
    assert client.get('/assets/1').json()['asset_key'] == 'A-0'
    assert client.delete('/assets/1').status_code == 204
    assert client.get('/assets/1').status_code == 404
    assert client.get('/assets').json()['total'] == 6

@pytest.mark.parametrize('payload', [{'name': ''}, {'name': '   '}, {'asset_key': 'bad key'}, {'location': None}, {'bogus': 1}])
def test_asset_validation(client, payload):
    client.post('/assets', json={'asset_key': 'A', 'name': 'Pump'})
    assert client.patch('/assets/1', json=payload).status_code == 422
    assert client.get('/assets/1').json()['name'] == 'Pump'

def test_work_order_create_read(client):
    client.post('/assets', json={'asset_key': 'A', 'name': 'Pump'})
    r = client.post('/work-orders', json={'asset_id': 1, 'title': 'Inspect seal'})
    assert r.status_code == 201
    assert r.json() == {'id': 1, 'asset_id': 1, 'title': 'Inspect seal', 'status': 'open', 'priority': 'normal', 'notes': ''}
    assert client.get('/work-orders/1').json() == r.json()

def test_work_order_manage_and_restrict_delete(client):
    client.post('/assets', json={'asset_key': 'A', 'name': 'Pump'})
    for i in range(7):
        assert client.post('/work-orders', json={'asset_id': 1, 'title': f'Inspection {i}', 'priority': 'high'}).status_code == 201
    assert client.post('/work-orders', json={'asset_id': 999, 'title': 'Bad link'}).status_code == 409
    assert client.delete('/assets/1').status_code == 409
    assert client.get('/assets/1').status_code == 200
    pages = [client.get('/work-orders', params={'asset_id':1, 'status':'open', 'priority':'high', 'limit':3, 'offset':o}).json() for o in (0,3,6)]
    assert [p['total'] for p in pages] == [7,7,7]
    assert [v['id'] for p in pages for v in p['items']] == list(range(1,8))
    assert client.patch('/work-orders/1', json={'status': 'done', 'notes': 'Seal replaced'}).json()['status'] == 'done'
    assert client.patch('/work-orders/1', json={'asset_id':999}).status_code == 409
    assert client.get('/work-orders/1').json()['asset_id'] == 1
    assert client.get('/work-orders', params={'status':'done'}).json()['total'] == 1
    for i in range(1,8): assert client.delete(f'/work-orders/{i}').status_code == 204
    assert client.get('/work-orders').json()['total'] == 0
    assert client.delete('/assets/1').status_code == 204

@pytest.mark.parametrize('payload', [{'title': ''}, {'status':'invalid'}, {'priority':'urgent'}, {'asset_id':True}, {'asset_id':0}, {'notes':None}, {'notes':'x'*2001}, {'unexpected':1}])
def test_order_validation(client, payload):
    client.post('/assets', json={'asset_key':'A', 'name':'Pump'})
    client.post('/work-orders', json={'asset_id':1, 'title':'Inspection'})
    assert client.patch('/work-orders/1', json=payload).status_code == 422
    assert client.get('/work-orders/1').json()['title'] == 'Inspection'

@pytest.mark.parametrize('resource', ['assets','work-orders'])
def test_missing_and_page_bounds(client, resource):
    assert client.get(f'/{resource}/999').status_code == 404
    assert client.patch(f'/{resource}/999', json={}).status_code == 404
    assert client.delete(f'/{resource}/999').status_code == 404
    for params in ({'limit':0}, {'limit':101}, {'offset':-1}):
        assert client.get(f'/{resource}', params=params).status_code == 422

def test_readiness_and_db_outage(client, tmp_path, database_url, isolated_database):
    assert client.get('/ready').json() == {'status':'ready', 'revision':'002'}
    if database_url.startswith('postgresql:') or database_url.startswith('postgresql+'):
        import socket
        from sqlalchemy.engine import make_url
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0))
            closed_port = sock.getsockname()[1]
        broken_url = make_url(database_url).set(port=closed_port).render_as_string(hide_password=False)
    else:
        broken_url = 'sqlite:///' + (tmp_path / 'missing' / 'outage.db').as_posix()
    broken = create_app(broken_url)
    with TestClient(broken) as c:
        assert c.get('/health').status_code == 200
        assert c.get('/ready').status_code == 503
        r = c.post('/assets', json={'asset_key':'A', 'name':'Pump'})
        assert r.status_code == 503
        assert r.json() == {'detail': 'Database unavailable'}
    broken.state.engine.dispose()
    unmigrated = create_app(isolated_database())
    with TestClient(unmigrated) as c:
        assert c.get('/ready').status_code == 503
    unmigrated.state.engine.dispose()

def test_openapi_list_and_error_contract(client):
    schema = client.get('/openapi.json').json()
    operation = schema['paths']['/assets']['get']
    assert '$ref' in operation['responses']['200']['content']['application/json']['schema']
    for status in ('404','409','503'):
        assert status in schema['paths']['/work-orders/{order_id}']['patch']['responses']


# Shared PostgreSQL INTEGER contract, also safe for SQLite driver conversion.
ID_MAX = 2147483647
INVALID_IDS = [-1, 0, ID_MAX + 1, 9223372036854775808]

def seed_for_bounds(client):
    assert client.post('/assets', json={'asset_key':'BOUND-1','name':'Keep asset'}).status_code == 201
    assert client.post('/work-orders', json={'asset_id':1,'title':'Keep order'}).status_code == 201

def snapshot(client):
    return (client.get('/assets').json(), client.get('/work-orders').json())

@pytest.mark.parametrize('resource', ['assets','work-orders'])
@pytest.mark.parametrize('method', ['GET','PATCH','DELETE'])
@pytest.mark.parametrize('value', INVALID_IDS)
def test_reject_out_of_contract_path_id(client, resource, method, value):
    seed_for_bounds(client)
    before = snapshot(client)
    kwargs = {'json': {'name':'MUST NOT WRITE'} if resource == 'assets' else {'title':'MUST NOT WRITE'}} if method == 'PATCH' else {}
    response = client.request(method, f'/{resource}/{value}', **kwargs)
    assert response.status_code == 422
    assert response.json()['detail'][0]['loc'] == ['path', 'asset_id' if resource == 'assets' else 'order_id']
    assert snapshot(client) == before

@pytest.mark.parametrize('value', INVALID_IDS)
@pytest.mark.parametrize('surface', ['filter','create','patch'])
def test_reject_out_of_contract_foreign_id(client, value, surface):
    seed_for_bounds(client)
    before = snapshot(client)
    if surface == 'filter': response = client.get('/work-orders', params={'asset_id':value})
    elif surface == 'create': response = client.post('/work-orders', json={'asset_id':value,'title':'Must not create'})
    else: response = client.patch('/work-orders/1', json={'asset_id':value,'title':'Must not update'})
    assert response.status_code == 422
    assert snapshot(client) == before
    # Subsequent valid write confirms no failed session/partial mutation remains.
    assert client.patch('/work-orders/1', json={'notes':'Valid after rejection'}).status_code == 200
    assert client.get('/work-orders/1').json()['asset_id'] == 1

@pytest.mark.parametrize('resource', ['assets','work-orders'])
@pytest.mark.parametrize('method', ['GET','PATCH','DELETE'])
def test_max_valid_path_id_is_not_found_not_invalid(client, resource, method):
    seed_for_bounds(client)
    before = snapshot(client)
    kwargs = {'json': {}} if method == 'PATCH' else {}
    assert client.request(method, f'/{resource}/{ID_MAX}', **kwargs).status_code == 404
    assert snapshot(client) == before

@pytest.mark.parametrize('value', [1, ID_MAX])
def test_foreign_id_min_max_and_rollback(client, value):
    seed_for_bounds(client)
    before = snapshot(client)
    listed = client.get('/work-orders', params={'asset_id':value})
    assert listed.status_code == 200
    assert listed.json()['total'] == (1 if value == 1 else 0)
    response = client.post('/work-orders', json={'asset_id':value,'title':'Boundary parent'})
    assert response.status_code == (201 if value == 1 else 409)
    response = client.patch('/work-orders/1', json={'asset_id':value,'title':'Boundary change'})
    assert response.status_code == (200 if value == 1 else 409)
    if value == ID_MAX: assert snapshot(client) == before
    assert client.patch('/work-orders/1', json={'notes':'After conflict'}).status_code == 200

@pytest.mark.parametrize('resource', ['assets','work-orders'])
@pytest.mark.parametrize('method', ['GET','PATCH','DELETE'])
def test_min_valid_path_id(client, resource, method):
    seed_for_bounds(client)
    kwargs = {'json': {}} if method == 'PATCH' else {}
    expected = 409 if method == 'DELETE' and resource == 'assets' else 204 if method == 'DELETE' else 200
    assert client.request(method, f'/{resource}/1', **kwargs).status_code == expected

@pytest.mark.parametrize('resource', ['assets','work-orders'])
def test_pagination_offset_is_db_compatible(client, resource):
    assert client.get(f'/{resource}', params={'offset':ID_MAX}).status_code == 200
    assert client.get(f'/{resource}', params={'offset':ID_MAX+1}).status_code == 422
    assert client.get(f'/{resource}', params={'offset':9223372036854775808}).status_code == 422

def test_health():
    with TestClient(create_app()) as c:
        assert c.get('/health').json() == {'status': 'alive'}
