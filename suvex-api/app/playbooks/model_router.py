"""Wave 1：通用多模型级联与锦标赛路由器（泛化 ctf_race 首胜策略至全场景）。

策略：
- `recon` / `summary`：优先选单价最低、已验证的快模型，降低侦察与摘要费用；
- `exploit` / `verify`：优先选历史 `$/Verified-Finding` ROI 最优或强推理模型；
- `stuck`（卡点升级）：自动返回「主推理模型 + 异构挑战者模型」双模并行锦标赛方案（First-Verified-Wins）。
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.playbooks import service as pb_service
from app.providers.models import ProviderAccount

_STRONG_HINTS = ("opus", "sonnet", "reasoner", "o3", "o1", "2.5-pro", "gpt-4o", "r1", "max")
_CHEAP_HINTS = ("mini", "flash", "haiku", "deepseek-chat", "qwen", "turbo", "lite")


def _model_tier_score(model_name: str) -> tuple[float, float]:
    """返回 `(cheap_score, reasoning_score)` 用于级联选模。"""
    low = (model_name or "").lower()
    in_cost = pb_service.estimate_cost_usd(low, 1_000_000, 0, 0)
    cheap_score = max(0.1, 10.0 - in_cost) + (2.0 if any(h in low for h in _CHEAP_HINTS) else 0.0)
    reason_score = (6.0 if any(h in low for h in _STRONG_HINTS) else 2.5) + min(4.0, in_cost * 0.4)
    return cheap_score, reason_score


def choose_model_route(
    db: Session,
    *,
    stage: str = "recon",
    budget_tier: str = "balanced",
    stuck_turns: int = 0,
) -> dict[str, Any]:
    """根据任务阶段、预算档位与连续卡点轮数决定模型路由（支持双模型锦标赛）。"""
    providers = list(
        db.execute(
            select(ProviderAccount).order_by(
                ProviderAccount.is_default.desc(), ProviderAccount.verified.desc()
            )
        ).scalars()
    )
    if not providers:
        return {
            "stage": stage,
            "strategy": "none",
            "primary": None,
            "challenger": None,
            "tournament": False,
            "reason": "尚未配置任何可用 LLM Provider。",
        }

    roi = pb_service.model_roi_summary(db, window_days=30)
    roi_by_model = {m["modelName"]: m for m in roi.get("models", [])}

    def _entry(p: ProviderAccount) -> dict[str, Any]:
        c_sc, r_sc = _model_tier_score(p.model)
        roi_row = roi_by_model.get(p.model)
        return {
            "providerId": p.id,
            "label": p.label,
            "model": p.model,
            "kind": p.kind,
            "verified": bool(p.verified),
            "cheapScore": round(c_sc, 2),
            "reasoningScore": round(r_sc, 2),
            "usdPerVerifiedFinding": roi_row["usdPerVerifiedFinding"] if roi_row else None,
        }

    ranked = [_entry(p) for p in providers]
    st = (stage or "recon").strip().lower()
    use_tournament = (st == "stuck" or stuck_turns >= 4) and len(ranked) >= 2 and budget_tier != "cheap"

    if not use_tournament and (st in ("recon", "summary") or budget_tier == "cheap"):
        ordered = sorted(ranked, key=lambda x: (-int(x["verified"]), -x["cheapScore"]))
        primary = ordered[0]
        return {
            "stage": st,
            "strategy": "cascade_economy",
            "primary": primary,
            "challenger": None,
            "tournament": False,
            "reason": f"侦察/摘要阶段优先选用低成本高速模型 {primary['model']}。",
        }

    # exploit / verify / stuck：优先选有最佳实证 ROI 或最强推理能力的模型
    def _exploit_key(x: dict[str, Any]) -> tuple[int, float, float]:
        roi_val = x["usdPerVerifiedFinding"]
        has_roi = 1 if (roi_val is not None and roi_val > 0) else 0
        roi_bonus = (10.0 / (roi_val + 0.1)) if has_roi else 0.0
        return (-int(x["verified"]), -(x["reasoningScore"] + roi_bonus), -x["cheapScore"])

    ordered = sorted(ranked, key=_exploit_key)
    primary = ordered[0]
    challenger = None
    if use_tournament:
        # 优先挑选不同模型家族的挑战者并行赛跑
        challenger = next((x for x in ordered[1:] if x["model"] != primary["model"]), ordered[1])
        return {
            "stage": st,
            "strategy": "tournament_first_verified_wins",
            "primary": primary,
            "challenger": challenger,
            "tournament": True,
            "reason": (
                f"检测到高难卡点（stuck_turns={stuck_turns}），触发双模型并行锦标赛："
                f"{primary['model']} vs {challenger['model']}（First-Verified-Wins）。"
            ),
        }

    return {
        "stage": st,
        "strategy": "cascade_reasoning",
        "primary": primary,
        "challenger": None,
        "tournament": False,
        "reason": f"高价值验证/利用阶段路由至强推理高 ROI 模型 {primary['model']}。",
    }
