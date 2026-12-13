import pytest

from nse_equity_research.technical.india_costs import IndiaDeliveryCostModel


def test_india_delivery_cost_breakdown_for_one_lakh():
    model = IndiaDeliveryCostModel()
    buy = model.calculate(100_000, "BUY")
    sell = model.calculate(100_000, "SELL")
    assert buy["stt_inr"] == 100
    assert buy["stamp_duty_inr"] == 15
    assert buy["exchange_transaction_inr"] == pytest.approx(3.22)
    assert buy["sebi_turnover_inr"] == pytest.approx(0.10)
    assert buy["gst_inr"] == pytest.approx(4.20)
    assert buy["total_cost_inr"] == 142.52
    assert sell["stamp_duty_inr"] == 0
    assert sell["total_cost_inr"] == 127.52


def test_invalid_side_and_negative_values_rejected():
    model = IndiaDeliveryCostModel()
    with pytest.raises(ValueError):
        model.calculate(100, "SHORT")
    with pytest.raises(ValueError):
        model.calculate(-100, "BUY")
    with pytest.raises(ValueError):
        IndiaDeliveryCostModel(brokerage_per_order_inr=-1)


def test_gst_includes_configured_dp_service_charge():
    model = IndiaDeliveryCostModel(dp_charge_per_sell_order_inr=15)
    sell = model.calculate(100_000, "SELL")
    assert sell["dp_charge_inr"] == 15
    assert sell["gst_inr"] == pytest.approx(6.90)
