"""Isolated filesystem/database checks for team boundaries and upload-only capabilities."""
from datetime import timedelta
import pytest
from fastapi import FastAPI,Depends,Request
from fastapi.testclient import TestClient
from starlette.middleware.sessions import SessionMiddleware
from sqlalchemy import create_engine,event
from sqlalchemy.orm import sessionmaker
from app.core.config import settings
from app.core.database import Base,get_db
from app.core.models import User,Plan,utcnow
from app.shared.http import current_user
from app.features.storage.routes import router as personal
from app.features.storage.collaboration_routes import router
from app.features.storage.team_version_routes import router as version_router
from app.features.storage.collaboration_models import FileRequest,TeamMember
from app.features.storage.native_models import FileNode,UploadSession
from app.features.storage.migration_models import FileVersion
from app.features.storage.native_service import blob_path, upload_path

@pytest.fixture
def env(tmp_path,monkeypatch):
    monkeypatch.setenv('STORAGE_ROOT',str(tmp_path/'storage'));monkeypatch.setattr(settings,'base_url','http://testserver')
    engine=create_engine('sqlite:///'+str(tmp_path/'test.db'),connect_args={'check_same_thread':False})
    @event.listens_for(engine,'connect')
    def fk(conn,_):conn.execute('PRAGMA foreign_keys=ON')
    factory=sessionmaker(engine,expire_on_commit=False,autoflush=False);Base.metadata.create_all(engine)
    with factory() as db:
        for code,size,price in [('free',5,0),('basic',100,39000),('standard',500,89000),('premium',2048,199000)]:db.add(Plan(code=code,name=code,quota_gb=size,price_vnd=price))
        db.flush();plans={p.code:p.id for p in db.query(Plan)}
        for i in range(1,9):db.add(User(id=i,email=f'member{i}@gmail.com',full_name=f'User {i}',password_hash='unused',is_verified=True,is_active=True,plan_id=plans['premium'] if i in (1,8) else plans['free'],plan_expires_at=utcnow()+timedelta(days=30) if i in (1,8) else None))
        db.commit()
    app=FastAPI();app.add_middleware(SessionMiddleware,secret_key='isolated-secret');app.include_router(personal);app.include_router(router);app.include_router(version_router)
    def test_db():
        with factory() as db:yield db
    def test_user(request:Request,db=Depends(get_db)):
        return db.get(User,int(request.headers['x-user'])) if request.headers.get('x-user') else None
    app.dependency_overrides[get_db]=test_db;app.dependency_overrides[current_user]=test_user
    with TestClient(app,headers={'x-user':'1'}) as client:yield client,factory
    engine.dispose()

def team(c):
    r=c.post('/api/teams',json={'name':'Research'});assert r.status_code==201,r.text;return r.json()
def folder(c,name='inbox'):
    r=c.post('/api/files/folders',json={'name':name});assert r.status_code==201,r.text;return r.json()['id']
def invite(c,t,uid=2,role='editor'):
    r=c.post(f'/api/teams/{t["id"]}/members',json={'email':f'member{uid}@gmail.com','role':role});assert r.status_code==201,r.text;return r.json()['id']
def join(c,t,uid=2,role='editor'):
    iid=invite(c,t,uid,role);c.headers['x-user']=str(uid);r=c.post('/api/team-invitations/'+iid+'/accept');assert r.status_code==200,r.text;return iid
def request(c,parent=None,**changes):
    r=c.post('/api/file-requests',json={'title':'Project','parent_id':parent or folder(c),'expires_days':7,'max_file_size':64,'max_total_size':128,**changes});assert r.status_code==201,r.text;return r.json(),r.json()['url'].split('/r/')[1]

def test_explicit_invitation_and_namespace(env):
    c,_=env;t=team(c);tid=t['id'];root=t['root_id'];iid=invite(c,t)
    assert root not in [x['id'] for x in c.get('/api/files').json()['items']]
    c.headers['x-user']='2';assert c.get(f'/api/teams/{tid}/files').status_code==404
    assert c.get('/api/teams').json()['invitations'][0]['id']==iid
    assert c.post('/api/team-invitations/'+iid+'/accept').status_code==200
    assert c.get(f'/api/teams/{tid}/files').status_code==200
    assert c.get('/api/files/'+root).status_code==404
    c.headers['x-user']='3';assert c.post('/api/team-invitations/'+iid+'/accept').status_code==404


def test_favorites_and_search_location_stay_personal(env):
    c, _ = env
    parent = folder(c, "Projects")
    child = c.post("/api/files/folders", json={"name": "Reports", "parent_id": parent}).json()["id"]
    t = team(c)
    hidden = c.post(f"/api/teams/{t['id']}/folders", json={"name": "Reports team"}).json()["id"]
    assert c.put(f"/api/files/{child}/favorite").status_code == 200
    assert c.put(f"/api/files/{child}/favorite").status_code == 200
    assert c.put(f"/api/files/{hidden}/favorite").status_code == 404
    results = c.get("/api/files", params={"q": "Reports", "kind": "folder", "favorites": True}).json()["items"]
    assert len(results) == 1
    assert results[0]["starred"] and results[0]["location"] == [{"id": parent, "name": "Projects"}]
    assert not c.get("/api/files?q=Reports&kind=pdf").json()["items"]
    c.headers["x-user"] = "2"
    assert c.delete(f"/api/files/{child}/favorite").status_code == 404
    assert not c.get("/api/files?favorites=true").json()["items"]
    c.headers["x-user"] = "1"
    assert c.delete(f"/api/files/{child}/favorite").status_code == 200
    assert not c.get("/api/files?favorites=true").json()["items"]


def test_team_preview_and_activity_respect_current_membership(env):
    c, _ = env
    personal_id = folder(c, "Personal")
    t = team(c)
    base = f"/api/teams/{t['id']}"
    join(c, t)
    upload = c.post(base + "/uploads", json={"name": "notes.txt", "size": 3}).json()["id"]
    assert c.put(f"{base}/uploads/{upload}", content=b"abc", headers={"Upload-Offset": "0"}).status_code == 200
    file = c.post(f"{base}/uploads/{upload}/complete").json()
    assert c.post(f"{base}/uploads/{upload}/complete").status_code == 200
    assert c.patch(f"{base}/files/{file['id']}", json={"name": "new.txt"}).status_code == 200
    url = f"{base}/files/{file['id']}/preview"
    assert c.head(url).headers["content-type"].startswith("text/plain")
    assert c.get(url).content == b"abc"
    assert c.get(f"{base}/files/{personal_id}/preview").status_code == 404
    assert c.get(f"/api/files/{file['id']}/preview").status_code == 404
    entries = c.get(base + "/activity").json()["items"]
    assert [(item["action"], item["name"], item["actor"]) for item in entries] == [
        ("rename", "new.txt", "User 2"), ("upload", "notes.txt", "User 2")
    ]
    c.headers["x-user"] = "1"
    assert c.patch(base + "/members/2", json={"role": "viewer"}).status_code == 200
    c.headers["x-user"] = "2"
    assert c.get(url).status_code == 200
    c.headers["x-user"] = "1"
    assert c.delete(base + "/members/2").status_code == 200
    c.headers["x-user"] = "2"
    assert c.get(url).status_code == 404
    assert c.get(base + "/activity").status_code == 404


def test_notifications_are_read_per_account_and_hide_stale_invites(env):
    c, factory = env
    t = team(c)
    invite(c, t, uid=2)
    with factory() as db:
        db.get(User, 1).plan_expires_at = utcnow() + timedelta(days=3)
        db.commit()
    plan = c.get("/api/notifications").json()["items"][0]
    assert plan["kind"] == "plan_expiry" and not plan["read"]
    c.headers["x-user"] = "2"
    notice = c.get("/api/notifications").json()["items"][0]
    assert notice["kind"] == "team_invite" and not notice["read"]
    assert c.post(f"/api/notifications/{plan['id']}/read").status_code == 404
    assert c.post(f"/api/notifications/{notice['id']}/read").status_code == 200
    assert c.get("/api/notifications").json()["items"][0]["read"]
    c.headers["x-user"] = "1"
    assert c.delete(f"/api/teams/{t['id']}/members/2").status_code == 200
    c.headers["x-user"] = "2"
    assert not c.get("/api/notifications").json()["items"]

def test_member_scope_and_revoked_upload(env):
    c,_=env;private=folder(c,'private');t=team(c);tid=t['id'];join(c,t)
    assert c.get(f'/api/teams/{tid}/files?parent={private}').status_code==404
    fid=c.post(f'/api/teams/{tid}/folders',json={'name':'Docs'}).json()['id']
    assert c.patch(f'/api/teams/{tid}/files/{fid}',json={'parent_id':private}).status_code==404
    uid=c.post(f'/api/teams/{tid}/uploads',json={'name':'a','size':3}).json()['id']
    c.headers['x-user']='1';assert c.delete(f'/api/teams/{tid}/members/2').status_code==200
    c.headers['x-user']='2';assert c.put(f'/api/teams/{tid}/uploads/{uid}',content=b'abc',headers={'Upload-Offset':'0'}).status_code==404
    assert c.get(f'/api/teams/{tid}/files').status_code==404

def test_viewer_seats_and_personal_backdoors(env):
    c,_=env;t=team(c);tid=t['id'];join(c,t,role='viewer')
    assert c.post(f'/api/teams/{tid}/folders',json={'name':'no'}).status_code==403
    assert c.post(f'/api/teams/{tid}/members',json={'email':'member3@gmail.com'}).status_code==403
    c.headers['x-user']='1'
    for uid in (3,4,5):invite(c,t,uid)
    assert c.post(f'/api/teams/{tid}/members',json={'email':'member6@gmail.com'}).status_code==409
    node=c.post(f'/api/teams/{tid}/folders',json={'name':'Hidden'}).json()['id']
    assert c.get('/api/files/'+node).status_code==404
    assert c.post('/api/files/'+node+'/shares').status_code==404
    assert c.patch('/api/files/'+node,json={'parent_id':None}).status_code==404
    c.headers['x-user']='8';other=team(c)
    assert c.get(f'/api/teams/{other["id"]}/files?parent={node}').status_code==404

def test_team_expiry_keeps_read_and_management(env):
    c,factory=env;t=team(c);join(c,t);tid=t['id']
    assert c.post(f'/api/teams/{tid}/folders',json={'name':'Kept'}).status_code==201
    with factory() as db:db.get(User,1).plan_expires_at=utcnow()-timedelta(seconds=1);db.commit()
    assert c.get(f'/api/teams/{tid}/files').status_code==200
    assert c.post(f'/api/teams/{tid}/folders',json={'name':'blocked'}).status_code==403
    c.headers['x-user']='1';assert c.delete(f'/api/teams/{tid}/members/2').status_code==200
    assert c.get(f'/api/teams/{tid}/files').json()['items'][0]['name']=='Kept'

def test_team_bytes_shared_quota_and_trash_restore(env):
    c,_=env;t=team(c);tid=t['id'];join(c,t)
    r=c.post(f'/api/teams/{tid}/uploads',json={'name':'a.txt','size':3});assert r.status_code==201,r.text;uid=r.json()['id']
    assert c.put(f'/api/teams/{tid}/uploads/{uid}',content=b'abc',headers={'Upload-Offset':'0'}).status_code==200
    r=c.post(f'/api/teams/{tid}/uploads/{uid}/complete');assert r.status_code==200,r.text;node=r.json()['id']
    assert c.get(f'/api/teams/{tid}/files/{node}/download').content==b'abc'
    assert c.post(f'/api/teams/{tid}/files/{node}/trash').status_code==200
    assert c.get(f'/api/teams/{tid}/files?trash=true').json()['items'][0]['id']==node
    assert c.post(f'/api/teams/{tid}/files/{node}/restore').status_code==200
    c.headers['x-user']='1';assert c.get('/api/storage/usage').json()['used']==3
    assert c.get('/api/files/'+node+'/download').status_code==404

def team_file(c, base, data, **options):
    payload = {"name": "report.txt", "size": len(data), **options}
    response = c.post(base + "/uploads", json=payload)
    assert response.status_code == 201, response.text
    upload = response.json()["id"]
    url = f"{base}/uploads/{upload}"
    assert c.put(url, content=data, headers={"Upload-Offset": "0"}).status_code == 200
    result = c.post(url + "/complete")
    assert result.status_code == 200, result.text
    return result.json()["id"], upload


def purge(c, base, node, **kwargs):
    return c.request("DELETE", f"{base}/files/{node}", json={"confirm_id": node}, **kwargs)


def test_team_purge_requires_owner_namespace_trash_and_confirmation(env):
    c, _ = env
    personal_id = folder(c)
    assert c.post(f"/api/files/{personal_id}/trash").status_code == 200
    t = team(c)
    base = f"/api/teams/{t['id']}"
    node, key = team_file(c, base, b"abc")
    assert purge(c, base, node).status_code == 409
    assert purge(c, base, t["root_id"]).status_code == 400
    assert purge(c, base, personal_id).status_code == 404
    join(c, t, 2)
    assert c.post(f"{base}/files/{node}/trash").status_code == 200
    assert purge(c, base, node).status_code == 403
    c.headers["x-user"] = "1"
    join(c, t, 3, "viewer")
    assert purge(c, base, node).status_code == 403
    c.headers["x-user"] = "8"
    other = team(c)
    assert purge(c, base, node).status_code == 404
    assert purge(c, f"/api/teams/{other['id']}", node).status_code == 404
    c.headers["x-user"] = "1"
    assert purge(c, "/api", node).status_code == 404
    assert purge(c, base, node, headers={"Origin": "https://other.invalid"}).status_code == 403
    url = f"{base}/files/{node}"
    assert c.delete(url).status_code == 422
    assert c.request("DELETE", url, json={"confirm_id": personal_id}).status_code == 400
    assert c.post(url + "/restore").status_code == 200
    assert purge(c, base, node).status_code == 409
    assert c.get(url + "/download").content == blob_path(key).read_bytes() == b"abc"
    assert c.post(f"/api/files/{personal_id}/restore").status_code == 200
    assert "purge" not in [row["action"] for row in c.get(base + "/activity").json()["items"]]


def test_team_purge_releases_versions_upload_and_shared_usage_once(env):
    c, factory = env
    t = team(c)
    base = f"/api/teams/{t['id']}"
    join(c, t)
    node, old = team_file(c, base, b"old")
    _, current = team_file(c, base, b"updated", replace_node_id=node)
    pending = c.post(base + "/uploads", json={
        "name": "report.txt", "size": 5, "replace_node_id": node
    }).json()["id"]
    assert c.post(f"{base}/files/{node}/trash").status_code == 200
    c.headers["x-user"] = "1"
    usage = c.get("/api/storage/usage").json()
    assert (usage["used"], usage["versions_used"], usage["reserved"]) == (10, 3, 5)
    assert blob_path(old).exists() and blob_path(current).exists() and upload_path(pending).exists()
    response = purge(c, base, node)
    assert response.status_code == 200, response.text
    assert response.json()["purged_count"] == 1
    assert not response.json()["cleanup_pending"]
    usage = c.get("/api/storage/usage").json()
    assert usage == response.json()["usage"]
    assert usage["used"] == usage["versions_used"] == usage["reserved"] == 0
    assert not any(p.exists() for p in (blob_path(old), blob_path(current), upload_path(pending)))
    with factory() as db:
        assert db.get(FileNode, node) is None
        assert db.query(FileVersion).filter_by(node_id=node).count() == 0
        assert db.get(UploadSession, pending).state == "aborted"
    assert purge(c, base, node).status_code == 404
    assert c.post(f"{base}/files/{node}/restore").status_code == 404
    events = c.get(base + "/activity").json()["items"]
    assert [(e["actor"], e["name"]) for e in events if e["action"] == "purge"] == [("User 1", "report.txt")]


def test_team_folder_purge_keeps_separately_trashed_files_recoverable(env):
    c, _ = env
    base = f"/api/teams/{team(c)['id']}"
    parent = c.post(base + "/folders", json={"name": "Docs"}).json()["id"]
    separate, key = team_file(c, base, b"keep", parent_id=parent)
    assert c.post(f"{base}/files/{separate}/trash").status_code == 200
    child, deleted = team_file(c, base, b"delete", parent_id=parent)
    assert c.post(f"{base}/files/{parent}/trash").status_code == 200
    assert purge(c, base, child).status_code == 409
    response = purge(c, base, parent)
    assert response.json()["purged_count"] == 2
    assert response.json()["usage"]["used"] == 4
    assert not blob_path(deleted).exists()
    assert c.get(base + "/files?trash=true").json()["items"][0]["id"] == separate
    assert c.post(f"{base}/files/{separate}/restore").status_code == 200
    assert c.get(f"{base}/files/{separate}/download").content == blob_path(key).read_bytes() == b"keep"


def test_team_purge_retries_cleanup_after_storage_error(env, monkeypatch):
    from app.features.storage.blobs import LocalBlobStore
    from app.features.storage.native_service import collect_garbage

    c, factory = env
    base = f"/api/teams/{team(c)['id']}"
    node, key = team_file(c, base, b"retry")
    assert c.post(f"{base}/files/{node}/trash").status_code == 200

    def unavailable(self, key):
        raise OSError("test storage temporarily unavailable")

    with monkeypatch.context() as patch:
        patch.setattr(LocalBlobStore, "delete", unavailable)
        result = purge(c, base, node).json()
        assert result["cleanup_pending"] and result["usage"]["used"] == 0
        # A different outstanding cleanup must not mark an empty folder as pending.
        folder_id = c.post(base + "/folders", json={"name": "Empty"}).json()["id"]
        assert c.post(f"{base}/files/{folder_id}/trash").status_code == 200
        assert purge(c, base, folder_id).json()["cleanup_pending"] is False
    assert blob_path(key).exists()
    assert c.get(base + "/files?trash=true").json()["items"] == []
    with factory() as db:
        assert collect_garbage(db) == 1
    assert not blob_path(key).exists()


def test_team_purge_rechecks_subscription_before_deletion(env):
    c, factory = env
    base = f"/api/teams/{team(c)['id']}"
    node, key = team_file(c, base, b"keep")
    assert c.post(f"{base}/files/{node}/trash").status_code == 200
    with factory() as db:
        db.get(User, 1).plan_expires_at = utcnow() - timedelta(seconds=1)
        db.commit()
    assert purge(c, base, node).status_code == 403
    assert c.get(base + "/files?trash=true").json()["items"][0]["id"] == node
    assert blob_path(key).read_bytes() == b"keep"


def test_request_upload_only_and_cross_tokens(env):
    c,_=env;row,token=request(c);_,other=request(c,folder(c,'other'));c.headers.pop('x-user')
    page=c.get('/r/'+token);assert page.status_code==200;assert 'script-src' in page.headers['content-security-policy']
    r=c.post(f'/api/requests/{token}/uploads',json={'name':'guest.txt','size':3});assert r.status_code==201,r.text;uid=r.json()['id']
    assert c.put(f'/api/requests/{token}/uploads/{uid}',content=b'abc',headers={'Upload-Offset':'0'}).status_code==200
    r=c.post(f'/api/requests/{token}/uploads/{uid}/complete');assert r.status_code==200,r.text
    assert r.json()=={'ok':True,'name':'guest.txt','size':3}
    assert c.post(f'/api/requests/{token}/uploads/{uid}/complete').status_code==200
    assert c.get('/api/notifications').status_code==401
    assert c.get(f'/api/requests/{token}/files').status_code==404
    assert c.post(f'/api/requests/{other}/uploads/{uid}/complete').status_code==404
    assert c.get('/api/files').status_code==401
    c.headers['x-user']='1';node=c.get('/api/files?parent='+row['parent_id']).json()['items'][0]
    assert c.get('/api/files/'+node['id']+'/download').content==b'abc'
    notices = c.get('/api/notifications').json()['items']
    assert len(notices) == 1 and (notices[0]['kind'], notices[0]['label']) == ('file_received', 'guest.txt')
    c.headers['x-user'] = '2'
    assert not c.get('/api/notifications').json()['items']

def test_request_budget_reservations_offsets_and_path(env):
    c,_=env;row,token=request(c)
    a=c.post(f'/api/requests/{token}/uploads',json={'name':'a','size':64}).json()['id']
    c.post(f'/api/requests/{token}/uploads',json={'name':'b','size':64})
    assert c.post(f'/api/requests/{token}/uploads',json={'name':'c','size':1}).status_code==413
    assert c.put(f'/api/requests/{token}/uploads/{a}',content=b'bad',headers={'Upload-Offset':'1'}).status_code==409
    assert c.delete(f'/api/requests/{token}/uploads/{a}').status_code==200
    assert c.post(f'/api/requests/{token}/uploads',json={'name':'../escape','size':1}).status_code==400
    assert c.post(f'/api/requests/{token}/uploads',json={'name':'huge','size':65}).status_code==413

def test_request_closure_and_downgrade_rechecked(env):
    c,factory=env;row,token=request(c)
    uid=c.post(f'/api/requests/{token}/uploads',json={'name':'pending','size':1}).json()['id']
    assert c.put(f'/api/requests/{token}/uploads/{uid}',content=b'x',headers={'Upload-Offset':'0'}).status_code==200
    assert c.delete('/api/file-requests/'+row['id']).status_code==200
    assert c.post(f'/api/requests/{token}/uploads/{uid}/complete').status_code==410
    _,token=request(c,folder(c,'next'))
    with factory() as db:db.get(User,1).plan_expires_at=utcnow()-timedelta(seconds=1);db.commit()
    assert c.get('/r/'+token).status_code==403
    assert c.post(f'/api/requests/{token}/uploads',json={'name':'new','size':0}).status_code==403

def test_request_targets_limits_and_owner_checks(env):
    c,_=env;t=team(c)
    assert c.post('/api/file-requests',json={'title':'no','parent_id':t['root_id']}).status_code==404
    target=folder(c)
    for extra in [{'expires_days':31},{'max_file_size':-1},{'max_total_size':2,'max_file_size':3}]:
        assert c.post('/api/file-requests',json={'title':'test','parent_id':target,**extra}).status_code in (400,422)
    row,_=request(c,target);c.headers['x-user']='2'
    assert c.delete('/api/file-requests/'+row['id']).status_code==404
    assert c.post('/api/file-requests',json={'title':'no','parent_id':target}).status_code==403


def test_group_versions_and_viewer_cannot_restore(env):
    c,_=env;t=team(c);tid=t['id']
    def send(data,replace=None):
        r=c.post(f'/api/teams/{tid}/uploads',json={'name':'a.txt','size':len(data),'replace_node_id':replace})
        assert r.status_code==201,r.text
        uid=r.json()['id']
        assert c.put(f'/api/teams/{tid}/uploads/{uid}',content=data,headers={'Upload-Offset':'0'}).status_code==200
        r=c.post(f'/api/teams/{tid}/uploads/{uid}/complete');assert r.status_code==200,r.text
        return r.json()['id']
    node=send(b'old');send(b'new',node)
    base=f'/api/teams/{tid}/files/{node}/versions'
    v=c.get(base).json()['items'][0]
    assert c.get(base+'/'+v['id']+'/download').content==b'old'
    # Even sponsor cannot access group data through the personal revision namespace.
    assert c.get('/api/files/'+node+'/versions').status_code==404
    join(c,t,role='viewer')
    assert c.get(base).json()['items'][0]['restorable'] is False
    assert c.post(base+'/'+v['id']+'/restore').status_code==403
    c.headers['x-user']='3';assert c.get(base).status_code==404
    c.headers['x-user']='1'
    assert c.post(base+'/'+v['id']+'/restore').status_code==200
    assert c.get(f'/api/teams/{tid}/files/{node}/download').content==b'old'


def test_group_paginated_search_does_not_include_personal(env):
    c,factory=env;t=team(c);tid=t['id'];folder(c,'personal')
    with factory() as db:
        db.add_all([FileNode(owner_id=1,parent_id=t['root_id'],name=f'f{i}',is_folder=True) for i in range(5)]);db.commit()
    first=c.get(f'/api/teams/{tid}/files?limit=2').json()
    assert first['has_more'] and first['next_offset']==2 and first['total_count']==5
    second=c.get(f'/api/teams/{tid}/files?limit=2&offset=2').json()
    assert not set(x['id'] for x in first['items']) & set(x['id'] for x in second['items'])
