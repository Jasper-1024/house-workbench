from __future__ import annotations

import calendar
import re
from typing import Any, Dict, List
from urllib.parse import urljoin

from bs4 import BeautifulSoup


NEWCODE_URL_RE = re.compile(r"/loupan/(\d+)(?:[/?._-]|$)")
DETAIL_URL_RE = re.compile(r"/loupan/(\d+)\.htm")
PHOTO_LIST_URL_RE = re.compile(r"/photo/list_(\d+)(?:_\d+)?\.htm")
PHOTO_DETAIL_URL_RE = re.compile(r"/photo/d_house_(\d+)\.htm")
MOBILE_FLOORPLAN_DETAIL_URL_RE = re.compile(r"/xf/[^/]+/(?P<newcode>\d+)/(?P<hxid>\d+)\.htm")
MOBILE_HOUSEPRICE_URL_RE = re.compile(
    r"/xf/business/houseprice/[^/]+/(?P<newcode>\d+)/(?P<dongid>\d+)/?"
)
NUMBER_RE = re.compile(r"\d+(?:\.\d+)?")
FINISH_DATE_RE = re.compile(r"交房时间\s+交房详情\s+([0-9]{4}-[0-9]{2}-[0-9]{2})")
ISO_DATE_RE = re.compile(r"([0-9]{4}-[0-9]{2}-[0-9]{2})")
YEAR_MONTH_DAY_RE = re.compile(r"([0-9]{4})年([0-9]{1,2})月(?:([0-9]{1,2})日)?")


def extract_newcode_from_fang_url(url: str | None) -> str | None:
    match = NEWCODE_URL_RE.search(str(url or ""))
    return match.group(1) if match else None


def extract_hxid_from_fang_floorplan_url(url: str | None) -> str | None:
    value = str(url or "")
    match = PHOTO_DETAIL_URL_RE.search(value)
    if match:
        return match.group(1)
    mobile_match = MOBILE_FLOORPLAN_DETAIL_URL_RE.search(value)
    return mobile_match.group("hxid") if mobile_match else None


def extract_mobile_houseprice_parts(url: str | None) -> tuple[str | None, str | None]:
    match = MOBILE_HOUSEPRICE_URL_RE.search(str(url or ""))
    if not match:
        return None, None
    return match.group("newcode"), match.group("dongid")


def parse_fang_district_list_html(
    html: str,
    *,
    page_url: str | None = None,
) -> Dict[str, Any]:
    soup = BeautifulSoup(html, "html.parser")

    projects: List[Dict[str, Any]] = []
    for item in soup.select("#newhouse_loupan_list > ul > li"):
        name_anchor = item.select_one(".nlcd_name a[href]")
        if name_anchor is None:
            continue

        origin_url = _absolute_url(name_anchor.get("href"), page_url)
        newcode = extract_newcode_from_fang_url(origin_url) or _clean_text(item.get("id", "").replace("lp_", ""))
        house_type_node = item.select_one(".house_type")
        address_anchor = item.select_one(".address a[href]")
        tel_node = item.select_one(".tel p")
        status_node = item.select_one(".fangyuan span")
        unit_price_node = item.select_one(".nhouse_price")
        total_price_node = item.select_one(".zj_price")
        image_node = item.select_one(".nlc_img img[alt]")

        tags = [
            _clean_text(tag.get_text(" ", strip=True))
            for tag in item.select(".fangyuan a")
            if _clean_text(tag.get_text(" ", strip=True))
        ]
        project = {
            "title": _clean_text(name_anchor.get_text(" ", strip=True)),
            "origin_url": origin_url,
            "newcode": newcode,
            "address_text": _clean_text(address_anchor.get_text(" ", strip=True)) if address_anchor else None,
            "address_title": _clean_text(address_anchor.get("title")) if address_anchor else None,
            "house_type_text": _clean_text(house_type_node.get_text(" ", strip=True)) if house_type_node else None,
            "tel_text": _clean_text(tel_node.get_text(" ", strip=True)) if tel_node else None,
            "status": _clean_text(status_node.get_text(" ", strip=True)) if status_node else None,
            "tags": tags,
            "unit_price_text": _clean_text(unit_price_node.get_text(" ", strip=True)) if unit_price_node else None,
            "total_price_text": _clean_text(total_price_node.get_text(" ", strip=True)) if total_price_node else None,
            "image_url": _absolute_url(image_node.get("src") if image_node else None, page_url),
            "source_list_url": page_url,
        }
        if project["title"] and project["origin_url"] and project["newcode"]:
            projects.append(project)

    next_page_url = None
    for anchor in soup.select("div.page a[href]"):
        text = _clean_text(anchor.get_text(" ", strip=True))
        if text == "下一页":
            next_page_url = _absolute_url(anchor.get("href"), page_url)
            break

    current_page = None
    current_page_node = soup.select_one("div.page a.cur, div.page a.on, div.page span.cur")
    if current_page_node is not None:
        current_page = _parse_first_int(current_page_node.get_text(" ", strip=True))

    return {
        "page_url": page_url,
        "project_count": len(projects),
        "current_page": current_page,
        "next_page_url": next_page_url,
        "projects": projects,
    }


def parse_fang_detail_html(html: str, *, detail_url: str | None = None) -> Dict[str, Any]:
    soup = BeautifulSoup(html, "html.parser")
    public_config = _extract_js_object_block(html, "pageConfig.publicConfig")

    title = _clean_text(soup.title.get_text()) if soup.title else None
    meta_description = None
    meta_tag = soup.find("meta", attrs={"name": re.compile(r"^description$", re.I)})
    if meta_tag:
        meta_description = _clean_text(meta_tag.get("content"))

    newcode = (
        _extract_js_assignment(html, "pageConfig.newcode")
        or _extract_js_object_field(public_config, "newcode")
        or extract_newcode_from_fang_url(detail_url)
    )
    price_text = (
        _extract_js_object_field(public_config, "price")
        or _extract_price_from_meta(meta_description)
    )
    address = (
        _extract_js_object_field(public_config, "address")
        or _extract_address_from_meta(meta_description)
    )
    developer = _extract_developer_from_meta(meta_description)
    sale_status = _extract_js_assignment(html, "pageConfig.salestatus")
    district = _extract_js_assignment(html, "pageConfig.district")
    property_type = _extract_js_assignment(html, "pageConfig.operastion")
    build_category = _extract_ub_field(html, "buildcategory")
    decoration_status = _extract_ub_field(html, "fixstatus")

    text_content = soup.get_text("\n", strip=True)
    finish_date_text = None
    finish_detail_url = None
    finish_date = None

    finish_info = _extract_finish_info_from_detail_page(soup, detail_url)
    if finish_info:
        finish_date_text = finish_info.get("finish_date_text")
        finish_detail_url = finish_info.get("finish_detail_url")
        finish_date = finish_info.get("finish_date") or _normalize_partial_finish_date(
            finish_date_text,
        )

    if not finish_date:
        finish_date_match = FINISH_DATE_RE.search(text_content)
        finish_date = finish_date_match.group(1) if finish_date_match else None

    layouts: List[Dict[str, Any]] = []
    for item in soup.select("div.layout_con li"):
        image = item.select_one("div.layout_img img")
        anchor = item.select_one("div.layout_img a")
        structure = item.select_one("div.layout_text h3")
        name = item.select_one("p.text_js")
        area = item.select_one("p.measure_area")
        status = item.select_one("div.tag_img span")
        tags = [
            _clean_text(tag.get_text())
            for tag in item.select("p.layout_tag span")
            if _clean_text(tag.get_text())
        ]
        thumbnail_url = _absolute_url(image.get("src") if image else None, detail_url)
        layout = {
            "layout_name": _clean_text(name.get_text()) if name else None,
            "layout_structure": _clean_text(structure.get_text()) if structure else None,
            "layout_area_text": _clean_text(area.get_text()) if area else None,
            "layout_area_sqm": _parse_first_number(area.get_text() if area else None),
            "layout_tags": tags,
            "sale_status": _clean_text(status.get_text()) if status else None,
            "thumbnail_url": thumbnail_url,
            "detail_page_url": _absolute_url(anchor.get("href") if anchor else None, detail_url),
            "image_candidates": derive_floorplan_candidate_urls(thumbnail_url),
        }
        if any(layout.get(key) for key in ["layout_name", "layout_structure", "thumbnail_url"]):
            layouts.append(layout)

    return {
        "newcode": newcode,
        "detail_url": detail_url,
        "title": title,
        "meta_description": meta_description,
        "address": address,
        "developer": developer,
        "sale_status": sale_status,
        "district": district,
        "property_type": property_type,
        "build_category": build_category,
        "decoration_status": decoration_status,
        "price_text": price_text,
        "finish_date": finish_date,
        "finish_date_text": finish_date_text,
        "finish_detail_url": finish_detail_url,
        "layouts": layouts,
    }


def parse_fang_floorplan_detail_html(
    html: str,
    *,
    detail_url: str | None = None,
) -> Dict[str, Any]:
    soup = BeautifulSoup(html, "html.parser")
    public_config = _extract_js_object_block(html, "pageConfig.publicConfig")

    title = _clean_text(soup.title.get_text()) if soup.title else None
    meta_description = None
    meta_tag = soup.find("meta", attrs={"name": re.compile(r"^description$", re.I)})
    if meta_tag:
        meta_description = _clean_text(meta_tag.get("content"))

    price_total_text = _clean_text(soup.select_one("#zongjia").get_text(" ", strip=True)) if soup.select_one("#zongjia") else None
    building_distribution_text = (
        _clean_text(soup.select_one("#fenbu").get_text(" ", strip=True)) if soup.select_one("#fenbu") else None
    )
    layout_tags = [
        _clean_text(tag.get_text(" ", strip=True))
        for tag in soup.select("#biaoqian a")
        if _clean_text(tag.get_text(" ", strip=True))
    ]
    image_items: List[Dict[str, Any]] = []
    for item in soup.select("#gaoqinglist li"):
        label = _clean_text(item.select_one("p").get_text(" ", strip=True)) if item.select_one("p") else None
        image_item = {
            "sort_order": _parse_first_int(item.get("data-id")),
            "label": label,
            "kind": _classify_floorplan_image_kind(label),
            "thumbnail_url": _absolute_url(item.get("data-hximgurl"), detail_url),
            "image_url": _absolute_url(item.get("data-imgbig"), detail_url),
            "source_image_url": _absolute_url(item.get("data-imgsource"), detail_url),
            "is_active": "img_on" in (item.get("class") or []),
        }
        if any(
            image_item.get(key)
            for key in ["label", "thumbnail_url", "image_url", "source_image_url"]
        ):
            image_items.append(image_item)

    image_items.sort(key=lambda item: (item.get("sort_order") or 0, item.get("label") or ""))
    primary_image_item = next(
        (item for item in image_items if item.get("is_active")),
        image_items[0] if image_items else None,
    )
    image_url = _absolute_url(
        soup.select_one("#oImage").get("src") if soup.select_one("#oImage") else None,
        detail_url,
    ) or (primary_image_item.get("image_url") if primary_image_item else None)

    return {
        "newcode": (
            _extract_js_object_field(public_config, "newcode")
            or extract_newcode_from_fang_url(detail_url)
        ),
        "detail_url": detail_url,
        "hxid": (
            _extract_js_assignment_any_quote(html, "pageConfig.hxid")
            or extract_hxid_from_fang_floorplan_url(detail_url)
        ),
        "project_name": _clean_text(soup.select_one("h1").get_text(" ", strip=True)) if soup.select_one("h1") else None,
        "layout_name": _clean_text(soup.select_one("h2").get_text(" ", strip=True)) if soup.select_one("h2") else None,
        "title": title,
        "meta_description": meta_description,
        "room_text": _clean_text(soup.select_one("#jushi").get_text(" ", strip=True)) if soup.select_one("#jushi") else None,
        "building_area_text": _clean_text(soup.select_one("#mianji_j").get_text(" ", strip=True)) if soup.select_one("#mianji_j") else None,
        "building_area_sqm": _parse_first_number(
            soup.select_one("#mianji_j").get_text(" ", strip=True) if soup.select_one("#mianji_j") else None
        ),
        "sale_status": _extract_info_value_by_heading(soup, "销售状态"),
        "building_distribution_text": building_distribution_text,
        "building_distribution": _split_building_distribution(building_distribution_text),
        "price_total_text": price_total_text,
        "layout_tags": layout_tags,
        "image_url": image_url,
        "source_image_url": primary_image_item.get("source_image_url") if primary_image_item else None,
        "image_items": image_items,
        "photodetail_ajax_url": _absolute_url(
            _extract_js_assignment_any_quote(html, "pageConfig.photodetailurl"),
            detail_url,
        ),
        "csrf_token": _extract_js_assignment_any_quote(html, "pageConfig.csrf"),
    }


def parse_fang_mobile_building_sales_html(
    html: str,
    *,
    page_url: str | None = None,
) -> Dict[str, Any]:
    soup = BeautifulSoup(html, "html.parser")
    page_text = soup.get_text(" ", strip=True)
    account_abnormal_marker = "检测到账号异常，请联系客服"

    page_message = _extract_js_assignment_any_quote(html, "pageConfig.message")
    if page_message is None and account_abnormal_marker in page_text:
        page_message = account_abnormal_marker

    page_islogin = None
    page_islogin_match = re.search(r"pageConfig\.islogin\s*=\s*(true|false|1|0)", html)
    if page_islogin_match:
        page_islogin = page_islogin_match.group(1) in {"true", "1"}

    page_userid = _extract_js_assignment_any_quote(html, "pageConfig.userid")
    if page_userid is None:
        page_userid_match = re.search(
            r"pageConfig\.userid\s*=\s*(?:(['\"])(.*?)\1|([0-9]+))",
            html,
            re.DOTALL,
        )
        if page_userid_match:
            page_userid = _clean_text(page_userid_match.group(2) or page_userid_match.group(3))

    has_account_abnormal = account_abnormal_marker in html or account_abnormal_marker in page_text
    has_login_wall = bool(
        page_islogin is False
        or page_userid == "0"
        or "请先登录" in page_text
    )

    title = _clean_text(soup.title.get_text(" ", strip=True)) if soup.title else None
    current_building_name = _clean_text(
        soup.select_one("section.fj-top-box .fj-banner p.int span em").get_text(" ", strip=True)
    ) if soup.select_one("section.fj-top-box .fj-banner p.int span em") else None
    average_price_text = None
    banner_int = _clean_text(
        soup.select_one("section.fj-top-box .fj-banner p.int").get_text(" ", strip=True)
    ) if soup.select_one("section.fj-top-box .fj-banner p.int") else None
    if banner_int:
        average_price_match = re.search(r"楼栋均价[:：]?\s*([0-9.]+\s*元/㎡)", banner_int)
        if average_price_match:
            average_price_text = _clean_text(average_price_match.group(1))

    capture_date_text = _clean_text(
        soup.select_one("section.fj-top-box .fj-banner p.time").get_text(" ", strip=True)
    ) if soup.select_one("section.fj-top-box .fj-banner p.time") else None
    capture_date = _normalize_mobile_capture_date(capture_date_text)

    building_switches: List[Dict[str, Any]] = []
    for item in soup.select("section.fj-top-box .fj-top-nav li[dongid]"):
        building_switches.append(
            {
                "building_name": _clean_text(item.get_text(" ", strip=True)),
                "dongid": _clean_text(item.get("dongid")),
                "is_current": "active" in (item.get("class") or []),
            }
        )

    status_legend: List[Dict[str, Any]] = []
    for item in soup.select("section.fj-top-box .fj-top-tags .tags > div"):
        icon = item.select_one("i")
        label = _clean_text(item.get_text(" ", strip=True))
        if not label:
            continue
        color = _extract_css_value(icon.get("style") if icon else None, "background")
        status_legend.append(
            {
                "label": label,
                "color": color,
                "status_code": _normalize_mobile_houseprice_status(label=label, color=color),
            }
        )

    floor_labels = [
        _clean_text(node.get_text(" ", strip=True))
        for node in soup.select("section.fj-lp-box .fj-lp > .tit-l > div:not(.tit-t)")
        if _clean_text(node.get_text(" ", strip=True))
    ]
    unit_labels = [
        _clean_text(node.get_text(" ", strip=True))
        for node in soup.select("section.fj-lp-box .fj-lp .con .fj-lp-top li .tit-t")
        if _clean_text(node.get_text(" ", strip=True))
    ]

    room_cells: List[Dict[str, Any]] = []
    container_lists = soup.select("section.fj-lp-box .fj-lp .con > ul")
    room_row_parent = container_lists[1] if len(container_lists) >= 2 else container_lists[0] if container_lists else None

    def append_room_cell(
        *,
        anchor: Any,
        unit_label: str | None,
        floor_label: str | None,
    ) -> None:
        floor_no = _normalize_floor_label(floor_label)
        room_no = _clean_text(
            anchor.select_one(".num span").get_text(" ", strip=True)
        ) if anchor.select_one(".num span") else None
        status_color = _clean_text(anchor.get("data-color")) or _extract_css_value(
            anchor.get("style"),
            "color",
        )
        status_code = _normalize_mobile_houseprice_status(
            label=_clean_text(anchor.select_one(".status").get_text(" ", strip=True))
            if anchor.select_one(".status")
            else None,
            color=status_color,
        )
        area_text = _clean_text(
            anchor.select_one(".con-int p").get_text(" ", strip=True)
        ) if anchor.select_one(".con-int p") else None
        unit_price_text = _clean_text(
            anchor.select_one(".con-int .price").get_text(" ", strip=True)
        ) if anchor.select_one(".con-int .price") else None
        room_cells.append(
            {
                "building_name": current_building_name,
                "dongid": _extract_js_assignment_any_quote(html, "pageConfig.dongid")
                or _extract_current_dongid_from_mobile_houseprice(page_url)
                or _find_current_building_switch_dongid(building_switches),
                "unit_no": unit_label,
                "floor_no": floor_no,
                "floor_label": floor_label,
                "room_no": room_no,
                "room_label": _build_mobile_room_label(
                    building_name=current_building_name,
                    unit_no=unit_label,
                    floor_no=floor_no,
                    room_no=room_no,
                ),
                "status_color": status_color,
                "status_code": status_code,
                "building_area_text": area_text,
                "building_area_sqm": _parse_first_number(anchor.get("data-jianzhumianji") or area_text),
                "source_hxid": _clean_text(anchor.get("data-hxid")),
                "room_detail_url": _absolute_url(anchor.get("data-href"), page_url),
                "unit_price_text": unit_price_text,
                "unit_price_yuan_per_sqm": _parse_first_number(
                    anchor.get("data-price") or unit_price_text
                ),
                "total_price_text": _format_mobile_total_price_text(anchor.get("data-totalprice")),
            }
        )

    room_group_items = room_row_parent.find_all("li", recursive=False) if room_row_parent is not None else []
    grouped_by_unit = bool(
        len(container_lists) >= 2
        and room_group_items
        and len(unit_labels) == len(room_group_items)
        and any(item.find_all("div", class_="c", recursive=False) for item in room_group_items)
    )

    if grouped_by_unit:
        for unit_index, group_item in enumerate(room_group_items):
            unit_label = unit_labels[unit_index] if unit_index < len(unit_labels) else _format_mobile_unit_label(unit_index + 1)
            row_containers = group_item.find_all("div", class_="c", recursive=False)
            for row_index, row_container in enumerate(row_containers):
                floor_label = floor_labels[row_index] if row_index < len(floor_labels) else None
                for cell_wrapper in row_container.find_all("div", recursive=False):
                    anchor = cell_wrapper.select_one("a.btndong")
                    if anchor is None:
                        continue
                    append_room_cell(
                        anchor=anchor,
                        unit_label=unit_label,
                        floor_label=floor_label,
                    )
    else:
        room_rows: List[Any] = []
        for row in room_group_items:
            direct_row_containers = row.find_all("div", class_="c", recursive=False)
            if direct_row_containers:
                room_rows.extend(direct_row_containers)
                continue
            row_container = row.select_one("div.c")
            if row_container is not None:
                room_rows.append(row_container)

        if not unit_labels and room_rows:
            inferred_column_count = len(room_rows[0].find_all("div", recursive=False))
            unit_labels = [
                _format_mobile_unit_label(index + 1)
                for index in range(inferred_column_count)
            ]

        for row_index, row_container in enumerate(room_rows):
            floor_label = floor_labels[row_index] if row_index < len(floor_labels) else None
            cell_wrappers = row_container.find_all("div", recursive=False)
            for column_index, cell_wrapper in enumerate(cell_wrappers):
                anchor = cell_wrapper.select_one("a.btndong")
                if anchor is None:
                    continue

                unit_label = unit_labels[column_index] if column_index < len(unit_labels) else None
                append_room_cell(
                    anchor=anchor,
                    unit_label=unit_label,
                    floor_label=floor_label,
                )

    project_total_rooms_text = _clean_text(
        soup.select_one(".fj-more-lp span").get_text(" ", strip=True)
    ) if soup.select_one(".fj-more-lp span") else None

    return {
        "newcode": _extract_js_assignment_any_quote(html, "pageConfig.newcode")
        or _extract_current_newcode_from_mobile_houseprice(page_url),
        "page_url": page_url,
        "page_message": page_message,
        "page_islogin": page_islogin,
        "page_userid": page_userid,
        "has_login_wall": has_login_wall,
        "has_account_abnormal": has_account_abnormal,
        "title": title,
        "project_name": _extract_js_assignment_any_quote(html, "pageConfig.projname")
        or _clean_text(soup.select_one("section.fj-top-box .fj-banner h1").get_text(" ", strip=True))
        if soup.select_one("section.fj-top-box .fj-banner h1")
        else None,
        "building_name": current_building_name,
        "dongid": _extract_js_assignment_any_quote(html, "pageConfig.dongid")
        or _extract_current_dongid_from_mobile_houseprice(page_url)
        or _find_current_building_switch_dongid(building_switches),
        "average_price_text": average_price_text,
        "average_price_yuan_per_sqm": _parse_first_number(average_price_text),
        "capture_date_text": capture_date_text,
        "capture_date": capture_date,
        "building_switches": building_switches,
        "status_legend": status_legend,
        "floor_labels": floor_labels,
        "unit_labels": unit_labels,
        "room_count": len(room_cells),
        "room_cells": room_cells,
        "project_total_rooms_text": project_total_rooms_text,
        "project_total_rooms": _parse_first_int(project_total_rooms_text),
    }


def parse_fang_mobile_floorplan_detail_html(
    html: str,
    *,
    detail_url: str | None = None,
) -> Dict[str, Any]:
    soup = BeautifulSoup(html, "html.parser")

    title = _clean_text(soup.title.get_text(" ", strip=True)) if soup.title else None
    summary_text = _clean_text(
        soup.select_one("section.xqCard .xq-hx-int").get_text(" ", strip=True)
    ) if soup.select_one("section.xqCard .xq-hx-int") else None
    layout_name = _extract_mobile_floorplan_summary_field(summary_text, prefix_position=0)
    layout_area_text = _extract_mobile_floorplan_summary_field(summary_text, label="建面")
    orientation_text = _extract_mobile_floorplan_summary_field(summary_text, label="朝向")
    sale_status = _clean_text(
        soup.select_one("section.xqCard .xq-bigtit .tag").get_text(" ", strip=True)
    ) if soup.select_one("section.xqCard .xq-bigtit .tag") else None
    room_text = _clean_text(
        soup.select_one("section.xqCard .xq-bigtit h1").get_text(" ", strip=True)
    ) if soup.select_one("section.xqCard .xq-bigtit h1") else None
    building_distribution = [
        _clean_text(node.get_text(" ", strip=True))
        for node in soup.select("section.xqCard .xq-hx-int2 .ld i")
        if _clean_text(node.get_text(" ", strip=True))
    ]
    project_name = _clean_text(
        soup.select_one("section.xqCard .xq-hx-int2 li:last-child a").get_text(" ", strip=True)
    ) if soup.select_one("section.xqCard .xq-hx-int2 li:last-child a") else None
    price_reference_text = _clean_text(
        soup.select_one("section.xqCard .price-box .price").get_text(" ", strip=True)
    ) if soup.select_one("section.xqCard .price-box .price") else None
    layout_tags = [
        _clean_text(node.get_text(" ", strip=True))
        for node in soup.select(".xq-hx-pingce .hx-int-list li")
        if _clean_text(node.get_text(" ", strip=True))
    ]
    one_price_anchor = soup.select_one("section.xqItems .tit a[href*='/xf/business/houseprice/']")
    one_price_url = _absolute_url(one_price_anchor.get("href"), detail_url) if one_price_anchor else None

    houseprice_targets_by_url: Dict[str, Dict[str, Any]] = {}
    houseprice_target_order: List[str] = []
    for index, anchor in enumerate(soup.select("a[href*='/xf/business/houseprice/']")):
        houseprice_url = _absolute_url(anchor.get("href"), detail_url)
        if houseprice_url is None:
            continue
        _, dongid = extract_mobile_houseprice_parts(houseprice_url)
        anchor_lines = [
            _clean_text(node.get_text(" ", strip=True))
            for node in anchor.select("p")
            if _clean_text(node.get_text(" ", strip=True))
        ]
        anchor_text = " ".join(anchor_lines) if anchor_lines else _clean_text(anchor.get_text(" ", strip=True))
        building_name_match = re.match(r"(?P<building_name>[^\s-]+#)", str(anchor_text or ""))
        target = houseprice_targets_by_url.setdefault(
            houseprice_url,
            {
                "houseprice_url": houseprice_url,
                "dongid": dongid,
                "building_name": None,
                "anchor_text": None,
                "is_one_price": houseprice_url == one_price_url,
                "sort_order": index,
            },
        )
        if houseprice_url not in houseprice_target_order:
            houseprice_target_order.append(houseprice_url)
        building_name = (
            _clean_text(building_name_match.group("building_name")) if building_name_match else None
        )
        if dongid is not None:
            target["dongid"] = dongid
        if building_name is not None and target.get("building_name") is None:
            target["building_name"] = building_name
        if anchor_text is not None and target.get("anchor_text") is None:
            target["anchor_text"] = anchor_text
        target["is_one_price"] = bool(target.get("is_one_price")) or houseprice_url == one_price_url
        target["sort_order"] = min(int(target.get("sort_order") or index), index)

    houseprice_targets = [houseprice_targets_by_url[url] for url in houseprice_target_order]

    metrics: List[Dict[str, Any]] = []
    for index, item in enumerate(soup.select(".score-list li")):
        spans = item.find_all("span", recursive=False)
        if len(spans) < 2:
            continue
        label = _clean_text(spans[0].get_text(" ", strip=True))
        value_text = _clean_text(spans[-1].get_text(" ", strip=True))
        if not label or not value_text:
            continue
        metrics.append(
            {
                "group_key": "score",
                "metric_key": f"score_{index}",
                "label": label,
                "value_text": value_text,
                "sort_order": index,
                "extra": {},
            }
        )

    image_items: List[Dict[str, Any]] = []
    focus_modal_sources = [
        _absolute_url(node.get("src"), detail_url)
        for node in soup.select(".photoBox .bigImageSwiper .swiper-slide img")
        if _absolute_url(node.get("src"), detail_url)
    ]
    for index, item in enumerate(soup.select(".focusImage .swiper-slide")):
        image = item.select_one("img")
        if image is None:
            continue
        label = _clean_text(item.get("data-type")) or f"顶部图片{index + 1}"
        thumbnail_url = _absolute_url(image.get("src"), detail_url)
        source_key = _clean_text(image.get("data-showbigimg"))
        source_image_url = _absolute_url(image.get("data-src"), detail_url)
        if source_image_url is None and index < len(focus_modal_sources):
            source_image_url = focus_modal_sources[index]
        if source_image_url is None:
            source_image_url = thumbnail_url
        image_items.append(
            {
                "kind": _classify_mobile_floorplan_image_kind(label=label, source_key=source_key),
                "label": label,
                "sort_order": index,
                "thumbnail_url": thumbnail_url,
                "source_image_url": source_image_url,
                "extra": {"source_key": source_key},
            }
        )

    detail_sections = soup.select(".xq-hx-pingce > section.xqItems")
    image_sort_order = len(image_items)
    for section in detail_sections:
        heading = _clean_text(
            section.select_one("h3.hx-pf-tit > span").get_text(" ", strip=True)
        ) if section.select_one("h3.hx-pf-tit > span") else None
        if heading == "空间测评":
            metrics.extend(_parse_mobile_space_metrics(section))
        elif heading == "采光测评":
            metrics.extend(_parse_mobile_lighting_metrics(section))
        elif heading == "房屋细节":
            metrics.extend(_parse_mobile_room_detail_metrics(section))

        image = section.select_one(".imgbox img")
        if image is not None:
            label = _clean_text(heading) or f"图片{image_sort_order + 1}"
            source_key = _clean_text(image.get("data-showbigimg"))
            image_items.append(
                {
                    "kind": _classify_mobile_floorplan_image_kind(label=label, source_key=source_key),
                    "label": label,
                    "sort_order": image_sort_order,
                    "thumbnail_url": _absolute_url(image.get("src"), detail_url),
                    "source_image_url": _absolute_url(image.get("data-src"), detail_url)
                    or _absolute_url(image.get("src"), detail_url),
                    "extra": {"source_key": source_key},
                }
            )
            image_sort_order += 1

    return {
        "newcode": _extract_js_assignment_any_quote(html, "pageConfig.newcode")
        or _extract_mobile_floorplan_detail_parts(detail_url)[0],
        "detail_url": detail_url,
        "hxid": _extract_js_assignment_any_quote(html, "pageConfig.hxid")
        or extract_hxid_from_fang_floorplan_url(detail_url),
        "title": title,
        "project_name": project_name,
        "layout_name": layout_name,
        "summary_text": summary_text,
        "room_text": room_text,
        "sale_status": sale_status,
        "layout_area_text": layout_area_text,
        "layout_area_sqm": _parse_first_number(layout_area_text),
        "orientation_text": orientation_text,
        "building_distribution_text": "、".join(building_distribution) if building_distribution else None,
        "building_distribution": building_distribution,
        "price_reference_text": price_reference_text,
        "layout_tags": layout_tags,
        "one_price_url": one_price_url,
        "houseprice_url": one_price_url,
        "houseprice_urls": [item["houseprice_url"] for item in houseprice_targets],
        "houseprice_targets": houseprice_targets,
        "metrics": metrics,
        "image_items": image_items,
    }


def parse_fang_delivery_detail_html(
    html: str,
    *,
    detail_url: str | None = None,
) -> Dict[str, Any]:
    soup = BeautifulSoup(html, "html.parser")
    public_config = _extract_js_object_block(html, "pageConfig.publicConfig")

    title = _clean_text(soup.title.get_text()) if soup.title else None
    story_items = soup.select("ul.storyUL li.storyList")
    target_item = None
    for item in story_items:
        lines = [_clean_text(node.get_text(" ", strip=True)) for node in item.select("p")]
        if any(line and line.startswith("交房时间") for line in lines):
            target_item = item
            break

    timeline_date = None
    finish_date_text = None
    finish_buildings_text = None
    finish_detail_text = None

    if target_item is not None:
        timeline_date = _extract_iso_date(
            target_item.select_one(".sLTime").get_text(" ", strip=True)
            if target_item.select_one(".sLTime")
            else None,
        )
        for node in target_item.select("p"):
            text = _clean_text(node.get_text(" ", strip=True))
            if not text or "：" not in text:
                continue
            heading, value = text.split("：", 1)
            normalized_heading = _normalize_field_heading(heading)
            cleaned_value = _clean_text(value)
            if normalized_heading == "交房时间":
                finish_date_text = cleaned_value
            elif normalized_heading == "交房楼栋":
                finish_buildings_text = cleaned_value
            elif normalized_heading == "交房详情":
                finish_detail_text = cleaned_value

    return {
        "newcode": (
            _extract_js_object_field(public_config, "newcode")
            or extract_newcode_from_fang_url(detail_url)
        ),
        "detail_url": detail_url,
        "title": title,
        "timeline_date": timeline_date,
        "finish_date": timeline_date or _normalize_partial_finish_date(finish_date_text),
        "finish_date_text": finish_date_text,
        "finish_buildings_text": finish_buildings_text,
        "finish_detail_text": finish_detail_text,
    }


def parse_fang_yfyj_html(html: str, *, base_url: str | None = None) -> List[Dict[str, Any]]:
    soup = BeautifulSoup(html, "html.parser")
    rows: List[Dict[str, Any]] = []
    for item in soup.select("div.yfyj_con li"):
        anchor = item.select_one("a.tit_yfyj")
        info_blocks = item.select("p.info_yfyj")
        status = item.select_one("p.tag_yfyj span")

        first_info = [
            _clean_text(span.get_text())
            for span in (info_blocks[0].select("span") if info_blocks else [])
            if _clean_text(span.get_text())
        ]
        second_info = [
            _clean_text(span.get_text())
            for span in (info_blocks[1].select("span") if len(info_blocks) > 1 else [])
            if _clean_text(span.get_text())
        ]

        layout_structure = None
        area_text = None
        if first_info:
            if len(first_info) == 1:
                area_text = first_info[0]
            else:
                layout_structure = first_info[0]
                area_text = first_info[-1]

        price_text = second_info[0] if second_info else None
        rows.append(
            {
                "title": _clean_text(anchor.get_text(" ", strip=True)) if anchor else None,
                "href": _absolute_url(anchor.get("href") if anchor else None, base_url),
                "layout_structure": layout_structure,
                "area_text": area_text,
                "area_sqm": _parse_first_number(area_text),
                "price_text": price_text,
                "unit_price_yuan_per_sqm": _parse_first_number(price_text),
                "sale_status": _clean_text(status.get_text()) if status else None,
            }
        )
    return rows


def parse_fang_fangyuan_overview_html(html: str) -> Dict[str, Any]:
    soup = BeautifulSoup(html, "html.parser")

    building_switches: List[Dict[str, Any]] = []
    current_building_title = None
    current_building_summary_text = None
    current_building_dongid = None

    for item in soup.select("div.info_list_ld li"):
        building_name = _clean_text(item.select_one("h3").get_text()) if item.select_one("h3") else None
        building_summary_text = (
            _clean_text(item.select_one("p").get_text()) if item.select_one("p") else None
        )
        dongid = _clean_text(item.get("dongid"))
        is_current = "on" in (item.get("class") or [])
        building_switches.append(
            {
                "building_name": building_name,
                "dongid": dongid,
                "summary_text": building_summary_text,
                "is_current": is_current,
            }
        )
        if is_current:
            current_building_title = building_name
            current_building_summary_text = building_summary_text
            current_building_dongid = dongid

    legend = []
    for item in soup.select("ul.list_fj_tag li"):
        icon = item.select_one("i")
        color = _extract_css_value(item.get("style"), "color") or _extract_css_value(
            icon.get("style") if icon else None,
            "background",
        )
        label = _clean_text(item.get_text(" ", strip=True))
        if label:
            legend.append({"label": label, "color": color})

    total_rooms_node = soup.select_one("a#lookallhouse")
    total_rooms_text = _clean_text(total_rooms_node.get_text()) if total_rooms_node else None

    return {
        "current_building_title": current_building_title,
        "current_building_summary_text": current_building_summary_text,
        "current_building_dongid": current_building_dongid,
        "building_switches": building_switches,
        "building_switch_count": len(building_switches),
        "status_legend": legend,
        "project_total_rooms_text": total_rooms_text,
        "project_total_rooms": _parse_first_int(total_rooms_text),
        "has_room_matrix_cells": bool(soup.select("a.info_ld")),
    }


def parse_fang_room_matrix_html(
    html: str,
    *,
    base_url: str | None = None,
) -> Dict[str, Any]:
    soup = BeautifulSoup(html, "html.parser")

    current_building_node = next(
        (
            item
            for item in soup.select("div.info_list_ld li")
            if "on" in (item.get("class") or [])
        ),
        None,
    )
    current_building_title = None
    current_building_summary_text = None
    current_building_dongid = None
    if current_building_node:
        title_node = current_building_node.select_one("h3")
        summary_node = current_building_node.select_one("p")
        current_building_title = _clean_text(title_node.get_text()) if title_node else None
        current_building_summary_text = _clean_text(summary_node.get_text()) if summary_node else None
        current_building_dongid = _clean_text(current_building_node.get("dongid"))

    unit_count = None
    household_count = None
    floor_count = None
    summary_numbers = re.search(
        r"(?:(\d+)个单元)?\s*(?:(\d+)户)?\s*共\s*(\d+)层",
        str(current_building_summary_text or ""),
    )
    if summary_numbers:
        unit_count = int(summary_numbers.group(1)) if summary_numbers.group(1) else None
        household_count = int(summary_numbers.group(2)) if summary_numbers.group(2) else None
        floor_count = int(summary_numbers.group(3)) if summary_numbers.group(3) else None

    legend = []
    for item in soup.select("ul.list_fj_tag li"):
        icon = item.select_one("i")
        color = _extract_css_value(item.get("style"), "color") or _extract_css_value(
            icon.get("style") if icon else None,
            "background",
        )
        label = _clean_text(item.get_text(" ", strip=True))
        if label:
            legend.append({"label": label, "color": color})

    project_total_rooms_text = None
    project_total_rooms = None
    total_rooms_node = soup.select_one("a#lookallhouse")
    if total_rooms_node:
        project_total_rooms_text = _clean_text(total_rooms_node.get_text())
        project_total_rooms = _parse_first_int(project_total_rooms_text)

    floor_labels = [
        _clean_text(cell.get_text())
        for cell in soup.select("table#left_table2 tr td")
        if _clean_text(cell.get_text())
    ]

    table_rows = soup.select("table#right_table2 tr")
    unit_columns: List[str | None] = []
    if table_rows:
        for cell in table_rows[0].find_all("td"):
            unit_name = _clean_text(cell.get_text())
            colspan = _parse_first_int(cell.get("colspan")) or 1
            unit_columns.extend([unit_name] * colspan)

    room_cells: List[Dict[str, Any]] = []
    status_counts: Dict[str, int] = {}
    for row_index, row in enumerate(table_rows[1:]):
        floor_label = floor_labels[row_index] if row_index < len(floor_labels) else None
        for column_index, cell in enumerate(row.find_all("td")):
            anchor = cell.select_one("a.info_ld")
            if not anchor:
                continue

            room_number_node = anchor.select_one("h4")
            status_node = anchor.select_one("p.ld_tag span")
            area_node = anchor.select_one("p.info_mj")
            price_nodes = anchor.select("p.info_jg")

            price_text = None
            secondary_price_text = None
            if price_nodes:
                price_text = _clean_text(price_nodes[0].get_text())
            if len(price_nodes) > 1:
                secondary_price_text = _clean_text(price_nodes[1].get_text())

            sale_status = _clean_text(status_node.get_text()) if status_node else None
            if sale_status:
                status_counts[sale_status] = status_counts.get(sale_status, 0) + 1

            room_cells.append(
                {
                    "floor_label": floor_label,
                    "column_index": column_index,
                    "unit_name": unit_columns[column_index] if column_index < len(unit_columns) else None,
                    "sale_status": sale_status,
                    "status_color": _extract_css_value(cell.get("style"), "background"),
                    "room_number": _clean_text(room_number_node.get_text()) if room_number_node else None,
                    "area_text": _clean_text(area_node.get_text()) if area_node else None,
                    "area_sqm": _parse_first_number(area_node.get_text() if area_node else None),
                    "price_text": price_text,
                    "unit_price_yuan_per_sqm": _parse_first_number(price_text),
                    "secondary_price_text": secondary_price_text,
                    "room_detail_path": _clean_text(anchor.get("data-href")),
                    "room_detail_url": _absolute_url(anchor.get("data-href"), base_url),
                }
            )

    return {
        "current_building_title": current_building_title,
        "current_building_dongid": current_building_dongid,
        "current_building_summary_text": current_building_summary_text,
        "current_building_unit_count": unit_count,
        "current_building_household_count": household_count,
        "current_building_floor_count": floor_count,
        "project_total_rooms_text": project_total_rooms_text,
        "project_total_rooms": project_total_rooms,
        "status_legend": legend,
        "floor_labels": floor_labels,
        "unit_columns": unit_columns,
        "room_count": len(room_cells),
        "status_counts": status_counts,
        "room_cells": room_cells,
    }


def parse_fang_album_html(html: str, *, page_url: str | None = None) -> Dict[str, Any]:
    soup = BeautifulSoup(html, "html.parser")
    public_config = _extract_js_object_block(html, "pageConfig.publicConfig")

    newcode = (
        _extract_js_assignment(html, "pageConfig.newcode")
        or _extract_js_object_field(public_config, "newcode")
        or extract_newcode_from_fang_url(page_url)
    )
    current_category_code = _extract_js_assignment(html, "pageConfig.type")

    categories: List[Dict[str, Any]] = []
    current_category_name = None
    current_category_count = None
    for item in soup.select("dd.dd"):
        anchor = item.select_one("a[href*='/photo/list_']")
        if not anchor:
            continue
        url = _absolute_url(anchor.get("href"), page_url)
        category_code = _extract_photo_category_code(url)
        name = _clean_text(anchor.select_one("span").get_text()) if anchor.select_one("span") else None
        count = _parse_first_int(anchor.select_one("em").get_text() if anchor.select_one("em") else None)
        is_current = "dd_on" in (item.get("class") or [])
        categories.append(
            {
                "category_code": category_code,
                "category_name": name,
                "declared_count": count,
                "url": url,
                "is_current": is_current,
            }
        )
        if is_current:
            current_category_name = name
            current_category_count = count

    big_image_urls = [
        _absolute_url(image.get("src"), page_url)
        for image in soup.select("img.bigImg")
        if _absolute_url(image.get("src"), page_url)
    ]
    thumb_strip_urls = [
        _absolute_url(image.get("src"), page_url)
        for image in soup.select("li.thumb img")
        if _absolute_url(image.get("src"), page_url)
    ]

    images: List[Dict[str, Any]] = []
    for index, item in enumerate(soup.select("li.xc_img_list")):
        anchor = item.select_one("a[href]")
        image = item.select_one("img")
        title = _clean_text(item.select_one("p").get_text()) if item.select_one("p") else None
        thumbnail_url = _absolute_url(image.get("src") if image else None, page_url)
        big_image_url = big_image_urls[index] if index < len(big_image_urls) else None
        thumb_strip_url = thumb_strip_urls[index] if index < len(thumb_strip_urls) else None
        image_candidates = derive_fang_album_image_candidate_urls(big_image_url or thumbnail_url)
        images.append(
            {
                "sort_order": index,
                "title": title,
                "detail_page_url": _absolute_url(anchor.get("href") if anchor else None, page_url),
                "thumbnail_url": thumbnail_url,
                "thumb_strip_url": thumb_strip_url,
                "big_image_url": big_image_url,
                "viewer_url": None,
                "image_url": _pick_preferred_fang_album_image_url(image_candidates),
                "image_candidates": image_candidates,
            }
        )

    if not images and thumb_strip_urls:
        viewer_urls = [
            _absolute_url(iframe.get("src"), page_url)
            for iframe in soup.select("iframe.imgUrl")
            if _absolute_url(iframe.get("src"), page_url)
        ]
        for index, thumbnail_url in enumerate(thumb_strip_urls):
            viewer_url = viewer_urls[index] if index < len(viewer_urls) else None
            image_candidates = [thumbnail_url]
            images.append(
                {
                    "sort_order": index,
                    "title": f"{current_category_name or '媒体'}{index + 1}",
                    "detail_page_url": viewer_url or page_url,
                    "thumbnail_url": thumbnail_url,
                    "thumb_strip_url": thumbnail_url,
                    "big_image_url": None,
                    "viewer_url": viewer_url,
                    "image_url": thumbnail_url,
                    "image_candidates": image_candidates,
                }
            )

    return {
        "newcode": newcode,
        "page_url": page_url,
        "current_category_code": current_category_code,
        "current_category_name": current_category_name,
        "current_category_count": current_category_count,
        "category_count": len(categories),
        "categories": categories,
        "image_count": len(images),
        "images": images,
    }


def derive_floorplan_candidate_urls(thumbnail_url: str | None) -> List[str]:
    normalized = _absolute_url(thumbnail_url)
    if not normalized:
        return []

    candidates: List[str] = [normalized]
    for old_size, new_size in [
        ("/124x82.", "/748x600."),
        ("/148x110.", "/748x600."),
        ("/174x116.", "/748x600."),
        ("/200x150.", "/748x600."),
        ("/262x262.", "/800x800."),
    ]:
        if old_size in normalized:
            candidates.append(normalized.replace(old_size, new_size))

    original_match = re.match(
        r"https?://(?P<host>[^/]+)/viewimage/(?P<bucket>house|housepic|huxing)/(?P<path>.+)/"
        r"(?P<size>1400x1050|900x600|800x800|748x600|262x262|200x150|174x116|148x110|124x82)"
        r"\.(?P<ext>jpg|jpeg|png|webp)(?:\?[^#]*)?$",
        normalized,
        re.IGNORECASE,
    )
    if original_match:
        bucket = original_match.group("bucket")
        path = original_match.group("path")
        ext = original_match.group("ext")
        host = original_match.group("host")
        size = original_match.group("size")
        if size != "1400x1050":
            candidates.append(
                f"https://{host}/viewimage/{bucket}/{path}/1400x1050.{ext}"
            )
        if size not in {"1400x1050", "900x600"}:
            candidates.append(
                f"https://{host}/viewimage/{bucket}/{path}/900x600.{ext}"
            )
        if size not in {"1400x1050", "900x600"}:
            candidates.append(
                f"https://{host}/viewimage/{bucket}/{path}/800x800.{ext}"
            )
        if size not in {"1400x1050", "900x600", "800x800"}:
            candidates.append(
                f"https://{host}/viewimage/{bucket}/{path}/748x600.{ext}"
            )
        candidates.append(f"https://{host}/{bucket}/{path}.{ext}")

    deduped: List[str] = []
    seen = set()
    for candidate in candidates:
        cleaned = candidate.strip()
        if cleaned and cleaned not in seen:
            seen.add(cleaned)
            deduped.append(cleaned)

    def _score(candidate: str) -> tuple[int, int]:
        if "/viewimage/" not in candidate:
            return (0, 0)
        if "/1400x1050." in candidate:
            return (1, 0)
        if "/900x600." in candidate:
            return (2, 0)
        if "/800x800." in candidate:
            return (3, 0)
        if "/748x600." in candidate:
            return (4, 0)
        if "/262x262." in candidate:
            return (8, 0)
        if "/200x150." in candidate:
            return (9, 0)
        if "/174x116." in candidate:
            return (10, 0)
        if "/148x110." in candidate:
            return (11, 0)
        if "/124x82." in candidate:
            return (12, 0)
        return (7, len(candidate))

    return sorted(deduped, key=_score)


def derive_fang_album_image_candidate_urls(image_url: str | None) -> List[str]:
    normalized = _absolute_url(image_url)
    if not normalized:
        return []

    candidates: List[str] = [normalized]
    for old_size in ["/148x110.", "/174x116.", "/262x262."]:
        if old_size in normalized:
            candidates.append(normalized.replace(old_size, "/1400x1050."))

    original_match = re.match(
        r"https?://(?P<host>[^/]+)/viewimage/(?P<bucket>house|housepic|huxing)/(?P<path>.+)/(?:1400x1050|800x800|262x262|174x116|148x110)\.(?P<ext>jpg|jpeg|png|webp)(?:\?[^#]*)?$",
        normalized,
        re.IGNORECASE,
    )
    if original_match:
        bucket = original_match.group("bucket")
        path = original_match.group("path")
        ext = original_match.group("ext")
        host = original_match.group("host")
        candidates.append(f"https://{host}/{bucket}/{path}.{ext}")

    deduped: List[str] = []
    seen = set()
    for candidate in candidates:
        cleaned = candidate.strip()
        if cleaned and cleaned not in seen:
            seen.add(cleaned)
            deduped.append(cleaned)
    return deduped


def _pick_preferred_fang_album_image_url(candidates: List[str]) -> str | None:
    for candidate in candidates:
        if not re.search(r"/(?:148x110|174x116|262x262)\.", candidate):
            return candidate
    return candidates[0] if candidates else None


def _extract_photo_category_code(url: str | None) -> str | None:
    match = PHOTO_LIST_URL_RE.search(str(url or ""))
    return match.group(1) if match else None


def _extract_js_object_block(text: str, prefix: str) -> str:
    match = re.search(re.escape(prefix) + r"\s*=\s*\{(.*?)\};", text, re.DOTALL)
    return match.group(1) if match else ""


def _extract_js_object_field(block: str, field: str) -> str | None:
    if not block:
        return None
    match = re.search(rf"{re.escape(field)}\s*:\s*'([^']*)'", block)
    return _clean_text(match.group(1)) if match else None


def _extract_js_assignment(text: str, name: str) -> str | None:
    match = re.search(re.escape(name) + r"\s*=\s*'([^']*)'", text)
    return _clean_text(match.group(1)) if match else None


def _extract_js_assignment_any_quote(text: str, name: str) -> str | None:
    match = re.search(re.escape(name) + r"\s*=\s*(['\"])(.*?)\1", text, re.DOTALL)
    return _clean_text(match.group(2)) if match else None


def _extract_ub_field(text: str, name: str) -> str | None:
    match = re.search(rf'"vwn\.{re.escape(name)}":"([^"]*)"', text)
    return _clean_text(match.group(1)) if match else None


def _extract_developer_from_meta(meta_description: str | None) -> str | None:
    match = re.search(r"由([^，。]+?)负责开发", str(meta_description or ""))
    return _clean_text(match.group(1)) if match else None


def _extract_address_from_meta(meta_description: str | None) -> str | None:
    match = re.search(r"楼盘地址是([^，。]+)", str(meta_description or ""))
    return _clean_text(match.group(1)) if match else None


def _extract_price_from_meta(meta_description: str | None) -> str | None:
    match = re.search(r"房价(?:参考均价|待定|参考总价)?：?([^位，。]+)", str(meta_description or ""))
    return _clean_text(match.group(1)) if match else None


def _extract_info_value_by_heading(soup: BeautifulSoup, heading: str) -> str | None:
    normalized_heading = _clean_text(heading)
    for item in soup.select("div.information_li"):
        title_node = item.select_one("h3")
        title = _clean_text(title_node.get_text(" ", strip=True)) if title_node else None
        if not title or not normalized_heading or normalized_heading not in title:
            continue

        values = []
        for child in item.find_all(["span", "p"], recursive=False):
            text = _clean_text(child.get_text(" ", strip=True))
            if text:
                values.append(text)
        if values:
            return values[0]
        item_text = _clean_text(item.get_text(" ", strip=True))
        if item_text and normalized_heading:
            return _clean_text(item_text.replace(normalized_heading, "", 1))
    return None


def _extract_finish_info_from_detail_page(
    soup: BeautifulSoup,
    detail_url: str | None,
) -> Dict[str, str | None] | None:
    for item in soup.select("li"):
        left = item.select_one(".list-left")
        right = item.select_one(".list-right")
        left_text = _normalize_field_heading(left.get_text(" ", strip=True)) if left else None
        if left_text != "交房时间" or right is None:
            continue

        finish_date_text = _extract_direct_text(right) or _clean_text(right.get_text(" ", strip=True))
        link = right.select_one("a[href]")
        return {
            "finish_date": _normalize_partial_finish_date(finish_date_text),
            "finish_date_text": finish_date_text,
            "finish_detail_url": _absolute_url(link.get("href") if link else None, detail_url),
        }
    return None


def _extract_direct_text(node: Any) -> str | None:
    texts: List[str] = []
    for child in getattr(node, "children", []):
        if getattr(child, "name", None) is not None:
            continue
        cleaned = _clean_text(child)
        if cleaned:
            texts.append(cleaned)
    return _clean_text(" ".join(texts))


def _classify_floorplan_image_kind(label: str | None) -> str:
    normalized_label = str(label or "")
    if "测评" in normalized_label or "评测" in normalized_label:
        return "review"
    return "layout"


def _classify_mobile_floorplan_image_kind(
    *,
    label: str | None,
    source_key: str | None,
) -> str:
    normalized_label = str(label or "")
    normalized_source_key = str(source_key or "")
    if normalized_source_key == "hx" or "户型" in normalized_label:
        return "layout"
    if normalized_source_key == "spaceComplexPicUrl" or "顶部" in normalized_label:
        return "review"
    if normalized_source_key == "spaceRulerComplexPicUrl" or "空间测评" in normalized_label:
        return "space_ruler"
    if normalized_source_key == "windComplexPicUrl" or "通风测评" in normalized_label:
        return "wind"
    if "采光测评" in normalized_label:
        return "lighting"
    if "测评" in normalized_label or "评测" in normalized_label:
        return "review"
    return "other"


def _normalize_field_heading(value: str | None) -> str | None:
    text = _clean_text(value)
    if not text:
        return None
    return re.sub(r"[\s：:]+", "", text)


def _normalize_partial_finish_date(value: str | None) -> str | None:
    text = _clean_text(value)
    if not text:
        return None

    iso_date = _extract_iso_date(text)
    if iso_date:
        return iso_date

    match = YEAR_MONTH_DAY_RE.search(text)
    if not match:
        return None

    year = int(match.group(1))
    month = int(match.group(2))
    day = int(match.group(3)) if match.group(3) else calendar.monthrange(year, month)[1]
    return f"{year:04d}-{month:02d}-{day:02d}"


def _extract_iso_date(value: str | None) -> str | None:
    match = ISO_DATE_RE.search(str(value or ""))
    return match.group(1) if match else None


def _split_building_distribution(value: str | None) -> List[str]:
    text = _clean_text(value)
    if not text:
        return []

    items: List[str] = []
    seen = set()
    for raw in re.split(r"[，,、/\s]+", text):
        cleaned = _clean_text(raw)
        if not cleaned or cleaned in seen:
            continue
        seen.add(cleaned)
        items.append(cleaned)
    return items


def _extract_current_newcode_from_mobile_houseprice(url: str | None) -> str | None:
    return extract_mobile_houseprice_parts(url)[0]


def _extract_current_dongid_from_mobile_houseprice(url: str | None) -> str | None:
    return extract_mobile_houseprice_parts(url)[1]


def _extract_mobile_floorplan_detail_parts(url: str | None) -> tuple[str | None, str | None]:
    match = MOBILE_FLOORPLAN_DETAIL_URL_RE.search(str(url or ""))
    if not match:
        return None, None
    return match.group("newcode"), match.group("hxid")


def _find_current_building_switch_dongid(building_switches: List[Dict[str, Any]]) -> str | None:
    for item in building_switches:
        if item.get("is_current"):
            return _clean_text(item.get("dongid"))
    return None


def _normalize_mobile_capture_date(value: str | None) -> str | None:
    text = _clean_text(value)
    if not text:
        return None
    match = re.search(r"([0-9]{4})[./-]([0-9]{2})[./-]([0-9]{2})", text)
    if not match:
        return None
    return f"{int(match.group(1)):04d}-{int(match.group(2)):02d}-{int(match.group(3)):02d}"


def _normalize_mobile_houseprice_status(
    *,
    label: str | None,
    color: str | None,
) -> str:
    normalized_label = _clean_text(label)
    if normalized_label in {"未售", "在售"}:
        return "unsold"
    if normalized_label in {"已售", "售完"}:
        return "sold"
    if normalized_label in {"受理", "锁定", "已锁定"}:
        return "pending"

    normalized_color = (_clean_text(color) or "").lower()
    if normalized_color in {"#33cc00", "rgb(51,204,0)"}:
        return "unsold"
    if normalized_color in {"#ff0000", "rgb(255,0,0)"}:
        return "sold"
    if normalized_color in {"#ffcc99", "rgb(255,204,153)"}:
        return "pending"
    return "unknown"


def _normalize_floor_label(value: str | None) -> str | None:
    text = _clean_text(value)
    if not text:
        return None
    match = re.search(r"(\d+)", text)
    return match.group(1) if match else text


def _format_mobile_unit_label(index: int) -> str:
    return f"{index} 单元"


def _build_mobile_room_label(
    *,
    building_name: str | None,
    unit_no: str | None,
    floor_no: str | None,
    room_no: str | None,
) -> str | None:
    parts = [
        _clean_text(building_name),
        _clean_text(unit_no),
        _clean_text(floor_no),
        _clean_text(room_no),
    ]
    if not all(parts):
        return None
    return f"{parts[0]}-{parts[1]}-{parts[2]}-{parts[3]}"


def _format_mobile_total_price_text(value: Any) -> str | None:
    amount = _parse_first_number(value)
    if amount is None or amount <= 0:
        return None
    if amount.is_integer():
        return f"{int(amount)}万/套"
    return f"{amount}万/套"


def _extract_mobile_floorplan_summary_field(
    summary_text: str | None,
    *,
    label: str | None = None,
    prefix_position: int | None = None,
) -> str | None:
    text = _clean_text(summary_text)
    if not text:
        return None
    parts = [_clean_text(part) for part in text.split("|")]
    parts = [part for part in parts if part]
    if prefix_position is not None and 0 <= prefix_position < len(parts):
        return parts[prefix_position]
    if label is None:
        return None
    for part in parts:
        if not part or "：" not in part:
            continue
        current_label, current_value = part.split("：", 1)
        if _clean_text(current_label) == label:
            return _clean_text(current_value)
    return None


def _parse_mobile_space_metrics(section: Any) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for index, item in enumerate(section.select(".hx-pf-table table tr")[1:]):
        cells = item.find_all("td")
        if len(cells) < 5:
            continue
        label = _clean_text(cells[0].get_text(" ", strip=True))
        area_text = _clean_text(cells[1].get_text(" ", strip=True))
        width_text = _clean_text(cells[2].get_text(" ", strip=True))
        depth_text = _clean_text(cells[3].get_text(" ", strip=True))
        rating_text = _clean_text(cells[4].get_text(" ", strip=True))
        if not label:
            continue
        rows.append(
            {
                "group_key": "space",
                "metric_key": f"space_{index}",
                "label": label,
                "value_text": " | ".join(
                    part for part in [area_text, f"面宽{width_text}m" if width_text else None, f"进深{depth_text}m" if depth_text else None, rating_text] if part
                ),
                "sort_order": index,
                "extra": {
                    "area_sqm": _parse_first_number(area_text),
                    "width_m": _parse_first_number(width_text),
                    "depth_m": _parse_first_number(depth_text),
                    "rating": rating_text,
                },
            }
        )
    return rows


def _parse_mobile_lighting_metrics(section: Any) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for index, item in enumerate(section.select(".hx-pf-table table tr")[1:]):
        cells = item.find_all("td")
        if len(cells) < 3:
            continue
        label = _clean_text(cells[0].get_text(" ", strip=True))
        percent_text = _clean_text(cells[1].get_text(" ", strip=True))
        rating_text = _clean_text(cells[2].get_text(" ", strip=True))
        if not label:
            continue
        rows.append(
            {
                "group_key": "lighting",
                "metric_key": f"lighting_{index}",
                "label": label,
                "value_text": percent_text or rating_text,
                "sort_order": index,
                "extra": {
                    "light_percent": _parse_first_number(percent_text),
                    "rating": rating_text,
                },
            }
        )
    return rows


def _parse_mobile_room_detail_metrics(section: Any) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    headings = section.find_all("h4")
    for index, heading in enumerate(headings):
        header_text = _clean_text(heading.get_text(" ", strip=True))
        if not header_text:
            continue
        room_name_match = re.search(r"([^\s]+)\s+([0-9.]+㎡)\s+\|\s+面宽([0-9.]+)m\s+\|\s+进深([0-9.]+)m", header_text)
        room_name = _clean_text(room_name_match.group(1)) if room_name_match else header_text
        detail_items: List[str] = []
        sibling = heading.next_sibling
        while sibling is not None:
            sibling_name = getattr(sibling, "name", None)
            if sibling_name == "h4":
                break
            if sibling_name == "ul" and "hx-xj-list" in (sibling.get("class") or []):
                for item in sibling.select("li"):
                    item_text = _clean_text(item.get_text(" ", strip=True))
                    if item_text:
                        detail_items.append(item_text)
            sibling = sibling.next_sibling

        rows.append(
            {
                "group_key": "room_detail",
                "metric_key": f"room_detail_{index}",
                "label": room_name,
                "value_text": header_text,
                "sort_order": index,
                "extra": {
                    "area_sqm": _parse_first_number(room_name_match.group(2)) if room_name_match else None,
                    "width_m": _parse_first_number(room_name_match.group(3)) if room_name_match else None,
                    "depth_m": _parse_first_number(room_name_match.group(4)) if room_name_match else None,
                    "detail_items": detail_items,
                },
            }
        )
    return rows


def _absolute_url(url: str | None, base_url: str | None = None) -> str | None:
    value = str(url or "").strip()
    if not value:
        return None
    if value.startswith("//"):
        return f"https:{value}"
    if value.startswith("http://") or value.startswith("https://"):
        return value
    if base_url:
        return urljoin(base_url, value)
    return value


def _parse_first_number(value: Any) -> float | None:
    match = NUMBER_RE.search(str(value or ""))
    if not match:
        return None
    return float(match.group(0))


def _parse_first_int(value: Any) -> int | None:
    number = _parse_first_number(value)
    return int(number) if number is not None else None


def _extract_css_value(style_text: str | None, property_name: str) -> str | None:
    if not style_text:
        return None
    match = re.search(rf"{re.escape(property_name)}\s*:\s*([^;]+)", style_text, re.IGNORECASE)
    return _clean_text(match.group(1)) if match else None


def _clean_text(value: Any) -> str | None:
    text = str(value or "").replace("\xa0", " ")
    text = re.sub(r"\s+", " ", text).strip()
    return text or None
