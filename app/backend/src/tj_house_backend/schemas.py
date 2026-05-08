from __future__ import annotations

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class ProjectBoundaryPoint(BaseModel):
    lng: float
    lat: float


class ProjectBoundaryRing(BaseModel):
    points: List[ProjectBoundaryPoint] = Field(default_factory=list)


class ProjectBoundaryPart(BaseModel):
    rings: List[ProjectBoundaryRing] = Field(default_factory=list)


class ProjectBoundaryGeometry(BaseModel):
    type: Optional[str] = None
    coordinate_system: Optional[str] = None
    coordinates: List[Any] = Field(default_factory=list)
    part_count: int = 0
    ring_count: int = 0
    point_count: int = 0
    closed: bool = False
    points: List[ProjectBoundaryPoint] = Field(default_factory=list)
    parts: List[ProjectBoundaryPart] = Field(default_factory=list)
    bbox: Dict[str, float] = Field(default_factory=dict)


class ProjectBoundarySummaryResponse(BaseModel):
    source: Optional[str] = None
    confidence: Optional[str] = None
    geometry_gcj02: Optional[ProjectBoundaryGeometry] = None


class ProjectPointResponse(BaseModel):
    longitude: Optional[float] = None
    latitude: Optional[float] = None
    longitude_wgs84: Optional[float] = None
    latitude_wgs84: Optional[float] = None
    longitude_gcj02: Optional[float] = None
    latitude_gcj02: Optional[float] = None
    coordinate_system: Optional[str] = None
    coordinate_status: Optional[str] = None
    coordinate_source: Optional[str] = None


class MetroCommuteTargetResponse(BaseModel):
    target_code: Optional[str] = None
    target_label: str
    commute_minutes: int


class ProjectEditableFieldsResponse(BaseModel):
    display_name: str
    fang_alias: Optional[str] = None
    district: Optional[str] = None
    address: Optional[str] = None
    sale_status: Optional[str] = None
    price_unit_text: Optional[str] = None
    price_total_text: Optional[str] = None
    finish_date: Optional[str] = None
    finish_year: Optional[int] = None
    house_type_text: Optional[str] = None
    area_range_text: Optional[str] = None
    metro_station_name: Optional[str] = None
    metro_walking_distance_meters: Optional[int] = None
    metro_commute_targets: List[MetroCommuteTargetResponse] = Field(default_factory=list)
    metro_commute_hub_code: Optional[str] = None
    metro_commute_minutes: Optional[int] = None
    metro_commute_summary_text: Optional[str] = None


class ProjectEditContextResponse(BaseModel):
    project_id: str
    display_name: str
    edit_revision: int = 0
    current_fields: ProjectEditableFieldsResponse
    source_fields: ProjectEditableFieldsResponse
    current_point: ProjectPointResponse
    source_point: ProjectPointResponse
    boundary: Optional[ProjectBoundaryResponse] = None
    source_boundary: Optional[ProjectBoundaryResponse] = None
    boundary_draft: Optional[ProjectBoundaryResponse] = None
    active_boundary_override: Optional[ProjectBoundaryOverrideResponse] = None
    selected_boundary_group_id: Optional[str] = None
    selected_boundary_candidate_id: Optional[str] = None
    buildings: List[ProjectBuildingResponse] = Field(default_factory=list)
    boundary_candidates: List[ProjectBoundaryCandidateResponse] = Field(default_factory=list)
    boundary_candidate_groups: List[ProjectBoundaryCandidateGroupResponse] = Field(default_factory=list)


class ProjectCreateRequest(BaseModel):
    longitude_gcj02: Any = None
    latitude_gcj02: Any = None
    district: Optional[str] = None


class ProjectCreateResponse(BaseModel):
    project_id: str


class ProjectDecisionTagCounts(BaseModel):
    follow: int = 0
    important: int = 0
    sprint: int = 0


class ProjectListItem(BaseModel):
    project_id: str
    display_name: str
    fang_alias: Optional[str] = None
    district: Optional[str] = None
    address: Optional[str] = None
    sale_status: Optional[str] = None
    house_type_text: Optional[str] = None
    metro_station_name: Optional[str] = None
    metro_walking_distance_meters: Optional[int] = None
    metro_commute_targets: List[MetroCommuteTargetResponse] = Field(default_factory=list)
    metro_commute_tianjin_minutes: Optional[int] = None
    metro_commute_tianjinxi_minutes: Optional[int] = None
    metro_commute_tianjinbei_minutes: Optional[int] = None
    metro_commute_hub_code: Optional[str] = None
    metro_commute_minutes: Optional[int] = None
    metro_commute_summary_text: Optional[str] = None
    price_unit_yuan_per_sqm: Optional[float] = None
    price_unit_text: Optional[str] = None
    price_total_text: Optional[str] = None
    sales_available_room_count: Optional[int] = None
    sales_pending_room_count: Optional[int] = None
    sales_sold_room_count: Optional[int] = None
    sales_unknown_room_count: Optional[int] = None
    sales_total_room_count: Optional[int] = None
    sales_sold_rate_percent: Optional[int] = None
    finish_date: Optional[str] = None
    finish_year: Optional[int] = None
    longitude_gcj02: Optional[float] = None
    latitude_gcj02: Optional[float] = None
    longitude_wgs84: Optional[float] = None
    latitude_wgs84: Optional[float] = None
    boundary_summary: Optional[ProjectBoundarySummaryResponse] = None
    decision_tag_counts: ProjectDecisionTagCounts = Field(
        default_factory=ProjectDecisionTagCounts
    )


class ProjectListResponse(BaseModel):
    total: int
    items: List[ProjectListItem]


class ProjectBoundaryResponse(BaseModel):
    boundary_type: Optional[str] = None
    source: Optional[str] = None
    source_detail: Optional[str] = None
    confidence: Optional[str] = None
    captured_at: Optional[str] = None
    source_artifact_path: Optional[str] = None
    notes: List[str] = Field(default_factory=list)
    geometry_gcj02: Optional[ProjectBoundaryGeometry] = None
    geometry_wgs84: Optional[ProjectBoundaryGeometry] = None
    geometry_bd09ll: Optional[ProjectBoundaryGeometry] = None
    geometry_bd_mercator: Optional[ProjectBoundaryGeometry] = None


class ProjectBoundaryOverrideResponse(ProjectBoundaryResponse):
    source_type: Optional[str] = None
    source_candidate_id: Optional[str] = None
    note: Optional[str] = None
    updated_at: Optional[str] = None


class ProjectBoundaryCandidateResponse(ProjectBoundaryResponse):
    candidate_id: str
    display_name: Optional[str] = None
    query: Optional[str] = None
    review_status: Optional[str] = None
    review_note: Optional[str] = None
    last_reviewed_at: Optional[str] = None


class ProjectBoundaryCandidateGroupMemberResponse(BaseModel):
    candidate_id: str
    display_name: Optional[str] = None
    query: Optional[str] = None
    source: Optional[str] = None
    source_detail: Optional[str] = None
    review_status: Optional[str] = None
    review_note: Optional[str] = None
    last_reviewed_at: Optional[str] = None
    is_source_boundary_candidate: bool = False


class ProjectBoundaryCandidateGroupResponse(ProjectBoundaryResponse):
    group_id: str
    geometry_hash: Optional[str] = None
    member_count: int = 0
    candidate_ids: List[str] = Field(default_factory=list)
    selected: bool = False
    effective: bool = False
    source_backed: bool = False
    members: List[ProjectBoundaryCandidateGroupMemberResponse] = Field(default_factory=list)


class ProjectPointDraftRequest(BaseModel):
    longitude_gcj02: float
    latitude_gcj02: float


class ProjectBuildingPointDraftRequest(BaseModel):
    building_id: str
    building_name: Optional[str] = None
    is_new: bool = False
    longitude_gcj02: float
    latitude_gcj02: float


class ProjectBoundaryDraftRequest(BaseModel):
    type: str
    coordinate_system: Optional[str] = None
    coordinates: List[Any] = Field(default_factory=list)


class ProjectEditSessionRequest(BaseModel):
    field_overrides: Dict[str, object] = Field(default_factory=dict)
    point_draft: Optional[ProjectPointDraftRequest] = None
    building_point_drafts: List[ProjectBuildingPointDraftRequest] = Field(default_factory=list)
    boundary_draft: Optional[ProjectBoundaryDraftRequest] = None
    clear_boundary_draft: bool = False
    selected_boundary_group_id: Optional[str] = None
    deleted_boundary_group_ids: List[str] = Field(default_factory=list)
    selected_boundary_candidate_id: Optional[str] = None
    deleted_boundary_candidate_ids: List[str] = Field(default_factory=list)


class ProjectBuildingRoomStatusUpdateRequest(BaseModel):
    building_room_id: str
    status_code: str


class ProjectBuildingSalesEditSessionRequest(BaseModel):
    room_updates: List[ProjectBuildingRoomStatusUpdateRequest] = Field(default_factory=list)


class EditLeaseAcquireRequest(BaseModel):
    client_id: str
    editing_project_id: Optional[str] = None


class EditLeaseRenewRequest(EditLeaseAcquireRequest):
    lease_token: str


class EditLeaseReleaseRequest(BaseModel):
    client_id: str
    lease_token: str


class EditLeaseStatusResponse(BaseModel):
    active: bool = False
    editing_project_id: Optional[str] = None
    expires_at: Optional[str] = None
    holder_user: Optional[str] = None
    lease_duration_seconds: int
    lease_token: Optional[str] = None
    renew_interval_seconds: int


class ProjectPhotoMedia(BaseModel):
    sort_order: Optional[int] = None
    category_code: Optional[str] = None
    category_name: Optional[str] = None
    title: Optional[str] = None
    page_url: Optional[str] = None
    viewer_url: Optional[str] = None
    detail_page_url: Optional[str] = None
    media_file_name: Optional[str] = None
    media_relative_path: Optional[str] = None
    local_media_url: Optional[str] = None
    media_url: Optional[str] = None
    source_image_url: Optional[str] = None
    thumbnail_url: Optional[str] = None
    source_artifact_path: Optional[str] = None


class ProjectFloorplanImage(BaseModel):
    kind: Optional[str] = None
    label: Optional[str] = None
    sort_order: Optional[int] = None
    image_id: Optional[str] = None
    media_file_name: Optional[str] = None
    media_relative_path: Optional[str] = None
    local_media_url: Optional[str] = None
    media_url: Optional[str] = None
    source_image_url: Optional[str] = None
    thumbnail_url: Optional[str] = None
    source_artifact_path: Optional[str] = None
    overlay: Optional["ProjectFloorplanImageOverlaySettings"] = None


class ProjectFloorplanImageOverlaySettings(BaseModel):
    offset_x_norm: Optional[float] = None
    offset_y_norm: Optional[float] = None
    scale: Optional[float] = None
    flip_x: bool = False
    visible: bool = False


class ProjectFloorplanPhotoMedia(BaseModel):
    photo_id: Optional[str] = None
    spot_id: Optional[str] = None
    sort_order: Optional[int] = None
    title: Optional[str] = None
    media_file_name: Optional[str] = None
    media_relative_path: Optional[str] = None
    local_media_url: Optional[str] = None
    media_url: Optional[str] = None
    thumbnail_url: Optional[str] = None


class ProjectNoteItem(BaseModel):
    note_id: str
    sort_order: Optional[int] = None
    body: str
    created_at: Optional[str] = None
    updated_at: Optional[str] = None


class ProjectFloorplanNoteItem(BaseModel):
    note_id: str
    spot_id: Optional[str] = None
    sort_order: Optional[int] = None
    body: str
    created_at: Optional[str] = None
    updated_at: Optional[str] = None


class ProjectFloorplanSpotItem(BaseModel):
    spot_id: str
    sort_order: Optional[int] = None
    title: Optional[str] = None
    x_norm: Optional[float] = None
    y_norm: Optional[float] = None
    angle_degrees: Optional[float] = None


class ProjectFloorplanMetricItem(BaseModel):
    metric_id: Optional[str] = None
    group_key: Optional[str] = None
    metric_key: Optional[str] = None
    label: Optional[str] = None
    value_text: Optional[str] = None
    sort_order: Optional[int] = None
    source_artifact_path: Optional[str] = None
    extra: Dict[str, Any] = Field(default_factory=dict)


class ProjectFloorplanHousepriceTarget(BaseModel):
    houseprice_url: Optional[str] = None
    dongid: Optional[str] = None
    building_name: Optional[str] = None
    anchor_text: Optional[str] = None
    is_one_price: bool = False
    sort_order: Optional[int] = None


class ProjectFloorplanGalleryGroup(BaseModel):
    kind: str
    label: Optional[str] = None
    items: List[ProjectFloorplanImage] = Field(default_factory=list)


class ProjectFloorplanMobileSupplement(BaseModel):
    source_hxid: Optional[str] = None
    layout_name: Optional[str] = None
    room_text: Optional[str] = None
    layout_area_text: Optional[str] = None
    entry_area_text: Optional[str] = None
    total_area_text: Optional[str] = None
    layout_area_sqm: Optional[float] = None
    orientation_text: Optional[str] = None
    sale_status: Optional[str] = None
    mobile_detail_url: Optional[str] = None
    mobile_detail_source_artifact_path: Optional[str] = None
    layout_tags: List[str] = Field(default_factory=list)
    building_distribution_text: Optional[str] = None
    building_distribution: List[str] = Field(default_factory=list)
    price_reference_text: Optional[str] = None
    price_reference_kind: Optional[str] = None
    one_price_url: Optional[str] = None
    houseprice_url: Optional[str] = None
    houseprice_urls: List[str] = Field(default_factory=list)
    houseprice_targets: List[ProjectFloorplanHousepriceTarget] = Field(default_factory=list)
    image_items: List[ProjectFloorplanImage] = Field(default_factory=list)
    gallery_groups: List[ProjectFloorplanGalleryGroup] = Field(default_factory=list)
    metrics: List[ProjectFloorplanMetricItem] = Field(default_factory=list)


class ProjectFloorplanMedia(BaseModel):
    floorplan_id: Optional[str] = None
    edit_revision: int = 0
    sort_order: Optional[int] = None
    layout_name: Optional[str] = None
    layout_structure: Optional[str] = None
    room_text: Optional[str] = None
    layout_area_text: Optional[str] = None
    entry_area_text: Optional[str] = None
    total_area_text: Optional[str] = None
    source_hxid: Optional[str] = None
    orientation_text: Optional[str] = None
    mobile_detail_url: Optional[str] = None
    mobile_detail_source_artifact_path: Optional[str] = None
    layout_area_sqm: Optional[float] = None
    layout_tags: List[str] = Field(default_factory=list)
    decision_tag: Optional[str] = None
    sale_status: Optional[str] = None
    media_file_name: Optional[str] = None
    media_relative_path: Optional[str] = None
    local_media_url: Optional[str] = None
    media_url: Optional[str] = None
    thumbnail_url: Optional[str] = None
    source_artifact_path: Optional[str] = None
    detail_page_url: Optional[str] = None
    detail_fetch_status: Optional[str] = None
    detail_source_artifact_path: Optional[str] = None
    detail_image_url: Optional[str] = None
    detail_media_file_name: Optional[str] = None
    detail_media_relative_path: Optional[str] = None
    detail_media_url: Optional[str] = None
    building_distribution_text: Optional[str] = None
    building_distribution: List[str] = Field(default_factory=list)
    price_reference_text: Optional[str] = None
    price_reference_kind: Optional[str] = None
    price_total_text: Optional[str] = None
    price_total_min_wan: Optional[float] = None
    price_total_max_wan: Optional[float] = None
    price_unit_text: Optional[str] = None
    price_total_effective_text: Optional[str] = None
    price_total_effective_min_wan: Optional[float] = None
    price_total_effective_max_wan: Optional[float] = None
    price_total_effective_source: Optional[str] = None
    image_items: List[ProjectFloorplanImage] = Field(default_factory=list)
    gallery_groups: List[ProjectFloorplanGalleryGroup] = Field(default_factory=list)
    metrics: List[ProjectFloorplanMetricItem] = Field(default_factory=list)
    photos: List[ProjectFloorplanPhotoMedia] = Field(default_factory=list)
    spots: List[ProjectFloorplanSpotItem] = Field(default_factory=list)
    notes: List[ProjectFloorplanNoteItem] = Field(default_factory=list)
    mobile_enrichment: Optional[ProjectFloorplanMobileSupplement] = None


class ProjectMediaResponse(BaseModel):
    floorplan_count: int = 0
    photo_count: int = 0
    floorplans: List[ProjectFloorplanMedia] = Field(default_factory=list)
    photos: List[ProjectPhotoMedia] = Field(default_factory=list)


class RoomStatusLegendItem(BaseModel):
    label: Optional[str] = None
    color: Optional[str] = None


class RoomStatusPreviewCell(BaseModel):
    floor_label: Optional[str] = None
    column_index: Optional[int] = None
    unit_name: Optional[str] = None
    sale_status: Optional[str] = None
    status_color: Optional[str] = None
    room_number: Optional[str] = None
    area_text: Optional[str] = None
    area_sqm: Optional[float] = None
    price_text: Optional[str] = None
    unit_price_yuan_per_sqm: Optional[float] = None
    secondary_price_text: Optional[str] = None
    room_detail_path: Optional[str] = None
    room_detail_url: Optional[str] = None


class RoomStatusPreviewSummary(BaseModel):
    sample_dongid: Optional[str] = None
    sample_dongid_source: Optional[str] = None
    preview_status: Optional[str] = None
    preview_current_building_title: Optional[str] = None
    preview_current_building_summary_text: Optional[str] = None
    project_total_rooms: Optional[int] = None
    building_switch_count: Optional[int] = None
    preview_unit_count: Optional[int] = None
    preview_household_count: Optional[int] = None
    preview_floor_count: Optional[int] = None
    preview_room_count: Optional[int] = None
    preview_status_counts: Dict[str, int] = Field(default_factory=dict)
    preview_first_room_number: Optional[str] = None
    preview_first_room_area_sqm: Optional[float] = None
    preview_first_room_unit_price_yuan_per_sqm: Optional[float] = None
    preview_first_room_status: Optional[str] = None
    preview_first_room_status_color: Optional[str] = None
    preview_first_room_detail_path: Optional[str] = None


class RoomStatusPreviewSample(BaseModel):
    current_building_title: Optional[str] = None
    current_building_dongid: Optional[str] = None
    current_building_summary_text: Optional[str] = None
    current_building_unit_count: Optional[int] = None
    current_building_household_count: Optional[int] = None
    current_building_floor_count: Optional[int] = None
    project_total_rooms_text: Optional[str] = None
    project_total_rooms: Optional[int] = None
    status_legend: List[RoomStatusLegendItem] = Field(default_factory=list)
    floor_labels: List[str] = Field(default_factory=list)
    unit_columns: List[str] = Field(default_factory=list)
    room_count: Optional[int] = None
    status_counts: Dict[str, int] = Field(default_factory=dict)
    room_cells: List[RoomStatusPreviewCell] = Field(default_factory=list)


class RoomStatusPreviewResponse(BaseModel):
    summary: Optional[RoomStatusPreviewSummary] = None
    sample_preview: Optional[RoomStatusPreviewSample] = None


class ProjectBuildingFloorplanSummaryResponse(BaseModel):
    building_floorplan_id: Optional[str] = None
    sales_run_id: Optional[str] = None
    floorplan_id: Optional[str] = None
    source_hxid: Optional[str] = None
    match_method: Optional[str] = None
    layout_name: Optional[str] = None
    layout_structure: Optional[str] = None
    layout_area_text: Optional[str] = None
    available_room_count: int = 0
    sold_room_count: int = 0
    pending_room_count: int = 0
    unknown_room_count: int = 0
    available_floors: List[str] = Field(default_factory=list)
    price_text: Optional[str] = None
    price_source: Optional[str] = None
    updated_at: Optional[str] = None


class ProjectBuildingRoomResponse(BaseModel):
    building_room_id: str
    sales_run_id: Optional[str] = None
    unit_no: Optional[str] = None
    floor_no: Optional[str] = None
    room_no: Optional[str] = None
    room_label: Optional[str] = None
    status_code: Optional[str] = None
    status_color: Optional[str] = None
    building_area_text: Optional[str] = None
    building_area_sqm: Optional[float] = None
    source_hxid: Optional[str] = None
    room_detail_url: Optional[str] = None
    source_html_path: Optional[str] = None


class ProjectBuildingResponse(BaseModel):
    building_id: str
    building_name: Optional[str] = None
    dongid: Optional[str] = None
    source_type: Optional[str] = None
    sort_order: Optional[int] = None
    point_longitude_gcj02: Optional[float] = None
    point_latitude_gcj02: Optional[float] = None
    point_source: Optional[str] = None
    sales_status_url: Optional[str] = None
    sale_state: Optional[str] = None
    status_note: Optional[str] = None
    source_note: Optional[str] = None
    floorplans: List[ProjectBuildingFloorplanSummaryResponse] = Field(default_factory=list)
    rooms: List[ProjectBuildingRoomResponse] = Field(default_factory=list)


class ProjectDetailResponse(BaseModel):
    project_id: str
    display_name: str
    edit_revision: int = 0
    development_name: Optional[str] = None
    marketing_name: Optional[str] = None
    district: Optional[str] = None
    address: Optional[str] = None
    longitude: Optional[float] = None
    latitude: Optional[float] = None
    longitude_wgs84: Optional[float] = None
    latitude_wgs84: Optional[float] = None
    longitude_gcj02: Optional[float] = None
    latitude_gcj02: Optional[float] = None
    coordinate_system: Optional[str] = None
    coordinate_status: Optional[str] = None
    coordinate_source: Optional[str] = None
    source_baidu_longitude: Optional[float] = None
    source_baidu_latitude: Optional[float] = None
    official_latest_issue_date: Optional[str] = None
    official_permit_count: Optional[int] = None
    official_sale_area_total: Optional[float] = None
    official_developer_names: List[str]
    official_project_names: List[str]
    official_permit_numbers: List[str]
    official_usage_types: List[str]
    official_sample_bjh: Optional[str] = None
    sale_status: Optional[str] = None
    property_type_text: Optional[str] = None
    house_type_text: Optional[str] = None
    metro_station_name: Optional[str] = None
    metro_walking_distance_meters: Optional[int] = None
    metro_commute_targets: List[MetroCommuteTargetResponse] = Field(default_factory=list)
    metro_commute_tianjin_minutes: Optional[int] = None
    metro_commute_tianjinxi_minutes: Optional[int] = None
    metro_commute_tianjinbei_minutes: Optional[int] = None
    metro_commute_hub_code: Optional[str] = None
    metro_commute_minutes: Optional[int] = None
    metro_commute_summary_text: Optional[str] = None
    area_min_sqm: Optional[float] = None
    area_max_sqm: Optional[float] = None
    area_range_text: Optional[str] = None
    price_unit_yuan_per_sqm: Optional[float] = None
    price_unit_text: Optional[str] = None
    price_total_min_wan: Optional[float] = None
    price_total_max_wan: Optional[float] = None
    price_total_text: Optional[str] = None
    sales_available_room_count: Optional[int] = None
    sales_pending_room_count: Optional[int] = None
    sales_sold_room_count: Optional[int] = None
    sales_unknown_room_count: Optional[int] = None
    sales_total_room_count: Optional[int] = None
    sales_sold_rate_percent: Optional[int] = None
    finish_date: Optional[str] = None
    finish_year: Optional[int] = None
    match_confidence: Optional[str] = None
    match_basis: Optional[str] = None
    source_main: Optional[str] = None
    source_aux: Optional[str] = None
    fang_url: Optional[str] = None
    fang_alias: Optional[str] = None
    notes: List[ProjectNoteItem] = Field(default_factory=list)
    boundary: Optional[ProjectBoundaryResponse] = None
    buildings: List[ProjectBuildingResponse] = Field(default_factory=list)
    media: ProjectMediaResponse = Field(default_factory=ProjectMediaResponse)
    room_status_preview: Optional[RoomStatusPreviewResponse] = None
    decision_tag_counts: ProjectDecisionTagCounts = Field(
        default_factory=ProjectDecisionTagCounts
    )


class ProjectFloorplanWriteRequest(BaseModel):
    layout_name: Optional[str] = None
    layout_structure: Optional[str] = None
    room_text: Optional[str] = None
    layout_area_text: Optional[str] = None
    entry_area_text: Optional[str] = None
    total_area_text: Optional[str] = None
    layout_area_sqm: Optional[float] = None
    layout_tags: List[str] = Field(default_factory=list)
    sale_status: Optional[str] = None
    building_distribution_text: Optional[str] = None
    building_distribution: List[str] = Field(default_factory=list)
    price_reference_text: Optional[str] = None
    price_reference_kind: Optional[str] = None
    price_total_text: Optional[str] = None
    price_total_min_wan: Optional[float] = None
    price_total_max_wan: Optional[float] = None
    price_unit_text: Optional[str] = None
    price_total_effective_text: Optional[str] = None
    price_total_effective_min_wan: Optional[float] = None
    price_total_effective_max_wan: Optional[float] = None
    price_total_effective_source: Optional[str] = None


class ProjectFloorplanDecisionTagWriteRequest(BaseModel):
    decision_tag: Optional[str] = None


class ProjectFloorplanDecisionTagResponse(BaseModel):
    project_id: str
    floorplan_id: str
    decision_tag: Optional[str] = None
    decision_tag_counts: ProjectDecisionTagCounts = Field(
        default_factory=ProjectDecisionTagCounts
    )


class DecisionSceneCreateRequest(BaseModel):
    name: Optional[str] = None


class DecisionSceneRenameRequest(BaseModel):
    name: str


class DecisionSceneCopyRequest(BaseModel):
    name: Optional[str] = None


class DecisionSceneMemberWriteRequest(BaseModel):
    floorplan_ids: List[str] = Field(default_factory=list)


class DecisionSceneWeightUpdateItem(BaseModel):
    dimension_id: Optional[str] = None
    dimension_key: Optional[str] = None
    weight_percent: float


class DecisionSceneWeightUpdateRequest(BaseModel):
    weights: List[DecisionSceneWeightUpdateItem] = Field(default_factory=list)


class DecisionSceneScoreUpdateRequest(BaseModel):
    floorplan_id: str
    dimension_id: Optional[str] = None
    dimension_key: Optional[str] = None
    score_scope: str
    final_score: Optional[int] = None
    note: Optional[str] = None


class DecisionSceneNotesUpdateRequest(BaseModel):
    fields: Dict[str, Optional[str]] = Field(default_factory=dict)


class DecisionSceneNoteFieldsResponse(BaseModel):
    scene_note: Optional[str] = None


class DecisionSceneDimensionResponse(BaseModel):
    dimension_id: str
    dimension_key: str
    label: str
    dimension_kind: str
    score_scope: str
    weight_percent: float
    sort_order: int


class DecisionSceneMemberDimensionScoreResponse(BaseModel):
    dimension_id: str
    dimension_key: str
    label: str
    dimension_kind: str
    score_scope: str
    weight_percent: float
    raw_value: Optional[float] = None
    raw_value_text: Optional[str] = None
    scoring_rule_text: Optional[str] = None
    suggested_score: Optional[float] = None
    final_score: Optional[float] = None
    final_score_source: str
    note: Optional[str] = None


class DecisionSceneRankingItemResponse(BaseModel):
    rank: int
    floorplan_id: str
    project_id: str
    project_display_name: str
    floorplan_display_name: str
    layout_structure: Optional[str] = None
    weighted_total: float


class DecisionSceneProjectContextResponse(BaseModel):
    project_id: str
    display_name: str
    district: Optional[str] = None
    metro_commute_minutes: Optional[int] = None
    finish_date: Optional[str] = None
    finish_year: Optional[int] = None
    price_total_text: Optional[str] = None
    longitude_gcj02: Optional[float] = None
    latitude_gcj02: Optional[float] = None


class DecisionSceneMemberResponse(BaseModel):
    floorplan_id: str
    project_id: str
    project_display_name: str
    project_district: Optional[str] = None
    floorplan_display_name: str
    layout_structure: Optional[str] = None
    layout_area_sqm: Optional[float] = None
    price_total_effective_text: Optional[str] = None
    decision_tag: Optional[str] = None
    metro_commute_minutes: Optional[int] = None
    finish_date: Optional[str] = None
    finish_year: Optional[int] = None
    inventory_available_room_count: Optional[int] = None
    rank: int
    weighted_total: float
    scores: List[DecisionSceneMemberDimensionScoreResponse] = Field(default_factory=list)


class DecisionSceneListItem(BaseModel):
    scene_id: str
    name: str
    member_count: int = 0
    updated_at: Optional[str] = None
    top_ranked_floorplans: List[DecisionSceneRankingItemResponse] = Field(default_factory=list)


class DecisionSceneListResponse(BaseModel):
    total: int
    items: List[DecisionSceneListItem] = Field(default_factory=list)


class DecisionSceneDeleteSummaryResponse(BaseModel):
    scene_id: str
    name: str
    member_count: int = 0
    updated_at: Optional[str] = None
    top_ranked_floorplans: List[DecisionSceneRankingItemResponse] = Field(default_factory=list)


class DecisionSceneDetailResponse(BaseModel):
    scene_id: str
    name: str
    created_at: Optional[str] = None
    updated_at: Optional[str] = None
    member_count: int = 0
    notes: DecisionSceneNoteFieldsResponse = Field(default_factory=DecisionSceneNoteFieldsResponse)
    dimensions: List[DecisionSceneDimensionResponse] = Field(default_factory=list)
    ranking: List[DecisionSceneRankingItemResponse] = Field(default_factory=list)
    members: List[DecisionSceneMemberResponse] = Field(default_factory=list)
    represented_projects: List[DecisionSceneProjectContextResponse] = Field(default_factory=list)
    candidate_projects: List[DecisionSceneProjectContextResponse] = Field(default_factory=list)


class DecisionSceneExportResponse(BaseModel):
    scene_id: str
    filename: str
    markdown: str


class ProjectNoteWriteRequest(BaseModel):
    body: str
    sort_order: Optional[int] = None


class ProjectFloorplanNoteWriteRequest(BaseModel):
    body: str
    spot_id: Optional[str] = None
    sort_order: Optional[int] = None


class ProjectFloorplanNoteEditRequest(BaseModel):
    note_id: str
    body: str
    spot_id: Optional[str] = None
    sort_order: Optional[int] = None


class ProjectFloorplanSpotWriteRequest(BaseModel):
    spot_id: Optional[str] = None
    sort_order: Optional[int] = None
    title: Optional[str] = None
    x_norm: Optional[float] = None
    y_norm: Optional[float] = None
    angle_degrees: Optional[float] = None


class ProjectFloorplanPhotoSpotWriteRequest(BaseModel):
    photo_id: str
    spot_id: Optional[str] = None


class ProjectFloorplanImageOverlayWriteRequest(BaseModel):
    image_id: str
    offset_x_norm: Optional[float] = None
    offset_y_norm: Optional[float] = None
    scale: Optional[float] = None
    flip_x: bool = False
    visible: bool = False


class ProjectFloorplanEditSessionRequest(BaseModel):
    deleted_image_ids: List[str] = Field(default_factory=list)
    deleted_note_ids: List[str] = Field(default_factory=list)
    deleted_photo_ids: List[str] = Field(default_factory=list)
    floorplan: ProjectFloorplanWriteRequest = Field(default_factory=ProjectFloorplanWriteRequest)
    spots: List[ProjectFloorplanSpotWriteRequest] = Field(default_factory=list)
    photo_spot_updates: List[ProjectFloorplanPhotoSpotWriteRequest] = Field(default_factory=list)
    image_overlay_updates: List[ProjectFloorplanImageOverlayWriteRequest] = Field(default_factory=list)
    note_updates: List[ProjectFloorplanNoteEditRequest] = Field(default_factory=list)
