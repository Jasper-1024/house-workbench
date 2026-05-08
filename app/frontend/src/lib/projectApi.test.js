import { describe, expect, it, vi } from "vitest";
import {
  acquireEditLease,
  createProject,
  createProjectFloorplan,
  createProjectFloorplanNote,
  createProjectNote,
  deleteProjectFloorplan,
  deleteProjectFloorplanImage,
  deleteProjectFloorplanNote,
  deleteProjectFloorplanPhoto,
  deleteProjectNote,
  fetchEditLeaseStatus,
  fetchProjectDetail,
  fetchProjectEditContext,
  fetchProjectList,
  releaseEditLease,
  saveProjectEditSession,
  saveProjectFloorplanEditSession,
  renewEditLease,
  updateProjectFloorplanDecisionTag,
  updateProjectFloorplan,
  updateProjectFloorplanNote,
  updateProjectNote,
  uploadProjectFloorplanImage,
  uploadProjectFloorplanPhoto
} from "./projectApi.js";

describe("projectApi", () => {
  it("supports a root-relative deployment api base for request paths", async () => {
    window.history.replaceState({}, "", "/demo");

    const fetchImpl = vi.fn(async () => ({
      ok: true,
      text: async () =>
        JSON.stringify({
          items: []
        })
    }));

    await fetchProjectList({
      env: {
        VITE_API_BASE_URL: "/api"
      },
      fetchImpl
    });

    expect(fetchImpl).toHaveBeenCalledWith("/api/projects");
  });

  it("resolves relative local media URLs against the configured API base URL", async () => {
    const fetchImpl = vi.fn(async () => ({
      ok: true,
      text: async () =>
        JSON.stringify({
          project_id: "demo-1",
          display_name: "演示项目",
          media: {
            floorplans: [
              {
                floorplan_id: "demo-floorplan-1",
                local_media_url: "/media/demo/floorplans/demo-1/01.jpg",
                detail_media_url: "/media/demo/floorplans/demo-1/01-review.png",
                image_items: [
                  {
                    image_id: "demo-image-review-1",
                    local_media_url: "/media/demo/floorplans/demo-1/01-review.png",
                    media_url: "/media/demo/floorplans/demo-1/01-review.png"
                  },
                  {
                    image_id: "demo-image-layout-1",
                    local_media_url: "/media/demo/floorplans/demo-1/01.jpg",
                    media_url: "/media/demo/floorplans/demo-1/01.jpg"
                  }
                ]
              }
            ],
            photos: [
              {
                photo_id: "demo-photo-1",
                local_media_url: "/media/demo/photos/demo-1/01.jpg"
              }
            ]
          }
        })
    }));

    const detail = await fetchProjectDetail("demo-1", {
      env: {
        VITE_API_BASE_URL: "http://127.0.0.1:8010"
      },
      fetchImpl
    });

    expect(detail.media.floorplans[0].local_media_url).toBe(
      "http://127.0.0.1:8010/media/demo/floorplans/demo-1/01.jpg?v=demo-floorplan-1"
    );
    expect(detail.media.floorplans[0].detail_media_url).toBe(
      "http://127.0.0.1:8010/media/demo/floorplans/demo-1/01-review.png?v=demo-floorplan-1%3Areview"
    );
    expect(detail.media.floorplans[0].image_items[0].local_media_url).toBe(
      "http://127.0.0.1:8010/media/demo/floorplans/demo-1/01-review.png?v=demo-image-review-1"
    );
    expect(detail.media.floorplans[0].image_items[1].media_url).toBe(
      "http://127.0.0.1:8010/media/demo/floorplans/demo-1/01.jpg?v=demo-image-layout-1"
    );
    expect(detail.media.photos[0].local_media_url).toBe(
      "http://127.0.0.1:8010/media/demo/photos/demo-1/01.jpg?v=demo-photo-1"
    );
  });

  it("resolves relative local media URLs against the current origin when using a relative api base", async () => {
    window.history.replaceState({}, "", "/detail");
    const runtimeOrigin = window.location.origin;

    const fetchImpl = vi.fn(async () => ({
      ok: true,
      text: async () =>
        JSON.stringify({
          project_id: "demo-1",
          display_name: "演示项目",
          media: {
            floorplans: [
              {
                floorplan_id: "demo-floorplan-1",
                local_media_url: "/media/demo/floorplans/demo-1/01.jpg"
              }
            ],
            photos: [
              {
                photo_id: "demo-photo-1",
                local_media_url: "/media/demo/photos/demo-1/01.jpg"
              }
            ]
          }
        })
    }));

    const detail = await fetchProjectDetail("demo-1", {
      env: {
        VITE_API_BASE_URL: "/api"
      },
      fetchImpl
    });

    expect(fetchImpl).toHaveBeenCalledWith(
      "/api/projects/demo-1"
    );
    expect(detail.media.floorplans[0].local_media_url).toBe(
      `${runtimeOrigin}/media/demo/floorplans/demo-1/01.jpg?v=demo-floorplan-1`
    );
    expect(detail.media.photos[0].local_media_url).toBe(
      `${runtimeOrigin}/media/demo/photos/demo-1/01.jpg?v=demo-photo-1`
    );
  });

  it("calls the unified project editing endpoints with the expected paths and payloads", async () => {
    const fetchImpl = vi.fn(async () => ({
      ok: true,
      text: async () =>
        JSON.stringify({
          project_id: "demo-1",
          display_name: "演示项目",
          current_point: {
            longitude_gcj02: 117.2264,
            latitude_gcj02: 39.1211
          },
          source_point: {
            longitude_gcj02: 117.2064,
            latitude_gcj02: 39.1011
          }
        })
    }));
    const env = {
      VITE_API_BASE_URL: "http://127.0.0.1:8010"
    };

    await fetchProjectEditContext("demo-1", { env, fetchImpl });
    await saveProjectEditSession(
      "demo-1",
      {
        field_overrides: {
          display_name: "演示项目（修订）"
        },
        point_draft: {
          longitude_gcj02: 117.2464,
          latitude_gcj02: 39.1411
        },
        selected_boundary_candidate_id: "boundary-1",
        deleted_boundary_candidate_ids: ["boundary-2"]
      },
      {
        env,
        expectedRevision: 4,
        fetchImpl,
        leaseToken: "lease-123"
      }
    );

    expect(fetchImpl).toHaveBeenNthCalledWith(
      1,
      "http://127.0.0.1:8010/projects/demo-1/edit-context",
      expect.objectContaining({
        body: undefined,
        headers: undefined,
        method: "GET"
      })
    );
    expect(fetchImpl).toHaveBeenNthCalledWith(
      2,
      "http://127.0.0.1:8010/projects/demo-1/edit-session",
      expect.objectContaining({
        body: JSON.stringify({
          field_overrides: {
            display_name: "演示项目（修订）"
          },
          point_draft: {
            longitude_gcj02: 117.2464,
            latitude_gcj02: 39.1411
          },
          selected_boundary_candidate_id: "boundary-1",
          deleted_boundary_candidate_ids: ["boundary-2"]
        }),
        headers: {
          "Content-Type": "application/json",
          "X-TJ-House-Expected-Revision": "4",
          "X-TJ-House-Lease-Token": "lease-123"
        },
        method: "PUT"
      })
    );
  });

  it("calls edit lease endpoints with the expected payloads", async () => {
    const fetchImpl = vi.fn(async () => ({
      ok: true,
      text: async () =>
        JSON.stringify({
          active: true,
          holder_user: "alice",
          lease_token: "lease-123",
          renew_interval_seconds: 30
        })
    }));
    const env = {
      VITE_API_BASE_URL: "http://127.0.0.1:8010"
    };

    await fetchEditLeaseStatus({ env, fetchImpl });
    await acquireEditLease(
      {
        client_id: "alice-tab",
        editing_project_id: "demo-1"
      },
      { env, fetchImpl }
    );
    await renewEditLease(
      {
        client_id: "alice-tab",
        editing_project_id: "demo-1",
        lease_token: "lease-123"
      },
      { env, fetchImpl }
    );
    await releaseEditLease(
      {
        client_id: "alice-tab",
        lease_token: "lease-123"
      },
      { env, fetchImpl }
    );

    expect(fetchImpl).toHaveBeenNthCalledWith(
      1,
      "http://127.0.0.1:8010/edit-lease",
      expect.objectContaining({
        body: undefined,
        headers: undefined,
        method: "GET"
      })
    );
    expect(fetchImpl).toHaveBeenNthCalledWith(
      2,
      "http://127.0.0.1:8010/edit-lease/acquire",
      expect.objectContaining({
        body: JSON.stringify({
          client_id: "alice-tab",
          editing_project_id: "demo-1"
        }),
        headers: {
          "Content-Type": "application/json"
        },
        method: "POST"
      })
    );
    expect(fetchImpl).toHaveBeenNthCalledWith(
      3,
      "http://127.0.0.1:8010/edit-lease/renew",
      expect.objectContaining({
        body: JSON.stringify({
          client_id: "alice-tab",
          editing_project_id: "demo-1",
          lease_token: "lease-123"
        }),
        headers: {
          "Content-Type": "application/json"
        },
        method: "POST"
      })
    );
    expect(fetchImpl).toHaveBeenNthCalledWith(
      4,
      "http://127.0.0.1:8010/edit-lease/release",
      expect.objectContaining({
        body: JSON.stringify({
          client_id: "alice-tab",
          lease_token: "lease-123"
        }),
        headers: {
          "Content-Type": "application/json"
        },
        method: "POST"
      })
    );
  });

  it("calls the create-project endpoint with the expected payload", async () => {
    const fetchImpl = vi.fn(async () => ({
      ok: true,
      text: async () =>
        JSON.stringify({
          project_id: "local-project:abcd1234"
        })
    }));
    const env = {
      VITE_API_BASE_URL: "http://127.0.0.1:8010"
    };

    await createProject(
      {
        district: "河北区",
        longitude_gcj02: 117.2555,
        latitude_gcj02: 39.1355
      },
      { env, fetchImpl }
    );

    expect(fetchImpl).toHaveBeenCalledWith(
      "http://127.0.0.1:8010/projects",
      expect.objectContaining({
        body: JSON.stringify({
          district: "河北区",
          longitude_gcj02: 117.2555,
          latitude_gcj02: 39.1355
        }),
        headers: {
          "Content-Type": "application/json"
        },
        method: "POST"
      })
    );
  });

  it("calls floorplan editing endpoints with the expected payloads and multipart bodies", async () => {
    const fetchImpl = vi.fn(async (url) => ({
      ok: true,
      text: async () => {
        if (String(url).includes("/notes")) {
          return JSON.stringify({
            note_id: "note-1",
            body: "采光不错"
          });
        }

        return JSON.stringify({
          floorplan_id: "floorplan-1",
          image_items: [
            {
              image_id: "image-1",
              kind: "layout",
              label: "户型图",
              media_relative_path: "local-edits/floorplans/demo-1/floorplan-1/layout.jpg"
            }
          ],
          photos: [
            {
              photo_id: "photo-1",
              title: "现场补拍",
              media_relative_path: "local-edits/floorplans/demo-1/floorplan-1/photo.jpg"
            }
          ]
        });
      }
    }));
    const env = {
      VITE_API_BASE_URL: "http://127.0.0.1:8010"
    };
    const imageFile = new File(["layout"], "layout.jpg", {
      type: "image/jpeg"
    });
    const photoFile = new File(["photo"], "photo.jpg", {
      type: "image/jpeg"
    });

    await createProjectFloorplan(
      "demo-1",
      {
        layout_name: "建面 118㎡",
        layout_structure: "4室2厅2卫"
      },
      {
        env,
        expectedRevision: 7,
        fetchImpl,
        leaseToken: "lease-123"
      }
    );
    await updateProjectFloorplan(
      "demo-1",
      "floorplan-1",
      {
        sale_status: "在售",
        price_total_effective_text: "338万元/套"
      },
      {
        env,
        expectedRevision: 2,
        fetchImpl,
        leaseToken: "lease-123"
      }
    );
    await saveProjectFloorplanEditSession(
      "demo-1",
      "floorplan-1",
      {
        floorplan: {
          sale_status: "待售"
        },
        note_updates: [
          {
            note_id: "note-1",
            body: "统一保存"
          }
        ],
        deleted_image_ids: ["image-1"],
        deleted_photo_ids: ["photo-1"],
        deleted_note_ids: ["note-2"]
      },
      {
        env,
        expectedRevision: 3,
        fetchImpl,
        leaseToken: "lease-123"
      }
    );
    await deleteProjectFloorplan("demo-1", "floorplan-1", {
      env,
      expectedRevision: 8,
      fetchImpl,
      leaseToken: "lease-123"
    });
    await uploadProjectFloorplanImage(
      "demo-1",
      "floorplan-1",
      {
        file: imageFile,
        kind: "layout",
        label: "户型图"
      },
      { env, fetchImpl }
    );
    await deleteProjectFloorplanImage("demo-1", "floorplan-1", "image-1", {
      env,
      expectedRevision: 4,
      fetchImpl,
      leaseToken: "lease-123"
    });
    await uploadProjectFloorplanPhoto(
      "demo-1",
      "floorplan-1",
      {
        file: photoFile,
        title: "现场补拍"
      },
      { env, fetchImpl }
    );
    await deleteProjectFloorplanPhoto("demo-1", "floorplan-1", "photo-1", {
      env,
      expectedRevision: 5,
      fetchImpl,
      leaseToken: "lease-123"
    });
    await createProjectFloorplanNote(
      "demo-1",
      "floorplan-1",
      {
        body: "采光不错"
      },
      { env, fetchImpl }
    );
    await updateProjectFloorplanNote(
      "demo-1",
      "floorplan-1",
      "note-1",
      {
        body: "餐客厅动线更顺"
      },
      {
        env,
        expectedRevision: 6,
        fetchImpl,
        leaseToken: "lease-123"
      }
    );
    await deleteProjectFloorplanNote("demo-1", "floorplan-1", "note-1", {
      env,
      expectedRevision: 7,
      fetchImpl,
      leaseToken: "lease-123"
    });

    expect(fetchImpl).toHaveBeenNthCalledWith(
      1,
      "http://127.0.0.1:8010/projects/demo-1/floorplans",
      expect.objectContaining({
        body: JSON.stringify({
          layout_name: "建面 118㎡",
          layout_structure: "4室2厅2卫"
        }),
        headers: {
          "Content-Type": "application/json",
          "X-TJ-House-Expected-Revision": "7",
          "X-TJ-House-Lease-Token": "lease-123"
        },
        method: "POST"
      })
    );
    expect(fetchImpl).toHaveBeenNthCalledWith(
      2,
      "http://127.0.0.1:8010/projects/demo-1/floorplans/floorplan-1",
      expect.objectContaining({
        body: JSON.stringify({
          sale_status: "在售",
          price_total_effective_text: "338万元/套"
        }),
        headers: {
          "Content-Type": "application/json",
          "X-TJ-House-Expected-Revision": "2",
          "X-TJ-House-Lease-Token": "lease-123"
        },
        method: "PUT"
      })
    );
    expect(fetchImpl).toHaveBeenNthCalledWith(
      3,
      "http://127.0.0.1:8010/projects/demo-1/floorplans/floorplan-1/edit-session",
      expect.objectContaining({
        body: JSON.stringify({
          floorplan: {
            sale_status: "待售"
          },
          note_updates: [
            {
              note_id: "note-1",
              body: "统一保存"
            }
          ],
          deleted_image_ids: ["image-1"],
          deleted_photo_ids: ["photo-1"],
          deleted_note_ids: ["note-2"]
        }),
        headers: {
          "Content-Type": "application/json",
          "X-TJ-House-Expected-Revision": "3",
          "X-TJ-House-Lease-Token": "lease-123"
        },
        method: "PUT"
      })
    );
    expect(fetchImpl).toHaveBeenNthCalledWith(
      4,
      "http://127.0.0.1:8010/projects/demo-1/floorplans/floorplan-1",
      expect.objectContaining({
        headers: {
          "X-TJ-House-Expected-Revision": "8",
          "X-TJ-House-Lease-Token": "lease-123"
        },
        method: "DELETE"
      })
    );

    const uploadImageCall = fetchImpl.mock.calls[4];
    expect(uploadImageCall[0]).toBe(
      "http://127.0.0.1:8010/projects/demo-1/floorplans/floorplan-1/images"
    );
    expect(uploadImageCall[1].method).toBe("POST");
    expect(uploadImageCall[1].body).toBeInstanceOf(FormData);
    expect(uploadImageCall[1].body.get("kind")).toBe("layout");
    expect(uploadImageCall[1].body.get("label")).toBe("户型图");
    expect(uploadImageCall[1].body.get("file")).toBe(imageFile);

    expect(fetchImpl).toHaveBeenNthCalledWith(
      6,
      "http://127.0.0.1:8010/projects/demo-1/floorplans/floorplan-1/images/image-1",
      expect.objectContaining({
        headers: {
          "X-TJ-House-Expected-Revision": "4",
          "X-TJ-House-Lease-Token": "lease-123"
        },
        method: "DELETE"
      })
    );

    const uploadPhotoCall = fetchImpl.mock.calls[6];
    expect(uploadPhotoCall[0]).toBe(
      "http://127.0.0.1:8010/projects/demo-1/floorplans/floorplan-1/photos"
    );
    expect(uploadPhotoCall[1].method).toBe("POST");
    expect(uploadPhotoCall[1].body).toBeInstanceOf(FormData);
    expect(uploadPhotoCall[1].body.get("title")).toBe("现场补拍");
    expect(uploadPhotoCall[1].body.get("file")).toBe(photoFile);

    expect(fetchImpl).toHaveBeenNthCalledWith(
      8,
      "http://127.0.0.1:8010/projects/demo-1/floorplans/floorplan-1/photos/photo-1",
      expect.objectContaining({
        headers: {
          "X-TJ-House-Expected-Revision": "5",
          "X-TJ-House-Lease-Token": "lease-123"
        },
        method: "DELETE"
      })
    );
    expect(fetchImpl).toHaveBeenNthCalledWith(
      9,
      "http://127.0.0.1:8010/projects/demo-1/floorplans/floorplan-1/notes",
      expect.objectContaining({
        body: JSON.stringify({
          body: "采光不错"
        }),
        headers: {
          "Content-Type": "application/json"
        },
        method: "POST"
      })
    );
    expect(fetchImpl).toHaveBeenNthCalledWith(
      10,
      "http://127.0.0.1:8010/projects/demo-1/floorplans/floorplan-1/notes/note-1",
      expect.objectContaining({
        body: JSON.stringify({
          body: "餐客厅动线更顺"
        }),
        headers: {
          "Content-Type": "application/json",
          "X-TJ-House-Expected-Revision": "6",
          "X-TJ-House-Lease-Token": "lease-123"
        },
        method: "PUT"
      })
    );
    expect(fetchImpl).toHaveBeenNthCalledWith(
      11,
      "http://127.0.0.1:8010/projects/demo-1/floorplans/floorplan-1/notes/note-1",
      expect.objectContaining({
        headers: {
          "X-TJ-House-Expected-Revision": "7",
          "X-TJ-House-Lease-Token": "lease-123"
        },
        method: "DELETE"
      })
    );
  });

  it("calls the floorplan decision-tag endpoint with the expected payload", async () => {
    const fetchImpl = vi.fn(async () => ({
      ok: true,
      text: async () =>
        JSON.stringify({
          decision_tag: "important",
          decision_tag_counts: {
            follow: 0,
            important: 1,
            sprint: 0
          },
          floorplan_id: "floorplan-1",
          project_id: "demo-1"
        })
    }));

    await updateProjectFloorplanDecisionTag(
      "demo-1",
      "floorplan-1",
      {
        decision_tag: "important"
      },
      {
        env: {
          VITE_API_BASE_URL: "http://127.0.0.1:8010"
        },
        fetchImpl
      }
    );

    expect(fetchImpl).toHaveBeenCalledWith(
      "http://127.0.0.1:8010/projects/demo-1/floorplans/floorplan-1/decision-tag",
      expect.objectContaining({
        body: JSON.stringify({
          decision_tag: "important"
        }),
        headers: {
          "Content-Type": "application/json"
        },
        method: "PUT"
      })
    );
  });

  it("builds project note write requests against the configured API base URL", async () => {
    const env = {
      VITE_API_BASE_URL: "http://127.0.0.1:8010"
    };
    const fetchImpl = vi.fn(async () => ({
      ok: true,
      text: async () => JSON.stringify({ project_id: "demo-1", notes: [] })
    }));

    await createProjectNote(
      "demo-1",
      {
        body: "整体更适合改善自住"
      },
      { env, fetchImpl }
    );
    await updateProjectNote(
      "demo-1",
      "project-note-1",
      {
        body: "更适合改善自住，先看临街噪音",
        sort_order: 2
      },
      {
        env,
        expectedRevision: 9,
        fetchImpl,
        leaseToken: "lease-123"
      }
    );
    await deleteProjectNote("demo-1", "project-note-1", {
      env,
      expectedRevision: 10,
      fetchImpl,
      leaseToken: "lease-123"
    });

    expect(fetchImpl).toHaveBeenNthCalledWith(
      1,
      "http://127.0.0.1:8010/projects/demo-1/notes",
      expect.objectContaining({
        body: JSON.stringify({
          body: "整体更适合改善自住"
        }),
        headers: {
          "Content-Type": "application/json"
        },
        method: "POST"
      })
    );
    expect(fetchImpl).toHaveBeenNthCalledWith(
      2,
      "http://127.0.0.1:8010/projects/demo-1/notes/project-note-1",
      expect.objectContaining({
        body: JSON.stringify({
          body: "更适合改善自住，先看临街噪音",
          sort_order: 2
        }),
        headers: {
          "Content-Type": "application/json",
          "X-TJ-House-Expected-Revision": "9",
          "X-TJ-House-Lease-Token": "lease-123"
        },
        method: "PUT"
      })
    );
    expect(fetchImpl).toHaveBeenNthCalledWith(
      3,
      "http://127.0.0.1:8010/projects/demo-1/notes/project-note-1",
      expect.objectContaining({
        headers: {
          "X-TJ-House-Expected-Revision": "10",
          "X-TJ-House-Lease-Token": "lease-123"
        },
        method: "DELETE"
      })
    );
  });

  it("includes spot_id when uploading floorplan photos", async () => {
    const env = {
      VITE_API_BASE_URL: "http://127.0.0.1:8010"
    };
    const fetchImpl = vi.fn(async () => ({
      ok: true,
      text: async () => JSON.stringify({ photo_id: "photo-1" })
    }));
    const file = new File(["photo"], "onsite.jpg", {
      type: "image/jpeg"
    });

    await uploadProjectFloorplanPhoto(
      "demo-1",
      "floorplan-1",
      {
        file,
        spot_id: "spot-2",
        title: "客厅阳台"
      },
      { env, fetchImpl }
    );

    const requestOptions = fetchImpl.mock.calls[0]?.[1];
    expect(requestOptions.method).toBe("POST");
    expect(requestOptions.body).toBeInstanceOf(FormData);
    expect(requestOptions.body.get("spot_id")).toBe("spot-2");
    expect(requestOptions.body.get("title")).toBe("客厅阳台");
    expect(requestOptions.body.get("file")).toBe(file);
  });
});
