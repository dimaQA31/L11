"""Незалежні числові перевірки для переписаних тестів L11."""
import pytest

from app.engines import fx


def test_partial_allowance_charges_spread_only_on_excess():
    # tier2: ліміт EUR 1000, залишок EUR 200; спред 0.9 % з EUR 200.
    q = fx.quote(400, "EUR", "EUR", "tier2", allowance_used_eur=800,
                 partial_allowance=True)

    assert q.allowance_applied is False
    assert q.spread_pct == 0.9
    assert q.gross_amount == 400
    assert q.spread_amount == pytest.approx(1.8)
    assert q.final_amount == pytest.approx(398.2)


def test_partial_allowance_exhausted_charges_full_tier2_spread():
    # Використано EUR 1200 із EUR 1000; залишок ліміту дорівнює нулю.
    q = fx.quote(400, "EUR", "EUR", "tier2", allowance_used_eur=1200,
                 partial_allowance=True)

    assert q.allowance_applied is False
    assert q.spread_pct == 0.9
    assert q.spread_amount == pytest.approx(3.6)
    assert q.final_amount == pytest.approx(396.4)


def test_quote_preserves_inputs_and_tier2_allowance_metadata():
    q = fx.quote(123.45, "EUR", "USD", "tier2", allowance_used_eur=7.0)

    assert q.from_currency == "EUR"
    assert q.to_currency == "USD"
    assert q.amount == 123.45
    assert q.tier == "tier2"
    assert q.allowance_total_eur == 1000
    assert q.allowance_used_before_eur == 7.0


def test_quote_as_dict_has_expected_numbers_rounded_to_six_places():
    # 1/3 EUR, спред tier2 0.9 %: 0.003 EUR; після спреду 0.330333… EUR.
    q = fx.quote(1 / 3, "EUR", "EUR", "tier2", allowance_used_eur=1000.0)

    assert q.as_dict() == {
        "from_currency": "EUR",
        "to_currency": "EUR",
        "amount": 0.333333,
        "mid_rate": 1.0,
        "tier": "tier2",
        "spread_pct": 0.9,
        "allowance_total_eur": 1000,
        "allowance_used_before_eur": 1000.0,
        "allowance_applied": False,
        "gross_amount": 0.333333,
        "spread_amount": 0.003,
        "final_amount": 0.330333,
    }


@pytest.mark.parametrize(
    "transfer_type, flat_fee, percent_fee, total_fee",
    [
        ("internal", 0.0, 0.0, 0.0),
        ("sepa", 0.35, 0.0, 0.35),
        ("swift", 15.0, 0.3, 18.0),
        ("card", 0.0, 1.2, 12.0),
    ],
)
def test_transfer_fee_uses_published_tariffs_for_1000_eur(
    transfer_type, flat_fee, percent_fee, total_fee
):
    result = fx.transfer_fee(1000.0, transfer_type)

    assert result == {
        "transfer_type": transfer_type,
        "amount_eur": 1000.0,
        "flat_fee_eur": flat_fee,
        "percent_fee": percent_fee,
        "total_fee_eur": total_fee,
    }


@pytest.mark.parametrize(
    "transfer_type, expected_fee",
    [("internal", 0.0), ("sepa", 0.35), ("swift", 15.0), ("card", 0.0)],
)
def test_transfer_fee_zero_amount_charges_only_published_flat_fee(
    transfer_type, expected_fee
):
    assert fx.transfer_fee(0.0, transfer_type)["total_fee_eur"] == expected_fee


def test_swift_transfer_fee_rounds_fractional_cents_to_two_places():
    # EUR 15 + EUR 12.34 × 0.3 % = EUR 15.03702 → EUR 15.04.
    assert fx.transfer_fee(12.34, "swift")["total_fee_eur"] == 15.04
