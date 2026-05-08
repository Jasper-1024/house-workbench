from __future__ import annotations

from typing import Any, Dict, Iterable, List

from tj_house_pipeline.adapters.base import SourceAdapter
from tj_house_pipeline.http_client import BoundedHttpClient
from tj_house_pipeline.models import RunConfig, RunSummary
from tj_house_pipeline.snapshots import SnapshotWriter, utc_now_iso


class LegacyOfficialAdapter(SourceAdapter):
    source_name = "legacy_official"

    def run(
        self,
        *,
        config: RunConfig,
        client: BoundedHttpClient,
        snapshots: SnapshotWriter,
        logger,
        run_id: str,
    ) -> RunSummary:
        base_url = config.source_options.get("base_url", "http://125.39.179.72:9091")
        filters = dict(config.source_options.get("list_filters", {}))
        detail_limit = max(config.request_bounds.detail_limit, 0)
        sale_page_size = int(config.source_options.get("sales_page_size", 50))

        notes: List[str] = []
        detail_count = 0

        for page in range(1, config.request_bounds.page_limit + 1):
            payload = {
                "current": page,
                "fwlx": "",
                "fwyt": "",
                "jtmc": "",
                "kfqy": "",
                "lpmc": "",
                "pageSize": config.request_bounds.page_size,
                "qs": "",
                "xcam": "",
                "xkzbh": "",
                "xmxx": "",
            }
            payload.update(filters)

            request_record, response_record = client.request(
                method="POST",
                url=f"{base_url}/xsxk/ipageList",
                json_body=payload,
            )
            collected_at = utc_now_iso()
            snapshots.save_raw(
                label=f"list_page_{page:03d}",
                request_record=request_record,
                response_record=response_record,
                collected_at=collected_at,
            )
            body = response_record.body
            records = body.get("data", {}).get("records", []) if isinstance(body, dict) else []
            normalized_records = [
                _normalize_record(
                    source=self.source_name,
                    run_id=run_id,
                    collected_at=collected_at,
                    record_type="permit_listing",
                    source_identifier=record.get("id") or record.get("xkzbh"),
                    payload=record,
                )
                for record in records
            ]
            if normalized_records:
                snapshots.append_normalized(record_type="permit_listing", records=normalized_records)
            logger.info("legacy list page=%s records=%s", page, len(records))

            if not records:
                notes.append(f"list page {page} returned no records")
                break

            for record in records:
                if detail_count >= detail_limit:
                    break

                detail_id = record.get("id")
                permit_number = record.get("xkzbh")
                if not detail_id or not permit_number:
                    continue

                self._fetch_detail(
                    base_url=base_url,
                    detail_id=detail_id,
                    permit_number=permit_number,
                    sale_page_size=sale_page_size,
                    client=client,
                    snapshots=snapshots,
                    logger=logger,
                    run_id=run_id,
                )
                detail_count += 1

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
        base_url: str,
        detail_id: str,
        permit_number: str,
        sale_page_size: int,
        client: BoundedHttpClient,
        snapshots: SnapshotWriter,
        logger,
        run_id: str,
    ) -> None:
        collected_at = utc_now_iso()
        detail_request, detail_response = client.request(
            method="GET",
            url=f"{base_url}/xsxk/findById",
            params={"id": detail_id},
        )
        snapshots.save_raw(
            label=f"detail_{permit_number}",
            request_record=detail_request,
            response_record=detail_response,
            collected_at=collected_at,
        )
        detail_payload = detail_response.body.get("data", {}) if isinstance(detail_response.body, dict) else {}
        snapshots.append_normalized(
            record_type="permit_detail",
            records=[
                _normalize_record(
                    source=self.source_name,
                    run_id=run_id,
                    collected_at=collected_at,
                    record_type="permit_detail",
                    source_identifier=detail_payload.get("id") or permit_number,
                    payload=detail_payload,
                )
            ],
        )

        sales_request, sales_response = client.request(
            method="POST",
            url=f"{base_url}/xsxk/fwxxIpageList",
            json_body={"current": 1, "pageSize": sale_page_size, "xkzbh": permit_number},
        )
        snapshots.save_raw(
            label=f"sales_page_001_{permit_number}",
            request_record=sales_request,
            response_record=sales_response,
            collected_at=collected_at,
        )
        sales_records = sales_response.body.get("data", {}).get("records", []) if isinstance(sales_response.body, dict) else []
        normalized_sales = [
            _normalize_record(
                source=self.source_name,
                run_id=run_id,
                collected_at=collected_at,
                record_type="house_sale_status",
                source_identifier=sales_record.get("fw_id") or permit_number,
                payload=sales_record,
            )
            for sales_record in sales_records
        ]
        if normalized_sales:
            snapshots.append_normalized(record_type="house_sale_status", records=normalized_sales)
        logger.info("legacy detail permit=%s sale_records=%s", permit_number, len(sales_records))


def _normalize_record(
    *,
    source: str,
    run_id: str,
    collected_at: str,
    record_type: str,
    source_identifier: str,
    payload: Dict[str, Any],
) -> Dict[str, Any]:
    return {
        "source": source,
        "record_type": record_type,
        "collected_at": collected_at,
        "identifiers": {
            "source_identifier": source_identifier,
            "permit_number": payload.get("xkzbh") or payload.get("xszh"),
            "project_name": payload.get("lpmc") or payload.get("xmmc"),
            "developer_name": payload.get("kfqy") or payload.get("gsmc"),
        },
        "provenance": {
            "run_id": run_id,
            "source": source,
            "record_type": record_type,
        },
        "data": payload,
    }
