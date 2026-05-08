from __future__ import annotations

from sqlalchemy.orm import Session

from .api_context import load_floorplan_with_relations
from .floorplan_serialization import serialize_floorplan
from .schemas import ProjectFloorplanMedia


def read_floorplan_response(
    session: Session,
    *,
    floorplan_id: str,
) -> ProjectFloorplanMedia | None:
    floorplan = load_floorplan_with_relations(session, floorplan_id=floorplan_id)
    if floorplan is None:
        return None
    return serialize_floorplan(floorplan)
