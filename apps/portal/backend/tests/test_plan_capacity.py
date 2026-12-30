from test_native_storage import env, upload
from app.core.models import User
from app.features.billing.benefit_routes import router as benefits_router
from app.features.storage.capacity import pool_usage


def test_global_pool_counts_pending_across_owners(env,monkeypatch):
    client,factory=env
    monkeypatch.setenv("STORAGE_POOL_LIMIT_BYTES","10")
    r=client.post("/api/uploads",json={"name":"first","size":7})
    assert r.status_code==201
    client.headers["x-test-user"]="2"
    rejected = client.post("/api/uploads", json={"name": "second", "size": 4})
    assert rejected.status_code == 507
    assert "không đủ dung lượng" in rejected.json()["detail"]
    assert "thử nghiệm" not in rejected.json()["detail"]
    client.headers["x-test-user"]="1"
    assert client.delete("/api/uploads/"+r.json()["id"]).status_code==200
    client.headers["x-test-user"]="2"
    assert client.post("/api/uploads",json={"name":"second","size":4}).status_code==201


def test_plan_benefits_keep_pool_information_for_admin_only(env, monkeypatch):
    client, factory = env
    client.app.include_router(benefits_router)
    limit = 20 * 1024**3
    monkeypatch.setenv("STORAGE_POOL_LIMIT_BYTES", str(limit))
    for user_id in ("", "1"):
        response = client.get("/api/plan-benefits", headers={"x-test-user": user_id})
        assert response.status_code == 200
        result = response.json()
        assert result["current"]["code"] == "free"
        assert result["plans"]["premium"]["team_space"] is True
        assert "deployment" not in result
        assert result["capacity"] is None
    with factory() as db:
        db.get(User, 1).role = "admin"
        db.commit()
    admin = client.get("/api/plan-benefits").json()
    assert admin["capacity"]["pool_limit_bytes"] == limit
    assert admin["capacity"]["available_bytes"] == limit
    assert "warning" not in admin["capacity"]


def test_trash_does_not_release_pool(env,monkeypatch):
    client,factory=env
    monkeypatch.setenv("STORAGE_POOL_LIMIT_BYTES","10")
    node,_=upload(client,data=b"1234567")
    assert client.post("/api/files/"+node["id"]+"/trash").status_code==200
    assert client.post("/api/uploads",json={"name":"next","size":4}).status_code==507
    with factory() as db:
        assert pool_usage(db)["used_bytes"]==7


def test_price_payload_uses_billing_calculation():
    from app.core.models import Plan
    from app.shared.frontend import plan as serialize
    from app.features.billing.service import calc_amount
    p=Plan(id=9,code='standard',name='Tiêu chuẩn',quota_gb=500,price_vnd=89000,is_active=True,sort=2)
    result=serialize(p)
    assert result['period_amounts']=={str(m):calc_amount(p,m) for m in (1,3,12)}
    assert result['period_amounts']=={'1':89000,'3':267000,'12':890000}


def test_approved_trial_catalog_keeps_prices():
    from app.features.billing.service import DEFAULT_PLANS
    assert [(row[0],row[2],row[3]) for row in DEFAULT_PLANS]==[('free',5,0),('basic',100,39000),('standard',500,89000),('premium',2048,199000)]
