"""TDD (RED): Unit tests for async Flagsmith REST API v1 client (mocked via respx)."""

from __future__ import annotations

import httpx
import pytest
import respx

from checks.models import ExperimentConfig
from flagsmith_client import FlagsmithAPIError, FlagsmithClient


def _sample_experiments_payload() -> dict[str, object]:
    return {
        "results": [
            {
                "id": 101,
                "name": "signup-button-test",
                "hypothesis": "Changing CTA copy increases signup_completed by +5% within 14 days.",
                "status": "draft",
                "feature": {
                    "id": 7,
                    "name": "signup_cta_copy",
                    "type": "MULTIVARIATE",
                    "multivariate_options": [
                        {
                            "id": 11,
                            "value": "Get started",
                            "default_percentage_allocation": 50,
                            "key": "control",
                        },
                        {
                            "id": 12,
                            "value": "Start free trial",
                            "default_percentage_allocation": 50,
                            "key": "trial_copy",
                        },
                    ],
                },
                "metrics": [
                    {
                        "id": 501,
                        "metric": 55,
                        "metric_name": "Signup Completed",
                        "aggregation": "occurrence",
                        "direction": "increase",
                        "expected_direction": "increase",
                    },
                    {
                        "id": 502,
                        "metric": 55,
                        "metric_name": "Signup Completed Copy",
                        "aggregation": "occurrence",
                        "direction": "increase",
                        "expected_direction": "increase",
                    },
                ],
            }
        ]
    }


@respx.mock
async def test_auth_header_scheme_selection_and_override() -> None:
    route = respx.get("https://api.flagsmith.com/api/v1/projects/1/features/").mock(
        return_value=httpx.Response(200, json={"results": []})
    )

    client_token = FlagsmithClient(api_token="pat_regular_token")
    await client_token.list_project_features(1)
    assert route.calls[0].request.headers["Authorization"] == "Token pat_regular_token"
    await client_token.aclose()

    client_fs = FlagsmithClient(api_token="fs.secret_key")
    await client_fs.list_project_features(1)
    assert route.calls[1].request.headers["Authorization"] == "Api-Key fs.secret_key"
    await client_fs.aclose()

    client_ser = FlagsmithClient(api_token="ser.server_key")
    await client_ser.list_project_features(1)
    assert route.calls[2].request.headers["Authorization"] == "Api-Key ser.server_key"
    await client_ser.aclose()

    client_override = FlagsmithClient(api_token="custom_key", auth_scheme="Api-Key")
    await client_override.list_project_features(1)
    assert route.calls[3].request.headers["Authorization"] == "Api-Key custom_key"
    await client_override.aclose()


@respx.mock
async def test_load_experiment_config_resolves_metric_events_and_deduplicates_fetches() -> None:
    respx.get("https://api.flagsmith.com/api/v1/environments/env_1/experiments/").mock(
        return_value=httpx.Response(200, json=_sample_experiments_payload())
    )
    metric_route = respx.get(
        "https://api.flagsmith.com/api/v1/environments/env_1/experiment-metrics/55/"
    ).mock(
        return_value=httpx.Response(
            200,
            json={
                "id": 55,
                "name": "Signup Completed",
                "aggregation": "occurrence",
                "direction": "increase",
                "definition": {"version": 1, "event": "signup_completed"},
            },
        )
    )

    async with FlagsmithClient(api_token="pat_123") as client:
        exp_by_name = await client.load_experiment_config("env_1", "signup-button-test")
        exp_by_id = await client.load_experiment_config("env_1", 101)

    assert isinstance(exp_by_name, ExperimentConfig)
    assert exp_by_name.id == 101
    assert exp_by_name.name == "signup-button-test"
    assert exp_by_name.feature_name == "signup_cta_copy"
    assert exp_by_name.status == "draft"
    assert len(exp_by_name.multivariate_options) == 2
    assert exp_by_name.multivariate_options[1].key == "trial_copy"
    assert exp_by_name.metrics[0].event_name == "signup_completed"
    assert exp_by_name.metrics[1].event_name == "signup_completed"
    assert exp_by_id.name == "signup-button-test"
    # Metric 55 appeared twice in the experiment and across 2 calls -> fetched only once.
    assert metric_route.call_count == 1


@respx.mock
async def test_load_experiment_config_list_payload_falls_back_to_metric_name() -> None:
    respx.get("https://api.flagsmith.com/api/v1/environments/env_2/experiments/").mock(
        return_value=httpx.Response(
            200,
            json=[
                {
                    "id": 202,
                    "name": "checkout-test",
                    "hypothesis": "",
                    "status": "running",
                    "feature": {"id": 9, "name": "checkout_flow", "multivariate_options": []},
                    "metrics": [
                        {
                            "id": 1,
                            "metric": 99,
                            "metric_name": "checkout_started",
                            "aggregation": "sum",
                            "direction": "increase",
                        }
                    ],
                }
            ],
        )
    )
    respx.get(
        "https://api.flagsmith.com/api/v1/environments/env_2/experiment-metrics/99/"
    ).mock(
        return_value=httpx.Response(
            200,
            json={"id": 99, "name": "Checkout Started", "definition": {}},
        )
    )

    async with FlagsmithClient(api_token="pat_123") as client:
        exp = await client.load_experiment_config("env_2", "202")

    assert exp.id == 202
    assert exp.metrics[0].event_name == "checkout_started"
    assert exp.metrics[0].aggregation == "sum"


@respx.mock
async def test_load_experiment_config_not_found_raises_flagsmith_api_error() -> None:
    respx.get("https://api.flagsmith.com/api/v1/environments/env_1/experiments/").mock(
        return_value=httpx.Response(200, json={"results": []})
    )

    async with FlagsmithClient(api_token="pat_123") as client:
        with pytest.raises(FlagsmithAPIError) as exc_info:
            await client.load_experiment_config("env_1", "missing-exp")

    assert exc_info.value.status_code == 404


@respx.mock
async def test_retries_on_429_and_succeeds_on_third_attempt() -> None:
    route = respx.get("https://api.flagsmith.com/api/v1/projects/42/features/").mock(
        side_effect=[
            httpx.Response(429, json={"detail": "Rate limit exceeded"}),
            httpx.Response(429, json={"detail": "Rate limit exceeded"}),
            httpx.Response(200, json={"results": [{"id": 7, "name": "signup_cta_copy"}]}),
        ]
    )

    async with FlagsmithClient(api_token="pat_123") as client:
        features = await client.list_project_features(42)

    assert route.call_count == 3
    assert features == [{"id": 7, "name": "signup_cta_copy"}]


@respx.mock
async def test_429_exhausted_raises_flagsmith_api_error() -> None:
    route = respx.get("https://api.flagsmith.com/api/v1/projects/42/features/").mock(
        side_effect=[
            httpx.Response(429, json={"detail": "Rate limit"}),
            httpx.Response(429, json={"detail": "Rate limit"}),
            httpx.Response(429, json={"detail": "Rate limit"}),
        ]
    )

    async with FlagsmithClient(api_token="pat_123") as client:
        with pytest.raises(FlagsmithAPIError) as exc_info:
            await client.list_project_features(42)

    assert route.call_count == 3
    assert exc_info.value.status_code == 429


@pytest.mark.parametrize("status_code", [401, 403, 404, 500])
@respx.mock
async def test_http_errors_raise_typed_flagsmith_api_error(status_code: int) -> None:
    respx.get("https://api.flagsmith.com/api/v1/projects/42/features/").mock(
        return_value=httpx.Response(status_code, json={"detail": f"Error {status_code}"})
    )

    async with FlagsmithClient(api_token="pat_123") as client:
        with pytest.raises(FlagsmithAPIError) as exc_info:
            await client.list_project_features(42)

    assert exc_info.value.status_code == status_code
    assert str(status_code) in exc_info.value.message


@respx.mock
async def test_timeout_raises_flagsmith_api_error_with_none_status() -> None:
    respx.get("https://api.flagsmith.com/api/v1/projects/42/features/").mock(
        side_effect=httpx.ReadTimeout("timed out")
    )

    async with FlagsmithClient(api_token="pat_123", timeout=0.5) as client:
        with pytest.raises(FlagsmithAPIError) as exc_info:
            await client.list_project_features(42)

    assert exc_info.value.status_code is None
    assert "timed out" in exc_info.value.message.lower()


@respx.mock
async def test_get_exposures_and_results() -> None:
    respx.get(
        "https://api.flagsmith.com/api/v1/environments/env_1/experiments/101/exposures/"
    ).mock(
        side_effect=[
            httpx.Response(200, json={"exposures": None}),
            httpx.Response(
                200,
                json={
                    "exposures": {
                        "as_of": "2026-11-27T12:00:00Z",
                        "is_final": False,
                        "payload": {"excluded_identities": 4, "timeseries": [{"day": 1}]},
                    }
                },
            ),
        ]
    )
    respx.get(
        "https://api.flagsmith.com/api/v1/environments/env_1/experiments/101/results/"
    ).mock(
        return_value=httpx.Response(
            200,
            json={
                "results": {
                    "as_of": "2026-11-27T12:00:00Z",
                    "is_final": True,
                    "payload": {"srm_p_value": 0.42, "metrics": [{"name": "signup_completed"}]},
                }
            },
        )
    )

    async with FlagsmithClient(api_token="pat_123") as client:
        empty_exp = await client.get_experiment_exposures("env_1", 101)
        filled_exp = await client.get_experiment_exposures("env_1", 101)
        results = await client.get_experiment_results("env_1", 101)

    assert empty_exp is None
    assert filled_exp is not None
    assert filled_exp["payload"]["excluded_identities"] == 4
    assert results is not None
    assert results["is_final"] is True
    assert results["payload"]["srm_p_value"] == 0.42


@respx.mock
async def test_feature_states_patch_hypothesis_and_archive_feature() -> None:
    states_route = respx.get(
        "https://api.flagsmith.com/api/v1/environments/env_1/featurestates/"
    ).mock(
        return_value=httpx.Response(
            200,
            json={"results": [{"id": 1, "enabled": True, "feature_state_value": "v1"}]},
        )
    )
    patch_hyp_route = respx.patch(
        "https://api.flagsmith.com/api/v1/environments/env_1/experiments/101/"
    ).mock(
        return_value=httpx.Response(
            200,
            json={"id": 101, "hypothesis": "Boost conversion by +5% within 14 days."},
        )
    )
    archive_route = respx.patch(
        "https://api.flagsmith.com/api/v1/projects/42/features/7/"
    ).mock(
        return_value=httpx.Response(200, json={"id": 7, "is_archived": True})
    )

    async with FlagsmithClient(api_token="pat_123") as client:
        states = await client.list_environment_feature_states("env_1")
        filtered = await client.list_environment_feature_states("env_1", feature_id=7)
        hyp_res = await client.patch_experiment_hypothesis(
            "env_1", 101, "Boost conversion by +5% within 14 days."
        )
        arch_res = await client.archive_feature(42, 7)

    assert len(states) == 1
    assert len(filtered) == 1
    assert states_route.calls[1].request.url.params["feature"] == "7"
    assert patch_hyp_route.called
    assert patch_hyp_route.calls[0].request.content == b'{"hypothesis":"Boost conversion by +5% within 14 days."}'
    assert hyp_res["hypothesis"] == "Boost conversion by +5% within 14 days."
    assert archive_route.calls[0].request.content == b'{"is_archived":true}'
    assert arch_res["is_archived"] is True


def test_safety_guard_forbids_start_and_launch_actions() -> None:
    client = FlagsmithClient(api_token="pat_123")

    with pytest.raises(PermissionError):
        FlagsmithClient.assert_action_allowed("start_experiment")
    with pytest.raises(PermissionError):
        client.assert_action_allowed("launch_experiment")

    # Allowed mutations do not raise
    client.assert_action_allowed("update_hypothesis")
    client.assert_action_allowed("archive_flag")

    # Zero start/complete endpoints exposed on client
    assert not hasattr(client, "start_experiment")
    assert not hasattr(client, "launch_experiment")
    assert not hasattr(client, "complete_experiment")


async def test_custom_transport_and_base_url_are_respected() -> None:
    seen_urls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_urls.append(str(request.url))
        return httpx.Response(200, json={"results": [{"id": 3, "name": "demo_flag"}]})

    transport = httpx.MockTransport(handler)
    async with FlagsmithClient(
        api_token="pat_custom",
        base_url="https://flagsmith.internal.local/api/v1/",
        transport=transport,
    ) as client:
        features = await client.list_project_features(9)

    assert features == [{"id": 3, "name": "demo_flag"}]
    assert seen_urls == ["https://flagsmith.internal.local/api/v1/projects/9/features/"]
