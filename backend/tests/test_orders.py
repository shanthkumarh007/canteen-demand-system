def _order(client, h, lines):
    return client.post("/api/orders", headers=h, json={"items": lines})


def test_place_order_prices_come_from_the_menu(client, student_h, menu):
    r = _order(client, student_h, [{"menu_item_id": menu["Dosa"]["id"], "quantity": 2, "unit_price": 1},
                                   {"menu_item_id": menu["Tea"]["id"], "quantity": 1},
                                   {"menu_item_id": menu["Dosa"]["id"], "quantity": 1}])
    assert r.status_code == 201
    o = r.get_json()["order"]
    assert o["status"] == "pending" and o["total_amount"] == 3 * 40 + 12
    dosa = next(i for i in o["items"] if i["item_name"] == "Dosa")
    assert dosa["quantity"] == 3 and dosa["line_total"] == 120 and len(o["items"]) == 2   # same item merged
    assert o["created_at"].endswith("Z")


def test_order_validation(client, admin_h, student_h, menu):
    dosa = menu["Dosa"]["id"]
    assert _order(client, student_h, []).status_code == 400
    assert _order(client, student_h, [{"menu_item_id": dosa, "quantity": 0}]).status_code == 400
    assert _order(client, student_h, [{"menu_item_id": dosa, "quantity": 1.5}]).status_code == 400
    assert _order(client, student_h, [{"menu_item_id": dosa, "quantity": 21}]).status_code == 400
    assert _order(client, student_h, [{"menu_item_id": "nope", "quantity": 1}]).status_code == 400
    client.put(f"/api/admin/menu/{dosa}", headers=admin_h, json={"is_available": False})
    r = _order(client, student_h, [{"menu_item_id": dosa, "quantity": 1}])
    assert r.status_code == 409 and "Dosa" in r.get_json()["error"]
    assert client.post("/api/orders", json={"items": []}).status_code == 401


def test_students_see_and_cancel_only_their_own(client, student_h, menu):
    oid = _order(client, student_h, [{"menu_item_id": menu["Tea"]["id"], "quantity": 1}]).get_json()["order"]["id"]
    other = client.post("/api/auth/register", json={"name": "B", "email": "b@test.local", "password": "secret1"})
    other_h = {"Authorization": f"Bearer {other.get_json()['token']}"}
    assert client.get(f"/api/orders/{oid}", headers=other_h).status_code == 404
    assert client.post(f"/api/orders/{oid}/cancel", headers=other_h).status_code == 409
    assert client.get("/api/orders/mine", headers=other_h).get_json()["orders"] == []
    assert len(client.get("/api/orders/mine", headers=student_h).get_json()["orders"]) == 1
    r = client.post(f"/api/orders/{oid}/cancel", headers=student_h)
    assert r.get_json()["order"]["status"] == "cancelled"


def test_admin_status_flow(client, admin_h, student_h, menu):
    oid = _order(client, student_h, [{"menu_item_id": menu["Tea"]["id"], "quantity": 1}]).get_json()["order"]["id"]
    url = f"/api/admin/orders/{oid}/status"
    assert client.patch(url, headers=admin_h, json={"status": "ready"}).status_code == 409   # can't skip a step
    for s in ("in_preparation", "ready", "delivered"):
        r = client.patch(url, headers=admin_h, json={"status": s})
        assert r.status_code == 200 and r.get_json()["order"]["status"] == s
    assert client.patch(url, headers=admin_h, json={"status": "cancelled"}).status_code == 409
    assert client.post(f"/api/orders/{oid}/cancel", headers=student_h).status_code == 409
    assert client.patch(url, headers=student_h, json={"status": "ready"}).status_code == 403
    listed = client.get("/api/admin/orders?status=delivered", headers=admin_h).get_json()["orders"]
    assert [o["id"] for o in listed] == [oid] and listed[0]["customer"]["email"] == "student@test.local"


def test_dashboard_counts_todays_orders(client, admin_h, student_h, menu):
    _order(client, student_h, [{"menu_item_id": menu["Biryani"]["id"], "quantity": 2}])
    t = client.get("/api/admin/dashboard", headers=admin_h).get_json()["today"]
    assert t["orders"] == 1 and t["revenue"] == 180 and t["open_orders"] == 1
    assert t["items_sold"] == [{"item_name": "Biryani", "quantity": 2}]
