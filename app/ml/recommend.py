"""Stock replenishment logic (Section 11.7).

Reorder Point (ROP)        = Expected demand during lead time + Safety stock
Safety stock               = z * sigma_daily * sqrt(lead_time)
Target stock               = Expected demand over planning period + Safety stock
Suggested order quantity   = max(0, Target - Available stock - On-order stock)
"""
import math


def compute_recommendation(*, stock: int, on_order: int, minimum_stock: int,
                           lead_time_days: int, daily_forecast: list[float],
                           daily_std: float, planning_days: int, z: float = 1.65) -> dict:
    lead = max(1, int(lead_time_days))
    plan = max(1, int(planning_days))
    f = list(daily_forecast)

    demand_lt = float(sum(f[:lead]))
    demand_plan = float(sum(f[:max(plan, lead)]))
    safety = z * float(daily_std) * math.sqrt(lead)

    rop = max(demand_lt + safety, float(minimum_stock))   # never below the minimum-stock rule
    target = demand_plan + safety
    position = stock + on_order
    suggested = max(0, math.ceil(target - stock - on_order))

    if stock <= 0:
        status = "out_of_stock"
    elif position <= rop and stock < demand_lt:
        status = "urgent"        # will likely run out before a new order arrives
    elif position <= rop:
        status = "reorder"
    elif stock > 2 * target + minimum_stock and target >= 0:
        status = "overstock"
    else:
        status = "ok"

    if status in ("ok", "overstock"):
        suggested = 0
    elif suggested == 0 and status in ("out_of_stock", "urgent", "reorder"):
        suggested = max(1, math.ceil(rop - position))  # at least restore to reorder point

    return {
        "lead_time_days": lead,
        "demand_lead_time": round(demand_lt, 1),
        "demand_planning_period": round(demand_plan, 1),
        "safety_stock": round(safety, 1),
        "reorder_point": round(rop, 1),
        "target_stock": round(target, 1),
        "suggested_order_qty": int(suggested),
        "status": status,
    }
