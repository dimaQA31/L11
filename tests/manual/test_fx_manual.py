"""Перевірки тарифів, безкоштовних лімітів і валютної арифметики."""
import pytest

from app.engines import fx


@pytest.mark.parametrize(
    "tier, expected_spread",
    [("tier1", 1.5), ("tier2", 0.9), ("tier3", 0.5)],
)
def test_each_tier_uses_its_spread_above_allowance(tier, expected_spread):
    q = fx.quote(6000, "EUR", "EUR", tier)

    assert q.spread_pct == expected_spread


@pytest.mark.parametrize(
    "tier, amount",
    [("tier1", 500), ("tier2", 1000), ("tier3", 5000)],
)
def test_exact_tier_allowance_is_free(tier, amount):
    q = fx.quote(amount, "EUR", "EUR", tier)

    assert q.allowance_applied is True
    assert q.spread_pct == 0.0
    assert q.spread_amount == 0.0
    assert q.final_amount == amount


def test_tier2_one_cent_above_allowance_charges_full_amount():
    q = fx.quote(1000.01, "EUR", "EUR", "tier2")

    assert q.allowance_applied is False
    assert q.spread_pct == 0.9
    assert q.spread_amount == pytest.approx(9.00009)
    assert q.final_amount == pytest.approx(991.00991)


def test_previous_usage_counts_toward_tier2_allowance():
    q = fx.quote(200, "EUR", "EUR", "tier2", allowance_used_eur=900)

    assert q.allowance_applied is False
    assert q.spread_pct == 0.9
    assert q.spread_amount == pytest.approx(1.8)
    assert q.final_amount == pytest.approx(198.2)


def test_usd_amount_is_converted_to_eur_before_allowance_check():
    # USD 1000 = EUR 920, що вкладається в ліміт tier2 EUR 1000.
    q = fx.quote(1000, "USD", "EUR", "tier2")

    assert q.mid_rate == 0.92
    assert q.allowance_applied is True
    assert q.spread_amount == 0.0
    assert q.gross_amount == pytest.approx(920)
    assert q.final_amount == pytest.approx(920)


def test_gbp_to_usd_deducts_tier2_spread_from_converted_amount():
    # GBP 920 = EUR 1076.4 = USD 1170; спред 0.9 % = USD 10.53.
    q = fx.quote(920, "GBP", "USD", "tier2")

    assert q.allowance_applied is False
    assert q.spread_pct == 0.9
    assert q.gross_amount == pytest.approx(1170)
    assert q.spread_amount == pytest.approx(10.53)
    assert q.final_amount == pytest.approx(1159.47)


def test_unknown_tier_raises_value_error():
    with pytest.raises(ValueError, match="^Unknown tier: tier4$"):
        fx.quote(100, "EUR", "USD", "tier4")
