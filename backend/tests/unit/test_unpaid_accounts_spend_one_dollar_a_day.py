"""An account that has paid nothing spends at most USD 1 of LLM a day (2026-11-28).

Owner rule, carried by the Observatory remediation lane (CEO request abab6d00). Before
it, `_no_plan()` carried a daily dollar ceiling of 0, which in this service means
*unlimited*, and `UsageService.check_token_budget` dropped the dollar ceiling entirely
when it could not read the subscription. On the hosted service (billing on) every call
runs on the operator's key, so both meant unlimited spend on someone else's account.

Scope, on purpose: billing ON only. A self-hosted install (billing off) pays its own
provider and nobody sold it a ceiling.
"""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest

from app.config import Settings
from app.services.entitlement_service import EntitlementService, unpaid_daily_cost_limit_usd
from app.services.usage_service import UsageService


def _sub(status: str, plan_id: str = "base"):
    return SimpleNamespace(
        status=status, plan_id=plan_id, cancel_at_period_end=False, current_period_end=None
    )


def _plan(daily_usd: float = 30.0):
    return SimpleNamespace(
        id="base",
        name="Base",
        daily_cost_limit_usd=daily_usd,
        monthly_cost_limit_usd=900.0,
        daily_token_limit=40_000_000,
        monthly_token_limit=120_000_000,
        max_connections=0,
        max_projects=0,
        max_index_bytes=0,
        seats=1,
    )


def _settings(**over):
    base = dict(
        billing_enabled=True,
        no_plan_daily_cost_limit_usd=1.0,
        trial_daily_cost_limit_usd=1.0,
        user_daily_token_limit=0,
        user_monthly_token_limit=0,
    )
    base.update(over)
    return SimpleNamespace(**base)


async def _entitlements(sub, plan=None, **over):
    svc = EntitlementService()
    with (
        patch("app.services.entitlement_service.settings", _settings(**over)),
        patch.object(svc, "get_subscription", AsyncMock(return_value=sub)),
        patch.object(svc, "get_plan", AsyncMock(return_value=plan)),
    ):
        return await svc.get_entitlements(AsyncMock(), "u1")


class TestNoPlan:
    @pytest.mark.asyncio
    async def test_no_subscription_spends_one_dollar_a_day(self) -> None:
        ent = await _entitlements(None)
        assert ent.daily_cost_limit_usd == 1.0

    @pytest.mark.asyncio
    @pytest.mark.parametrize("status", ["canceled", "unpaid", "incomplete"])
    async def test_a_dead_subscription_is_unpaid_too(self, status) -> None:
        ent = await _entitlements(_sub(status))
        assert ent.daily_cost_limit_usd == 1.0

    @pytest.mark.asyncio
    async def test_a_plan_the_catalogue_lost_is_unpaid_too(self) -> None:
        ent = await _entitlements(_sub("active"), plan=None)
        assert ent.daily_cost_limit_usd == 1.0

    @pytest.mark.asyncio
    async def test_self_hosted_billing_off_is_untouched(self) -> None:
        ent = await _entitlements(None, billing_enabled=False)
        assert ent.daily_cost_limit_usd == 0.0

    @pytest.mark.asyncio
    async def test_zero_switches_the_ceiling_off(self) -> None:
        ent = await _entitlements(None, no_plan_daily_cost_limit_usd=0.0)
        assert ent.daily_cost_limit_usd == 0.0

    def test_the_helper_agrees_with_the_setting(self) -> None:
        with patch("app.services.entitlement_service.settings", _settings()):
            assert unpaid_daily_cost_limit_usd() == 1.0
        with patch("app.services.entitlement_service.settings", _settings(billing_enabled=False)):
            assert unpaid_daily_cost_limit_usd() == 0.0


class TestTrial:
    @pytest.mark.asyncio
    async def test_a_trial_spends_one_dollar_a_day_not_its_plans_thirty(self) -> None:
        ent = await _entitlements(_sub("trialing"), plan=_plan(30.0))
        assert ent.daily_cost_limit_usd == 1.0
        assert ent.monthly_cost_limit_usd == 900.0

    @pytest.mark.asyncio
    async def test_a_trial_never_gets_more_than_its_plan(self) -> None:
        ent = await _entitlements(_sub("trialing"), plan=_plan(0.5))
        assert ent.daily_cost_limit_usd == 0.5

    @pytest.mark.asyncio
    async def test_a_paid_subscription_keeps_what_it_bought(self) -> None:
        ent = await _entitlements(_sub("active"), plan=_plan(30.0))
        assert ent.daily_cost_limit_usd == 30.0


class TestLookupFailure:
    @pytest.mark.asyncio
    async def test_an_unreadable_subscription_is_treated_as_unpaid(self) -> None:
        svc = UsageService()
        check = AsyncMock(return_value={})
        with (
            patch("app.services.entitlement_service.settings", _settings()),
            patch("app.config.settings", _settings()),
            patch(
                "app.services.entitlement_service.EntitlementService.effective_token_limits",
                AsyncMock(side_effect=RuntimeError("db down")),
            ),
            patch.object(svc, "check_budget", check),
        ):
            assert await svc.check_token_budget(AsyncMock(), "u1") is None
        assert check.await_args.kwargs["daily_cost_limit"] == 1.0


def test_a_negative_ceiling_refuses_to_boot() -> None:
    with pytest.raises(ValueError, match="NO_PLAN_DAILY_COST_LIMIT_USD"):
        Settings(no_plan_daily_cost_limit_usd=-1)
    with pytest.raises(ValueError, match="TRIAL_DAILY_COST_LIMIT_USD"):
        Settings(trial_daily_cost_limit_usd=-0.5)
