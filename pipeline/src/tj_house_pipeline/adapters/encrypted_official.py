from __future__ import annotations

import re
from typing import Any, Dict, Iterable, List

from tj_house_pipeline.adapters.base import SourceAdapter
from tj_house_pipeline.crypto_bridge import OfficialCryptoBridge
from tj_house_pipeline.http_client import BoundedHttpClient
from tj_house_pipeline.models import RunConfig, RunSummary
from tj_house_pipeline.snapshots import SnapshotWriter, utc_now_iso


class EncryptedOfficialAdapter(SourceAdapter):
    source_name = "encrypted_official"

    def run(
        self,
        *,
        config: RunConfig,
        client: BoundedHttpClient,
        snapshots: SnapshotWriter,
        logger,
        run_id: str,
    ) -> RunSummary:
        base_url = config.source_options.get("base_url", "https://szzj.zfcxjs.tj.gov.cn:9000")
        endpoint = config.source_options.get(
            "list_endpoint",
            "/api/spfxsxkqyd/xsxkLogin/publicGETxkzgsList",
        )
        detail_endpoint = config.source_options.get(
            "detail_endpoint",
            "/api/spfxsxkqyd/xsxkLogin/publicGETXkzAndZjjg",
        )
        lpxx_endpoint = config.source_options.get(
            "lpxx_endpoint",
            "/api/spfxsxkqyd/xsxkLogin/newGETLpxx",
        )
        filters = dict(config.source_options.get("list_filters", {}))
        detail_zzlx = config.source_options.get("detail_zzlx", 4)
        detail_licno_field_raw = config.source_options.get("detail_licno_field")
        detail_licno_field = (
            str(detail_licno_field_raw).strip() if detail_licno_field_raw else None
        )
        lpxx_limit = max(int(config.source_options.get("lpxx_limit", 0)), 0)
        crypto = OfficialCryptoBridge()
        notes: List[str] = []
        detail_requests_remaining = max(config.request_bounds.detail_limit, 0)

        for page in range(1, config.request_bounds.page_limit + 1):
            payload = {
                "pageindex": page,
                "pagesize": config.request_bounds.page_size,
                "xkzh": "",
                "gsmc": "",
                "xmmc": "",
                "fzqs": "",
                "fzzz": "",
            }
            payload.update(filters)

            encrypted_request = crypto.encrypt_request(payload)
            request_record, response_record = client.request(
                method="POST",
                url=f"{base_url}{endpoint}",
                headers={
                    "content-type": "application/json;charset=UTF-8",
                    "app-key": encrypted_request["appkey"],
                    "MD5": encrypted_request["md5"],
                },
                json_body=encrypted_request["data"],
            )
            collected_at = utc_now_iso()
            snapshots.save_raw(
                label=f"list_page_{page:03d}",
                request_record=request_record,
                response_record=response_record,
                collected_at=collected_at,
            )

            decrypted = crypto.decrypt_response(
                response_headers=response_record.headers,
                response_body=response_record.body,
            )
            rows = decrypted.get("data")
            if not isinstance(rows, list):
                rows = decrypted.get("rows", [])
            normalized_records = [
                {
                    "source": self.source_name,
                    "record_type": "permit_listing",
                    "collected_at": collected_at,
                    "identifiers": {
                        "source_identifier": row.get("xkzh") or row.get("xmmc"),
                        "permit_number": row.get("xkzh"),
                        "project_name": row.get("xmmc"),
                        "developer_name": row.get("gsmc"),
                    },
                    "provenance": {
                        "run_id": run_id,
                        "source": self.source_name,
                        "record_type": "permit_listing",
                    },
                    "data": row,
                }
                for row in rows
            ]
            if normalized_records:
                snapshots.append_normalized(record_type="permit_listing", records=normalized_records)
            logger.info("encrypted list page=%s records=%s", page, len(normalized_records))

            if not normalized_records:
                notes.append(f"encrypted list page {page} returned no rows")
                break

            if detail_requests_remaining > 0:
                for row in rows[:detail_requests_remaining]:
                    notes.extend(
                        self._fetch_detail(
                            row=row,
                            base_url=base_url,
                            detail_endpoint=detail_endpoint,
                            lpxx_endpoint=lpxx_endpoint,
                            detail_zzlx=detail_zzlx,
                            detail_licno_field=detail_licno_field,
                            lpxx_limit=lpxx_limit,
                            crypto=crypto,
                            client=client,
                            snapshots=snapshots,
                            logger=logger,
                            run_id=run_id,
                        )
                    )
                    detail_requests_remaining -= 1
                    if detail_requests_remaining <= 0:
                        break

        return RunSummary(
            source=self.source_name,
            run_id=run_id,
            success=True,
            requests_made=client.request_count,
            normalized_counts=snapshots.normalized_counts,
            raw_snapshots=snapshots.raw_paths,
            notes=notes,
        )

    def _fetch_detail(
        self,
        *,
        row: Dict[str, Any],
        base_url: str,
        detail_endpoint: str,
        lpxx_endpoint: str,
        detail_zzlx: Any,
        detail_licno_field: str | None,
        lpxx_limit: int,
        crypto: OfficialCryptoBridge,
        client: BoundedHttpClient,
        snapshots: SnapshotWriter,
        logger,
        run_id: str,
    ) -> List[str]:
        notes: List[str] = []
        bjh = str(row.get("bjh") or "").strip()
        extra_permit = row.get(detail_licno_field) if detail_licno_field else None
        permit_number = str(row.get("xkzh") or extra_permit or "").strip()

        licno: str | None = None
        if detail_licno_field:
            licno_candidate = str(row.get(detail_licno_field) or "").strip()
            # The official detail route can omit `licno` entirely (QR/list link does).
            # If a value is provided, it appears to be parsed as hex server-side, so avoid
            # sending human-readable permit numbers like "2026-0182" which contain "-".
            if licno_candidate and _is_hex_string(licno_candidate):
                licno = licno_candidate
        label_token = _slugify(permit_number or bjh or "detail")

        if not bjh:
            notes.append("encrypted detail skipped because bjh is missing")
            return notes

        detail_payload: Dict[str, Any] = {
            "bjh": bjh,
            "zzlx": detail_zzlx,
        }
        if licno:
            detail_payload["licno"] = licno
        collected_at, decrypted = self._post_encrypted(
            url=f"{base_url}{detail_endpoint}",
            payload=detail_payload,
            label=f"detail_{label_token}",
            crypto=crypto,
            client=client,
            snapshots=snapshots,
        )
        detail_code = decrypted.get("code")
        logger.info("encrypted detail permit=%s code=%s", permit_number or bjh, detail_code)

        if detail_code == 5365591:
            notes.append(
                f"encrypted detail permit {permit_number or bjh} hit verification gate code 5365591"
            )
            return notes

        detail_data = decrypted.get("data")
        if not isinstance(detail_data, dict):
            notes.append(
                f"encrypted detail permit {permit_number or bjh} returned non-dict data"
            )
            return notes

        snapshots.append_normalized(
            record_type="permit_detail",
            records=[
                _normalize_record(
                    source=self.source_name,
                    run_id=run_id,
                    collected_at=collected_at,
                    record_type="permit_detail",
                    source_identifier=bjh,
                    payload=detail_data,
                    permit_number=permit_number,
                    project_name=row.get("xmmc"),
                    developer_name=row.get("gsmc"),
                )
            ],
        )

        candidates = _extract_lpxx_candidates(detail_data)
        if not candidates:
            notes.append(f"encrypted detail permit {permit_number or bjh} returned no lpxx candidates")
            return notes

        for index, candidate in enumerate(candidates[:lpxx_limit], start=1):
            lpxx_payload: Dict[str, Any] = {
                "bjh": bjh,
                "zzlx": detail_zzlx,
                "fwzl": candidate["fwzl"],
            }
            if licno:
                lpxx_payload["licno"] = licno
            lpxx_collected_at, lpxx_decrypted = self._post_encrypted(
                url=f"{base_url}{lpxx_endpoint}",
                payload=lpxx_payload,
                label=f"lpxx_{label_token}_{index:02d}",
                crypto=crypto,
                client=client,
                snapshots=snapshots,
            )
            lpxx_code = lpxx_decrypted.get("code")
            logger.info(
                "encrypted lpxx permit=%s fwzl=%s code=%s",
                permit_number or bjh,
                candidate["fwzl"],
                lpxx_code,
            )
            if lpxx_code == 5365591:
                notes.append(
                    f"encrypted lpxx permit {permit_number or bjh} fwzl {candidate['fwzl']} hit verification gate code 5365591"
                )
                continue

            lpxx_data = lpxx_decrypted.get("data")
            if lpxx_data is None:
                notes.append(
                    f"encrypted lpxx permit {permit_number or bjh} fwzl {candidate['fwzl']} returned no data"
                )
                continue

            snapshots.append_normalized(
                record_type="building_detail",
                records=[
                    _normalize_record(
                        source=self.source_name,
                        run_id=run_id,
                        collected_at=lpxx_collected_at,
                        record_type="building_detail",
                        source_identifier=f"{bjh}:{candidate['fwzl']}",
                        payload={
                            "request": lpxx_payload,
                            "response": lpxx_data,
                            "candidate": candidate["item"],
                        },
                        permit_number=permit_number,
                        project_name=row.get("xmmc"),
                        developer_name=row.get("gsmc"),
                    )
                ],
            )

        return notes

    def _post_encrypted(
        self,
        *,
        url: str,
        payload: Dict[str, Any],
        label: str,
        crypto: OfficialCryptoBridge,
        client: BoundedHttpClient,
        snapshots: SnapshotWriter,
    ) -> tuple[str, Dict[str, Any]]:
        encrypted_request = crypto.encrypt_request(payload)
        request_record, response_record = client.request(
            method="POST",
            url=url,
            headers={
                "content-type": "application/json;charset=UTF-8",
                "app-key": encrypted_request["appkey"],
                "MD5": encrypted_request["md5"],
            },
            json_body=encrypted_request["data"],
        )
        collected_at = utc_now_iso()
        snapshots.save_raw(
            label=label,
            request_record=request_record,
            response_record=response_record,
            collected_at=collected_at,
        )
        decrypted = crypto.decrypt_response(
            response_headers=response_record.headers,
            response_body=response_record.body,
        )
        return collected_at, decrypted


def _normalize_record(
    *,
    source: str,
    run_id: str,
    collected_at: str,
    record_type: str,
    source_identifier: str,
    payload: Dict[str, Any],
    permit_number: str | None,
    project_name: str | None,
    developer_name: str | None,
) -> Dict[str, Any]:
    return {
        "source": source,
        "record_type": record_type,
        "collected_at": collected_at,
        "identifiers": {
            "source_identifier": source_identifier,
            "permit_number": permit_number,
            "project_name": project_name,
            "developer_name": developer_name,
        },
        "provenance": {
            "run_id": run_id,
            "source": source,
            "record_type": record_type,
        },
        "data": payload,
    }


def _extract_lpxx_candidates(detail_data: Dict[str, Any]) -> List[Dict[str, Any]]:
    seen: set[str] = set()
    candidates: List[Dict[str, Any]] = []
    for key, value in detail_data.items():
        if not isinstance(value, list):
            continue
        for item in value:
            if not isinstance(item, dict):
                continue
            fwzl = str(item.get("zhuanghao") or item.get("fwzl") or "").strip()
            if not fwzl or fwzl in seen:
                continue
            seen.add(fwzl)
            candidates.append({"source_key": key, "fwzl": fwzl, "item": item})
    return candidates


def _slugify(value: str) -> str:
    return re.sub(r"[^0-9A-Za-z_.-]+", "_", value).strip("_") or "detail"


def _is_hex_string(value: str) -> bool:
    return bool(re.fullmatch(r"[0-9A-Fa-f]+", value))
