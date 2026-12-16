def test_create_flag_returns_201_and_the_flag(client):
    response = client.post("/flags", json={"key": "new_checkout", "rollout_percentage": 20})

    assert response.status_code == 201
    body = response.json()
    assert body["key"] == "new_checkout"
    assert body["rollout_percentage"] == 20
    assert body["enabled"] is False
    assert body["rules"] == []
    assert "id" in body

def test_create_flag_with_rules(client):
    payload = {
        "key": "new_checkout",
        "rules": [
            {"attribute": "country", "operator": "equals", "value": "BD"},
            {"attribute": "beta_tester", "operator": "equals", "value": True}
        ]
    }

    response = client.post("/flags", json=payload)

    assert response.status_code == 201
    body = response.json()
    assert body["rules"] == payload["rules"]
    assert body["enabled"] is False
    assert "id" in body

def test_rule_in_operator_requires_a_list(client):
    payload = {
        "key": "new_checkout",
        "rules": [{"attribute": "country", "operator": "in", "value": "BD"},
            {"attribute": "beta_tester", "operator": "equals", "value": True}],
    }

    response = client.post("/flags", json=payload)
    assert response.status_code == 422
    errors = response.json()["detail"]
    assert len(errors) == 1
    assert errors[0]["loc"] == ["body", "rules", 0]
    assert "needs a list" in errors[0]["msg"]

def test_rule_equals_operator_rejects_a_list(client):
    payload = {
        "key": "new_checkout",
        "rules": [{"attribute": "country", "operator": "equals", "value": ["BD", "IN"]}],
    }

    response = client.post("/flags", json=payload)

    assert response.status_code == 422
    errors = response.json()["detail"]
    assert len(errors) == 1
    assert errors[0]["loc"] == ["body", "rules", 0]
    assert "not a list" in errors[0]["msg"]

def test_rule_in_operator_accepts_a_list(client):
    payload = {
        "key": "new_checkout",
        "rules": [{"attribute": "country", "operator": "in", "value": ["BD", "IN"]}],
    }

    response = client.post("/flags", json=payload)

    assert response.status_code == 201
    assert response.json()["rules"] == payload["rules"]