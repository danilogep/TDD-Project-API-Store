"""Contratos de catálogo: dados inválidos, páginas e concorrência no Mongo real."""

import asyncio
from datetime import UTC, datetime

import pytest

from store.models.product import ProductModel


@pytest.mark.parametrize(
    "field,value",
    [
        ("name", "   "),
        ("name", "x" * 161),
        ("quantity", -1),
        ("quantity", 1.5),
        ("quantity", True),
        ("price", -0.01),
        ("status", "inventado"),
        ("campo_extra", "não aceito"),
    ],
)
async def test_reject_invalid_product_before_persisting(
    client, db_client, produto_payload, field, value
):
    response = await client.post("/products/", json=produto_payload(**{field: value}))
    assert response.status_code == 422
    assert await db_client.products.count_documents({}) == 0


async def test_bounded_stable_pages_and_filters(client, db_client):
    models = [
        ProductModel(
            name=f"Produto {i}",
            quantity=10,
            price=i * 10,
            status="available",
            created_at=datetime(2026, 1, i + 1, tzinfo=UTC),
        ).model_dump()
        for i in range(7)
    ]
    await db_client.products.insert_many(models[::-1])
    first = await client.get("/products/?limit=3&offset=0")
    second = await client.get("/products/?limit=3&offset=3")
    assert [p["name"] for p in first.json()] == ["Produto 0", "Produto 1", "Produto 2"]
    assert [p["name"] for p in second.json()] == ["Produto 3", "Produto 4", "Produto 5"]
    assert not {p["uuid"] for p in first.json()} & {p["uuid"] for p in second.json()}
    assert (await client.get("/products/?limit=101")).status_code == 422
    assert (await client.get("/products/?offset=-1")).status_code == 422
    assert (await client.get("/products/?price_min=50&price_max=10")).status_code == 422
    assert len((await client.get("/products/?price_min=10&price_max=50&limit=2")).json()) == 2


async def test_repeated_noop_update_remains_successful(client, produto_payload):
    product = (await client.post("/products/", json=produto_payload())).json()
    update = {"price": 100, "updated_at": "2026-01-01T00:00:00Z"}
    for _ in range(2):
        response = await client.put(f"/products/{product['uuid']}", json=update)
        assert response.status_code == 200
        assert response.json()["price"] == 100


async def test_competing_stock_decrements_never_oversell(client, db_client, produto_payload):
    product = (await client.post("/products/", json=produto_payload(quantity=5))).json()
    route = f"/products/{product['uuid']}/stock-adjustments"
    responses = await asyncio.gather(*(client.post(route, json={"delta": -1}) for _ in range(12)))
    assert sum(r.status_code == 200 for r in responses) == 5
    assert sum(r.status_code == 409 for r in responses) == 7
    assert (await client.get(f"/products/{product['uuid']}")).json()["quantity"] == 0
    assert (await client.post(route, json={"delta": 3})).json()["quantity"] == 3
    assert (await client.post(route, json={"delta": 0})).status_code == 422
    assert (
        await client.post(
            "/products/00000000-0000-4000-8000-000000000000/stock-adjustments", json={"delta": -1}
        )
    ).status_code == 404


async def test_empty_update_and_nonfinite_price_are_rejected(client, produto_payload):
    product = (await client.post("/products/", json=produto_payload())).json()
    assert (await client.put(f"/products/{product['uuid']}", json={})).status_code == 422
    assert (
        await client.put(f"/products/{product['uuid']}", json={"quantity": None})
    ).status_code == 422
    response = await client.post(
        "/products/",
        content='{"name":"Teste","quantity":1,"price":NaN,"status":"available"}',
        headers={"Content-Type": "application/json"},
    )
    assert response.status_code == 422


async def test_database_failure_has_sanitized_service_response(client, monkeypatch):
    from pymongo.errors import PyMongoError

    from store.repositories.product import ProductRepository

    async def fail(*args, **kwargs):
        raise PyMongoError("credencial-interna-não-deve-vazar")

    monkeypatch.setattr(ProductRepository, "list", fail)
    response = await client.get("/products/")
    assert response.status_code == 503
    assert response.json() == {"detail": "Banco temporariamente indisponível."}
    assert response.headers["retry-after"] == "5"
