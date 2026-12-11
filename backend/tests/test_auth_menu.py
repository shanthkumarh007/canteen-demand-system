def test_register_login_me(client):
    r = client.post("/api/auth/register", json={"name": "Asha", "email": "Asha@Test.local", "password": "secret1"})
    assert r.status_code == 201
    body = r.get_json()
    assert body["user"]["role"] == "student" and "password_hash" not in body["user"]
    assert client.post("/api/auth/register", json={"name": "A", "email": "asha@test.local",
                                                   "password": "secret1"}).status_code == 409
    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {body['token']}"})
    assert me.get_json()["user"]["email"] == "asha@test.local"


def test_register_validation(client):
    assert client.post("/api/auth/register", json={"name": "A", "email": "bad", "password": "secret1"}).status_code == 400
    assert client.post("/api/auth/register", json={"name": "A", "email": "a@b.co", "password": "123"}).status_code == 400
    assert client.post("/api/auth/register", json={"email": "a@b.co"}).status_code == 400


def test_login_and_token_checks(client, student_h):
    assert client.post("/api/auth/login", json={"email": "student@test.local", "password": "no"}).status_code == 401
    assert client.get("/api/auth/me").status_code == 401
    assert client.get("/api/auth/me", headers={"Authorization": "Bearer junk"}).status_code == 401
    assert client.get("/api/admin/menu", headers=student_h).status_code == 403


def test_menu_crud_and_public_menu(client, admin_h, menu):
    tea = menu["Tea"]
    r = client.put(f"/api/admin/menu/{tea['id']}", headers=admin_h, json={"is_available": False, "price": 15})
    assert r.get_json()["item"]["price"] == 15 and r.get_json()["item"]["is_available"] is False
    names = [i["name"] for i in client.get("/api/menu").get_json()["items"]]
    assert "Tea" not in names and "Dosa" in names
    assert len(client.get("/api/admin/menu", headers=admin_h).get_json()["items"]) == 3
    assert client.post("/api/admin/menu", headers=admin_h, json={"name": "X", "category": "Snacks",
                                                                 "price": -1}).status_code == 400
    assert client.put("/api/admin/menu/notanid", headers=admin_h, json={"price": 5}).status_code == 400


def test_delete_hides_items_with_history(client, admin_h, student_h, menu):
    client.post("/api/orders", headers=student_h, json={"items": [{"menu_item_id": menu["Dosa"]["id"], "quantity": 1}]})
    r = client.delete(f"/api/admin/menu/{menu['Dosa']['id']}", headers=admin_h)
    assert r.get_json()["hidden"] is True
    r = client.delete(f"/api/admin/menu/{menu['Biryani']['id']}", headers=admin_h)
    assert r.get_json()["deleted"] is True
    assert len(client.get("/api/admin/menu", headers=admin_h).get_json()["items"]) == 2
