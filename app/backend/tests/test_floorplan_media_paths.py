from pathlib import Path

import pytest

from tj_house_backend.floorplan_editing import save_uploaded_media


def test_save_uploaded_media_rejects_paths_outside_media_root(tmp_path: Path) -> None:
    media_root = tmp_path / "media-root"
    media_root.mkdir(parents=True)

    with pytest.raises(ValueError, match="invalid media path"):
        save_uploaded_media(
            media_root=media_root,
            project_id="../escape",
            floorplan_id="floorplan-1",
            category="photos",
            original_filename="onsite.jpg",
            content_type="image/jpeg",
            data=b"fake-jpg",
        )

