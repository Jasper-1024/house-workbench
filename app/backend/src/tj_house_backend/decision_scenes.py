from __future__ import annotations

from datetime import date, datetime, timezone
import math
import re
from uuid import uuid4

from sqlalchemy import delete, select
from sqlalchemy.orm import Session, selectinload

from .models import (
    DecisionScene,
    DecisionSceneDimension,
    DecisionSceneMember,
    DecisionSceneMemberScore,
    Project,
    ProjectFloorplan,
)
from .schemas import (
    DecisionSceneDeleteSummaryResponse,
    DecisionSceneDetailResponse,
    DecisionSceneDimensionResponse,
    DecisionSceneExportResponse,
    DecisionSceneListItem,
    DecisionSceneListResponse,
    DecisionSceneMemberDimensionScoreResponse,
    DecisionSceneMemberResponse,
    DecisionSceneNoteFieldsResponse,
    DecisionSceneProjectContextResponse,
    DecisionSceneRankingItemResponse,
)


DEFAULT_SCENE_NAME = "新的比较场景"
SCENE_NOTE_FIELD_NAMES = {"scene_note", "my_note", "partner_note", "shared_conclusion"}
OBJECTIVE_RULE_TEXTS = {
    "total-price": "取总价 P 与总面积 A；总价为区间时取下限，调整值 C=P+A×0.2。C<=240 为 9 分，240<C<=300 为 9-(C-240)/20，300<C<=320 为 6-(C-300)/6.67，320<C<=340 为 3-(C-320)/20，C>340 为 1 分。",
    "total-area": "取户型详情里的总面积 A；A<=70 为 3.5 分，70<A<=75 为 4.5 分，75<A<=80 为 5+0.2×(A-75)，80<A<=90 为 6+0.2×(A-80)，90<A<=100 为 8+0.03×(A-90)，100<A<=115 为 8.3，115<A<=130 为 8.1，A>130 为 7.8。",
    "commute": "取天津站与天津西站中更近的通勤时间；20 分钟内 10 分，25 分钟内 9 分，30 分钟内 8 分，35 分钟内 7 分，40 分钟内 6 分，45 分钟内 5 分，50 分钟内 4 分，55 分钟内 3 分，60 分钟内 2 分，70 分钟内 1 分，以上 0 分。",
    "inventory": "可售库存越高越好；120 套及以上 10 分，90 套及以上 9 分，70 套及以上 8 分，50 套及以上 7 分，35 套及以上 6 分，20 套及以上 5 分，10 套及以上 4 分，5 套及以上 3 分，2 套及以上 2 分，1 套及以上 1 分，0 套 0 分。",
    "delivery": "目标交付窗口为 2027 年 1-6 月；2027-06-30 及以前统一 8 分，延期 3 个月内 7 分，6 个月内 6 分，12 个月内 5 分，18 个月内 4 分，24 个月内 3 分，30 个月内 2 分，36 个月内 1 分，更晚 0 分。",
}
COMMUTE_SCORE_STEPS = (
    (20.0, 10),
    (25.0, 9),
    (30.0, 8),
    (35.0, 7),
    (40.0, 6),
    (45.0, 5),
    (50.0, 4),
    (55.0, 3),
    (60.0, 2),
    (70.0, 1),
)
INVENTORY_SCORE_STEPS = (
    (120.0, 10),
    (90.0, 9),
    (70.0, 8),
    (50.0, 7),
    (35.0, 6),
    (20.0, 5),
    (10.0, 4),
    (5.0, 3),
    (2.0, 2),
    (1.0, 1),
)
DELIVERY_TARGET_END_DATE = date(2027, 6, 30)
DELIVERY_SCORE_STEPS = (
    (0.0, 8),
    (3.0, 7),
    (6.0, 6),
    (12.0, 5),
    (18.0, 4),
    (24.0, 3),
    (30.0, 2),
    (36.0, 1),
)
TOTAL_PRICE_NUMBER_PATTERN = re.compile(r"\d+(?:\.\d+)?")
TOTAL_PRICE_PER_AREA_UNIT_PATTERN = re.compile(
    r"(?:元|万)\s*/?\s*(?:㎡|平(?:方米)?|m²|m2)"
)
TOTAL_PRICE_PER_AREA_LABEL_PATTERN = re.compile(r"(?:单价|均价)\s*[:：]?$")
TOTAL_PRICE_PER_AREA_PATTERN = re.compile(
    r"(?:元|万)\s*/?\s*(?:㎡|平(?:方米)?|m²|m2)|"
    r"(?:单价|均价)\s*[:：]?\s*\d+(?:\.\d+)?"
)
TOTAL_PRICE_TOTAL_MARKER_PATTERN = re.compile(
    r"总价|总款|万\s*元?\s*/?\s*套|元\s*/?\s*套|/套|每套|一套|一口价"
)
DEFAULT_SCENE_DIMENSIONS = (
    {
        "dimension_key": "total-price",
        "label": "总价",
        "dimension_kind": "objective",
        "score_scope": "global",
    },
    {
        "dimension_key": "total-area",
        "label": "总面积",
        "dimension_kind": "objective",
        "score_scope": "global",
    },
    {
        "dimension_key": "commute",
        "label": "通勤",
        "dimension_kind": "objective",
        "score_scope": "global",
    },
    {
        "dimension_key": "inventory",
        "label": "库存",
        "dimension_kind": "objective",
        "score_scope": "global",
    },
    {
        "dimension_key": "delivery",
        "label": "交付",
        "dimension_kind": "objective",
        "score_scope": "global",
    },
    {
        "dimension_key": "layout-preference",
        "label": "户型偏好",
        "dimension_kind": "subjective",
        "score_scope": "scene",
    },
    {
        "dimension_key": "location",
        "label": "位置",
        "dimension_kind": "subjective",
        "score_scope": "scene",
    },
    {
        "dimension_key": "location-school",
        "label": "学区",
        "dimension_kind": "subjective",
        "score_scope": "scene",
    },
)
DEPRECATED_SCENE_DIMENSION_KEYS = {"noise-environment"}
SUBJECTIVE_DEFAULT_SCORES = {"location-school": 5}


def _utc_now_iso() -> str:
    return (
        datetime.now(timezone.utc)
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z")
    )


def _normalize_text(value: object) -> str | None:
    if value is None:
        return None
    normalized = str(value).strip()
    return normalized or None


def _normalize_scene_name(value: object, *, fallback: str = DEFAULT_SCENE_NAME) -> str:
    return _normalize_text(value) or fallback


def _build_scene_note(
    *,
    scene_note: object = None,
    shared_conclusion: object = None,
    my_note: object = None,
    partner_note: object = None,
) -> str | None:
    normalized_scene_note = _normalize_text(scene_note)
    if normalized_scene_note is not None:
        return normalized_scene_note

    normalized_summary = _normalize_text(shared_conclusion)
    normalized_my_note = _normalize_text(my_note)
    normalized_partner_note = _normalize_text(partner_note)
    if normalized_summary is not None and normalized_my_note is None and normalized_partner_note is None:
        return normalized_summary

    sections: list[str] = []
    if normalized_summary is not None:
        sections.append(normalized_summary)
    if normalized_my_note is not None:
        sections.append(f"我的判断：{normalized_my_note}")
    if normalized_partner_note is not None:
        sections.append(f"对象判断：{normalized_partner_note}")
    return "\n\n".join(sections) or None


def _resolve_scene_note(scene: DecisionScene) -> str | None:
    return _build_scene_note(
        shared_conclusion=scene.shared_conclusion,
        my_note=scene.my_note,
        partner_note=scene.partner_note,
    )


def _persist_canonical_scene_note(scene: DecisionScene, scene_note: object) -> None:
    scene.my_note = None
    scene.partner_note = None
    scene.shared_conclusion = _normalize_text(scene_note)


def _normalize_score(value: object) -> int | None:
    if value is None:
        return None
    if isinstance(value, bool):
        raise ValueError("final_score must be an integer between 0 and 10")
    if isinstance(value, int):
        normalized = value
    elif isinstance(value, float):
        if not math.isfinite(value) or not value.is_integer():
            raise ValueError("final_score must be an integer between 0 and 10")
        normalized = int(value)
    else:
        raw_value = str(value).strip()
        if not raw_value:
            return None
        try:
            normalized = int(raw_value)
        except ValueError as error:
            raise ValueError("final_score must be an integer between 0 and 10") from error
    if normalized < 0 or normalized > 10:
        raise ValueError("final_score must be an integer between 0 and 10")
    return normalized


def _normalize_weight(value: object) -> float:
    try:
        normalized = round(float(value), 2)
    except (TypeError, ValueError) as error:
        raise ValueError("weight_percent must be a valid number") from error
    if not math.isfinite(normalized) or normalized < 0 or normalized > 100:
        raise ValueError("weight_percent must be within 0.00 and 100.00")
    return normalized


def _normalize_score_scope(value: object) -> str:
    normalized = str(value or "").strip()
    if normalized not in {"global", "scene"}:
        raise ValueError("score_scope must be global or scene")
    return normalized


def _build_default_weight_values() -> list[float]:
    dimension_count = len(DEFAULT_SCENE_DIMENSIONS)
    base_cents = 10000 // dimension_count
    weights = [base_cents] * dimension_count
    weights[-1] = 10000 - base_cents * (dimension_count - 1)
    return [round(value / 100, 2) for value in weights]


def _normalize_dimension_weights_to_total(dimensions: list[DecisionSceneDimension]) -> bool:
    if not dimensions:
        return False

    current_weights = [
        max(0.0, min(round(float(dimension.weight_percent or 0), 2), 100.0))
        for dimension in dimensions
    ]
    if round(sum(current_weights), 2) == 100.0:
        return False

    if sum(current_weights) <= 0:
        base_cents = 10000 // len(dimensions)
        normalized_cents = [base_cents] * len(dimensions)
        normalized_cents[-1] = 10000 - base_cents * (len(dimensions) - 1)
    else:
        scaled_cents = [
            (weight / sum(current_weights)) * 10000
            for weight in current_weights
        ]
        normalized_cents = [int(math.floor(value)) for value in scaled_cents]
        remainder = 10000 - sum(normalized_cents)
        fractional_order = sorted(
            range(len(scaled_cents)),
            key=lambda index: scaled_cents[index] - normalized_cents[index],
            reverse=True,
        )
        for index in fractional_order[:remainder]:
            normalized_cents[index] += 1

    changed = False
    for dimension, cents in zip(dimensions, normalized_cents, strict=True):
        next_weight = round(cents / 100, 2)
        if round(float(dimension.weight_percent or 0), 2) != next_weight:
            dimension.weight_percent = next_weight
            changed = True
    return changed


def _build_scene_id() -> str:
    return f"decision-scene:{uuid4().hex[:16]}"


def _build_dimension_id(scene_id: str, dimension_key: str) -> str:
    return f"{scene_id}:dimension:{dimension_key}"


def _sync_scene_default_dimensions(session: Session, scene: DecisionScene) -> bool:
    changed = False
    default_order_by_key = {
        definition["dimension_key"]: index
        for index, definition in enumerate(DEFAULT_SCENE_DIMENSIONS)
    }
    deprecated_dimensions = [
        dimension
        for dimension in scene.dimensions
        if dimension.dimension_key in DEPRECATED_SCENE_DIMENSION_KEYS
    ]
    if deprecated_dimensions:
        deprecated_dimension_ids = [dimension.dimension_id for dimension in deprecated_dimensions]
        session.execute(
            delete(DecisionSceneMemberScore).where(
                DecisionSceneMemberScore.scene_id == scene.scene_id,
                DecisionSceneMemberScore.dimension_id.in_(deprecated_dimension_ids),
            )
        )
        for dimension in deprecated_dimensions:
            session.delete(dimension)
        session.flush()
        changed = True

    existing_by_key = {
        dimension.dimension_key: dimension
        for dimension in scene.dimensions
        if dimension.dimension_key not in DEPRECATED_SCENE_DIMENSION_KEYS
    }

    for dimension in scene.dimensions:
        default_order = default_order_by_key.get(dimension.dimension_key)
        if default_order is not None and int(dimension.sort_order or 0) != default_order:
            dimension.sort_order = default_order
            changed = True
        definition = next(
            (
                item
                for item in DEFAULT_SCENE_DIMENSIONS
                if item["dimension_key"] == dimension.dimension_key
            ),
            None,
        )
        if definition is not None:
            for field_name in ("label", "dimension_kind", "score_scope"):
                if getattr(dimension, field_name) != definition[field_name]:
                    setattr(dimension, field_name, definition[field_name])
                    changed = True

    for index, definition in enumerate(DEFAULT_SCENE_DIMENSIONS):
        if definition["dimension_key"] in existing_by_key:
            continue
        dimension = DecisionSceneDimension(
            dimension_id=_build_dimension_id(scene.scene_id, definition["dimension_key"]),
            scene_id=scene.scene_id,
            dimension_key=definition["dimension_key"],
            label=definition["label"],
            dimension_kind=definition["dimension_kind"],
            score_scope=definition["score_scope"],
            weight_percent=0.0,
            sort_order=index,
        )
        scene.dimensions.append(dimension)
        session.add(dimension)
        changed = True

    active_dimensions = [
        dimension
        for dimension in scene.dimensions
        if dimension.dimension_key not in DEPRECATED_SCENE_DIMENSION_KEYS
    ]
    if _normalize_dimension_weights_to_total(active_dimensions):
        changed = True

    if changed:
        session.flush()
    return changed


def _load_scene(session: Session, scene_id: str) -> DecisionScene | None:
    return session.scalar(
        select(DecisionScene)
        .execution_options(populate_existing=True)
        .options(
            selectinload(DecisionScene.dimensions),
            selectinload(DecisionScene.members)
            .selectinload(DecisionSceneMember.floorplan)
            .selectinload(ProjectFloorplan.project),
            selectinload(DecisionScene.members)
            .selectinload(DecisionSceneMember.floorplan)
            .selectinload(ProjectFloorplan.building_summaries),
            selectinload(DecisionScene.member_scores),
        )
        .where(DecisionScene.scene_id == scene_id)
    )


def _get_scene_or_raise(session: Session, scene_id: str) -> DecisionScene:
    scene = _load_scene(session, scene_id)
    if scene is None:
        raise LookupError("scene not found")
    if _sync_scene_default_dimensions(session, scene):
        scene = _load_scene(session, scene_id)
        if scene is None:
            raise LookupError("scene not found")
    return scene


def _build_default_dimensions(scene_id: str) -> list[DecisionSceneDimension]:
    weights = _build_default_weight_values()
    dimensions: list[DecisionSceneDimension] = []
    for index, definition in enumerate(DEFAULT_SCENE_DIMENSIONS):
        dimensions.append(
            DecisionSceneDimension(
                dimension_id=_build_dimension_id(scene_id, definition["dimension_key"]),
                scene_id=scene_id,
                dimension_key=definition["dimension_key"],
                label=definition["label"],
                dimension_kind=definition["dimension_kind"],
                score_scope=definition["score_scope"],
                weight_percent=weights[index],
                sort_order=index,
            )
        )
    return dimensions


def _serialize_dimensions(scene: DecisionScene) -> list[DecisionSceneDimensionResponse]:
    return [
        DecisionSceneDimensionResponse(
            dimension_id=dimension.dimension_id,
            dimension_key=dimension.dimension_key,
            label=dimension.label,
            dimension_kind=dimension.dimension_kind,
            score_scope=dimension.score_scope,
            weight_percent=round(float(dimension.weight_percent or 0), 2),
            sort_order=int(dimension.sort_order or 0),
        )
        for dimension in sorted(
            scene.dimensions,
            key=lambda item: (int(item.sort_order or 0), item.dimension_key),
        )
    ]


def _resolve_inventory_count(floorplan: ProjectFloorplan) -> int | None:
    building_summaries = getattr(floorplan, "building_summaries", None) or []
    if not building_summaries:
        return None
    total = sum(int(getattr(item, "available_room_count", 0) or 0) for item in building_summaries)
    return total


def _resolve_delivery_raw(project: Project | None) -> tuple[float | None, str | None]:
    if project is None:
        return None, None
    finish_date = _normalize_text(getattr(project, "finish_date", None))
    if finish_date:
        try:
            parsed = date.fromisoformat(finish_date[:10])
        except ValueError:
            parsed = None
        if parsed is not None:
            return float(_count_delivery_delay_months(parsed)), finish_date[:10]
    finish_year = getattr(project, "finish_year", None)
    if isinstance(finish_year, int):
        parsed = date(finish_year, 12, 31)
        return float(_count_delivery_delay_months(parsed)), f"{finish_year}年"
    return None, None


def _count_delivery_delay_months(finish_date: date) -> int:
    if finish_date <= DELIVERY_TARGET_END_DATE:
        return 0
    month_delta = (
        (finish_date.year - DELIVERY_TARGET_END_DATE.year) * 12
        + (finish_date.month - DELIVERY_TARGET_END_DATE.month)
    )
    return max(0, month_delta)


def _price_bounds_min(
    raw_min: object,
    raw_max: object,
) -> float | None:
    if isinstance(raw_min, (int, float)) and isinstance(raw_max, (int, float)):
        return min(float(raw_min), float(raw_max))
    if isinstance(raw_min, (int, float)):
        return float(raw_min)
    if isinstance(raw_max, (int, float)):
        return float(raw_max)
    return None


def _extract_total_price_wan(value: object) -> float | None:
    raw_text = _normalize_text(value)
    if raw_text is None:
        return None

    compact_text = (
        raw_text.replace(",", "")
        .replace("，", "")
        .replace("～", "-")
        .replace("~", "-")
        .replace("－", "-")
        .replace("—", "-")
        .replace("–", "-")
        .replace("至", "-")
    )
    compact_text = re.sub(r"\s+", "", compact_text)
    if not compact_text:
        return None

    has_total_marker = TOTAL_PRICE_TOTAL_MARKER_PATTERN.search(compact_text) is not None
    if TOTAL_PRICE_PER_AREA_PATTERN.search(compact_text) and not has_total_marker:
        return None

    candidates: list[float] = []
    for match in TOTAL_PRICE_NUMBER_PATTERN.finditer(compact_text):
        token = match.group(0)
        token_prefix = compact_text[max(0, match.start() - 4) : match.start()]
        token_suffix = compact_text[match.end() : match.end() + 8]
        token_unit_context = f"{token}{token_suffix}"
        if TOTAL_PRICE_PER_AREA_LABEL_PATTERN.search(token_prefix):
            continue
        if TOTAL_PRICE_PER_AREA_UNIT_PATTERN.search(token_unit_context):
            continue
        try:
            price_value = float(token)
        except ValueError:
            continue
        if not math.isfinite(price_value):
            continue
        if "万" not in token_unit_context and "元" in token_unit_context and price_value >= 10000:
            price_value /= 10000
        candidates.append(price_value)

    if candidates:
        return candidates[0]
    return None


def _adjust_total_price_for_area(
    floorplan: ProjectFloorplan,
    price_value: float | None,
) -> float | None:
    if price_value is None:
        return None
    area_value, _ = _resolve_total_area_raw(floorplan)
    if area_value is None:
        return None
    return round(price_value + area_value * 0.2, 2)


def _resolve_total_price_raw(floorplan: ProjectFloorplan) -> tuple[float | None, str | None]:
    effective_text = _normalize_text(getattr(floorplan, "price_total_effective_text", None))
    if effective_text is not None:
        return _adjust_total_price_for_area(
            floorplan,
            _extract_total_price_wan(effective_text),
        ), effective_text

    effective_value = _price_bounds_min(
        getattr(floorplan, "price_total_effective_min_wan", None),
        getattr(floorplan, "price_total_effective_max_wan", None),
    )
    if effective_value is not None:
        return _adjust_total_price_for_area(floorplan, effective_value), effective_text

    raw_text = _normalize_text(getattr(floorplan, "price_total_text", None))
    raw_value = _price_bounds_min(
        getattr(floorplan, "price_total_min_wan", None),
        getattr(floorplan, "price_total_max_wan", None),
    )
    if raw_value is not None:
        return _adjust_total_price_for_area(floorplan, raw_value), raw_text
    return _adjust_total_price_for_area(floorplan, _extract_total_price_wan(raw_text)), raw_text


def _extract_area_sqm(value: object) -> float | None:
    normalized = _normalize_text(value)
    if normalized is None:
        return None
    match = re.search(r"(\d+(?:\.\d+)?)", normalized)
    if match is None:
        return None
    try:
        area_value = float(match.group(1))
    except ValueError:
        return None
    if not math.isfinite(area_value):
        return None
    return area_value


def _resolve_total_area_raw(floorplan: ProjectFloorplan) -> tuple[float | None, str | None]:
    raw_text = _normalize_text(getattr(floorplan, "total_area_text", None))
    raw_value = _extract_area_sqm(raw_text)
    if raw_value is not None:
        return raw_value, f"{raw_value:g}㎡"
    return None, raw_text


def _resolve_commute_raw(project: Project | None) -> tuple[float | None, str | None]:
    if project is None:
        return None, None

    candidates: list[tuple[float, str]] = []
    tianjin_minutes = getattr(project, "metro_commute_tianjin_minutes", None)
    if isinstance(tianjin_minutes, (int, float)):
        candidates.append((float(tianjin_minutes), "天津站"))
    tianjinxi_minutes = getattr(project, "metro_commute_tianjinxi_minutes", None)
    if isinstance(tianjinxi_minutes, (int, float)):
        candidates.append((float(tianjinxi_minutes), "天津西站"))

    if not candidates:
        generic_minutes = getattr(project, "metro_commute_minutes", None)
        if isinstance(generic_minutes, (int, float)):
            return float(generic_minutes), f"{int(generic_minutes)} 分钟"
        return None, None

    best_minutes, best_label = min(candidates, key=lambda item: (item[0], item[1]))
    return best_minutes, f"{best_label} {int(best_minutes)} 分钟"


def _resolve_dimension_raw_value(
    *,
    floorplan: ProjectFloorplan,
    dimension_key: str,
) -> tuple[float | None, str | None]:
    project = getattr(floorplan, "project", None)
    if dimension_key == "total-price":
        return _resolve_total_price_raw(floorplan)
    if dimension_key == "total-area":
        return _resolve_total_area_raw(floorplan)
    if dimension_key == "commute":
        return _resolve_commute_raw(project)
    if dimension_key == "inventory":
        raw_value = _resolve_inventory_count(floorplan)
        return (
            float(raw_value),
            f"{int(raw_value)} 套",
        ) if raw_value is not None else (None, None)
    if dimension_key == "delivery":
        return _resolve_delivery_raw(project)
    return None, None


def _clamp_score(value: float) -> int:
    return max(0, min(10, int(round(value))))


def _round_objective_score(value: float) -> float:
    return round(max(0.0, min(10.0, float(value))), 2)


def _score_total_area(value: float) -> float:
    if value <= 70:
        return 3.5
    if value <= 75:
        return 4.5
    if value <= 80:
        return _round_objective_score(5 + 0.2 * (value - 75))
    if value <= 90:
        return _round_objective_score(6 + 0.2 * (value - 80))
    if value <= 100:
        return _round_objective_score(8 + 0.03 * (value - 90))
    if value <= 115:
        return 8.3
    if value <= 130:
        return 8.1
    return 7.8


def _score_total_price(value: float) -> float:
    if value <= 240:
        return 9
    if value <= 300:
        return _round_objective_score(9 - (value - 240) / 20)
    if value <= 320:
        return _round_objective_score(6 - (value - 300) / 6.67)
    if value <= 340:
        return _round_objective_score(3 - (value - 320) / 20)
    return 1


def _score_by_upper_bound(value: float, steps: tuple[tuple[float, int], ...]) -> int:
    for upper_bound, score in steps:
        if value <= upper_bound:
            return score
    return 0


def _score_by_lower_bound(value: float, steps: tuple[tuple[float, int], ...]) -> int:
    for lower_bound, score in steps:
        if value >= lower_bound:
            return score
    return 0


def _score_objective_dimension(dimension_key: str, raw_value: float | None) -> float:
    if raw_value is None:
        return 0
    if dimension_key == "total-price":
        return _score_total_price(raw_value)
    if dimension_key == "total-area":
        return _score_total_area(raw_value)
    if dimension_key == "commute":
        return _score_by_upper_bound(raw_value, COMMUTE_SCORE_STEPS)
    if dimension_key == "inventory":
        return _score_by_lower_bound(raw_value, INVENTORY_SCORE_STEPS)
    if dimension_key == "delivery":
        return _score_by_upper_bound(raw_value, DELIVERY_SCORE_STEPS)
    return _clamp_score(raw_value)


def _resolve_floorplan_display_name(floorplan: ProjectFloorplan) -> str:
    return (
        _normalize_text(getattr(floorplan, "layout_name", None))
        or _normalize_text(getattr(floorplan, "room_text", None))
        or _normalize_text(getattr(floorplan, "layout_structure", None))
        or floorplan.floorplan_id
    )


def _build_scene_materialized_payload(
    session: Session,
    scene: DecisionScene,
) -> tuple[
    list[DecisionSceneRankingItemResponse],
    list[DecisionSceneMemberResponse],
]:
    sorted_dimensions = sorted(
        scene.dimensions,
        key=lambda item: (int(item.sort_order or 0), item.dimension_key),
    )
    member_lookup = {
        member.floorplan_id: member
        for member in sorted(
            scene.members,
            key=lambda item: (int(item.sort_order or 0), item.floorplan_id),
        )
    }
    floorplan_ids = list(member_lookup.keys())
    if not floorplan_ids:
        return [], []

    objective_dimension_keys = [
        dimension.dimension_key
        for dimension in sorted_dimensions
        if dimension.dimension_kind == "objective"
    ]
    scene_scores = {
        (score.floorplan_id, score.dimension_id): score
        for score in scene.member_scores
    }

    member_rows: list[dict[str, object]] = []
    for floorplan_id, member in member_lookup.items():
        floorplan = member.floorplan
        if floorplan is None:
            continue
        project = getattr(floorplan, "project", None)
        weighted_total = 0.0
        score_responses: list[DecisionSceneMemberDimensionScoreResponse] = []
        for dimension in sorted_dimensions:
            raw_value, raw_value_text = _resolve_dimension_raw_value(
                floorplan=floorplan,
                dimension_key=dimension.dimension_key,
            )
            scene_score = scene_scores.get((floorplan.floorplan_id, dimension.dimension_id))
            scoring_rule_text = OBJECTIVE_RULE_TEXTS.get(dimension.dimension_key)

            if dimension.dimension_kind == "objective":
                if raw_value_text is None:
                    raw_value_text = "待补数据"
                final_score = _score_objective_dimension(dimension.dimension_key, raw_value)
                suggested_score = final_score
                final_score_source = "rule"
                note = None
            else:
                default_score = SUBJECTIVE_DEFAULT_SCORES.get(dimension.dimension_key)
                suggested_score = None
                if scene_score is not None and scene_score.final_score is not None:
                    final_score = int(scene_score.final_score)
                    final_score_source = "scene"
                elif default_score is not None:
                    final_score = default_score
                    final_score_source = "default"
                else:
                    final_score = None
                    final_score_source = "unset"
                note = scene_score.note if scene_score is not None else None

            weighted_total += (float(final_score or 0) * float(dimension.weight_percent or 0)) / 100
            score_responses.append(
                DecisionSceneMemberDimensionScoreResponse(
                    dimension_id=dimension.dimension_id,
                    dimension_key=dimension.dimension_key,
                    label=dimension.label,
                    dimension_kind=dimension.dimension_kind,
                    score_scope=dimension.score_scope,
                    weight_percent=round(float(dimension.weight_percent or 0), 2),
                    raw_value=raw_value,
                    raw_value_text=raw_value_text,
                    scoring_rule_text=scoring_rule_text,
                    suggested_score=suggested_score,
                    final_score=final_score,
                    final_score_source=final_score_source,
                    note=note,
                )
            )

        member_rows.append(
            {
                "floorplan_id": floorplan.floorplan_id,
                "project_id": project.project_id if project is not None else floorplan.project_id,
                "project_display_name": (
                    _normalize_text(getattr(project, "display_name", None))
                    or floorplan.project_id
                ),
                "project_district": _normalize_text(getattr(project, "district", None)),
                "floorplan_display_name": _resolve_floorplan_display_name(floorplan),
                "layout_structure": _normalize_text(getattr(floorplan, "layout_structure", None)),
                "layout_area_sqm": getattr(floorplan, "layout_area_sqm", None),
                "price_total_effective_text": _normalize_text(
                    getattr(floorplan, "price_total_effective_text", None)
                    or getattr(floorplan, "price_total_text", None)
                ),
                "decision_tag": _normalize_text(getattr(floorplan, "decision_tag_code", None)),
                "metro_commute_minutes": getattr(project, "metro_commute_minutes", None)
                if project is not None
                else None,
                "finish_date": _normalize_text(getattr(project, "finish_date", None))
                if project is not None
                else None,
                "finish_year": getattr(project, "finish_year", None) if project is not None else None,
                "inventory_available_room_count": _resolve_inventory_count(floorplan),
                "weighted_total": round(weighted_total, 2),
                "sort_order": int(member.sort_order or 0),
                "scores": score_responses,
            }
        )

    member_rows.sort(
        key=lambda item: (
            -float(item["weighted_total"]),
            int(item["sort_order"]),
            str(item["project_display_name"]),
            str(item["floorplan_id"]),
        )
    )

    ranking: list[DecisionSceneRankingItemResponse] = []
    members: list[DecisionSceneMemberResponse] = []
    for index, item in enumerate(member_rows, start=1):
        ranking_item = DecisionSceneRankingItemResponse(
            rank=index,
            floorplan_id=str(item["floorplan_id"]),
            project_id=str(item["project_id"]),
            project_display_name=str(item["project_display_name"]),
            floorplan_display_name=str(item["floorplan_display_name"]),
            layout_structure=item["layout_structure"],
            weighted_total=float(item["weighted_total"]),
        )
        ranking.append(ranking_item)
        members.append(
            DecisionSceneMemberResponse(
                floorplan_id=str(item["floorplan_id"]),
                project_id=str(item["project_id"]),
                project_display_name=str(item["project_display_name"]),
                project_district=item["project_district"],
                floorplan_display_name=str(item["floorplan_display_name"]),
                layout_structure=item["layout_structure"],
                layout_area_sqm=item["layout_area_sqm"],
                price_total_effective_text=item["price_total_effective_text"],
                decision_tag=item["decision_tag"],
                metro_commute_minutes=item["metro_commute_minutes"],
                finish_date=item["finish_date"],
                finish_year=item["finish_year"],
                inventory_available_room_count=item["inventory_available_room_count"],
                rank=index,
                weighted_total=float(item["weighted_total"]),
                scores=item["scores"],
            )
        )

    return ranking, members


def _serialize_scene_project(project: Project) -> DecisionSceneProjectContextResponse:
    return DecisionSceneProjectContextResponse(
        project_id=project.project_id,
        display_name=_normalize_text(getattr(project, "display_name", None)) or project.project_id,
        district=_normalize_text(getattr(project, "district", None)),
        metro_commute_minutes=getattr(project, "metro_commute_minutes", None),
        finish_date=_normalize_text(getattr(project, "finish_date", None)),
        finish_year=getattr(project, "finish_year", None),
        price_total_text=_normalize_text(getattr(project, "price_total_text", None)),
        longitude_gcj02=getattr(project, "longitude_gcj02", None),
        latitude_gcj02=getattr(project, "latitude_gcj02", None),
    )


def _build_scene_project_context(
    session: Session,
    scene: DecisionScene,
    *,
    candidate_project_ids: list[str] | None = None,
) -> tuple[
    list[DecisionSceneProjectContextResponse],
    list[DecisionSceneProjectContextResponse],
]:
    represented_projects: list[DecisionSceneProjectContextResponse] = []
    represented_project_ids: set[str] = set()
    for member in sorted(scene.members, key=lambda item: (int(item.sort_order or 0), item.floorplan_id)):
        project = getattr(getattr(member, "floorplan", None), "project", None)
        project_id = getattr(project, "project_id", None)
        if project is None or project_id is None or project_id in represented_project_ids:
            continue
        represented_projects.append(_serialize_scene_project(project))
        represented_project_ids.add(project_id)

    normalized_candidate_ids: list[str] = []
    seen_candidate_ids: set[str] = set()
    for project_id in candidate_project_ids or []:
        normalized = _normalize_text(project_id)
        if normalized is None or normalized in seen_candidate_ids:
            continue
        normalized_candidate_ids.append(normalized)
        seen_candidate_ids.add(normalized)

    if not normalized_candidate_ids:
        return represented_projects, []

    candidate_projects_by_id = {
        project.project_id: project
        for project in session.scalars(
            select(Project).where(Project.project_id.in_(normalized_candidate_ids))
        ).all()
    }
    candidate_projects = [
        _serialize_scene_project(candidate_projects_by_id[project_id])
        for project_id in normalized_candidate_ids
        if project_id in candidate_projects_by_id
    ]
    return represented_projects, candidate_projects


def build_scene_detail_response(
    session: Session,
    *,
    scene: DecisionScene,
    candidate_project_ids: list[str] | None = None,
) -> DecisionSceneDetailResponse:
    if _sync_scene_default_dimensions(session, scene):
        refreshed_scene = _load_scene(session, scene.scene_id)
        if refreshed_scene is not None:
            scene = refreshed_scene
    ranking, members = _build_scene_materialized_payload(session, scene)
    represented_projects, candidate_projects = _build_scene_project_context(
        session,
        scene,
        candidate_project_ids=candidate_project_ids,
    )
    return DecisionSceneDetailResponse(
        scene_id=scene.scene_id,
        name=scene.name,
        created_at=scene.created_at,
        updated_at=scene.updated_at,
        member_count=len(members),
        notes=DecisionSceneNoteFieldsResponse(
            scene_note=_resolve_scene_note(scene),
        ),
        dimensions=_serialize_dimensions(scene),
        ranking=ranking,
        members=members,
        represented_projects=represented_projects,
        candidate_projects=candidate_projects,
    )


def list_scene_responses(session: Session) -> DecisionSceneListResponse:
    scenes = list(
        session.scalars(
            select(DecisionScene).order_by(DecisionScene.updated_at.desc(), DecisionScene.scene_id.desc())
        ).all()
    )
    items: list[DecisionSceneListItem] = []
    for scene_stub in scenes:
        scene = _load_scene(session, scene_stub.scene_id)
        if scene is None:
            continue
        detail = build_scene_detail_response(session, scene=scene)
        items.append(
            DecisionSceneListItem(
                scene_id=detail.scene_id,
                name=detail.name,
                member_count=detail.member_count,
                updated_at=detail.updated_at,
                top_ranked_floorplans=detail.ranking[:3],
            )
        )
    return DecisionSceneListResponse(total=len(items), items=items)


def read_scene_detail_response(
    session: Session,
    *,
    scene_id: str,
    candidate_project_ids: list[str] | None = None,
) -> DecisionSceneDetailResponse | None:
    scene = _load_scene(session, scene_id)
    if scene is None:
        return None
    return build_scene_detail_response(
        session,
        scene=scene,
        candidate_project_ids=candidate_project_ids,
    )


def read_scene_delete_summary_response(
    session: Session,
    *,
    scene_id: str,
) -> DecisionSceneDeleteSummaryResponse | None:
    detail = read_scene_detail_response(session, scene_id=scene_id)
    if detail is None:
        return None
    return DecisionSceneDeleteSummaryResponse(
        scene_id=detail.scene_id,
        name=detail.name,
        member_count=detail.member_count,
        updated_at=detail.updated_at,
        top_ranked_floorplans=detail.ranking[:3],
    )


def create_scene(
    session: Session,
    *,
    name: object = None,
) -> DecisionScene:
    scene_id = _build_scene_id()
    timestamp = _utc_now_iso()
    scene = DecisionScene(
        scene_id=scene_id,
        name=_normalize_scene_name(name),
        created_at=timestamp,
        updated_at=timestamp,
    )
    session.add(scene)
    session.flush()
    session.add_all(_build_default_dimensions(scene_id))
    session.flush()
    return _get_scene_or_raise(session, scene_id)


def rename_scene(
    session: Session,
    *,
    scene_id: str,
    name: object,
) -> DecisionScene:
    scene = _get_scene_or_raise(session, scene_id)
    scene.name = _normalize_scene_name(name)
    scene.updated_at = _utc_now_iso()
    session.flush()
    return _get_scene_or_raise(session, scene_id)


def copy_scene(
    session: Session,
    *,
    scene_id: str,
    name: object = None,
) -> DecisionScene:
    source_scene = _get_scene_or_raise(session, scene_id)
    target_scene = create_scene(
        session,
        name=_normalize_scene_name(name, fallback=f"{source_scene.name} - 副本"),
    )
    target_dimensions_by_key = {
        dimension.dimension_key: dimension
        for dimension in target_scene.dimensions
    }
    source_dimensions = {
        dimension.dimension_id: dimension
        for dimension in source_scene.dimensions
    }
    timestamp = _utc_now_iso()

    _persist_canonical_scene_note(target_scene, _resolve_scene_note(source_scene))
    target_scene.updated_at = timestamp

    for target_dimension in target_dimensions_by_key.values():
        source_dimension = next(
            (
                item
                for item in source_scene.dimensions
                if item.dimension_key == target_dimension.dimension_key
            ),
            None,
        )
        if source_dimension is not None:
            target_dimension.weight_percent = source_dimension.weight_percent

    for member in source_scene.members:
        session.add(
            DecisionSceneMember(
                scene_id=target_scene.scene_id,
                floorplan_id=member.floorplan_id,
                sort_order=int(member.sort_order or 0),
                created_at=timestamp,
                updated_at=timestamp,
            )
        )

    for score in source_scene.member_scores:
        source_dimension = source_dimensions.get(score.dimension_id)
        if source_dimension is None:
            continue
        target_dimension = target_dimensions_by_key.get(source_dimension.dimension_key)
        if target_dimension is None:
            continue
        session.add(
            DecisionSceneMemberScore(
                scene_id=target_scene.scene_id,
                floorplan_id=score.floorplan_id,
                dimension_id=target_dimension.dimension_id,
                final_score=score.final_score,
                note=score.note,
                updated_at=timestamp,
            )
        )

    session.flush()
    return _get_scene_or_raise(session, target_scene.scene_id)


def delete_scene(session: Session, *, scene_id: str) -> None:
    scene = session.get(DecisionScene, scene_id)
    if scene is None:
        raise LookupError("scene not found")
    session.delete(scene)
    session.flush()


def _load_floorplans_by_id(
    session: Session,
    *,
    floorplan_ids: list[str],
) -> dict[str, ProjectFloorplan]:
    if not floorplan_ids:
        return {}
    floorplans = list(
        session.scalars(
            select(ProjectFloorplan).where(ProjectFloorplan.floorplan_id.in_(floorplan_ids))
        ).all()
    )
    return {
        floorplan.floorplan_id: floorplan
        for floorplan in floorplans
    }


def add_scene_members(
    session: Session,
    *,
    scene_id: str,
    floorplan_ids: list[str],
) -> DecisionScene:
    scene = _get_scene_or_raise(session, scene_id)
    normalized_ids = []
    seen_ids: set[str] = set()
    for floorplan_id in floorplan_ids:
        normalized = _normalize_text(floorplan_id)
        if normalized is None or normalized in seen_ids:
            continue
        normalized_ids.append(normalized)
        seen_ids.add(normalized)
    if not normalized_ids:
        raise ValueError("floorplan_ids must contain at least one floorplan_id")

    floorplans_by_id = _load_floorplans_by_id(session, floorplan_ids=normalized_ids)
    missing_ids = [floorplan_id for floorplan_id in normalized_ids if floorplan_id not in floorplans_by_id]
    if missing_ids:
        raise LookupError(f"unknown floorplan ids: {', '.join(missing_ids)}")

    existing_ids = {member.floorplan_id for member in scene.members}
    next_sort_order = (
        max((int(member.sort_order or 0) for member in scene.members), default=-1) + 1
    )
    timestamp = _utc_now_iso()
    changed = False
    for floorplan_id in normalized_ids:
        if floorplan_id in existing_ids:
            continue
        session.add(
            DecisionSceneMember(
                scene_id=scene.scene_id,
                floorplan_id=floorplan_id,
                sort_order=next_sort_order,
                created_at=timestamp,
                updated_at=timestamp,
            )
        )
        next_sort_order += 1
        changed = True

    if changed:
        scene.updated_at = timestamp
        session.flush()
    return _get_scene_or_raise(session, scene_id)


def remove_scene_members(
    session: Session,
    *,
    scene_id: str,
    floorplan_ids: list[str],
) -> DecisionScene:
    scene = _get_scene_or_raise(session, scene_id)
    normalized_ids = {
        floorplan_id
        for floorplan_id in (_normalize_text(item) for item in floorplan_ids)
        if floorplan_id is not None
    }
    if not normalized_ids:
        raise ValueError("floorplan_ids must contain at least one floorplan_id")

    existing_ids = {member.floorplan_id for member in scene.members}
    removable_ids = sorted(normalized_ids & existing_ids)
    if not removable_ids:
        return scene

    session.execute(
        delete(DecisionSceneMemberScore).where(
            DecisionSceneMemberScore.scene_id == scene_id,
            DecisionSceneMemberScore.floorplan_id.in_(removable_ids),
        )
    )
    session.execute(
        delete(DecisionSceneMember).where(
            DecisionSceneMember.scene_id == scene_id,
            DecisionSceneMember.floorplan_id.in_(removable_ids),
        )
    )
    scene.updated_at = _utc_now_iso()
    session.flush()
    return _get_scene_or_raise(session, scene_id)


def update_scene_weights(
    session: Session,
    *,
    scene_id: str,
    weights: list[dict[str, object]],
) -> DecisionScene:
    scene = _get_scene_or_raise(session, scene_id)
    if not weights:
        raise ValueError("weights must contain at least one weight update")

    active_dimensions = [
        dimension
        for dimension in scene.dimensions
        if dimension.dimension_key not in DEPRECATED_SCENE_DIMENSION_KEYS
    ]
    dimensions_by_id = {dimension.dimension_id: dimension for dimension in active_dimensions}
    dimensions_by_key = {dimension.dimension_key: dimension for dimension in active_dimensions}
    next_weights = {
        dimension.dimension_id: round(float(dimension.weight_percent or 0), 2)
        for dimension in active_dimensions
    }

    for item in weights:
        dimension_id = _normalize_text(item.get("dimension_id"))
        dimension_key = _normalize_text(item.get("dimension_key"))
        dimension = None
        if dimension_id is not None:
            dimension = dimensions_by_id.get(dimension_id)
        if dimension is None and dimension_key is not None:
            dimension = dimensions_by_key.get(dimension_key)
        if dimension is None:
            if dimension_key in DEPRECATED_SCENE_DIMENSION_KEYS or any(
                dimension_id is not None and dimension_id.endswith(f":dimension:{key}")
                for key in DEPRECATED_SCENE_DIMENSION_KEYS
            ):
                continue
            raise LookupError("scene dimension not found")
        next_weights[dimension.dimension_id] = _normalize_weight(item.get("weight_percent"))

    if round(sum(next_weights.values()), 2) != 100.0:
        raise ValueError("scene weights must total exactly 100.00")

    for dimension in active_dimensions:
        dimension.weight_percent = next_weights[dimension.dimension_id]
    scene.updated_at = _utc_now_iso()
    session.flush()
    return _get_scene_or_raise(session, scene_id)


def update_scene_score(
    session: Session,
    *,
    scene_id: str,
    floorplan_id: str,
    dimension_id: str | None = None,
    dimension_key: str | None = None,
    score_scope: object,
    final_score: object,
    note: object = None,
) -> DecisionScene:
    scene = _get_scene_or_raise(session, scene_id)
    if floorplan_id not in {member.floorplan_id for member in scene.members}:
        raise LookupError("scene member not found")

    normalized_dimension_id = _normalize_text(dimension_id)
    normalized_dimension_key = _normalize_text(dimension_key)
    dimension = None
    if normalized_dimension_id is not None:
        dimension = next(
            (item for item in scene.dimensions if item.dimension_id == normalized_dimension_id),
            None,
        )
    if dimension is None and normalized_dimension_key is not None:
        dimension = next(
            (item for item in scene.dimensions if item.dimension_key == normalized_dimension_key),
            None,
        )
    if dimension is None:
        raise LookupError("scene dimension not found")

    if dimension.dimension_kind != "subjective":
        raise ValueError("objective dimensions are auto-scored and cannot be edited")

    normalized_scope = _normalize_score_scope(score_scope)
    if normalized_scope != "scene":
        raise ValueError("subjective dimensions only support scene score_scope")

    normalized_score = _normalize_score(final_score)
    normalized_note = _normalize_text(note)
    timestamp = _utc_now_iso()

    score_key = {
        "scene_id": scene.scene_id,
        "floorplan_id": floorplan_id,
        "dimension_id": dimension.dimension_id,
    }
    existing_scene_score = session.get(DecisionSceneMemberScore, score_key)
    if normalized_score is None and normalized_note is None:
        if existing_scene_score is not None:
            session.delete(existing_scene_score)
    elif existing_scene_score is None:
        session.add(
            DecisionSceneMemberScore(
                scene_id=scene.scene_id,
                floorplan_id=floorplan_id,
                dimension_id=dimension.dimension_id,
                final_score=normalized_score,
                note=normalized_note,
                updated_at=timestamp,
            )
        )
    else:
        existing_scene_score.final_score = normalized_score
        existing_scene_score.note = normalized_note
        existing_scene_score.updated_at = timestamp

    scene.updated_at = timestamp
    session.flush()
    return _get_scene_or_raise(session, scene_id)


def update_scene_notes(
    session: Session,
    *,
    scene_id: str,
    fields: dict[str, object],
) -> DecisionScene:
    scene = _get_scene_or_raise(session, scene_id)
    if not fields:
        raise ValueError("fields must contain at least one note field")
    unknown_keys = sorted(set(fields) - SCENE_NOTE_FIELD_NAMES)
    if unknown_keys:
        raise ValueError(f"unsupported scene note fields: {', '.join(unknown_keys)}")

    if "scene_note" in fields:
        next_scene_note = _normalize_text(fields.get("scene_note"))
    else:
        next_scene_note = _build_scene_note(
            shared_conclusion=(
                fields["shared_conclusion"] if "shared_conclusion" in fields else scene.shared_conclusion
            ),
            my_note=fields["my_note"] if "my_note" in fields else scene.my_note,
            partner_note=fields["partner_note"] if "partner_note" in fields else scene.partner_note,
        )
    _persist_canonical_scene_note(scene, next_scene_note)
    scene.updated_at = _utc_now_iso()
    session.flush()
    return _get_scene_or_raise(session, scene_id)


def _sanitize_filename_fragment(value: str) -> str:
    normalized = re.sub(r"[^\w\u4e00-\u9fff-]+", "-", value, flags=re.UNICODE)
    normalized = re.sub(r"-{2,}", "-", normalized).strip("-")
    return normalized or "decision-scene"


def export_scene_markdown(
    session: Session,
    *,
    scene_id: str,
) -> DecisionSceneExportResponse | None:
    detail = read_scene_detail_response(session, scene_id=scene_id)
    if detail is None:
        return None

    lines: list[str] = [
        f"# {detail.name}",
        "",
        "## 场景备注",
        "",
        detail.notes.scene_note or "（待补充）",
        "",
        "## 排名结果",
        "",
        "| 排名 | 项目 | 户型 | 加权总分 |",
        "| --- | --- | --- | --- |",
    ]
    for item in detail.ranking:
        lines.append(
            f"| {item.rank} | {item.project_display_name} | {item.floorplan_display_name} | {item.weighted_total:.2f} |"
        )

    lines.extend(
        [
            "",
            "## 权重表",
            "",
            "| 维度 | 类型 | 分数作用域 | 权重 |",
            "| --- | --- | --- | --- |",
        ]
    )
    for dimension in detail.dimensions:
        lines.append(
            f"| {dimension.label} | {dimension.dimension_kind} | {dimension.score_scope} | {dimension.weight_percent:.2f}% |"
        )

    lines.extend(
        [
            "",
            "## 详细比较",
            "",
        ]
    )
    for member in detail.members:
        lines.extend(
            [
                f"### {member.rank}. {member.project_display_name} / {member.floorplan_display_name}",
                "",
                f"- 加权总分: {member.weighted_total:.2f}",
                f"- 项目区域: {member.project_district or '未知'}",
                f"- 通勤分钟: {member.metro_commute_minutes if member.metro_commute_minutes is not None else '未知'}",
                f"- 可售库存: {member.inventory_available_room_count if member.inventory_available_room_count is not None else '未知'}",
                f"- 交付时间: {member.finish_date or (str(member.finish_year) + '年' if member.finish_year is not None else '未知')}",
                "",
                "| 维度 | 权重 | 原始值 | 建议分 | 最终分 | 来源 | 备注 |",
                "| --- | --- | --- | --- | --- | --- | --- |",
            ]
        )
        for score in member.scores:
            lines.append(
                "| "
                + " | ".join(
                    [
                        score.label,
                        f"{score.weight_percent:.2f}%",
                        score.raw_value_text or (f"{score.raw_value:.2f}" if score.raw_value is not None else ""),
                        "" if score.suggested_score is None else str(score.suggested_score),
                        "" if score.final_score is None else str(score.final_score),
                        score.final_score_source,
                        score.note or "",
                    ]
                )
                + " |"
            )
        lines.append("")

    exported_at = _utc_now_iso().replace(":", "-")
    filename = f"{_sanitize_filename_fragment(detail.name)}-{exported_at}.md"
    return DecisionSceneExportResponse(
        scene_id=detail.scene_id,
        filename=filename,
        markdown="\n".join(lines).strip() + "\n",
    )
