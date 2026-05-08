const PROJECT_ONE_METRO_TARGETS = [
  {
    target_code: "tj",
    target_label: "天津",
    commute_minutes: 23
  },
  {
    target_code: "tjx",
    target_label: "天津西",
    commute_minutes: 18
  },
  {
    target_code: "tjb",
    target_label: "天津北",
    commute_minutes: 29
  }
];

const PROJECT_TWO_METRO_TARGETS = [
  {
    target_code: "tj",
    target_label: "天津",
    commute_minutes: 25
  },
  {
    target_code: "tjx",
    target_label: "天津西",
    commute_minutes: 29
  },
  {
    target_code: "tjb",
    target_label: "天津北",
    commute_minutes: 31
  }
];

function cloneMetroTargets(targets) {
  return Array.isArray(targets) ? targets.map((target) => ({ ...target })) : [];
}

export const projectListItems = [
  {
    project_id: "project-1",
    display_name: "项目一",
    fang_alias: "项目一花园",
    district: "南开区",
    address: "南开区测试地址",
    sale_status: "在售",
    metro_station_name: "海光寺",
    metro_walking_distance_meters: 320,
    metro_commute_targets: cloneMetroTargets(PROJECT_ONE_METRO_TARGETS),
    metro_commute_tianjin_minutes: 23,
    metro_commute_tianjinxi_minutes: 18,
    metro_commute_tianjinbei_minutes: 29,
    metro_commute_hub_code: "tjx",
    metro_commute_minutes: 18,
    metro_commute_summary_text: "海光寺 320m/天津 27min 天津西 22min 天津北 33min",
    price_unit_yuan_per_sqm: 35000,
    price_unit_text: "35000元/㎡",
    price_total_text: "300-500万元/套",
    sales_available_room_count: 1,
    sales_pending_room_count: 0,
    sales_sold_room_count: 0,
    sales_total_room_count: 1,
    sales_sold_rate_percent: 0,
    sales_unknown_room_count: 0,
    finish_date: "2027-06-30",
    finish_year: 2027,
    longitude_gcj02: 117.2,
    latitude_gcj02: 39.1,
    longitude_wgs84: 117.19,
    latitude_wgs84: 39.09,
    decision_tag_counts: {
      follow: 0,
      important: 0,
      sprint: 0
    }
  },
  {
    project_id: "project-2",
    display_name: "项目二",
    fang_alias: "誉东苑,海河府",
    district: "河东区",
    address: "河东区测试地址",
    sale_status: "待售",
    metro_station_name: "顺驰桥",
    metro_walking_distance_meters: 200,
    metro_commute_targets: cloneMetroTargets(PROJECT_TWO_METRO_TARGETS),
    metro_commute_tianjin_minutes: 25,
    metro_commute_tianjinxi_minutes: 29,
    metro_commute_tianjinbei_minutes: 31,
    metro_commute_hub_code: "tj",
    metro_commute_minutes: 25,
    metro_commute_summary_text: "顺驰桥 200m/天津 28min 天津西 32min 天津北 34min",
    price_unit_yuan_per_sqm: 42000,
    price_unit_text: "42000元/㎡",
    price_total_text: "500-800万元/套",
    sales_available_room_count: 5,
    sales_pending_room_count: 2,
    sales_sold_room_count: 9,
    sales_total_room_count: 16,
    sales_sold_rate_percent: 56,
    sales_unknown_room_count: 0,
    finish_date: "2028-12-31",
    finish_year: 2028,
    longitude_gcj02: 117.3,
    latitude_gcj02: 39.2,
    longitude_wgs84: 117.29,
    latitude_wgs84: 39.19,
    decision_tag_counts: {
      follow: 1,
      important: 1,
      sprint: 0
    }
  },
  {
    project_id: "project-3",
    display_name: "项目三",
    fang_alias: "项目三雅苑",
    district: "河东区",
    address: "河东区另一测试地址",
    sale_status: "在售",
    metro_station_name: null,
    metro_walking_distance_meters: null,
    metro_commute_targets: [],
    metro_commute_tianjin_minutes: null,
    metro_commute_tianjinxi_minutes: null,
    metro_commute_tianjinbei_minutes: null,
    metro_commute_hub_code: null,
    metro_commute_minutes: null,
    metro_commute_summary_text: null,
    price_unit_yuan_per_sqm: 46000,
    price_unit_text: "46000元/㎡",
    price_total_text: "420-620万元/套",
    sales_available_room_count: null,
    sales_pending_room_count: null,
    sales_sold_room_count: null,
    sales_total_room_count: null,
    sales_sold_rate_percent: null,
    sales_unknown_room_count: null,
    finish_date: "2029-12-31",
    finish_year: 2029,
    longitude_gcj02: 117.31,
    latitude_gcj02: 39.21,
    longitude_wgs84: 117.3,
    latitude_wgs84: 39.2,
    decision_tag_counts: {
      follow: 0,
      important: 0,
      sprint: 0
    }
  }
];

export const projectEditBoundary = {
  source: "baidu_consumer_page",
  confidence: "high",
  geometry_gcj02: {
    coordinate_system: "gcj02",
    point_count: 5,
    closed: true,
    points: [
      { lng: 117.295, lat: 39.195 },
      { lng: 117.305, lat: 39.195 },
      { lng: 117.305, lat: 39.205 },
      { lng: 117.295, lat: 39.205 },
      { lng: 117.295, lat: 39.195 }
    ]
  }
};

function lookupProject(projectId) {
  return projectListItems.find((project) => project.project_id === projectId) || null;
}

export function buildProjectBuildingsFixture(projectId) {
  if (projectId === "project-2") {
    return [
      {
        building_id: "project-2:building:1",
        building_name: "1#",
        dongid: "172054",
        floorplans: [
          {
            available_floors: ["18层", "17层", "14层"],
            available_room_count: 6,
            floorplan_id: "project-2:floorplan:89",
            layout_area_text: "建面 89㎡",
            layout_name: "89㎡",
            layout_structure: "3室2厅2卫",
            pending_room_count: 1,
            price_text: "约270万/套",
            sold_room_count: 13,
            unknown_room_count: 0
          },
          {
            available_floors: ["16层", "12层"],
            available_room_count: 4,
            floorplan_id: "project-2:floorplan:102",
            layout_area_text: "建面 102㎡",
            layout_name: "102㎡",
            layout_structure: "3室2厅2卫",
            pending_room_count: 0,
            price_text: "约310万/套",
            sold_room_count: 8,
            unknown_room_count: 0
          }
        ],
        rooms: [
          {
            building_room_id: "project-2:building:1:18:1:1801",
            building_area_text: "89㎡",
            floor_no: "18",
            room_no: "1801",
            source_hxid: "hx-89",
            status_code: "sold",
            unit_no: "1单元"
          },
          {
            building_room_id: "project-2:building:1:18:1:1802",
            building_area_text: "89㎡",
            floor_no: "18",
            room_no: "1802",
            source_hxid: "hx-89",
            status_code: "available",
            unit_no: "1单元"
          },
          {
            building_room_id: "project-2:building:1:18:2:1801",
            building_area_text: "102㎡",
            floor_no: "18",
            room_no: "1801",
            source_hxid: "hx-102",
            status_code: "sold",
            unit_no: "2单元"
          },
          {
            building_room_id: "project-2:building:1:18:2:1802",
            building_area_text: "102㎡",
            floor_no: "18",
            room_no: "1802",
            source_hxid: "hx-102",
            status_code: "available",
            unit_no: "2单元"
          },
          {
            building_room_id: "project-2:building:1:17:1:1701",
            building_area_text: "89㎡",
            floor_no: "17",
            room_no: "1701",
            source_hxid: "hx-89",
            status_code: "sold",
            unit_no: "1单元"
          },
          {
            building_room_id: "project-2:building:1:17:1:1702",
            building_area_text: "89㎡",
            floor_no: "17",
            room_no: "1702",
            source_hxid: "hx-89",
            status_code: "sold",
            unit_no: "1单元"
          },
          {
            building_room_id: "project-2:building:1:17:2:1701",
            building_area_text: "102㎡",
            floor_no: "17",
            room_no: "1701",
            source_hxid: "hx-102",
            status_code: "sold",
            unit_no: "2单元"
          },
          {
            building_room_id: "project-2:building:1:17:2:1702",
            building_area_text: "102㎡",
            floor_no: "17",
            room_no: "1702",
            source_hxid: "hx-102",
            status_code: "available",
            unit_no: "2单元"
          },
          {
            building_room_id: "project-2:building:1:16:1:1601",
            building_area_text: "89㎡",
            floor_no: "16",
            room_no: "1601",
            source_hxid: "hx-89",
            status_code: "pending",
            unit_no: "1单元"
          },
          {
            building_room_id: "project-2:building:1:16:1:1602",
            building_area_text: "89㎡",
            floor_no: "16",
            room_no: "1602",
            source_hxid: "hx-89",
            status_code: "available",
            unit_no: "1单元"
          },
          {
            building_room_id: "project-2:building:1:16:2:1601",
            building_area_text: "102㎡",
            floor_no: "16",
            room_no: "1601",
            source_hxid: "hx-102",
            status_code: "sold",
            unit_no: "2单元"
          },
          {
            building_room_id: "project-2:building:1:16:2:1602",
            building_area_text: "105㎡",
            floor_no: "16",
            room_no: "1602",
            source_hxid: null,
            status_code: "sold",
            unit_no: "2单元"
          }
        ],
        point_latitude_gcj02: null,
        point_longitude_gcj02: null,
        point_source: null,
        sales_status_url: "https://m.example.test/project-2/building-1",
        sort_order: 0
      },
      {
        building_id: "project-2:building:2",
        building_name: "2#",
        dongid: "172055",
        floorplans: [
          {
            available_floors: ["20层", "18层"],
            available_room_count: 2,
            floorplan_id: "project-2:floorplan:128",
            layout_area_text: "建面 128㎡",
            layout_name: "128㎡",
            layout_structure: "4室2厅2卫",
            pending_room_count: 1,
            price_text: "约418万/套",
            sold_room_count: 6,
            unknown_room_count: 0
          }
        ],
        rooms: [
          {
            building_room_id: "project-2:building:2:20:1:2001",
            building_area_text: "128㎡",
            floor_no: "20",
            room_no: "2001",
            source_hxid: "hx-128",
            status_code: "sold",
            unit_no: "1单元"
          },
          {
            building_room_id: "project-2:building:2:20:1:2002",
            building_area_text: "128㎡",
            floor_no: "20",
            room_no: "2002",
            source_hxid: "hx-128",
            status_code: "available",
            unit_no: "1单元"
          },
          {
            building_room_id: "project-2:building:2:18:1:1801",
            building_area_text: "128㎡",
            floor_no: "18",
            room_no: "1801",
            source_hxid: "hx-128",
            status_code: "pending",
            unit_no: "1单元"
          },
          {
            building_room_id: "project-2:building:2:18:1:1802",
            building_area_text: "128㎡",
            floor_no: "18",
            room_no: "1802",
            source_hxid: "hx-128",
            status_code: "sold",
            unit_no: "1单元"
          }
        ],
        point_latitude_gcj02: null,
        point_longitude_gcj02: null,
        point_source: null,
        sales_status_url: "https://m.example.test/project-2/building-2",
        sort_order: 1
      }
    ];
  }

  if (projectId === "project-1") {
    return [
      {
        building_id: "project-1:building:1",
        building_name: "1#",
        dongid: "171000",
        floorplans: [
          {
            available_floors: ["11层"],
            available_room_count: 1,
            floorplan_id: "project-1:floorplan:99",
            layout_area_text: "建面 99㎡",
            layout_name: "99㎡",
            layout_structure: "3室2厅2卫",
            pending_room_count: 0,
            price_text: "约298万/套",
            sold_room_count: 5,
            unknown_room_count: 0
          }
        ],
        rooms: [
          {
            building_room_id: "project-1:building:1:11:1:1101",
            building_area_text: "99㎡",
            floor_no: "11",
            room_no: "1101",
            source_hxid: "hx-99",
            status_code: "available",
            unit_no: "1单元"
          }
        ],
        point_latitude_gcj02: 39.1008,
        point_longitude_gcj02: 117.2008,
        point_source: "manual",
        sales_status_url: "https://m.example.test/project-1/building-1",
        sort_order: 0
      }
    ];
  }

  return [];
}

export function buildProjectDetailFixture(projectId, overrides = {}) {
  const floorplanMediaItems =
    projectId === "project-2"
      ? [
          {
            building_distribution_text: "1#",
            detail_media_url: "/media/demo/floorplans/project-2/89-review.png",
            edit_revision: 0,
            floorplan_id: "project-2:floorplan:89",
            image_items: [
              {
                image_id: `${projectId}-image-review-89`,
                kind: "review",
                label: "评测图",
                local_media_url: "/media/demo/floorplans/project-2/89-review.png",
                media_url: "/media/demo/floorplans/project-2/89-review.png",
                overlay: {
                  flip_x: false,
                  offset_x_norm: 0.02,
                  offset_y_norm: 0.04,
                  scale: 0.96,
                  visible: true
                }
              },
              {
                image_id: `${projectId}-image-layout-89`,
                kind: "layout",
                label: "户型图",
                local_media_url: "/media/demo/floorplans/project-2/89.jpg",
                media_url: "/media/demo/floorplans/project-2/89.jpg",
                source_image_url:
                  "https://imgwcs2.soufunimg.com/viewimage/house/2024_09/12/358413f8-0506-437d-b675-605e46eafecc/1400x989.png?t=1"
              }
            ],
            entry_area_text: "81.9㎡",
            layout_area_text: "建面 89㎡",
            layout_name: "洋房89平",
            layout_structure: "3室2厅2卫",
            layout_tags: ["明卫", "南北通透"],
            decision_tag: "important",
            local_media_url: "/media/demo/floorplans/project-2/89.jpg",
            notes: [
              {
                body: "采光面不错",
                note_id: `${projectId}-floorplan-note-89`,
                sort_order: 0,
                spot_id: `${projectId}-floorplan-spot-89-2`
              },
              {
                body: "门口收纳得现场确认",
                note_id: `${projectId}-floorplan-note-89-unlinked`,
                sort_order: 1,
                spot_id: null
              }
            ],
            photos: [
              {
                local_media_url: "/media/demo/floorplans/project-2/photos/89-01.jpg",
                photo_id: `${projectId}-floorplan-photo-89`,
                spot_id: `${projectId}-floorplan-spot-89-1`,
                title: "样板间 89"
              },
              {
                local_media_url: "/media/demo/floorplans/project-2/photos/89-02.jpg",
                photo_id: `${projectId}-floorplan-photo-89-2`,
                spot_id: `${projectId}-floorplan-spot-89-2`,
                title: "主卧视角"
              },
              {
                local_media_url: "/media/demo/floorplans/project-2/photos/89-03.jpg",
                photo_id: `${projectId}-floorplan-photo-89-3`,
                spot_id: null,
                title: "待归类照片"
              }
            ],
            price_total_effective_source: "房天下摘要",
            price_total_effective_text: "268万元/套",
            price_unit_text: "27000元/㎡",
            sale_status: "在售",
            source_hxid: "hx-89",
            spots: [
              {
                angle_degrees: 35,
                sort_order: 0,
                spot_id: `${projectId}-floorplan-spot-89-1`,
                title: "客厅阳台",
                x_norm: 0.42,
                y_norm: 0.58
              },
              {
                angle_degrees: 110,
                sort_order: 1,
                spot_id: `${projectId}-floorplan-spot-89-2`,
                title: "主卧窗边",
                x_norm: 0.74,
                y_norm: 0.32
              }
            ],
            total_area_text: "96.8㎡"
          },
          {
            building_distribution_text: "1#",
            detail_media_url: "/media/demo/floorplans/project-2/102-review.png",
            edit_revision: 0,
            floorplan_id: "project-2:floorplan:102",
            image_items: [
              {
                image_id: `${projectId}-image-review-102`,
                kind: "review",
                label: "评测图",
                local_media_url: "/media/demo/floorplans/project-2/102-review.png",
                media_url: "/media/demo/floorplans/project-2/102-review.png"
              },
              {
                image_id: `${projectId}-image-layout-102`,
                kind: "layout",
                label: "户型图",
                local_media_url: "/media/demo/floorplans/project-2/102.jpg",
                media_url: "/media/demo/floorplans/project-2/102.jpg"
              }
            ],
            entry_area_text: "",
            layout_area_text: "建面 102㎡",
            layout_name: "洋房102平",
            layout_structure: "3室2厅2卫",
            layout_tags: [],
            decision_tag: "follow",
            local_media_url: "/media/demo/floorplans/project-2/102.jpg",
            notes: [],
            photos: [],
            price_total_effective_source: "房天下摘要",
            price_total_effective_text: "310万元/套",
            price_unit_text: "30400元/㎡",
            sale_status: "在售",
            source_hxid: "hx-102",
            total_area_text: ""
          },
          {
            building_distribution_text: "2#",
            detail_media_url: "/media/demo/floorplans/project-2/128-review.png",
            edit_revision: 0,
            floorplan_id: "project-2:floorplan:128",
            image_items: [
              {
                image_id: `${projectId}-image-review-128`,
                kind: "review",
                label: "评测图",
                local_media_url: "/media/demo/floorplans/project-2/128-review.png",
                media_url: "/media/demo/floorplans/project-2/128-review.png"
              },
              {
                image_id: `${projectId}-image-layout-128`,
                kind: "layout",
                label: "户型图",
                local_media_url: "/media/demo/floorplans/project-2/128.jpg",
                media_url: "/media/demo/floorplans/project-2/128.jpg"
              }
            ],
            entry_area_text: "",
            layout_area_text: "建面 128㎡",
            layout_name: "洋房128平",
            layout_structure: "4室2厅2卫",
            layout_tags: [],
            decision_tag: null,
            local_media_url: "/media/demo/floorplans/project-2/128.jpg",
            notes: [],
            photos: [],
            price_total_effective_source: "房天下摘要",
            price_total_effective_text: "418万元/套",
            price_unit_text: "32600元/㎡",
            sale_status: "在售",
            source_hxid: "hx-128",
            total_area_text: ""
          }
        ]
      : [
          {
            building_distribution_text: "1#、2#",
            detail_media_url: "/media/demo/floorplans/project-2/01-review.png",
            edit_revision: 0,
            floorplan_id: `${projectId}-floorplan-1`,
            image_items: [
              {
                image_id: `${projectId}-image-review-1`,
                kind: "review",
                label: "评测图",
                local_media_url: "/media/demo/floorplans/project-2/01-review.png",
                media_url: "/media/demo/floorplans/project-2/01-review.png"
              },
              {
                image_id: `${projectId}-image-layout-1`,
                kind: "layout",
                label: "户型图",
                local_media_url: "/media/demo/floorplans/project-2/01.jpg",
                media_url: "/media/demo/floorplans/project-2/01.jpg"
              }
            ],
            entry_area_text: "81.9㎡",
            layout_area_text: "建面 99㎡",
            layout_name: "建面 99㎡",
            layout_structure: "3室2厅2卫",
            layout_tags: ["明卫", "南北通透"],
            decision_tag: null,
            local_media_url: "/media/demo/floorplans/project-2/01.jpg",
            notes: [
              {
                body: "采光面不错",
                note_id: `${projectId}-floorplan-note-1`,
                sort_order: 0
              }
            ],
            photos: [
              {
                local_media_url: "/media/demo/floorplans/project-2/photos/01.jpg",
                photo_id: `${projectId}-floorplan-photo-1`,
                title: "样板间 01"
              }
            ],
            price_total_effective_source: "房天下摘要",
            price_total_effective_text: "268万元/套",
            price_unit_text: "27000元/㎡",
            sale_status: "在售",
            total_area_text: "96.8㎡"
          }
        ];

  return {
    ...lookupProject(projectId),
    metro_commute_targets: cloneMetroTargets(lookupProject(projectId)?.metro_commute_targets),
    area_range_text: "99-128㎡",
    boundary: projectEditBoundary,
    buildings: buildProjectBuildingsFixture(projectId),
    edit_revision: 0,
    fang_url: `https://example.com/${projectId}`,
    house_type_text: "三居",
    decision_tag_counts:
      projectId === "project-2"
        ? {
            follow: 1,
            important: 1,
            sprint: 0
          }
        : {
            follow: 0,
            important: 0,
            sprint: 0
          },
    notes:
      projectId === "project-2"
        ? [
            {
              body: "河东改善盘，首看楼栋余量和噪音影响。",
              note_id: `${projectId}-project-note-1`,
              sort_order: 0
            }
          ]
        : [],
    media: {
      floorplan_count: floorplanMediaItems.length,
      photo_count: 3,
      floorplans: floorplanMediaItems,
      photos: [
        {
          category_name: "效果图",
          local_media_url: "/media/demo/photos/project-2/01.jpg",
          sort_order: 0,
          title: "主视觉"
        },
        {
          category_name: "效果图",
          local_media_url: "/media/demo/photos/project-2/02.jpg",
          sort_order: 1,
          title: "园林视角"
        },
        {
          category_name: "实景图",
          local_media_url: "/media/demo/photos/project-2/03.jpg",
          sort_order: 0,
          title: "实景图 01"
        }
      ]
    },
    room_status_preview: {
      sample_preview: {
        room_cells: [
          {
            area_text: "99㎡",
            floor_label: "11层",
            price_text: "27628",
            room_number: "1101",
            sale_status: "未售"
          }
        ],
        room_count: 6
      },
      summary: {
        preview_current_building_summary_text: "1个单元 22户 共11层",
        preview_current_building_title: "项目二 1#",
        preview_first_room_number: "1101",
        preview_room_count: 6,
        preview_status_counts: {
          未售: 6
        },
        project_total_rooms: 88
      }
    },
    ...overrides
  };
}

export function buildLeaseFixture(overrides = {}) {
  return {
    active: true,
    holder_user: "local-dev",
    lease_token: "lease-123",
    renew_interval_seconds: 30,
    ...overrides
  };
}

export function buildProjectEditContextFixture(projectId, overrides = {}) {
  const isProjectTwo = projectId === "project-2";
  return {
    active_boundary_override: null,
    boundary: projectEditBoundary,
    boundary_candidates: [
      {
        candidate_id: "boundary-1",
        confidence: "high",
        display_name: `${projectId} 原始范围`,
        geometry_gcj02: projectEditBoundary.geometry_gcj02,
        query: `${projectId} 原始范围`,
        source: "baidu_consumer_page"
      },
      {
        candidate_id: "boundary-2",
        confidence: "medium",
        display_name: `${projectId} 别名范围`,
        geometry_gcj02: {
          coordinate_system: "gcj02",
          point_count: 5,
          closed: true,
          points: [
            { lng: 117.296, lat: 39.196 },
            { lng: 117.306, lat: 39.196 },
            { lng: 117.306, lat: 39.206 },
            { lng: 117.296, lat: 39.206 },
            { lng: 117.296, lat: 39.196 }
          ]
        },
        query: `${projectId} 别名范围`,
        source: "amap_consumer_page"
      }
    ],
    current_fields: {
      address: isProjectTwo ? "河东区测试地址" : "南开区测试地址",
      area_range_text: "99-128㎡",
      display_name: isProjectTwo ? "项目二" : "项目一",
      district: isProjectTwo ? "河东区" : "南开区",
      fang_alias: isProjectTwo ? "誉东苑,海河府" : "项目一花园",
      finish_date: isProjectTwo ? "2028-12" : "2027-06",
      finish_year: isProjectTwo ? 2028 : 2027,
      house_type_text: "三居",
      metro_commute_targets: cloneMetroTargets(
        isProjectTwo ? PROJECT_TWO_METRO_TARGETS : PROJECT_ONE_METRO_TARGETS
      ),
      metro_commute_hub_code: isProjectTwo ? "tj" : "tjx",
      metro_commute_minutes: isProjectTwo ? 25 : 18,
      metro_station_name: isProjectTwo ? "顺驰桥" : "海光寺",
      metro_walking_distance_meters: isProjectTwo ? 200 : 320,
      price_total_text: isProjectTwo ? "500-800万元/套" : "300-500万元/套",
      price_unit_text: isProjectTwo ? "42000元/㎡" : "35000元/㎡",
      sale_status: isProjectTwo ? "待售" : "在售"
    },
    current_point: {
      coordinate_source: "fang_demo",
      coordinate_status: "source",
      latitude_gcj02: isProjectTwo ? 39.2 : 39.1,
      longitude_gcj02: isProjectTwo ? 117.3 : 117.2
    },
    buildings: buildProjectBuildingsFixture(projectId),
    display_name: isProjectTwo ? "项目二" : "项目一",
    project_id: projectId,
    selected_boundary_candidate_id: "boundary-1",
    source_boundary: projectEditBoundary,
    source_fields: {
      address: isProjectTwo ? "河东区测试地址" : "南开区测试地址",
      area_range_text: "99-128㎡",
      display_name: isProjectTwo ? "项目二" : "项目一",
      district: isProjectTwo ? "河东区" : "南开区",
      fang_alias: isProjectTwo ? "誉东苑,海河府" : "项目一花园",
      finish_date: isProjectTwo ? "2028-12" : "2027-06",
      finish_year: isProjectTwo ? 2028 : 2027,
      house_type_text: "三居",
      metro_commute_targets: cloneMetroTargets(
        isProjectTwo ? PROJECT_TWO_METRO_TARGETS : PROJECT_ONE_METRO_TARGETS
      ),
      metro_commute_hub_code: isProjectTwo ? "tj" : "tjx",
      metro_commute_minutes: isProjectTwo ? 25 : 18,
      metro_station_name: isProjectTwo ? "顺驰桥" : "海光寺",
      metro_walking_distance_meters: isProjectTwo ? 200 : 320,
      price_total_text: isProjectTwo ? "500-800万元/套" : "300-500万元/套",
      price_unit_text: isProjectTwo ? "42000元/㎡" : "35000元/㎡",
      sale_status: isProjectTwo ? "待售" : "在售"
    },
    source_point: {
      coordinate_source: "fang_demo",
      coordinate_status: "source",
      latitude_gcj02: isProjectTwo ? 39.2 : 39.1,
      longitude_gcj02: isProjectTwo ? 117.3 : 117.2
    },
    ...overrides
  };
}

const DECISION_SCENE_DIMENSIONS = [
  {
    dimension_key: "total-price",
    label: "总价",
    dimension_kind: "objective",
    score_scope: "global",
    weight_percent: 18,
    sort_order: 0
  },
  {
    dimension_key: "total-area",
    label: "总面积",
    dimension_kind: "objective",
    score_scope: "global",
    weight_percent: 13,
    sort_order: 1
  },
  {
    dimension_key: "commute",
    label: "通勤",
    dimension_kind: "objective",
    score_scope: "global",
    weight_percent: 15,
    sort_order: 2
  },
  {
    dimension_key: "inventory",
    label: "库存",
    dimension_kind: "objective",
    score_scope: "global",
    weight_percent: 12,
    sort_order: 3
  },
  {
    dimension_key: "delivery",
    label: "交付",
    dimension_kind: "objective",
    score_scope: "global",
    weight_percent: 12,
    sort_order: 4
  },
  {
    dimension_key: "layout-preference",
    label: "户型偏好",
    dimension_kind: "subjective",
    score_scope: "scene",
    weight_percent: 12,
    sort_order: 5
  },
  {
    dimension_key: "location",
    label: "位置",
    dimension_kind: "subjective",
    score_scope: "scene",
    weight_percent: 10,
    sort_order: 6
  },
  {
    dimension_key: "location-school",
    label: "学区",
    dimension_kind: "subjective",
    score_scope: "scene",
    weight_percent: 10,
    sort_order: 7
  }
];

const DECISION_SCENE_OBJECTIVE_RULE_TEXTS = {
  "total-price":
    "取总价 P 与总面积 A；总价为区间时取下限，调整值 C=P+A×0.2。C<=240 为 9 分，240<C<=300 为 9-(C-240)/20，300<C<=320 为 6-(C-300)/6.67，320<C<=340 为 3-(C-320)/20，C>340 为 1 分。",
  "total-area":
    "取户型详情里的总面积 A；A<=70 为 3.5 分，70<A<=75 为 4.5 分，75<A<=80 为 5+0.2×(A-75)，80<A<=90 为 6+0.2×(A-80)，90<A<=100 为 8+0.03×(A-90)，100<A<=115 为 8.3，115<A<=130 为 8.1，A>130 为 7.8。",
  commute:
    "取天津站与天津西站中更近的通勤时间；20 分钟内 10 分，25 分钟内 9 分，30 分钟内 8 分，35 分钟内 7 分，40 分钟内 6 分，45 分钟内 5 分，50 分钟内 4 分，55 分钟内 3 分，60 分钟内 2 分，70 分钟内 1 分，以上 0 分。",
  inventory:
    "可售库存越高越好；120 套及以上 10 分，90 套及以上 9 分，70 套及以上 8 分，50 套及以上 7 分，35 套及以上 6 分，20 套及以上 5 分，10 套及以上 4 分，5 套及以上 3 分，2 套及以上 2 分，1 套及以上 1 分，0 套 0 分。",
  delivery:
    "目标交付窗口为 2027 年 1-6 月；2027-06-30 及以前统一 8 分，延期 3 个月内 7 分，6 个月内 6 分，12 个月内 5 分，18 个月内 4 分，24 个月内 3 分，30 个月内 2 分，36 个月内 1 分，更晚 0 分。"
};

const DECISION_SCENE_SUBJECTIVE_DEFAULT_SCORES = {
  "location-school": 5
};

function buildDecisionSceneDimensions(sceneId) {
  return DECISION_SCENE_DIMENSIONS.map((dimension) => ({
    ...dimension,
    dimension_id: `${sceneId}:dimension:${dimension.dimension_key}`
  }));
}

function buildDecisionSceneProjectContext(projectId) {
  const project = projectListItems.find((item) => item.project_id === projectId);
  if (!project) {
    return null;
  }

  return {
    display_name: project.display_name,
    district: project.district,
    finish_date: project.finish_date,
    finish_year: project.finish_year,
    latitude_gcj02: project.latitude_gcj02,
    longitude_gcj02: project.longitude_gcj02,
    metro_commute_minutes: project.metro_commute_minutes,
    price_total_text: project.price_total_text,
    project_id: project.project_id
  };
}

function buildDecisionSceneMemberScores(sceneId, scoreOverrides) {
  const dimensions = buildDecisionSceneDimensions(sceneId);
  const overridesByKey = new Map(
    (Array.isArray(scoreOverrides) ? scoreOverrides : []).map((item) => [
      item.dimension_key,
      item
    ])
  );

  return dimensions.map((dimension) => {
    const override = overridesByKey.get(dimension.dimension_key) || {};
    const defaultScore = DECISION_SCENE_SUBJECTIVE_DEFAULT_SCORES[dimension.dimension_key] ?? null;
    const finalScore = override.final_score ?? defaultScore;
    return {
      dimension_id: dimension.dimension_id,
      dimension_key: dimension.dimension_key,
      label: dimension.label,
      dimension_kind: dimension.dimension_kind,
      score_scope: dimension.score_scope,
      weight_percent: dimension.weight_percent,
      raw_value: override.raw_value ?? null,
      raw_value_text: override.raw_value_text ?? null,
      scoring_rule_text:
        override.scoring_rule_text ??
        (dimension.dimension_kind === "objective"
          ? DECISION_SCENE_OBJECTIVE_RULE_TEXTS[dimension.dimension_key] || null
          : null),
      suggested_score: override.suggested_score ?? null,
      final_score: finalScore,
      final_score_source: override.final_score_source ?? (defaultScore === null ? "unset" : "default"),
      note: override.note ?? null
    };
  });
}

export function buildDecisionSceneDetailFixture(
  sceneId = "decision-scene:demo-1",
  overrides = {}
) {
  const projectTwoFloorplan = buildProjectDetailFixture("project-2").media.floorplans[0];
  const projectOneFloorplan = buildProjectDetailFixture("project-1").media.floorplans[0];

  const ranking = [
    {
      rank: 1,
      floorplan_id: projectTwoFloorplan.floorplan_id,
      project_id: "project-2",
      project_display_name: "项目二",
      floorplan_display_name: projectTwoFloorplan.layout_name,
      layout_structure: projectTwoFloorplan.layout_structure,
      weighted_total: 7.19
    },
    {
      rank: 2,
      floorplan_id: projectOneFloorplan.floorplan_id,
      project_id: "project-1",
      project_display_name: "项目一",
      floorplan_display_name: projectOneFloorplan.layout_name,
      layout_structure: projectOneFloorplan.layout_structure,
      weighted_total: 6.87
    }
  ];

  return {
    scene_id: sceneId,
    name: "首轮对比",
    created_at: "2026-05-01T09:00:00Z",
    updated_at: "2026-05-01T10:30:00Z",
    member_count: 2,
    notes: {
      scene_note:
        "项目二 89 平暂时领先，项目一保留作价格锚点。\n\n我的判断：预算压着走，但希望通勤别太差。\n\n对象判断：更看重居住舒适度和交付确定性。"
    },
    dimensions: buildDecisionSceneDimensions(sceneId),
    represented_projects: [
      buildDecisionSceneProjectContext("project-2"),
      buildDecisionSceneProjectContext("project-1")
    ].filter(Boolean),
    candidate_projects: [
      buildDecisionSceneProjectContext("project-1"),
      buildDecisionSceneProjectContext("project-2"),
      buildDecisionSceneProjectContext("project-3")
    ].filter(Boolean),
    ranking,
    members: [
      {
        floorplan_id: projectTwoFloorplan.floorplan_id,
        project_id: "project-2",
        project_display_name: "项目二",
        project_district: "河东区",
        floorplan_display_name: projectTwoFloorplan.layout_name,
        layout_structure: projectTwoFloorplan.layout_structure,
        layout_area_sqm: 89,
        price_total_effective_text: projectTwoFloorplan.price_total_effective_text,
        decision_tag: projectTwoFloorplan.decision_tag,
        metro_commute_minutes: 25,
        finish_date: "2028-12-31",
        finish_year: 2028,
        inventory_available_room_count: 6,
        rank: 1,
        weighted_total: 7.19,
        scores: buildDecisionSceneMemberScores(sceneId, [
          {
            dimension_key: "total-price",
            raw_value: 269.36,
            raw_value_text: "250-286 万/套",
            suggested_score: 7.53,
            final_score: 7.53,
            final_score_source: "rule"
          },
          {
            dimension_key: "total-area",
            raw_value: 96.8,
            raw_value_text: "96.8㎡",
            suggested_score: 8.2,
            final_score: 8.2,
            final_score_source: "rule"
          },
          {
            dimension_key: "commute",
            raw_value: 25,
            raw_value_text: "天津站 25 分钟",
            suggested_score: 9,
            final_score: 9,
            final_score_source: "rule"
          },
          {
            dimension_key: "inventory",
            raw_value: 6,
            raw_value_text: "6 套",
            suggested_score: 3,
            final_score: 3,
            final_score_source: "rule"
          },
          {
            dimension_key: "delivery",
            raw_value: 18,
            raw_value_text: "2028-12-31",
            suggested_score: 4,
            final_score: 4,
            final_score_source: "rule"
          },
          {
            dimension_key: "layout-preference",
            final_score: 9,
            final_score_source: "scene",
            note: "客厅开间更顺手。"
          },
          {
            dimension_key: "location",
            final_score: 7,
            final_score_source: "scene"
          },
          {
            dimension_key: "location-school",
            final_score: 8,
            final_score_source: "scene",
            note: "配套成熟一点。"
          }
        ])
      },
      {
        floorplan_id: projectOneFloorplan.floorplan_id,
        project_id: "project-1",
        project_display_name: "项目一",
        project_district: "南开区",
        floorplan_display_name: projectOneFloorplan.layout_name,
        layout_structure: projectOneFloorplan.layout_structure,
        layout_area_sqm: 99,
        price_total_effective_text: projectOneFloorplan.price_total_effective_text,
        decision_tag: projectOneFloorplan.decision_tag,
        metro_commute_minutes: 18,
        finish_date: "2027-06-30",
        finish_year: 2027,
        inventory_available_room_count: 1,
        rank: 2,
        weighted_total: 6.87,
        scores: buildDecisionSceneMemberScores(sceneId, [
          {
            dimension_key: "total-price",
            raw_value: 299.36,
            raw_value_text: "280-316 万/套",
            suggested_score: 6.03,
            final_score: 6.03,
            final_score_source: "rule"
          },
          {
            dimension_key: "total-area",
            raw_value: 96.8,
            raw_value_text: "96.8㎡",
            suggested_score: 8.2,
            final_score: 8.2,
            final_score_source: "rule"
          },
          {
            dimension_key: "commute",
            raw_value: 18,
            raw_value_text: "天津西站 18 分钟",
            suggested_score: 10,
            final_score: 10,
            final_score_source: "rule"
          },
          {
            dimension_key: "inventory",
            raw_value: 1,
            raw_value_text: "1 套",
            suggested_score: 1,
            final_score: 1,
            final_score_source: "rule"
          },
          {
            dimension_key: "delivery",
            raw_value: 0,
            raw_value_text: "2027-06-30",
            suggested_score: 8,
            final_score: 8,
            final_score_source: "rule"
          },
          {
            dimension_key: "layout-preference",
            final_score: 7,
            final_score_source: "scene",
            note: "中规中矩。"
          },
          {
            dimension_key: "location",
            final_score: 6,
            final_score_source: "scene"
          },
          {
            dimension_key: "location-school",
            final_score: 7,
            final_score_source: "scene",
            note: "通勤有优势。"
          }
        ])
      }
    ],
    ...overrides
  };
}

export function buildDecisionSceneListFixture(items) {
  const resolvedItems = Array.isArray(items)
    ? items
    : [
        buildDecisionSceneDetailFixture("decision-scene:demo-1"),
        buildDecisionSceneDetailFixture("decision-scene:demo-2", {
          name: "五月复盘",
          updated_at: "2026-05-01T08:30:00Z"
        })
      ];

  return {
    total: resolvedItems.length,
    items: resolvedItems.map((scene) => ({
      scene_id: scene.scene_id,
      name: scene.name,
      member_count: scene.member_count,
      updated_at: scene.updated_at,
      top_ranked_floorplans: scene.ranking.slice(0, 3)
    }))
  };
}

export function buildDecisionSceneDeleteSummaryFixture(sceneId, overrides = {}) {
  const scene = buildDecisionSceneDetailFixture(sceneId, overrides);
  return {
    scene_id: scene.scene_id,
    name: scene.name,
    member_count: scene.member_count,
    updated_at: scene.updated_at,
    top_ranked_floorplans: scene.ranking.slice(0, 3)
  };
}

export function buildDecisionSceneExportFixture(sceneId, overrides = {}) {
  const scene = buildDecisionSceneDetailFixture(sceneId, overrides);
  return {
    scene_id: scene.scene_id,
    filename: `${scene.name}-20260501-1030.md`,
    markdown: `# ${scene.name}\n\n## 场景备注\n\n${scene.notes.scene_note || ""}\n`
  };
}
