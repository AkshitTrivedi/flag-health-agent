"""Async Flagsmith Management REST API v1 client with retry & safety guards."""

from __future__ import annotations

import asyncio
import re
from typing import Any, Self
from urllib.parse import quote

import httpx

from checks.models import ExperimentConfig, MetricConfig, MultivariateOption

_FORBIDDEN_ENDPOINT_RE = re.compile(r"/(?:start|launch|complete)(?:/|$)", re.IGNORECASE)


class FlagsmithAPIError(Exception):
    """Typed error raised on Flagsmith HTTP, timeout, or payload failures."""

    def __init__(self, status_code: int | None, message: str) -> None:
        self.status_code = status_code
        self.message = message
        prefix = (
            f"Flagsmith API error ({status_code})"
            if status_code is not None
            else "Flagsmith API error"
        )
        super().__init__(f"{prefix}: {message}")


def _extract_error_detail(response: httpx.Response) -> str:
    detail = ""
    try:
        payload = response.json()
    except ValueError:
        payload = None

    if isinstance(payload, dict):
        for key in ("detail", "message", "error"):
            val = payload.get(key)
            if val:
                detail = str(val)
                break
        if not detail and payload:
            detail = str(payload)
    elif payload is not None:
        detail = str(payload)

    if not detail:
        detail = response.text.strip() or response.reason_phrase or "Request failed"

    code_str = str(response.status_code)
    return detail if code_str in detail else f"HTTP {code_str}: {detail}"


def _unwrap_list(payload: Any) -> list[dict[str, Any]]:
    if isinstance(payload, dict) and isinstance(payload.get("results"), list):
        return [item for item in payload["results"] if isinstance(item, dict)]
    if isinstance(payload, list):
        return [item for item in payload if isinstance(item, dict)]
    raise FlagsmithAPIError(None, "Unexpected list payload format from Flagsmith API")


class FlagsmithClient:
    """Async REST v1 client for reading Flagsmith experiments/flags and safe mutations."""

    def __init__(
        self,
        api_token: str,
        base_url: str = "https://api.flagsmith.com/api/v1",
        timeout: float = 10.0,
        transport: httpx.AsyncBaseTransport | None = None,
        *,
        auth_scheme: str | None = None,
        max_retries: int = 2,
        backoff_base_seconds: float = 0.01,
    ) -> None:
        self.api_token = api_token
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self._transport = transport
        self._max_retries = max(0, max_retries)
        self._backoff_base_seconds = max(0.0, backoff_base_seconds)

        if auth_scheme:
            scheme = auth_scheme.strip()
        elif api_token.startswith(("fs.", "ser.")):
            scheme = "Api-Key"
        else:
            scheme = "Token"

        self._headers = {
            "Authorization": f"{scheme} {api_token}",
            "Accept": "application/json",
        }
        self._client: httpx.AsyncClient | None = None
        self._metric_cache: dict[tuple[str, str], dict[str, Any]] = {}

    async def __aenter__(self) -> Self:
        self._get_client()
        return self

    async def __aexit__(self, *_exc: object) -> None:
        await self.aclose()

    def _get_client(self) -> httpx.AsyncClient:
        if self._client is None or self._client.is_closed:
            kwargs: dict[str, Any] = {
                "base_url": self.base_url,
                "headers": self._headers,
                "timeout": self.timeout,
            }
            if self._transport is not None:
                kwargs["transport"] = self._transport
            self._client = httpx.AsyncClient(**kwargs)
        return self._client

    async def aclose(self) -> None:
        """Close the underlying httpx AsyncClient if open."""
        if self._client is not None and not self._client.is_closed:
            await self._client.aclose()
        self._client = None

    @staticmethod
    def assert_action_allowed(action_type: str) -> None:
        """Hard safety guard: refuse any action that starts or launches experiments."""
        normalized = action_type.strip().lower()
        if (
            "start" in normalized
            or "launch" in normalized
            or normalized in {"complete_experiment", "activate_experiment"}
        ):
            raise PermissionError(
                f"Action '{action_type}' is forbidden: experiments must only be started or "
                "launched manually by a human in Flagsmith."
            )

    async def _request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, str] | None = None,
        json_body: dict[str, Any] | None = None,
    ) -> Any:
        if _FORBIDDEN_ENDPOINT_RE.search(path):
            raise PermissionError(
                f"Endpoint '{path}' is forbidden: experiment lifecycle start/complete calls are disabled."
            )

        client = self._get_client()
        attempts = self._max_retries + 1

        for attempt in range(attempts):
            try:
                response = await client.request(
                    method,
                    path,
                    params=params,
                    json=json_body,
                )
            except httpx.TimeoutException as exc:
                raise FlagsmithAPIError(None, f"Request timed out: {exc}") from exc
            except httpx.RequestError as exc:
                raise FlagsmithAPIError(None, f"Request failed: {exc}") from exc

            if response.status_code == 429 and attempt < self._max_retries:
                delay = self._backoff_base_seconds * (2**attempt)
                await asyncio.sleep(delay)
                continue

            if response.status_code >= 400:
                raise FlagsmithAPIError(
                    response.status_code, _extract_error_detail(response)
                )

            if not response.content:
                return None

            try:
                return response.json()
            except ValueError as exc:
                raise FlagsmithAPIError(
                    response.status_code, "Invalid JSON response from Flagsmith API"
                ) from exc

        raise FlagsmithAPIError(429, "Rate limit exceeded after retries")

    async def _get_experiment_metric(
        self, environment_key: str, metric_id: int | str
    ) -> dict[str, Any] | None:
        cache_key = (environment_key, str(metric_id))
        if cache_key in self._metric_cache:
            return self._metric_cache[cache_key]

        env_seg = quote(str(environment_key), safe="")
        metric_seg = quote(str(metric_id), safe="")
        try:
            data = await self._request(
                "GET", f"/environments/{env_seg}/experiment-metrics/{metric_seg}/"
            )
        except FlagsmithAPIError as exc:
            if exc.status_code == 404:
                return None
            raise

        if isinstance(data, dict):
            self._metric_cache[cache_key] = data
            return data
        return None

    async def load_experiment_config(
        self, environment_key: str, experiment_identifier: str | int
    ) -> ExperimentConfig:
        """Fetch an experiment by ID or exact name and hydrate metric event names."""
        env_seg = quote(str(environment_key), safe="")
        payload = await self._request("GET", f"/environments/{env_seg}/experiments/")
        experiments = _unwrap_list(payload)

        matched: dict[str, Any] | None = None
        if isinstance(experiment_identifier, int):
            matched = next(
                (item for item in experiments if item.get("id") == experiment_identifier),
                None,
            )
        else:
            target = str(experiment_identifier)
            matched = next(
                (item for item in experiments if item.get("name") == target),
                None,
            )
            if matched is None:
                matched = next(
                    (
                        item
                        for item in experiments
                        if item.get("id") is not None and str(item.get("id")) == target
                    ),
                    None,
                )

        if matched is None:
            raise FlagsmithAPIError(
                404,
                f"Experiment '{experiment_identifier}' not found in environment '{environment_key}'.",
            )

        feature = matched.get("feature") or {}
        options = [
            MultivariateOption(
                id=opt.get("id"),
                value="" if opt.get("value") is None else str(opt.get("value")),
                default_percentage_allocation=float(
                    opt.get("default_percentage_allocation") or 0.0
                ),
                key=opt.get("key"),
            )
            for opt in (feature.get("multivariate_options") or [])
            if isinstance(opt, dict)
        ]

        metrics: list[MetricConfig] = []
        for entry in matched.get("metrics") or []:
            if not isinstance(entry, dict):
                continue
            metric_id = entry.get("metric")
            metric_detail: dict[str, Any] = {}
            if metric_id is not None:
                fetched = await self._get_experiment_metric(environment_key, metric_id)
                if fetched is not None:
                    metric_detail = fetched

            definition = metric_detail.get("definition")
            event_from_def = (
                definition.get("event") if isinstance(definition, dict) else None
            )
            event_name = (
                event_from_def
                or entry.get("metric_name")
                or metric_detail.get("name")
                or ""
            )
            metric_name = (
                entry.get("metric_name")
                or metric_detail.get("name")
                or event_name
            )
            aggregation = (
                entry.get("aggregation")
                or metric_detail.get("aggregation")
                or "occurrence"
            )
            direction = (
                entry.get("direction")
                or entry.get("expected_direction")
                or metric_detail.get("direction")
                or "increase"
            )
            metrics.append(
                MetricConfig(
                    id=metric_detail.get("id") or metric_id or entry.get("id"),
                    name=str(metric_name),
                    event_name=str(event_name),
                    aggregation=str(aggregation),
                    direction=str(direction),
                )
            )

        return ExperimentConfig(
            id=matched.get("id"),
            name=str(matched.get("name") or ""),
            feature_name=str(feature.get("name") or ""),
            hypothesis=str(matched.get("hypothesis") or ""),
            status=str(matched.get("status") or "draft"),
            metrics=metrics,
            multivariate_options=options,
        )

    async def get_experiment_exposures(
        self, environment_key: str, experiment_id: int | str
    ) -> dict[str, Any] | None:
        """Fetch Flagsmith exposure timeseries payload (or None if not yet recorded)."""
        env_seg = quote(str(environment_key), safe="")
        exp_seg = quote(str(experiment_id), safe="")
        data = await self._request(
            "GET", f"/environments/{env_seg}/experiments/{exp_seg}/exposures/"
        )
        if isinstance(data, dict):
            if "exposures" in data:
                exposures = data["exposures"]
                return exposures if isinstance(exposures, dict) else None
            return data if data else None
        return None

    async def get_experiment_results(
        self, environment_key: str, experiment_id: int | str
    ) -> dict[str, Any] | None:
        """Fetch Flagsmith statistical experiment results payload (or None if unavailable)."""
        env_seg = quote(str(environment_key), safe="")
        exp_seg = quote(str(experiment_id), safe="")
        data = await self._request(
            "GET", f"/environments/{env_seg}/experiments/{exp_seg}/results/"
        )
        if isinstance(data, dict):
            if "results" in data:
                results = data["results"]
                return results if isinstance(results, dict) else None
            return data if data else None
        return None

    async def list_project_features(self, project_id: int | str) -> list[dict[str, Any]]:
        """List all feature flags configured in a Flagsmith project."""
        proj_seg = quote(str(project_id), safe="")
        data = await self._request("GET", f"/projects/{proj_seg}/features/")
        return _unwrap_list(data)

    async def list_environment_feature_states(
        self, environment_key: str, feature_id: int | str | None = None
    ) -> list[dict[str, Any]]:
        """List feature states in an environment, optionally filtered by feature ID."""
        env_seg = quote(str(environment_key), safe="")
        params = {"feature": str(feature_id)} if feature_id is not None else None
        data = await self._request(
            "GET", f"/environments/{env_seg}/featurestates/", params=params
        )
        return _unwrap_list(data)

    async def patch_experiment_hypothesis(
        self, environment_key: str, experiment_id: int | str, hypothesis: str
    ) -> dict[str, Any]:
        """Update only an experiment's hypothesis text (never lifecycle status)."""
        self.assert_action_allowed("update_hypothesis")
        env_seg = quote(str(environment_key), safe="")
        exp_seg = quote(str(experiment_id), safe="")
        data = await self._request(
            "PATCH",
            f"/environments/{env_seg}/experiments/{exp_seg}/",
            json_body={"hypothesis": hypothesis},
        )
        return data if isinstance(data, dict) else {}

    async def archive_feature(
        self, project_id: int | str, feature_id: int | str
    ) -> dict[str, Any]:
        """Archive a stale feature flag in Flagsmith."""
        self.assert_action_allowed("archive_flag")
        proj_seg = quote(str(project_id), safe="")
        feat_seg = quote(str(feature_id), safe="")
        data = await self._request(
            "PATCH",
            f"/projects/{proj_seg}/features/{feat_seg}/",
            json_body={"is_archived": True},
        )
        return data if isinstance(data, dict) else {}
