import importlib
import pytest
from fastapi.testclient import TestClient

@pytest.fixture
def env(tmp_path,monkeypatch):
    monkeypatch.setenv('IASA_DB',str(tmp_path/'test.sqlite3'))
    import app
    importlib.reload(app)
    return app

def account(env,email='one@example.test'):
    c=TestClient(env.app)
    r=c.post('/api/v1/auth/register',json={'name':'Tester','email':email,'password':'a-strong-test-password'})
    assert r.status_code==200
    c.headers['X-IASA-Request']='1'
    w=c.get('/api/v1/workspaces').json()[0]['id']
    return c,w

def test_requires_auth(env):
    assert TestClient(env.app).get('/api/v1/workspaces').status_code==401

def test_truthful_projects(env):
    c,w=account(env)
    projects=c.get(f'/api/v1/workspaces/{w}/projects').json()
    assert {p['name'] for p in projects}=={'Campus Guardian','DietSense'}
    assert all(p['last_checked'] is None and p['tools']==[] and p['status']=='not_configured' for p in projects)

def test_private_isolation(env):
    a,wa=account(env); b,wb=account(env,'two@example.test')
    for resource in ['projects','messages','activity']:
        assert b.get(f'/api/v1/workspaces/{wa}/{resource}').status_code==404
    assert b.post(f'/api/v1/workspaces/{wa}/messages',json={'content':'intrusion'}).status_code==404

def test_csrf_header(env):
    c,w=account(env);del c.headers['X-IASA-Request']
    assert c.post(f'/api/v1/workspaces/{w}/messages',json={'content':'hello'}).status_code==403

def test_chat_is_explicitly_not_ai(env):
    c,w=account(env)
    r=c.post(f'/api/v1/workspaces/{w}/messages',json={'content':'Check camera'})
    assert r.json()['tools_executed']==[]
    assert r.json()['source']=='foundation_system'
    assert len(c.get(f'/api/v1/workspaces/{w}/messages').json())==2

def test_private_membership_denied(env):
    c,w=account(env)
    assert c.post(f'/api/v1/workspaces/{w}/members',json={'email':'one@example.test'}).status_code==403

def test_shared_membership_and_owner_boundary(env):
    a,wa=account(env);b,wb=account(env,'two@example.test')
    w=a.post('/api/v1/workspaces',json={'name':'Team'}).json()['id']
    assert a.post(f'/api/v1/workspaces/{w}/members',json={'email':'two@example.test'}).status_code==200
    assert b.get(f'/api/v1/workspaces/{w}/projects').status_code==200
    assert b.post(f'/api/v1/workspaces/{w}/projects',json={'name':'Other'}).status_code==403
    assert b.post(f'/api/v1/workspaces/{w}/members',json={'email':'one@example.test'}).status_code==403

def test_validation_and_registry(env):
    c,w=account(env)
    assert c.post(f'/api/v1/workspaces/{w}/projects',json={'name':''}).status_code==422
    r=c.post(f'/api/v1/workspaces/{w}/projects',json={'name':'Future project'})
    assert r.json()['status']=='not_configured'
    assert len(c.get(f'/api/v1/workspaces/{w}/projects').json())==3

def test_login_logout(env):
    c,w=account(env)
    assert c.post('/api/v1/auth/logout').status_code==200
    assert c.get('/api/v1/me').status_code==401
    assert c.post('/api/v1/auth/login',json={'email':'one@example.test','password':'incorrect-password'}).status_code==401
    assert c.post('/api/v1/auth/login',json={'email':'one@example.test','password':'a-strong-test-password'}).status_code==200
    assert c.get('/api/v1/me').status_code==200

def test_no_execution_endpoint(env):
    c,w=account(env)
    assert c.post(f'/api/v1/workspaces/{w}/execute',json={'url':'http://localhost'}).status_code==404

def test_security_headers(env):
    r=TestClient(env.app).get('/')
    assert r.status_code==200
    assert r.headers['x-content-type-options']=='nosniff'
    assert 'connect-src' in r.headers['content-security-policy']

def test_weak_password_rejected(env):
    c=TestClient(env.app)
    assert c.post('/api/v1/auth/register',json={'email':'test@example.test','password':'short'}).status_code==422
