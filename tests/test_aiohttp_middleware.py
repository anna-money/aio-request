import prometheus_client as prom
from aiohttp.test_utils import TestClient

import aio_request
from tests.conftest import ClientFactory


async def test_success(client: ClientFactory) -> None:
    response_ctx = client().request(
        aio_request.get("?delay=1"),
        deadline=aio_request.Deadline.from_timeout(1.5),
        strategy=aio_request.single_attempt_strategy(),
    )
    async with response_ctx as response:
        assert response.status == 200


async def test_not_enough_timeout(client: ClientFactory) -> None:
    response_ctx = client().request(
        aio_request.get("?delay=1"),
        deadline=aio_request.Deadline.from_timeout(0.5),
        strategy=aio_request.single_attempt_strategy(),
    )
    async with response_ctx as response:
        assert response.status == 408


async def test_expired_budget(client: ClientFactory) -> None:
    response_ctx = client().request(
        aio_request.get("?delay=1"),
        deadline=aio_request.Deadline.from_timeout(0),
        strategy=aio_request.single_attempt_strategy(),
    )
    async with response_ctx as response:
        assert response.status == 408


async def test_low_timeout_threshold(client: ClientFactory) -> None:
    response_ctx = client().request(
        aio_request.get("?delay=1"),
        deadline=aio_request.Deadline.from_timeout(0.005),
        strategy=aio_request.single_attempt_strategy(),
    )
    async with response_ctx as response:
        assert response.status == 408


async def test_func_handler_timeout(client: ClientFactory) -> None:
    deadline = aio_request.Deadline.from_timeout(1)
    response_ctx = client(emit_system_headers=False).request(
        aio_request.get("with_timeout?delay=1"),
        deadline=deadline,
        strategy=aio_request.single_attempt_strategy(),
    )
    async with response_ctx as response:
        assert response.status == 408
        assert not deadline.expired


async def test_view_handler_timeout(client: ClientFactory) -> None:
    deadline = aio_request.Deadline.from_timeout(1)
    response_ctx = client(emit_system_headers=False).request(
        aio_request.get("view_with_timeout?delay=1"),
        deadline=deadline,
        strategy=aio_request.single_attempt_strategy(),
    )
    async with response_ctx as response:
        assert response.status == 408
        assert not deadline.expired


async def test_func_handler_timeout_priority(client: ClientFactory) -> None:
    deadline = aio_request.Deadline.from_timeout(1)
    response_ctx = client().request(
        aio_request.get("with_timeout?delay=0.5"),
        deadline=deadline,
        strategy=aio_request.single_attempt_strategy(),
    )
    async with response_ctx as response:
        assert response.status == 200
        assert not deadline.expired


async def test_view_handler_timeout_priority(client: ClientFactory) -> None:
    deadline = aio_request.Deadline.from_timeout(1)
    response_ctx = client().request(
        aio_request.get("view_with_timeout?delay=0.5"),
        deadline=deadline,
        strategy=aio_request.single_attempt_strategy(),
    )
    async with response_ctx as response:
        assert response.status == 200
        assert not deadline.expired


async def test_requests_without_a_route_share_one_path_label(server: TestClient) -> None:
    headers = {"X-Service-Name": "scanner"}
    for path in ("/.env", "/wp-login.php", "/admin/config.json"):
        await server.get(path, headers=headers)
    await server.post("/view_with_timeout", headers=headers)
    await server.get("/view_with_timeout", headers=headers)

    [metric] = [metric for metric in prom.REGISTRY.collect() if metric.name == "aio_request_server_latency"]
    assert {
        (sample.labels["request_method"], sample.labels["request_path"], sample.labels["response_status"]): sample.value
        for sample in metric.samples
        if sample.name.endswith("_count") and sample.labels["request_client"] == "scanner"
    } == {
        ("GET", "<unmatched>", "404"): 3,
        ("POST", "<unmatched>", "405"): 1,
        ("GET", "/view_with_timeout", "200"): 1,
    }
