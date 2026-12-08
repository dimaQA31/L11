"""Згенеровані unit-тести для app/engines/fx.py.

Очікувані значення виводяться з app.engines.policy, а не хардкодяться.
"""
import pytest

from app.engines import fx, policy

CURRENCIES = list(policy.RATES_TO_EUR)
TIERS = list(policy.TIERS)
CUR_A = CURRENCIES[0]
CUR_B = CURRENCIES[1] if len(CURRENCIES) > 1 else CURRENCIES[0]
TIER = TIERS[0]


def _allowance(tier):
    return policy.FX_FREE_MONTHLY_ALLOWANCE_EUR[tier]


def _spread(tier):
    return policy.FX_SPREAD_PCT[tier]


def _amount_eur(amount, cur):
    return policy.to_eur(amount, cur)


def _amount_in_eur_of(cur, eur):
    """Сума у валюті cur, що дорівнює eur за політикою."""
    return eur / policy.RATES_TO_EUR[cur]


# ---------- mid_rate ----------

def test_mid_rate_same_currency_is_one():
    assert fx.mid_rate(CUR_A, CUR_A) == pytest.approx(1.0)


def test_mid_rate_is_ratio_of_eur_rates():
    expected = policy.RATES_TO_EUR[CUR_A] / policy.RATES_TO_EUR[CUR_B]
    assert fx.mid_rate(CUR_A, CUR_B) == pytest.approx(expected)


def test_mid_rate_inverse_pair_multiplies_to_one():
    assert fx.mid_rate(CUR_A, CUR_B) * fx.mid_rate(CUR_B, CUR_A) == pytest.approx(1.0)


@pytest.mark.parametrize("args", [("XXX", CUR_A), (CUR_A, "XXX"), ("XXX", "YYY")])
def test_mid_rate_unknown_currency_raises(args):
    with pytest.raises(ValueError, match="Unknown currency"):
        fx.mid_rate(*args)


# ---------- quote: валідація ----------

def test_quote_unknown_tier_raises():
    with pytest.raises(ValueError, match="Unknown tier"):
        fx.quote(100, CUR_A, CUR_B, "no-such-tier")


def test_quote_unknown_currency_raises():
    with pytest.raises(ValueError, match="Unknown currency"):
        fx.quote(100, "XXX", CUR_B, TIER)


# ---------- quote: у межах ліміту ----------

@pytest.mark.parametrize("tier", TIERS)
def test_quote_within_allowance_has_no_spread(tier):
    amount = _amount_in_eur_of(CUR_A, _allowance(tier) / 2)
    q = fx.quote(amount, CUR_A, CUR_B, tier)
    assert q.allowance_applied is True
    assert q.spread_pct == 0.0
    assert q.spread_amount == 0.0
    assert q.final_amount == pytest.approx(q.gross_amount)
    assert q.gross_amount == pytest.approx(amount * fx.mid_rate(CUR_A, CUR_B))


def test_quote_exactly_at_allowance_boundary_is_within():
    amount = _amount_in_eur_of(CUR_A, _allowance(TIER))
    # to_eur може давати похибку float — беремо суму, для якої виконується <=
    if _amount_eur(amount, CUR_A) > _allowance(TIER):
        pytest.skip("float rounding makes boundary amount exceed the allowance")
    q = fx.quote(amount, CUR_A, CUR_B, TIER)
    assert q.allowance_applied is True
    assert q.spread_amount == 0.0


def test_quote_prior_usage_counts_toward_allowance():
    total = _allowance(TIER)
    amount = _amount_in_eur_of(CUR_A, total / 2)
    q = fx.quote(amount, CUR_A, CUR_B, TIER, allowance_used_eur=total)
    assert q.allowance_applied is False
    assert q.allowance_used_before_eur == total


# ---------- quote: перевищення ліміту ----------

@pytest.mark.parametrize("tier", TIERS)
def test_quote_over_allowance_charges_tier_spread(tier):
    amount = _amount_in_eur_of(CUR_A, _allowance(tier) + 1000)
    q = fx.quote(amount, CUR_A, CUR_B, tier)
    gross = amount * fx.mid_rate(CUR_A, CUR_B)
    assert q.allowance_applied is False
    assert q.spread_pct == _spread(tier)
    assert q.gross_amount == pytest.approx(gross)
    assert q.spread_amount == pytest.approx(gross * _spread(tier) / 100)
    assert q.final_amount == pytest.approx(gross - q.spread_amount)


def test_quote_spread_override_applies_when_over_allowance():
    amount = _amount_in_eur_of(CUR_A, _allowance(TIER) + 1000)
    q = fx.quote(amount, CUR_A, CUR_B, TIER, spread_pct_override=2.5)
    assert q.spread_pct == 2.5
    assert q.spread_amount == pytest.approx(q.gross_amount * 0.025)


def test_quote_spread_override_zero_is_respected():
    amount = _amount_in_eur_of(CUR_A, _allowance(TIER) + 1000)
    q = fx.quote(amount, CUR_A, CUR_B, TIER, spread_pct_override=0.0)
    assert q.spread_pct == 0.0
    assert q.spread_amount == 0.0


def test_quote_spread_override_ignored_within_allowance():
    amount = _amount_in_eur_of(CUR_A, _allowance(TIER) / 2)
    q = fx.quote(amount, CUR_A, CUR_B, TIER, spread_pct_override=5.0)
    assert q.spread_pct == 0.0
    assert q.spread_amount == 0.0


# ---------- quote: partial_allowance ----------

def test_quote_partial_allowance_charges_only_excess():
    total = _allowance(TIER)
    used = total / 2
    amount_eur = total  # залишок = total/2, тож половина суми оплачується
    amount = _amount_in_eur_of(CUR_A, amount_eur)
    q = fx.quote(amount, CUR_A, CUR_B, TIER, allowance_used_eur=used,
                 partial_allowance=True)
    real_eur = _amount_eur(amount, CUR_A)
    share = (real_eur - (total - used)) / real_eur
    gross = amount * fx.mid_rate(CUR_A, CUR_B)
    assert q.allowance_applied is False
    assert q.spread_amount == pytest.approx(gross * share * _spread(TIER) / 100)
    # менше за повний спред
    assert q.spread_amount < gross * _spread(TIER) / 100 or _spread(TIER) == 0


def test_quote_partial_allowance_exhausted_charges_full_spread():
    total = _allowance(TIER)
    amount = _amount_in_eur_of(CUR_A, 100)
    q = fx.quote(amount, CUR_A, CUR_B, TIER, allowance_used_eur=total * 2,
                 partial_allowance=True)
    assert q.spread_amount == pytest.approx(q.gross_amount * _spread(TIER) / 100)


def test_quote_partial_flag_has_no_effect_within_allowance():
    amount = _amount_in_eur_of(CUR_A, _allowance(TIER) / 2)
    q = fx.quote(amount, CUR_A, CUR_B, TIER, partial_allowance=True)
    assert q.spread_amount == 0.0
    assert q.final_amount == pytest.approx(q.gross_amount)


def test_quote_partial_allowance_zero_amount_does_not_divide_by_zero():
    q = fx.quote(0, CUR_A, CUR_B, TIER, allowance_used_eur=_allowance(TIER) + 1,
                 partial_allowance=True)
    assert q.gross_amount == 0
    assert q.spread_amount == 0


# ---------- quote: загальні інваріанти ----------

def test_quote_echoes_inputs_and_allowance_total():
    q = fx.quote(123.45, CUR_A, CUR_B, TIER, allowance_used_eur=7.0)
    assert (q.from_currency, q.to_currency, q.amount, q.tier) == (
        CUR_A, CUR_B, 123.45, TIER)
    assert q.allowance_total_eur == _allowance(TIER)
    assert q.allowance_used_before_eur == 7.0
    assert q.mid_rate == pytest.approx(fx.mid_rate(CUR_A, CUR_B))


@pytest.mark.parametrize("tier", TIERS)
def test_quote_final_equals_gross_minus_spread(tier):
    q = fx.quote(10_000, CUR_A, CUR_B, tier, allowance_used_eur=1e9)
    assert q.final_amount == pytest.approx(q.gross_amount - q.spread_amount)


def test_quote_as_dict_rounds_floats_to_6_places():
    q = fx.quote(1 / 3, CUR_A, CUR_B, TIER, allowance_used_eur=1e9)
    d = q.as_dict()
    for k, v in d.items():
        if isinstance(v, float):
            assert v == round(v, 6), k
    assert d["from_currency"] == CUR_A
    assert d["allowance_applied"] is False
    assert set(d) == set(fx.FxQuote.__dataclass_fields__)


# ---------- transfer_fee ----------

@pytest.mark.parametrize("ttype", list(policy.TRANSFER_FEES))
def test_transfer_fee_matches_policy(ttype):
    flat, pct = policy.TRANSFER_FEES[ttype]
    result = fx.transfer_fee(1000.0, ttype)
    assert result["transfer_type"] == ttype
    assert result["amount_eur"] == 1000.0
    assert result["flat_fee_eur"] == flat
    assert result["percent_fee"] == pct
    assert result["total_fee_eur"] == round(flat + 1000.0 * pct / 100.0, 2)


@pytest.mark.parametrize("ttype", list(policy.TRANSFER_FEES))
def test_transfer_fee_zero_amount_is_flat_only(ttype):
    flat, _ = policy.TRANSFER_FEES[ttype]
    assert fx.transfer_fee(0, ttype)["total_fee_eur"] == round(flat, 2)


def test_transfer_fee_rounds_to_two_decimals():
    ttype = next(iter(policy.TRANSFER_FEES))
    fee = fx.transfer_fee(33.333333, ttype)["total_fee_eur"]
    assert fee == round(fee, 2)


def test_transfer_fee_unknown_type_raises():
    with pytest.raises(ValueError, match="Unknown transfer type"):
        fx.transfer_fee(100, "no-such-type")
