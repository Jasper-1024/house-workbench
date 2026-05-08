import { describe, expect, it, vi } from "vitest";
import {
  initializeDecisionSceneMap,
  initializeProjectMap
} from "./amapMap.js";

describe("initializeProjectMap", () => {
  it("anchors custom project markers to the pin center instead of the full label width", async () => {
    const createdMarkers = [];

    class PixelMock {
      constructor(x, y) {
        this.x = x;
        this.y = y;
      }
    }

    class MarkerMock {
      constructor(options) {
        this.options = options;
        createdMarkers.push(this);
      }

      on = vi.fn();
      off = vi.fn();
      setContent = vi.fn();
      setTitle = vi.fn();
      setAnchor = vi.fn();
      setOffset = vi.fn();
    }

    class MapMock {
      add = vi.fn();
      destroy = vi.fn();
      panTo = vi.fn();
      setCenter = vi.fn();
      setFitView = vi.fn();
    }

    const AMap = {
      Map: MapMock,
      Marker: MarkerMock,
      Pixel: PixelMock
    };

    const controller = await initializeProjectMap({
      container: document.createElement("div"),
      labelFields: [],
      loadAmapSdk: vi.fn(async () => AMap),
      projects: [
        {
          project_id: "project-1",
          display_name: "项目一",
          longitude_gcj02: 117.2,
          latitude_gcj02: 39.1
        }
      ]
    });

    expect(createdMarkers).toHaveLength(1);
    expect(createdMarkers[0].options.anchor).toBe("top-left");
    expect(createdMarkers[0].options.offset).toEqual(
      expect.objectContaining({
        x: -11,
        y: -11
      })
    );

    controller.destroy();
  });

  it("restores an explicit viewport without running the default fitView and keeps restored selection highlight from refocusing the map", async () => {
    const createdMaps = [];
    const expectedViewport = {
      centerLat: 39.1266,
      centerLng: 117.2455,
      zoom: 13.5
    };
    const onViewportChange = vi.fn();

    class PixelMock {
      constructor(x, y) {
        this.x = x;
        this.y = y;
      }
    }

    class MarkerMock {
      constructor(options) {
        this.options = options;
      }

      on = vi.fn();
      off = vi.fn();
      setContent = vi.fn();
      setMap = vi.fn();
      setTitle = vi.fn();
    }

    class MapMock {
      constructor(_container, options) {
        this.handlers = new Map();
        this.options = options;
        this.center = options.center;
        this.zoom = options.zoom;
        createdMaps.push(this);
      }

      add = vi.fn();
      destroy = vi.fn();
      getCenter = vi.fn(() => ({
        lat: this.center[1],
        lng: this.center[0]
      }));
      getZoom = vi.fn(() => this.zoom);
      on(eventName, handler) {
        this.handlers.set(eventName, handler);
      }
      off(eventName) {
        this.handlers.delete(eventName);
      }
      panTo = vi.fn((position) => {
        this.center = position;
      });
      setCenter = vi.fn((position) => {
        this.center = position;
      });
      setFitView = vi.fn();
    }

    const controller = await initializeProjectMap({
      container: document.createElement("div"),
      initialViewport: expectedViewport,
      loadAmapSdk: vi.fn(async () => ({
        Map: MapMock,
        Marker: MarkerMock,
        Pixel: PixelMock
      })),
      onViewportChange,
      projects: [
        {
          project_id: "project-1",
          display_name: "项目一",
          longitude_gcj02: 117.2,
          latitude_gcj02: 39.1
        }
      ]
    });

    const map = createdMaps[0];

    expect(map?.options.center).toEqual([117.2455, 39.1266]);
    expect(map?.options.zoom).toBe(13.5);
    expect(map?.setFitView).not.toHaveBeenCalled();
    expect(onViewportChange).toHaveBeenCalledWith(expectedViewport);

    controller.setSelectedProject("project-1", {
      focus: false
    });

    expect(map?.panTo).not.toHaveBeenCalled();
    expect(map?.setCenter).not.toHaveBeenCalled();

    controller.destroy();
  });

  it("places a temporary create marker on left click and only opens the create menu from that marker", async () => {
    const createdMaps = [];
    const createdMarkers = [];
    const onRequestCreateProject = vi.fn();
    const container = document.createElement("div");
    Object.defineProperty(container, "clientWidth", {
      configurable: true,
      value: 500
    });

    class PixelMock {
      constructor(x, y) {
        this.x = x;
        this.y = y;
      }
    }

    class MarkerMock {
      constructor(options) {
        this.handlers = new Map();
        this.options = options;
        this.position = options.position;
        createdMarkers.push(this);
      }

      on(eventName, handler) {
        this.handlers.set(eventName, handler);
      }
      off(eventName) {
        this.handlers.delete(eventName);
      }
      getPosition() {
        return this.position;
      }
      setPosition(position) {
        this.position = position;
      }
      setContent = vi.fn();
      setMap = vi.fn();
      setOffset = vi.fn();
      setTitle = vi.fn();
    }

    class MapMock {
      constructor() {
        this.handlers = new Map();
        this.containerPixel = [160, 96];
        createdMaps.push(this);
      }

      add = vi.fn();
      destroy = vi.fn();
      lngLatToContainer = vi.fn(() => new PixelMock(...this.containerPixel));
      on(eventName, handler) {
        this.handlers.set(eventName, handler);
      }
      off(eventName) {
        this.handlers.delete(eventName);
      }
      panTo = vi.fn();
      setCenter = vi.fn();
      setFitView = vi.fn();
    }

    const controller = await initializeProjectMap({
      container,
      loadAmapSdk: vi.fn(async () => ({
        Map: MapMock,
        Marker: MarkerMock,
        Pixel: PixelMock
      })),
      onRequestCreateProject,
      projectCreationEnabled: true,
      projects: [
        {
          project_id: "project-1",
          display_name: "项目一",
          longitude_gcj02: 117.2,
          latitude_gcj02: 39.1
        }
      ]
    });

    createdMaps[0].handlers.get("click")({
      lnglat: {
        lng: 117.2555,
        lat: 39.1355
      }
    });

    expect(createdMarkers).toHaveLength(2);
    const createMarker = createdMarkers[1];
    const action = container.querySelector(".map-context-menu__action");
    expect(container.querySelector(".map-context-menu")?.hidden).toBe(true);

    createMarker.handlers.get("rightclick")({
      lnglat: {
        lng: 117.2555,
        lat: 39.1355
      }
    });

    expect(action).not.toBeNull();
    expect(action?.textContent).toBe("添加小区");
    expect(container.querySelector(".map-context-menu")?.hidden).toBe(false);
    expect(container.querySelector(".map-context-menu")?.style.left).toBe("160px");

    window.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true }));
    expect(container.querySelector(".map-context-menu")?.hidden).toBe(true);

    createMarker.handlers.get("rightclick")({
      lnglat: {
        lng: 117.2555,
        lat: 39.1355
      }
    });
    expect(container.querySelector(".map-context-menu")?.hidden).toBe(false);

    createdMaps[0].handlers.get("click")({
      lnglat: {
        lng: 117.2666,
        lat: 39.1444
      }
    });
    expect(container.querySelector(".map-context-menu")?.hidden).toBe(true);

    createMarker.handlers.get("rightclick")({
      lnglat: {
        lng: 117.2666,
        lat: 39.1444
      }
    });
    expect(container.querySelector(".map-context-menu")?.hidden).toBe(false);

    createdMaps[0].handlers.get("mapmove")?.();
    expect(container.querySelector(".map-context-menu")?.hidden).toBe(true);

    createMarker.handlers.get("rightclick")({
      lnglat: {
        lng: 117.2666,
        lat: 39.1444
      }
    });
    expect(container.querySelector(".map-context-menu")?.hidden).toBe(false);

    action?.dispatchEvent(new MouseEvent("click", { bubbles: true }));

    expect(onRequestCreateProject).toHaveBeenCalledWith({
      longitude_gcj02: 117.2666,
      latitude_gcj02: 39.1444
    });

    controller.setEditorState({
      enabled: true,
      projectId: "project-1"
    });
    createdMaps[0].handlers.get("click")({
      lnglat: {
        lng: 117.2666,
        lat: 39.1444
      }
    });

    const menu = container.querySelector(".map-context-menu");
    expect(menu?.hidden).toBe(true);

    controller.destroy();
  });

  it("dismisses the transient create menu when controller updates change the map context", async () => {
    const createdMaps = [];
    const createdMarkers = [];
    const container = document.createElement("div");
    Object.defineProperty(container, "clientWidth", {
      configurable: true,
      value: 500
    });

    class PixelMock {
      constructor(x, y) {
        this.x = x;
        this.y = y;
      }
    }

    class MarkerMock {
      constructor(options) {
        this.handlers = new Map();
        this.options = options;
        this.position = options.position;
        createdMarkers.push(this);
      }

      on(eventName, handler) {
        this.handlers.set(eventName, handler);
      }
      off(eventName) {
        this.handlers.delete(eventName);
      }
      getPosition() {
        return this.position;
      }
      setPosition(position) {
        this.position = position;
      }
      setContent = vi.fn();
      setMap = vi.fn();
      setOffset = vi.fn();
      setTitle = vi.fn();
    }

    class MapMock {
      constructor() {
        this.handlers = new Map();
        this.containerPixel = [160, 96];
        createdMaps.push(this);
      }

      add = vi.fn();
      destroy = vi.fn();
      lngLatToContainer = vi.fn(() => new PixelMock(...this.containerPixel));
      on(eventName, handler) {
        this.handlers.set(eventName, handler);
      }
      off(eventName) {
        this.handlers.delete(eventName);
      }
      panTo = vi.fn();
      setCenter = vi.fn();
      setFitView = vi.fn();
    }

    const controller = await initializeProjectMap({
      container,
      loadAmapSdk: vi.fn(async () => ({
        Map: MapMock,
        Marker: MarkerMock,
        Pixel: PixelMock
      })),
      onRequestCreateProject: vi.fn(),
      projectCreationEnabled: true,
      projects: [
        {
          project_id: "project-1",
          display_name: "项目一",
          longitude_gcj02: 117.2,
          latitude_gcj02: 39.1
        }
      ]
    });

    createdMaps[0].handlers.get("click")({
      lnglat: {
        lng: 117.2555,
        lat: 39.1355
      }
    });

    const createMarker = createdMarkers[1];
    const menu = container.querySelector(".map-context-menu");
    expect(menu).not.toBeNull();

    createMarker.handlers.get("rightclick")({
      lnglat: {
        lng: 117.2555,
        lat: 39.1355
      }
    });
    expect(menu?.hidden).toBe(false);

    controller.setProjects([
      {
        project_id: "project-1",
        display_name: "项目一",
        longitude_gcj02: 117.2,
        latitude_gcj02: 39.1
      },
      {
        project_id: "project-2",
        display_name: "项目二",
        longitude_gcj02: 117.28,
        latitude_gcj02: 39.16
      }
    ]);
    expect(menu?.hidden).toBe(true);

    createMarker.handlers.get("rightclick")({
      lnglat: {
        lng: 117.2555,
        lat: 39.1355
      }
    });
    expect(menu?.hidden).toBe(false);

    controller.setPoiSearchState({
      activeQuery: "海河医院",
      loading: false,
      requestKey: 1,
      results: [
        {
          id: "poi-1",
          name: "海河医院",
          longitude_gcj02: 117.2666,
          latitude_gcj02: 39.1444
        }
      ],
      selectedResultId: null
    });
    expect(menu?.hidden).toBe(true);

    createMarker.handlers.get("rightclick")({
      lnglat: {
        lng: 117.2555,
        lat: 39.1355
      }
    });
    expect(menu?.hidden).toBe(false);

    controller.setProjectBoundaryVisibility(true);
    expect(menu?.hidden).toBe(true);

    controller.destroy();
  });

  it("refocuses the map after a large direct point edit while keeping edit-entry stable", async () => {
    const createdMaps = [];

    class PixelMock {
      constructor(x, y) {
        this.x = x;
        this.y = y;
      }
    }

    class MarkerMock {
      constructor(options) {
        this.options = options;
      }

      on = vi.fn();
      off = vi.fn();
      setContent = vi.fn();
      setMap = vi.fn();
      setOffset = vi.fn();
      setTitle = vi.fn();
    }

    class MapMock {
      constructor() {
        this.handlers = new Map();
        createdMaps.push(this);
      }

      add = vi.fn();
      destroy = vi.fn();
      getZoom = vi.fn(() => 11);
      on(eventName, handler) {
        this.handlers.set(eventName, handler);
      }
      off(eventName) {
        this.handlers.delete(eventName);
      }
      panTo = vi.fn();
      setCenter = vi.fn();
      setFitView = vi.fn();
      setZoom = vi.fn();
      setZoomAndCenter = vi.fn();
    }

    const controller = await initializeProjectMap({
      container: document.createElement("div"),
      loadAmapSdk: vi.fn(async () => ({
        Map: MapMock,
        Marker: MarkerMock,
        Pixel: PixelMock
      })),
      projects: [
        {
          project_id: "project-1",
          display_name: "项目一",
          longitude_gcj02: 117.2,
          latitude_gcj02: 39.1
        }
      ]
    });

    controller.setEditorState({
      enabled: true,
      projectId: "project-1",
      currentPoint: {
        longitude_gcj02: 117.2,
        latitude_gcj02: 39.1
      },
      draftPoint: {
        longitude_gcj02: 117.2,
        latitude_gcj02: 39.1
      },
      pointCandidates: [],
      boundaryCandidates: [],
      boundary: null,
      boundaryDraft: null,
      boundaryToolMode: null,
      selectedBoundaryPartIndex: 0,
      projectMarkerProject: {
        display_name: "项目一"
      }
    });

    expect(createdMaps[0].setZoomAndCenter).not.toHaveBeenCalled();

    controller.setEditorState({
      enabled: true,
      projectId: "project-1",
      currentPoint: {
        longitude_gcj02: 117.2,
        latitude_gcj02: 39.1
      },
      draftPoint: {
        longitude_gcj02: 117.2555,
        latitude_gcj02: 39.1355
      },
      pointCandidates: [],
      boundaryCandidates: [],
      boundary: null,
      boundaryDraft: null,
      boundaryToolMode: null,
      selectedBoundaryPartIndex: 0,
      projectMarkerProject: {
        display_name: "项目一"
      }
    });

    expect(createdMaps[0].setZoomAndCenter).toHaveBeenCalledWith(15, [117.2555, 39.1355]);

    controller.destroy();
  });

  it("runs a generic PlaceSearch by default and renders temporary POI markers separately from projects", async () => {
    const createdMaps = [];
    const createdMarkers = [];
    const placeSearchInstances = [];

    class PixelMock {
      constructor(x, y) {
        this.x = x;
        this.y = y;
      }
    }

    class MarkerMock {
      constructor(options) {
        this.handlers = new Map();
        this.options = options;
        createdMarkers.push(this);
      }

      on(event, handler) {
        this.handlers.set(event, handler);
      }

      off(event) {
        this.handlers.delete(event);
      }

      setAnchor = vi.fn();
      setContent = vi.fn();
      setMap = vi.fn();
      setOffset = vi.fn();
      setTitle = vi.fn();
      setzIndex = vi.fn();
    }

    class PlaceSearchMock {
      constructor(options) {
        this.options = options;
        this.search = vi.fn();
        placeSearchInstances.push(this);
      }
    }

    class MapMock {
      constructor() {
        createdMaps.push(this);
      }

      add = vi.fn();
      destroy = vi.fn();
      getZoom = vi.fn(() => 13);
      panTo = vi.fn();
      setCenter = vi.fn();
      setFitView = vi.fn();
      setZoom = vi.fn();
      setZoomAndCenter = vi.fn();
    }

    const onPoiSearchResultsChange = vi.fn();
    const onSelectPoiSearchResult = vi.fn();
    const controller = await initializeProjectMap({
      container: document.createElement("div"),
      loadAmapSdk: vi.fn(async () => ({
        Map: MapMock,
        Marker: MarkerMock,
        Pixel: PixelMock,
        PlaceSearch: PlaceSearchMock
      })),
      onPoiSearchResultsChange,
      onSelectPoiSearchResult,
      projects: [
        {
          project_id: "project-1",
          display_name: "项目一",
          longitude_gcj02: 117.2,
          latitude_gcj02: 39.1
        }
      ]
    });

    controller.setPoiSearchState({
      activeQuery: "天津站",
      error: null,
      loading: true,
      requestKey: 1,
      results: [],
      selectedResultId: null
    });
    await Promise.resolve();

    expect(placeSearchInstances).toHaveLength(1);
    expect(placeSearchInstances[0].options).toEqual({
      extensions: "base",
      pageIndex: 1,
      pageSize: 20
    });
    expect(placeSearchInstances[0].search).toHaveBeenCalledWith(
      "天津站",
      expect.any(Function)
    );

    const searchCallback = placeSearchInstances[0].search.mock.calls[0][1];
    searchCallback("complete", {
      info: "OK",
      poiList: {
        pois: [
          {
            address: "河北区新纬路 1 号",
            adname: "河北区",
            cityname: "天津市",
            id: "poi-1",
            location: {
              lng: 117.2062,
              lat: 39.1361
            },
            name: "天津站",
            type: "火车站"
          }
        ]
      }
    });

    expect(onPoiSearchResultsChange).toHaveBeenCalledWith(
      expect.objectContaining({
        activeQuery: "天津站",
        error: null,
        loading: false,
        requestKey: 1,
        results: [
          expect.objectContaining({
            address: "河北区新纬路 1 号 河北区 天津市",
            cityname: "天津市",
            district: "河北区",
            id: "poi-1",
            latitude_gcj02: 39.1361,
            longitude_gcj02: 117.2062,
            name: "天津站",
            type: "火车站"
          })
        ]
      })
    );

    const map = createdMaps[0];
    expect(map.setFitView).toHaveBeenCalled();

    const poiMarker = createdMarkers[createdMarkers.length - 1];
    poiMarker.handlers.get("click")();

    expect(onSelectPoiSearchResult).toHaveBeenCalledWith(
      expect.objectContaining({
        id: "poi-1",
        name: "天津站"
      })
    );
    expect(map.setZoomAndCenter).toHaveBeenCalledWith(15, [117.2062, 39.1361]);

    controller.setPoiSearchState({
      activeQuery: "",
      error: null,
      loading: false,
      requestKey: 1,
      results: [],
      selectedResultId: null
    });

    expect(poiMarker.setMap).toHaveBeenCalledWith(null);

    controller.destroy();
  });

  it("expands cluster markers when the aggregated count bubble is clicked", async () => {
    const clusterMarkers = [];
    const createdMaps = [];

    class PixelMock {
      constructor(x, y) {
        this.x = x;
        this.y = y;
      }
    }

    class LngLatMock {
      constructor(lng, lat) {
        this.lng = lng;
        this.lat = lat;
      }
    }

    class BoundsMock {
      constructor(southWest, northEast) {
        this.southWest = southWest;
        this.northEast = northEast;
      }
    }

    class ClusterMarkerMock {
      constructor() {
        this.handlers = new Map();
        clusterMarkers.push(this);
      }

      on(event, handler) {
        this.handlers.set(event, handler);
      }

      off(event) {
        this.handlers.delete(event);
      }

      setAnchor = vi.fn();
      setContent = vi.fn();
      setOffset = vi.fn();
      setTitle = vi.fn();
      getPosition = vi.fn(() => [117.25, 39.12]);
    }

    class MarkerClusterMock {
      constructor(map, points, options) {
        this.map = map;
        this.points = points;
        this.options = options;

        const marker = new ClusterMarkerMock();
        options.renderClusterMarker({
          count: points.length,
          data: points,
          marker
        });
      }

      setMap = vi.fn();
    }

    class MapMock {
      constructor() {
        this.plugin = vi.fn((plugins, callback) => callback());
        createdMaps.push(this);
      }

      destroy = vi.fn();
      getZoom = vi.fn(() => 11);
      setBounds = vi.fn();
      setFitView = vi.fn();
      setZoom = vi.fn();
      setZoomAndCenter = vi.fn();
    }

    const AMap = {
      Bounds: BoundsMock,
      LngLat: LngLatMock,
      Map: MapMock,
      MarkerCluster: MarkerClusterMock,
      Pixel: PixelMock
    };
    const projects = Array.from({ length: 25 }, (_, index) => ({
      project_id: `project-${index + 1}`,
      display_name: `项目${index + 1}`,
      longitude_gcj02: 117.2 + index * 0.02,
      latitude_gcj02: 39.1 + index * 0.02
    }));

    const controller = await initializeProjectMap({
      container: document.createElement("div"),
      loadAmapSdk: vi.fn(async () => AMap),
      projects
    });

    expect(clusterMarkers).toHaveLength(1);
    const map = createdMaps[0];
    const clickHandler = clusterMarkers[0].handlers.get("click");

    expect(clickHandler).toBeTypeOf("function");
    clickHandler();

    expect(map?.setBounds).toHaveBeenCalledWith(
      expect.objectContaining({
        southWest: expect.objectContaining({ lng: 117.2, lat: 39.1 }),
        northEast: expect.objectContaining({ lng: 117.68, lat: 39.58 })
      }),
      false,
      [72, 72, 72, 72]
    );

    controller.destroy();
  });

  it("renders and clears an offline district boundary overlay beneath project markers", async () => {
    const createdMaps = [];
    const createdMarkers = [];
    const createdPolygons = [];

    class PixelMock {
      constructor(x, y) {
        this.x = x;
        this.y = y;
      }
    }

    class MarkerMock {
      constructor(options) {
        this.options = options;
        createdMarkers.push(this);
      }

      on = vi.fn();
      off = vi.fn();
      setContent = vi.fn();
      setTitle = vi.fn();
      setAnchor = vi.fn();
      setOffset = vi.fn();
    }

    class PolygonMock {
      constructor(options) {
        this.options = options;
        createdPolygons.push(this);
      }

      setMap = vi.fn();
    }

    class MapMock {
      constructor() {
        createdMaps.push(this);
      }

      add = vi.fn();
      destroy = vi.fn();
      panTo = vi.fn();
      setCenter = vi.fn();
      setFitView = vi.fn();
    }

    const AMap = {
      Map: MapMock,
      Marker: MarkerMock,
      Pixel: PixelMock,
      Polygon: PolygonMock
    };

    const controller = await initializeProjectMap({
      activeDistrict: "河东区",
      container: document.createElement("div"),
      loadAmapSdk: vi.fn(async () => AMap),
      projects: [
        {
          project_id: "project-1",
          display_name: "项目一",
          longitude_gcj02: 117.2,
          latitude_gcj02: 39.1
        }
      ]
    });

    const map = createdMaps[0];

    expect(createdMarkers).toHaveLength(1);
    expect(createdPolygons.length).toBeGreaterThan(0);
    expect(createdPolygons[0].options.zIndex).toBe(9);
    expect(map?.add).toHaveBeenNthCalledWith(
      1,
      expect.arrayContaining(createdPolygons)
    );

    controller.setDistrictBoundary(null);

    createdPolygons.forEach((polygon) => {
      expect(polygon.setMap).toHaveBeenCalledWith(null);
    });

    controller.destroy();
  });

  it("renders project boundary overlays immediately when enabled and clears them when disabled", async () => {
    const createdMaps = [];
    const createdPolygons = [];

    class PixelMock {
      constructor(x, y) {
        this.x = x;
        this.y = y;
      }
    }

    class MarkerMock {
      constructor() {}

      on = vi.fn();
      off = vi.fn();
      setContent = vi.fn();
      setTitle = vi.fn();
      setAnchor = vi.fn();
      setOffset = vi.fn();
    }

    class PolygonMock {
      constructor(options) {
        this.options = options;
        createdPolygons.push(this);
      }

      setMap = vi.fn();
    }

    class MapMock {
      constructor() {
        createdMaps.push(this);
      }

      add = vi.fn();
      destroy = vi.fn();
      panTo = vi.fn();
      setCenter = vi.fn();
      setFitView = vi.fn();
    }

    const AMap = {
      Map: MapMock,
      Marker: MarkerMock,
      Pixel: PixelMock,
      Polygon: PolygonMock
    };

    const controller = await initializeProjectMap({
      container: document.createElement("div"),
      loadAmapSdk: vi.fn(async () => AMap),
      projects: [
        {
          project_id: "project-1",
          display_name: "项目一",
          longitude_gcj02: 117.2,
          latitude_gcj02: 39.1,
          boundary_summary: {
            source: "baidu_consumer_page",
            confidence: "high",
            geometry_gcj02: {
              coordinate_system: "gcj02",
              point_count: 4,
              closed: true,
              points: [
                { lng: 117.2, lat: 39.1 },
                { lng: 117.201, lat: 39.1 },
                { lng: 117.201, lat: 39.101 },
                { lng: 117.2, lat: 39.1 }
              ]
            }
          }
        }
      ],
      showProjectBoundaries: true
    });

    const map = createdMaps[0];

    const projectBoundaryPolygon = createdPolygons.find(
      (polygon) => polygon.options.zIndex === 10
    );
    expect(projectBoundaryPolygon).toBeDefined();
    expect(map?.add).toHaveBeenLastCalledWith(
      expect.arrayContaining([projectBoundaryPolygon])
    );

    controller.setProjectBoundaryVisibility(false);

    expect(projectBoundaryPolygon?.setMap).toHaveBeenCalledWith(null);

    controller.destroy();
  });

  it("opens project detail when the project boundary polygon is clicked", async () => {
    const createdMaps = [];
    const createdMarkers = [];
    const createdPolygons = [];
    const onSelectProject = vi.fn();

    class PixelMock {
      constructor(x, y) {
        this.x = x;
        this.y = y;
      }
    }

    class MarkerMock {
      constructor(options) {
        this.options = options;
        createdMarkers.push(this);
      }

      on = vi.fn();
      off = vi.fn();
      setContent = vi.fn();
      setTitle = vi.fn();
      setAnchor = vi.fn();
      setOffset = vi.fn();
    }

    class PolygonMock {
      constructor(options) {
        this.options = options;
        this.handlers = new Map();
        createdPolygons.push(this);
      }

      off(event) {
        this.handlers.delete(event);
      }

      on(event, handler) {
        this.handlers.set(event, handler);
      }

      setMap = vi.fn();
    }

    class MapMock {
      constructor() {
        createdMaps.push(this);
      }

      add = vi.fn();
      destroy = vi.fn();
      panTo = vi.fn();
      setCenter = vi.fn();
      setFitView = vi.fn();
    }

    const project = {
      project_id: "project-1",
      display_name: "项目一",
      longitude_gcj02: 117.2,
      latitude_gcj02: 39.1,
      boundary_summary: {
        source: "baidu_consumer_page",
        confidence: "high",
        geometry_gcj02: {
          coordinate_system: "gcj02",
          point_count: 4,
          closed: true,
          points: [
            { lng: 117.2, lat: 39.1 },
            { lng: 117.201, lat: 39.1 },
            { lng: 117.201, lat: 39.101 },
            { lng: 117.2, lat: 39.1 }
          ]
        }
      }
    };
    const AMap = {
      Map: MapMock,
      Marker: MarkerMock,
      Pixel: PixelMock,
      Polygon: PolygonMock
    };

    const controller = await initializeProjectMap({
      container: document.createElement("div"),
      loadAmapSdk: vi.fn(async () => AMap),
      onSelectProject,
      projects: [project],
      showProjectBoundaries: true
    });

    const map = createdMaps[0];
    const marker = createdMarkers[0];
    const projectBoundaryPolygon = createdPolygons.find(
      (polygon) => polygon.options.zIndex === 10
    );

    projectBoundaryPolygon?.handlers.get("click")?.();

    expect(map?.panTo).toHaveBeenCalledWith([117.2, 39.1]);
    expect(onSelectProject).toHaveBeenCalledWith(project);
    expect(marker?.setContent).toHaveBeenLastCalledWith(
      expect.stringContaining("is-selected")
    );

    controller.destroy();
  });

  it("hides other project boundary overlays while edit mode is active", async () => {
    const createdMaps = [];
    const createdPolygons = [];

    class PixelMock {
      constructor(x, y) {
        this.x = x;
        this.y = y;
      }
    }

    class MarkerMock {
      constructor() {}

      on = vi.fn();
      off = vi.fn();
      setContent = vi.fn();
      setTitle = vi.fn();
      setAnchor = vi.fn();
      setOffset = vi.fn();
    }

    class PolygonMock {
      constructor(options) {
        this.options = options;
        this.handlers = new Map();
        createdPolygons.push(this);
      }

      off(event) {
        this.handlers.delete(event);
      }

      on(event, handler) {
        this.handlers.set(event, handler);
      }

      setMap = vi.fn();
    }

    class MapMock {
      constructor() {
        createdMaps.push(this);
      }

      add = vi.fn();
      destroy = vi.fn();
      on = vi.fn();
      off = vi.fn();
      panTo = vi.fn();
      setCenter = vi.fn();
      setFitView = vi.fn();
    }

    const AMap = {
      Map: MapMock,
      Marker: MarkerMock,
      Pixel: PixelMock,
      Polygon: PolygonMock
    };

    const controller = await initializeProjectMap({
      container: document.createElement("div"),
      editorState: {
        enabled: true,
        boundary: {
          geometry_gcj02: {
            coordinate_system: "gcj02",
            type: "Polygon",
            coordinates: [
              [
                [117.2, 39.1],
                [117.21, 39.1],
                [117.21, 39.11],
                [117.2, 39.11],
                [117.2, 39.1]
              ]
            ]
          }
        },
        boundaryDraft: {
          coordinate_system: "gcj02",
          type: "Polygon",
          coordinates: [
            [
              [117.2, 39.1],
              [117.21, 39.1],
              [117.21, 39.11],
              [117.2, 39.11],
              [117.2, 39.1]
            ]
          ]
        },
        boundaryCandidates: [],
        currentPoint: {
          longitude_gcj02: 117.205,
          latitude_gcj02: 39.105
        },
        draftPoint: {
          longitude_gcj02: 117.205,
          latitude_gcj02: 39.105
        },
        pointCandidates: [],
        projectId: "project-1",
        projectMarkerProject: {
          project_id: "project-1",
          display_name: "项目一",
          longitude_gcj02: 117.205,
          latitude_gcj02: 39.105
        },
        selectedBoundaryPartIndex: 0,
        sourcePoint: {
          longitude_gcj02: 117.205,
          latitude_gcj02: 39.105
        }
      },
      loadAmapSdk: vi.fn(async () => AMap),
      projects: [
        {
          project_id: "project-1",
          display_name: "项目一",
          longitude_gcj02: 117.205,
          latitude_gcj02: 39.105,
          boundary_summary: {
            source: "manual",
            confidence: "manual",
            geometry_gcj02: {
              coordinate_system: "gcj02",
              type: "Polygon",
              coordinates: [
                [
                  [117.2, 39.1],
                  [117.21, 39.1],
                  [117.21, 39.11],
                  [117.2, 39.11],
                  [117.2, 39.1]
                ]
              ]
            }
          }
        },
        {
          project_id: "project-2",
          display_name: "项目二",
          longitude_gcj02: 117.24,
          latitude_gcj02: 39.12,
          boundary_summary: {
            source: "source",
            confidence: "high",
            geometry_gcj02: {
              coordinate_system: "gcj02",
              type: "Polygon",
              coordinates: [
                [
                  [117.235, 39.115],
                  [117.245, 39.115],
                  [117.245, 39.125],
                  [117.235, 39.125],
                  [117.235, 39.115]
                ]
              ]
            }
          }
        }
      ],
      showProjectBoundaries: true
    });

    const projectBoundaryOverlays = createdPolygons.filter(
      (polygon) => polygon.options.zIndex === 10
    );
    const editorBoundaryOverlays = createdPolygons.filter(
      (polygon) => polygon.options.zIndex === 19
    );

    expect(projectBoundaryOverlays).toHaveLength(0);
    expect(editorBoundaryOverlays).toHaveLength(1);

    controller.destroy();
  });

  it("updates the selected project marker in place after an upsert", async () => {
    const createdMarkers = [];
    const createdPolygons = [];

    class PixelMock {
      constructor(x, y) {
        this.x = x;
        this.y = y;
      }
    }

    class MarkerMock {
      constructor(options) {
        this.options = options;
        this.handlers = new Map();
        createdMarkers.push(this);
      }

      off(event) {
        this.handlers.delete(event);
      }

      on(event, handler) {
        this.handlers.set(event, handler);
      }

      setAnchor = vi.fn();
      setContent = vi.fn();
      setMap = vi.fn();
      setOffset = vi.fn();
      setPosition = vi.fn();
      setTitle = vi.fn();
    }

    class PolygonMock {
      constructor(options) {
        this.options = options;
        createdPolygons.push(this);
      }

      setMap = vi.fn();
    }

    class MapMock {
      add = vi.fn();
      destroy = vi.fn();
      panTo = vi.fn();
      setCenter = vi.fn();
      setFitView = vi.fn();
    }

    const AMap = {
      Map: MapMock,
      Marker: MarkerMock,
      Pixel: PixelMock,
      Polygon: PolygonMock
    };

    const controller = await initializeProjectMap({
      container: document.createElement("div"),
      loadAmapSdk: vi.fn(async () => AMap),
      projects: [
        {
          project_id: "project-1",
          display_name: "项目一",
          longitude_gcj02: 117.2,
          latitude_gcj02: 39.1,
          boundary_summary: {
            source: "baidu_consumer_page",
            confidence: "high",
            geometry_gcj02: {
              coordinate_system: "gcj02",
              point_count: 4,
              closed: true,
              points: [
                { lng: 117.2, lat: 39.1 },
                { lng: 117.201, lat: 39.1 },
                { lng: 117.201, lat: 39.101 },
                { lng: 117.2, lat: 39.1 }
              ]
            }
          }
        }
      ],
      showProjectBoundaries: true
    });

    controller.setSelectedProject("project-1");
    controller.upsertProject({
      project_id: "project-1",
      display_name: "项目一（修订）",
      longitude_gcj02: 117.25,
      latitude_gcj02: 39.15,
      boundary_summary: {
        source: "amap_consumer_page",
        confidence: "high",
        geometry_gcj02: {
          coordinate_system: "gcj02",
          point_count: 4,
          closed: true,
          points: [
            { lng: 117.25, lat: 39.15 },
            { lng: 117.251, lat: 39.15 },
            { lng: 117.251, lat: 39.151 },
            { lng: 117.25, lat: 39.15 }
          ]
        }
      }
    });

    const marker = createdMarkers[0];
    const latestBoundaryPolygon = createdPolygons[createdPolygons.length - 1];

    expect(marker?.setPosition).toHaveBeenCalledWith([117.25, 39.15]);
    expect(marker?.setTitle).toHaveBeenCalledWith("项目一（修订）");
    expect(marker?.setContent).toHaveBeenLastCalledWith(
      expect.stringContaining("项目一（修订）")
    );
    expect(latestBoundaryPolygon?.options.path).toEqual([
      [117.25, 39.15],
      [117.251, 39.15],
      [117.251, 39.151],
      [117.25, 39.15]
    ]);

    controller.destroy();
  });

  it("renders point editor overlays and publishes the dragged draft point", async () => {
    const createdMarkers = [];
    const onEditDraftPointChange = vi.fn();

    class PixelMock {
      constructor(x, y) {
        this.x = x;
        this.y = y;
      }
    }

    class MarkerMock {
      constructor(options) {
        this.options = options;
        this.handlers = new Map();
        createdMarkers.push(this);
      }

      off(event) {
        this.handlers.delete(event);
      }

      on(event, handler) {
        this.handlers.set(event, handler);
      }

      setAnchor = vi.fn();
      setContent = vi.fn();
      setMap = vi.fn();
      setOffset = vi.fn();
      setTitle = vi.fn();
    }

    class MapMock {
      add = vi.fn();
      destroy = vi.fn();
      panTo = vi.fn();
      setCenter = vi.fn();
      setFitView = vi.fn();
    }

    const AMap = {
      Map: MapMock,
      Marker: MarkerMock,
      Pixel: PixelMock
    };

    const controller = await initializeProjectMap({
      container: document.createElement("div"),
      editorState: {
        enabled: true,
        currentPoint: {
          longitude_gcj02: 117.2064,
          latitude_gcj02: 39.1011,
          coordinate_status: "current"
        },
        draftPoint: {
          longitude_gcj02: 117.2164,
          latitude_gcj02: 39.1111
        },
        projectMarkerProject: {
          project_id: "project-1",
          display_name: "项目一",
          longitude_gcj02: 117.2,
          latitude_gcj02: 39.1
        },
        pointCandidates: [
          {
            candidate_id: "candidate-1",
            title: "项目一候选点",
            longitude_gcj02: 117.2264,
            latitude_gcj02: 39.1211,
            review_status: "pending"
          }
        ],
        sourcePoint: {
          longitude_gcj02: 117.1964,
          latitude_gcj02: 39.0911,
          coordinate_status: "source"
        }
      },
      loadAmapSdk: vi.fn(async () => AMap),
      onEditDraftPointChange,
      projects: [
        {
          project_id: "project-1",
          display_name: "项目一",
          longitude_gcj02: 117.2,
          latitude_gcj02: 39.1
        }
      ]
    });

    const draftMarker = createdMarkers.find(
      (marker) => marker.options.draggable === true
    );

    expect(draftMarker).toBeDefined();
    expect(draftMarker?.options.content).toContain("项目一");
    expect(draftMarker?.options.content).toContain("project-marker");

    draftMarker.handlers.get("dragend")?.({
      lnglat: {
        getLng: () => 117.2464,
        getLat: () => 39.1411
      }
    });

    expect(onEditDraftPointChange).toHaveBeenCalledWith({
      longitude_gcj02: 117.2464,
      latitude_gcj02: 39.1411
    });

    controller.destroy();
  });

  it("renders draggable building editor markers and publishes dragged building points", async () => {
    const createdMarkers = [];
    const onEditBuildingPointDraftChange = vi.fn();

    class PixelMock {
      constructor(x, y) {
        this.x = x;
        this.y = y;
      }
    }

    class MarkerMock {
      constructor(options) {
        this.options = options;
        this.handlers = new Map();
        createdMarkers.push(this);
      }

      off(event) {
        this.handlers.delete(event);
      }

      on(event, handler) {
        this.handlers.set(event, handler);
      }

      setAnchor = vi.fn();
      setContent = vi.fn();
      setMap = vi.fn();
      setOffset = vi.fn();
      setTitle = vi.fn();
    }

    class MapMock {
      add = vi.fn();
      destroy = vi.fn();
      panTo = vi.fn();
      setCenter = vi.fn();
      setFitView = vi.fn();
    }

    const AMap = {
      Map: MapMock,
      Marker: MarkerMock,
      Pixel: PixelMock
    };

    const controller = await initializeProjectMap({
      container: document.createElement("div"),
      editorState: {
        buildingPointDrafts: [
          {
            building_id: "building-1",
            building_name: "1#",
            latitude_gcj02: 39.201,
            longitude_gcj02: 117.301
          }
        ],
        currentPoint: {
          longitude_gcj02: 117.3,
          latitude_gcj02: 39.2,
          coordinate_status: "current"
        },
        draftPoint: {
          longitude_gcj02: 117.3,
          latitude_gcj02: 39.2
        },
        enabled: true,
        onEditBuildingPointDraftChange,
        projectMarkerProject: {
          project_id: "project-1",
          display_name: "项目一",
          longitude_gcj02: 117.3,
          latitude_gcj02: 39.2,
          boundary: {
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
          },
          buildings: [
            {
              building_id: "building-1",
              building_name: "项目一1#",
              sort_order: 0
            }
          ]
        }
      },
      loadAmapSdk: vi.fn(async () => AMap),
      projects: [
        {
          project_id: "project-1",
          display_name: "项目一",
          longitude_gcj02: 117.3,
          latitude_gcj02: 39.2
        }
      ]
    });

    const buildingMarker = createdMarkers.find(
      (marker) =>
        marker.options.draggable === true &&
        String(marker?.options?.content || "").includes("building-map-marker")
    );

    expect(buildingMarker).toBeDefined();
    expect(String(buildingMarker?.options?.content || "")).toContain("1#");

    buildingMarker.handlers.get("dragend")?.({
      lnglat: {
        getLng: () => 117.3022,
        getLat: () => 39.2022
      }
    });

    expect(onEditBuildingPointDraftChange).toHaveBeenCalledWith({
      building_id: "building-1",
      longitude_gcj02: 117.3022,
      latitude_gcj02: 39.2022
    });

    controller.destroy();
  });

  it("renders selected project building markers with fallback placement inside the project boundary", async () => {
    const createdMarkers = [];
    const createdMaps = [];

    class PixelMock {
      constructor(x, y) {
        this.x = x;
        this.y = y;
      }
    }

    class MarkerMock {
      constructor(options) {
        this.options = options;
        this.handlers = new Map();
        createdMarkers.push(this);
      }

      off(event) {
        this.handlers.delete(event);
      }

      on(event, handler) {
        this.handlers.set(event, handler);
      }

      setAnchor = vi.fn();
      setContent = vi.fn();
      setMap = vi.fn();
      setOffset = vi.fn();
      setPosition = vi.fn();
      setTitle = vi.fn();
    }

    class MapMock {
      constructor() {
        createdMaps.push(this);
      }

      add = vi.fn();
      destroy = vi.fn();
      panTo = vi.fn();
      setCenter = vi.fn();
      setFitView = vi.fn();
    }

    const AMap = {
      Map: MapMock,
      Marker: MarkerMock,
      Pixel: PixelMock
    };

    const controller = await initializeProjectMap({
      container: document.createElement("div"),
      loadAmapSdk: vi.fn(async () => AMap),
      projects: [
        {
          project_id: "project-1",
          display_name: "项目一",
          longitude_gcj02: 117.3,
          latitude_gcj02: 39.2
        }
      ]
    });

    controller.setSelectedProject("project-1", {
      focus: false
    });
    controller.upsertProject({
      project_id: "project-1",
      display_name: "项目一",
      longitude_gcj02: 117.3,
      latitude_gcj02: 39.2,
      boundary: {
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
      },
      buildings: [
        {
          building_id: "building-1",
          building_name: "1#",
          sort_order: 0
        },
        {
          building_id: "building-2",
          building_name: "2#",
          sort_order: 1
        }
      ]
    });

    const buildingMarkers = createdMarkers.filter((marker) =>
      String(marker?.options?.content || "").includes("building-map-marker")
    );

    expect(buildingMarkers).toHaveLength(2);
    expect(buildingMarkers.every((marker) => Array.isArray(marker.options.position))).toBe(true);
    expect(
      buildingMarkers.every((marker) =>
        marker.options.position[0] >= 117.295 &&
        marker.options.position[0] <= 117.305 &&
        marker.options.position[1] >= 39.195 &&
        marker.options.position[1] <= 39.205
      )
    ).toBe(true);
    expect(createdMaps[0].add).toHaveBeenCalledWith(
      expect.arrayContaining(buildingMarkers)
    );

    controller.destroy();
  });

  it("renders selected project building markers when detailed building points are available", async () => {
    const createdMarkers = [];
    const createdMaps = [];

    class PixelMock {
      constructor(x, y) {
        this.x = x;
        this.y = y;
      }
    }

    class MarkerMock {
      constructor(options) {
        this.options = options;
        this.handlers = new Map();
        createdMarkers.push(this);
      }

      off(event) {
        this.handlers.delete(event);
      }

      on(event, handler) {
        this.handlers.set(event, handler);
      }

      setAnchor = vi.fn();
      setContent = vi.fn();
      setMap = vi.fn();
      setOffset = vi.fn();
      setPosition = vi.fn();
      setTitle = vi.fn();
    }

    class MapMock {
      constructor() {
        createdMaps.push(this);
      }

      add = vi.fn();
      destroy = vi.fn();
      panTo = vi.fn();
      setCenter = vi.fn();
      setFitView = vi.fn();
    }

    const AMap = {
      Map: MapMock,
      Marker: MarkerMock,
      Pixel: PixelMock
    };

    const controller = await initializeProjectMap({
      container: document.createElement("div"),
      loadAmapSdk: vi.fn(async () => AMap),
      projects: [
        {
          project_id: "project-1",
          display_name: "项目一",
          longitude_gcj02: 117.2,
          latitude_gcj02: 39.1
        }
      ]
    });

    controller.setSelectedProject("project-1", {
      focus: false
    });
    controller.upsertProject({
      project_id: "project-1",
      display_name: "项目一",
      longitude_gcj02: 117.2,
      latitude_gcj02: 39.1,
      buildings: [
        {
          building_id: "building-1",
          building_name: "项目一3号楼",
          sale_state: "available",
          rooms: [
            {
              building_area_text: "89.6㎡",
              floor_no: "18",
              room_no: "1801",
              status_code: "available",
              unit_no: "1单元"
            },
            {
              building_area_text: "89.3㎡",
              floor_no: "17",
              room_no: "1701",
              status_code: "available",
              unit_no: "1单元"
            },
            {
              building_area_text: "103.31㎡",
              floor_no: "16",
              room_no: "1601",
              status_code: "available",
              unit_no: "2单元"
            }
          ],
          point_longitude_gcj02: 117.201,
          point_latitude_gcj02: 39.101
        },
        {
          building_id: "building-2",
          building_name: "2#",
          sale_state: "available",
          floorplans: [
            {
              available_room_count: 1,
              sold_room_count: 3,
              layout_area_text: "建面 128㎡"
            }
          ],
          point_longitude_gcj02: 117.202,
          point_latitude_gcj02: 39.102
        },
        {
          building_id: "building-3",
          building_name: "4#",
          sale_state: "sold_out",
          floorplans: [
            {
              sold_room_count: 6,
              layout_area_text: "建面 118㎡"
            }
          ],
          point_longitude_gcj02: 117.203,
          point_latitude_gcj02: 39.103
        },
        {
          building_id: "building-4",
          building_name: "5#",
          sale_state: "unknown",
          floorplans: [
            {
              layout_area_text: "建面 143㎡"
            }
          ],
          point_longitude_gcj02: 117.204,
          point_latitude_gcj02: 39.104
        }
      ]
    });

    const buildingMarkers = createdMarkers.filter((marker) =>
      String(marker?.options?.content || "").includes("building-map-marker")
    );
    const buildingContents = buildingMarkers.map((marker) => marker.options.content);

    expect(buildingMarkers).toHaveLength(4);
    expect(buildingContents).toEqual(
      expect.arrayContaining([
        expect.stringContaining('data-availability-percent="100"'),
        expect.stringContaining('data-availability-percent="25"'),
        expect.stringContaining('data-availability-percent="0"'),
        expect.stringContaining("building-map-marker--unknown"),
        expect.stringContaining("3#"),
        expect.stringContaining("18F"),
        expect.stringContaining("89,103"),
        expect.stringContaining("2#"),
        expect.stringContaining("4#"),
        expect.stringContaining("5#")
      ])
    );
    expect(createdMaps[0].add).toHaveBeenCalledWith(
      expect.arrayContaining(buildingMarkers)
    );

    controller.setSelectedProject(null);

    expect(buildingMarkers[0].setMap).toHaveBeenCalledWith(null);
    expect(buildingMarkers[1].setMap).toHaveBeenCalledWith(null);
    expect(buildingMarkers[2].setMap).toHaveBeenCalledWith(null);
    expect(buildingMarkers[3].setMap).toHaveBeenCalledWith(null);

    controller.destroy();
  });

  it("calls the building selection callback when a selected project building marker is clicked", async () => {
    const createdMarkers = [];
    const onSelectProjectBuilding = vi.fn();

    class PixelMock {
      constructor(x, y) {
        this.x = x;
        this.y = y;
      }
    }

    class MarkerMock {
      constructor(options) {
        this.options = options;
        this.handlers = new Map();
        createdMarkers.push(this);
      }

      off(event) {
        this.handlers.delete(event);
      }

      on(event, handler) {
        this.handlers.set(event, handler);
      }

      setAnchor = vi.fn();
      setContent = vi.fn();
      setMap = vi.fn();
      setOffset = vi.fn();
      setPosition = vi.fn();
      setTitle = vi.fn();
    }

    class MapMock {
      add = vi.fn();
      destroy = vi.fn();
      panTo = vi.fn();
      setCenter = vi.fn();
      setFitView = vi.fn();
    }

    const controller = await initializeProjectMap({
      container: document.createElement("div"),
      loadAmapSdk: vi.fn(async () => ({
        Map: MapMock,
        Marker: MarkerMock,
        Pixel: PixelMock
      })),
      onSelectProjectBuilding,
      projects: [
        {
          project_id: "project-1",
          display_name: "项目一",
          longitude_gcj02: 117.2,
          latitude_gcj02: 39.1
        }
      ]
    });

    controller.setSelectedProject("project-1", {
      focus: false
    });
    controller.upsertProject({
      project_id: "project-1",
      display_name: "项目一",
      longitude_gcj02: 117.2,
      latitude_gcj02: 39.1,
      buildings: [
        {
          building_id: "building-1",
          building_name: "1#",
          floorplans: [
            {
              available_floors: ["18层"],
              available_room_count: 2,
              layout_area_text: "建面 89㎡"
            }
          ],
          point_latitude_gcj02: 39.101,
          point_longitude_gcj02: 117.201
        }
      ]
    });

    const buildingMarker = createdMarkers.find((marker) =>
      String(marker?.options?.content || "").includes("building-map-marker")
    );

    buildingMarker.handlers.get("click")?.();

    expect(onSelectProjectBuilding).toHaveBeenCalledWith(
      expect.objectContaining({
        building_id: "building-1"
      }),
      expect.objectContaining({
        project_id: "project-1"
      })
    );

    controller.destroy();
  });

  it("only renders selected project building markers when building visibility is enabled", async () => {
    const createdMarkers = [];

    class PixelMock {
      constructor(x, y) {
        this.x = x;
        this.y = y;
      }
    }

    class MarkerMock {
      constructor(options) {
        this.options = options;
        this.handlers = new Map();
        createdMarkers.push(this);
      }

      off(event) {
        this.handlers.delete(event);
      }

      on(event, handler) {
        this.handlers.set(event, handler);
      }

      setAnchor = vi.fn();
      setContent = vi.fn();
      setMap = vi.fn();
      setOffset = vi.fn();
      setPosition = vi.fn();
      setTitle = vi.fn();
    }

    class MapMock {
      add = vi.fn();
      destroy = vi.fn();
      panTo = vi.fn();
      setCenter = vi.fn();
      setFitView = vi.fn();
    }

    const AMap = {
      Map: MapMock,
      Marker: MarkerMock,
      Pixel: PixelMock
    };

    const controller = await initializeProjectMap({
      container: document.createElement("div"),
      loadAmapSdk: vi.fn(async () => AMap),
      projects: [
        {
          project_id: "project-1",
          display_name: "项目一",
          longitude_gcj02: 117.2,
          latitude_gcj02: 39.1
        }
      ],
      showProjectBuildings: false
    });

    controller.setSelectedProject("project-1", {
      focus: false
    });
    controller.upsertProject({
      project_id: "project-1",
      display_name: "项目一",
      longitude_gcj02: 117.2,
      latitude_gcj02: 39.1,
      buildings: [
        {
          building_id: "building-1",
          building_name: "1#",
          point_longitude_gcj02: 117.201,
          point_latitude_gcj02: 39.101
        },
        {
          building_id: "building-2",
          building_name: "2#",
          point_longitude_gcj02: 117.202,
          point_latitude_gcj02: 39.102
        }
      ]
    });

    expect(
      createdMarkers.filter((marker) =>
        String(marker?.options?.content || "").includes("building-map-marker")
      )
    ).toHaveLength(0);

    controller.setProjectBuildingVisibility(true);

    const buildingMarkers = createdMarkers.filter((marker) =>
      String(marker?.options?.content || "").includes("building-map-marker")
    );
    expect(buildingMarkers).toHaveLength(2);

    controller.setProjectBuildingVisibility(false);

    expect(buildingMarkers[0].setMap).toHaveBeenCalledWith(null);
    expect(buildingMarkers[1].setMap).toHaveBeenCalledWith(null);

    controller.destroy();
  });

  it("highlights the selected project boundary during desktop edit mode even when global boundaries are hidden", async () => {
    const createdPolygons = [];

    class PixelMock {
      constructor(x, y) {
        this.x = x;
        this.y = y;
      }
    }

    class MarkerMock {
      constructor(options) {
        this.options = options;
        this.handlers = new Map();
      }

      off(event) {
        this.handlers.delete(event);
      }

      on(event, handler) {
        this.handlers.set(event, handler);
      }

      setAnchor = vi.fn();
      setContent = vi.fn();
      setMap = vi.fn();
      setOffset = vi.fn();
      setTitle = vi.fn();
    }

    class PolygonMock {
      constructor(options) {
        this.options = options;
        createdPolygons.push(this);
      }

      setMap = vi.fn();
    }

    class MapMock {
      add = vi.fn();
      destroy = vi.fn();
      panTo = vi.fn();
      setCenter = vi.fn();
      setFitView = vi.fn();
    }

    const AMap = {
      Map: MapMock,
      Marker: MarkerMock,
      Pixel: PixelMock,
      Polygon: PolygonMock
    };

    const controller = await initializeProjectMap({
      container: document.createElement("div"),
      editorState: {
        enabled: true,
        boundary: {
          source: "baidu_consumer_page",
          confidence: "high",
          geometry_gcj02: {
            coordinate_system: "gcj02",
            point_count: 5,
            closed: true,
            points: [
              { lng: 117.2, lat: 39.1 },
              { lng: 117.21, lat: 39.1 },
              { lng: 117.21, lat: 39.11 },
              { lng: 117.2, lat: 39.11 },
              { lng: 117.2, lat: 39.1 }
            ]
          }
        },
        currentPoint: {
          longitude_gcj02: 117.2064,
          latitude_gcj02: 39.1011
        },
        draftPoint: {
          longitude_gcj02: 117.2064,
          latitude_gcj02: 39.1011
        },
        projectMarkerProject: {
          project_id: "project-1",
          display_name: "项目一",
          longitude_gcj02: 117.2,
          latitude_gcj02: 39.1
        },
        pointCandidates: [],
        sourcePoint: {
          longitude_gcj02: 117.2064,
          latitude_gcj02: 39.1011
        }
      },
      loadAmapSdk: vi.fn(async () => AMap),
      projects: [
        {
          project_id: "project-1",
          display_name: "项目一",
          longitude_gcj02: 117.2,
          latitude_gcj02: 39.1
        }
      ],
      showProjectBoundaries: false
    });

    const selectedBoundaryPolygon = createdPolygons.find(
      (polygon) => polygon.options.zIndex === 19
    );

    expect(selectedBoundaryPolygon).toBeDefined();
    expect(selectedBoundaryPolygon?.options.strokeColor).toBe("#f97316");

    controller.destroy();
  });

  it("keeps smaller overlapping boundary parts above larger ones so they remain selectable", async () => {
    const createdPolygons = [];

    class PixelMock {
      constructor(x, y) {
        this.x = x;
        this.y = y;
      }
    }

    class MarkerMock {
      constructor(options) {
        this.options = options;
        this.handlers = new Map();
      }

      off(event) {
        this.handlers.delete(event);
      }

      on(event, handler) {
        this.handlers.set(event, handler);
      }

      setAnchor = vi.fn();
      setContent = vi.fn();
      setMap = vi.fn();
      setOffset = vi.fn();
      setTitle = vi.fn();
    }

    class PolygonMock {
      constructor(options) {
        this.options = options;
        this.handlers = new Map();
        createdPolygons.push(this);
      }

      off(event) {
        this.handlers.delete(event);
      }

      on(event, handler) {
        this.handlers.set(event, handler);
      }

      setMap = vi.fn();
    }

    class MapMock {
      add = vi.fn();
      destroy = vi.fn();
      panTo = vi.fn();
      setCenter = vi.fn();
      setFitView = vi.fn();
    }

    const AMap = {
      Map: MapMock,
      Marker: MarkerMock,
      Pixel: PixelMock,
      Polygon: PolygonMock
    };

    const controller = await initializeProjectMap({
      container: document.createElement("div"),
      editorState: {
        enabled: true,
        boundary: {
          geometry_gcj02: {
            coordinate_system: "gcj02",
            type: "MultiPolygon",
            coordinates: [
              [
                [
                  [117.2, 39.1],
                  [117.26, 39.1],
                  [117.26, 39.16],
                  [117.2, 39.16],
                  [117.2, 39.1]
                ]
              ],
              [
                [
                  [117.22, 39.12],
                  [117.24, 39.12],
                  [117.24, 39.14],
                  [117.22, 39.14],
                  [117.22, 39.12]
                ]
              ]
            ]
          }
        },
        currentPoint: {
          longitude_gcj02: 117.23,
          latitude_gcj02: 39.13
        },
        draftPoint: {
          longitude_gcj02: 117.23,
          latitude_gcj02: 39.13
        },
        onSelectBoundaryPart: vi.fn(),
        projectMarkerProject: {
          project_id: "project-1",
          display_name: "项目一",
          longitude_gcj02: 117.23,
          latitude_gcj02: 39.13
        },
        selectedBoundaryPartIndex: 0,
        pointCandidates: [],
        sourcePoint: {
          longitude_gcj02: 117.23,
          latitude_gcj02: 39.13
        }
      },
      loadAmapSdk: vi.fn(async () => AMap),
      projects: [
        {
          project_id: "project-1",
          display_name: "项目一",
          longitude_gcj02: 117.23,
          latitude_gcj02: 39.13
        }
      ]
    });

    const largePolygon = createdPolygons.find(
      (polygon) => Array.isArray(polygon.options.path) && polygon.options.path[0]?.[0] === 117.2
    );
    const smallPolygon = createdPolygons.find(
      (polygon) => Array.isArray(polygon.options.path) && polygon.options.path[0]?.[0] === 117.22
    );

    expect(largePolygon).toBeDefined();
    expect(smallPolygon).toBeDefined();
    expect(smallPolygon.options.zIndex).toBeGreaterThan(largePolygon.options.zIndex);

    controller.destroy();
  });

  it("selects a boundary part on hover during browse-style edit selection", async () => {
    const createdPolygons = [];
    const onSelectBoundaryPart = vi.fn();

    class PixelMock {
      constructor(x, y) {
        this.x = x;
        this.y = y;
      }
    }

    class MarkerMock {
      constructor(options) {
        this.options = options;
        this.handlers = new Map();
      }

      off(event) {
        this.handlers.delete(event);
      }

      on(event, handler) {
        this.handlers.set(event, handler);
      }

      setAnchor = vi.fn();
      setContent = vi.fn();
      setMap = vi.fn();
      setOffset = vi.fn();
      setTitle = vi.fn();
    }

    class PolygonMock {
      constructor(options) {
        this.options = options;
        this.handlers = new Map();
        createdPolygons.push(this);
      }

      off(event) {
        this.handlers.delete(event);
      }

      on(event, handler) {
        this.handlers.set(event, handler);
      }

      setMap = vi.fn();
    }

    class MapMock {
      add = vi.fn();
      destroy = vi.fn();
      panTo = vi.fn();
      setCenter = vi.fn();
      setFitView = vi.fn();
    }

    const AMap = {
      Map: MapMock,
      Marker: MarkerMock,
      Pixel: PixelMock,
      Polygon: PolygonMock
    };

    const controller = await initializeProjectMap({
      container: document.createElement("div"),
      editorState: {
        enabled: true,
        boundary: {
          geometry_gcj02: {
            coordinate_system: "gcj02",
            type: "MultiPolygon",
            coordinates: [
              [
                [
                  [117.2, 39.1],
                  [117.26, 39.1],
                  [117.26, 39.16],
                  [117.2, 39.16],
                  [117.2, 39.1]
                ]
              ],
              [
                [
                  [117.22, 39.12],
                  [117.24, 39.12],
                  [117.24, 39.14],
                  [117.22, 39.14],
                  [117.22, 39.12]
                ]
              ]
            ]
          }
        },
        currentPoint: {
          longitude_gcj02: 117.23,
          latitude_gcj02: 39.13
        },
        draftPoint: {
          longitude_gcj02: 117.23,
          latitude_gcj02: 39.13
        },
        onSelectBoundaryPart,
        projectMarkerProject: {
          project_id: "project-1",
          display_name: "项目一",
          longitude_gcj02: 117.23,
          latitude_gcj02: 39.13
        },
        selectedBoundaryPartIndex: 0,
        pointCandidates: [],
        sourcePoint: {
          longitude_gcj02: 117.23,
          latitude_gcj02: 39.13
        }
      },
      loadAmapSdk: vi.fn(async () => AMap),
      projects: [
        {
          project_id: "project-1",
          display_name: "项目一",
          longitude_gcj02: 117.23,
          latitude_gcj02: 39.13
        }
      ]
    });

    const hoverTarget = createdPolygons.find(
      (polygon) => Array.isArray(polygon.options.path) && polygon.options.path[0]?.[0] === 117.22
    );

    hoverTarget.handlers.get("mouseover")?.();

    expect(onSelectBoundaryPart).toHaveBeenCalledWith(1);

    controller.destroy();
  });

  it("does not re-focus the map on every editor-state sync unless the focus key changes", async () => {
    const createdMaps = [];

    class PixelMock {
      constructor(x, y) {
        this.x = x;
        this.y = y;
      }
    }

    class MarkerMock {
      constructor(options) {
        this.options = options;
        this.handlers = new Map();
      }

      off(event) {
        this.handlers.delete(event);
      }

      on(event, handler) {
        this.handlers.set(event, handler);
      }

      setAnchor = vi.fn();
      setContent = vi.fn();
      setMap = vi.fn();
      setOffset = vi.fn();
      setTitle = vi.fn();
    }

    class MapMock {
      constructor() {
        createdMaps.push(this);
      }

      add = vi.fn();
      destroy = vi.fn();
      panTo = vi.fn();
      setCenter = vi.fn();
      setFitView = vi.fn();
    }

    const AMap = {
      Map: MapMock,
      Marker: MarkerMock,
      Pixel: PixelMock
    };

    const controller = await initializeProjectMap({
      container: document.createElement("div"),
      editorState: {
        enabled: true,
        focusKey: 1,
        currentPoint: {
          longitude_gcj02: 117.2064,
          latitude_gcj02: 39.1011
        },
        draftPoint: {
          longitude_gcj02: 117.2164,
          latitude_gcj02: 39.1111
        },
        projectMarkerProject: {
          project_id: "project-1",
          display_name: "项目一",
          longitude_gcj02: 117.2,
          latitude_gcj02: 39.1
        },
        pointCandidates: [],
        sourcePoint: {
          longitude_gcj02: 117.1964,
          latitude_gcj02: 39.0911
        }
      },
      loadAmapSdk: vi.fn(async () => AMap),
      projects: [
        {
          project_id: "project-1",
          display_name: "项目一",
          longitude_gcj02: 117.2,
          latitude_gcj02: 39.1
        }
      ]
    });

    const map = createdMaps[0];
    expect(map?.setFitView).toHaveBeenCalledTimes(2);

    controller.setEditorState({
      enabled: true,
      focusKey: 1,
      currentPoint: {
        longitude_gcj02: 117.2064,
        latitude_gcj02: 39.1011
      },
      draftPoint: {
        longitude_gcj02: 117.2264,
        latitude_gcj02: 39.1211
      },
      projectMarkerProject: {
        project_id: "project-1",
        display_name: "项目一",
        longitude_gcj02: 117.2,
        latitude_gcj02: 39.1
      },
      pointCandidates: [],
      sourcePoint: {
        longitude_gcj02: 117.1964,
        latitude_gcj02: 39.0911
      }
    });

    expect(map?.setFitView).toHaveBeenCalledTimes(2);

    controller.setEditorState({
      enabled: true,
      focusKey: 2,
      currentPoint: {
        longitude_gcj02: 117.2064,
        latitude_gcj02: 39.1011
      },
      draftPoint: {
        longitude_gcj02: 117.2264,
        latitude_gcj02: 39.1211
      },
      projectMarkerProject: {
        project_id: "project-1",
        display_name: "项目一",
        longitude_gcj02: 117.2,
        latitude_gcj02: 39.1
      },
      pointCandidates: [],
      sourcePoint: {
        longitude_gcj02: 117.1964,
        latitude_gcj02: 39.0911
      }
    });

    expect(map?.setFitView).toHaveBeenCalledTimes(3);

    controller.destroy();
  });

  it("renders grouped boundary candidates and keeps the selected group visible during manual draft review", async () => {
    const createdPolygons = [];

    class PixelMock {
      constructor(x, y) {
        this.x = x;
        this.y = y;
      }
    }

    class MarkerMock {
      constructor() {}

      on = vi.fn();
      off = vi.fn();
      setAnchor = vi.fn();
      setContent = vi.fn();
      setMap = vi.fn();
      setOffset = vi.fn();
      setTitle = vi.fn();
    }

    class PolygonMock {
      constructor(options) {
        this.options = options;
        this.handlers = new Map();
        createdPolygons.push(this);
      }

      off(event) {
        this.handlers.delete(event);
      }

      on(event, handler) {
        this.handlers.set(event, handler);
      }

      getPath = vi.fn(() => this.options.path);
      setMap = vi.fn();
    }

    class MapMock {
      add = vi.fn();
      destroy = vi.fn();
      panTo = vi.fn();
      setCenter = vi.fn();
      setFitView = vi.fn();
    }

    const candidateGeometry = {
      coordinate_system: "gcj02",
      type: "Polygon",
      coordinates: [
        [
          [117.22, 39.12],
          [117.23, 39.12],
          [117.23, 39.13],
          [117.22, 39.13],
          [117.22, 39.12]
        ]
      ]
    };
    const AMap = {
      Map: MapMock,
      Marker: MarkerMock,
      Pixel: PixelMock,
      Polygon: PolygonMock
    };

    const controller = await initializeProjectMap({
      container: document.createElement("div"),
      editorState: {
        enabled: true,
        boundary: {
          geometry_gcj02: candidateGeometry
        },
        boundaryCandidates: [
          {
            group_id: "amap:group:1",
            geometry_gcj02: candidateGeometry
          },
          {
            group_id: "amap:group:2",
            geometry_gcj02: {
              coordinate_system: "gcj02",
              type: "Polygon",
              coordinates: [
                [
                  [117.24, 39.14],
                  [117.25, 39.14],
                  [117.25, 39.15],
                  [117.24, 39.15],
                  [117.24, 39.14]
                ]
              ]
            }
          }
        ],
        boundaryDraft: candidateGeometry,
        currentPoint: {
          longitude_gcj02: 117.2064,
          latitude_gcj02: 39.1011
        },
        draftPoint: {
          longitude_gcj02: 117.2064,
          latitude_gcj02: 39.1011
        },
        projectMarkerProject: {
          project_id: "project-1",
          display_name: "项目一",
          longitude_gcj02: 117.2,
          latitude_gcj02: 39.1
        },
        selectedBoundaryCandidateId: "amap:group:2",
        selectedBoundaryPartIndex: 0,
        pointCandidates: [],
        sourcePoint: {
          longitude_gcj02: 117.2064,
          latitude_gcj02: 39.1011
        }
      },
      loadAmapSdk: vi.fn(async () => AMap),
      projects: [
        {
          project_id: "project-1",
          display_name: "项目一",
          longitude_gcj02: 117.2,
          latitude_gcj02: 39.1
        }
      ]
    });

    expect(
      createdPolygons.some(
        (polygon) =>
          polygon.options.zIndex === 18 &&
          polygon.options.strokeColor === "#0f766e"
      )
    ).toBe(true);

    controller.destroy();
  });

  it("appends a new boundary part when MouseTool finishes drawing in desktop edit mode", async () => {
    const createdMouseTools = [];
    const onBoundaryDraftChange = vi.fn();
    const onBoundaryToolModeChange = vi.fn();
    const removedOverlays = [];

    class PixelMock {
      constructor(x, y) {
        this.x = x;
        this.y = y;
      }
    }

    class MarkerMock {
      constructor() {}

      on = vi.fn();
      off = vi.fn();
      setAnchor = vi.fn();
      setContent = vi.fn();
      setMap = vi.fn();
      setOffset = vi.fn();
      setTitle = vi.fn();
    }

    class MouseToolMock {
      constructor() {
        this.handlers = new Map();
        createdMouseTools.push(this);
      }

      on(event, handler) {
        this.handlers.set(event, handler);
      }

      off(event) {
        this.handlers.delete(event);
      }

      close = vi.fn();
      polygon = vi.fn();
    }

    class PolygonMock {
      constructor(options) {
        this.options = options;
        this.handlers = new Map();
      }

      off(event) {
        this.handlers.delete(event);
      }

      on(event, handler) {
        this.handlers.set(event, handler);
      }

      getPath = vi.fn(() => this.options.path);
      setMap = vi.fn();
    }

    class MapMock {
      add = vi.fn();
      destroy = vi.fn();
      panTo = vi.fn();
      remove = vi.fn((overlay) => {
        removedOverlays.push(overlay);
      });
      setCenter = vi.fn();
      setFitView = vi.fn();
    }

    const AMap = {
      Map: MapMock,
      Marker: MarkerMock,
      MouseTool: MouseToolMock,
      Pixel: PixelMock,
      Polygon: PolygonMock
    };

    const controller = await initializeProjectMap({
      container: document.createElement("div"),
      editorState: {
        enabled: true,
        boundary: {
          geometry_gcj02: {
            coordinate_system: "gcj02",
            type: "Polygon",
            coordinates: [
              [
                [117.2, 39.1],
                [117.21, 39.1],
                [117.21, 39.11],
                [117.2, 39.11],
                [117.2, 39.1]
              ]
            ]
          }
        },
        boundaryDraft: {
          coordinate_system: "gcj02",
          type: "Polygon",
          coordinates: [
            [
              [117.2, 39.1],
              [117.21, 39.1],
              [117.21, 39.11],
              [117.2, 39.11],
              [117.2, 39.1]
            ]
          ]
        },
        boundaryToolMode: "draw",
        currentPoint: {
          longitude_gcj02: 117.2064,
          latitude_gcj02: 39.1011
        },
        draftPoint: {
          longitude_gcj02: 117.2064,
          latitude_gcj02: 39.1011
        },
        onBoundaryDraftChange,
        onBoundaryToolModeChange,
        projectMarkerProject: {
          project_id: "project-1",
          display_name: "项目一",
          longitude_gcj02: 117.2,
          latitude_gcj02: 39.1
        },
        selectedBoundaryPartIndex: 0,
        pointCandidates: [],
        sourcePoint: {
          longitude_gcj02: 117.2064,
          latitude_gcj02: 39.1011
        }
      },
      loadAmapSdk: vi.fn(async () => AMap),
      projects: [
        {
          project_id: "project-1",
          display_name: "项目一",
          longitude_gcj02: 117.2,
          latitude_gcj02: 39.1
        }
      ]
    });

    expect(createdMouseTools).toHaveLength(1);
    createdMouseTools[0].handlers.get("draw")?.({
      obj: {
        getPath: () => [
          [117.22, 39.12],
          [117.23, 39.12],
          [117.23, 39.13],
          [117.22, 39.13],
          [117.22, 39.12]
        ],
        setMap: vi.fn()
      }
    });

    expect(onBoundaryDraftChange).toHaveBeenCalledWith(
      expect.objectContaining({
        type: "MultiPolygon"
      }),
      expect.objectContaining({
        selectedBoundaryPartIndex: 1
      })
    );
    expect(onBoundaryToolModeChange).toHaveBeenCalledWith(null);
    expect(removedOverlays).toHaveLength(1);

    controller.destroy();
  });

  it("commits the transient draw overlay into the draft when draw mode stops", async () => {
    const createdMaps = [];
    const createdMouseTools = [];
    const onBoundaryDraftChange = vi.fn();
    const removedOverlays = [];

    class PixelMock {
      constructor(x, y) {
        this.x = x;
        this.y = y;
      }
    }

    class MarkerMock {
      constructor() {}

      on = vi.fn();
      off = vi.fn();
      setAnchor = vi.fn();
      setContent = vi.fn();
      setMap = vi.fn();
      setOffset = vi.fn();
      setTitle = vi.fn();
    }

    class MouseToolMock {
      constructor() {
        this.handlers = new Map();
        this.close = vi.fn();
        createdMouseTools.push(this);
      }

      on(event, handler) {
        this.handlers.set(event, handler);
      }

      off(event) {
        this.handlers.delete(event);
      }

      polygon = vi.fn();
    }

    class PolygonMock {
      constructor(options) {
        this.options = options;
        this.handlers = new Map();
      }

      off(event) {
        this.handlers.delete(event);
      }

      on(event, handler) {
        this.handlers.set(event, handler);
      }

      getPath = vi.fn(() => this.options.path);
      setMap = vi.fn();
    }

    class MapMock {
      constructor() {
        this.overlays = [];
        createdMaps.push(this);
      }

      add = vi.fn();
      destroy = vi.fn();
      getAllOverlays = vi.fn(() => this.overlays);
      panTo = vi.fn();
      remove = vi.fn((overlay) => {
        removedOverlays.push(overlay);
        this.overlays = this.overlays.filter((item) => item !== overlay);
      });
      setCenter = vi.fn();
      setFitView = vi.fn();
    }

    const AMap = {
      Map: MapMock,
      Marker: MarkerMock,
      MouseTool: MouseToolMock,
      Pixel: PixelMock,
      Polygon: PolygonMock
    };

    const transientPolygon = {
      getPath: vi.fn(() => [
        [117.22, 39.12],
        [117.23, 39.12],
        [117.23, 39.13],
        [117.22, 39.13],
        [117.22, 39.12]
      ]),
      setMap: vi.fn()
    };

    const controller = await initializeProjectMap({
      container: document.createElement("div"),
      editorState: {
        enabled: true,
        boundary: {
          geometry_gcj02: {
            coordinate_system: "gcj02",
            type: "Polygon",
            coordinates: [
              [
                [117.2, 39.1],
                [117.21, 39.1],
                [117.21, 39.11],
                [117.2, 39.11],
                [117.2, 39.1]
              ]
            ]
          }
        },
        boundaryDraft: {
          coordinate_system: "gcj02",
          type: "Polygon",
          coordinates: [
            [
              [117.2, 39.1],
              [117.21, 39.1],
              [117.21, 39.11],
              [117.2, 39.11],
              [117.2, 39.1]
            ]
          ]
        },
        boundaryToolMode: "draw",
        currentPoint: {
          longitude_gcj02: 117.2064,
          latitude_gcj02: 39.1011
        },
        draftPoint: {
          longitude_gcj02: 117.2064,
          latitude_gcj02: 39.1011
        },
        onBoundaryDraftChange,
        onBoundaryToolModeChange: vi.fn(),
        projectMarkerProject: {
          project_id: "project-1",
          display_name: "项目一",
          longitude_gcj02: 117.2,
          latitude_gcj02: 39.1
        },
        selectedBoundaryPartIndex: 0,
        pointCandidates: [],
        sourcePoint: {
          longitude_gcj02: 117.2064,
          latitude_gcj02: 39.1011
        }
      },
      loadAmapSdk: vi.fn(async () => AMap),
      projects: [
        {
          project_id: "project-1",
          display_name: "项目一",
          longitude_gcj02: 117.2,
          latitude_gcj02: 39.1
        }
      ]
    });

    expect(createdMouseTools).toHaveLength(1);
    controller.setEditorState({
      enabled: true,
      boundary: {
        geometry_gcj02: {
          coordinate_system: "gcj02",
          type: "Polygon",
          coordinates: [
            [
              [117.2, 39.1],
              [117.21, 39.1],
              [117.21, 39.11],
              [117.2, 39.11],
              [117.2, 39.1]
            ]
          ]
        }
      },
      boundaryDraft: {
        coordinate_system: "gcj02",
        type: "Polygon",
        coordinates: [
          [
            [117.2, 39.1],
            [117.21, 39.1],
            [117.21, 39.11],
            [117.2, 39.11],
            [117.2, 39.1]
          ]
        ]
      },
      boundaryToolMode: "draw",
      currentPoint: {
        longitude_gcj02: 117.2064,
        latitude_gcj02: 39.1011
      },
      draftPoint: {
        longitude_gcj02: 117.2064,
        latitude_gcj02: 39.1011
      },
      onBoundaryDraftChange,
      onBoundaryToolModeChange: vi.fn(),
      projectMarkerProject: {
        project_id: "project-1",
        display_name: "项目一",
        longitude_gcj02: 117.2,
        latitude_gcj02: 39.1
      },
      selectedBoundaryPartIndex: 0,
      pointCandidates: [],
      sourcePoint: {
        longitude_gcj02: 117.2064,
        latitude_gcj02: 39.1011
      }
    });

    const mapInstance = createdMaps[0];
    mapInstance.overlays = [transientPolygon];

    controller.setEditorState({
      enabled: true,
      boundary: {
        geometry_gcj02: {
          coordinate_system: "gcj02",
          type: "Polygon",
          coordinates: [
            [
              [117.2, 39.1],
              [117.21, 39.1],
              [117.21, 39.11],
              [117.2, 39.11],
              [117.2, 39.1]
            ]
          ]
        }
      },
      boundaryDraft: {
        coordinate_system: "gcj02",
        type: "Polygon",
        coordinates: [
          [
            [117.2, 39.1],
            [117.21, 39.1],
            [117.21, 39.11],
            [117.2, 39.11],
            [117.2, 39.1]
          ]
        ]
      },
      boundaryToolMode: null,
      currentPoint: {
        longitude_gcj02: 117.2064,
        latitude_gcj02: 39.1011
      },
      draftPoint: {
        longitude_gcj02: 117.2064,
        latitude_gcj02: 39.1011
      },
      onBoundaryDraftChange,
      onBoundaryToolModeChange: vi.fn(),
      projectMarkerProject: {
        project_id: "project-1",
        display_name: "项目一",
        longitude_gcj02: 117.2,
        latitude_gcj02: 39.1
      },
      selectedBoundaryPartIndex: 0,
      pointCandidates: [],
      sourcePoint: {
        longitude_gcj02: 117.2064,
        latitude_gcj02: 39.1011
      }
    });

    expect(onBoundaryDraftChange).toHaveBeenCalledWith(
      expect.objectContaining({
        type: "MultiPolygon"
      }),
      expect.objectContaining({
        selectedBoundaryPartIndex: 1
      })
    );
    expect(removedOverlays).toEqual([transientPolygon]);
    expect(transientPolygon.setMap).toHaveBeenCalledWith(null);
    expect(createdMouseTools[0].close).toHaveBeenCalledWith();

    controller.destroy();
  });

  it("publishes updated draft geometry after PolyEditor adjusts the selected boundary part", async () => {
    const createdPolygons = [];
    const createdPolyEditors = [];
    const onBoundaryDraftChange = vi.fn();

    class PixelMock {
      constructor(x, y) {
        this.x = x;
        this.y = y;
      }
    }

    class MarkerMock {
      constructor() {}

      on = vi.fn();
      off = vi.fn();
      setAnchor = vi.fn();
      setContent = vi.fn();
      setMap = vi.fn();
      setOffset = vi.fn();
      setTitle = vi.fn();
    }

    class PolygonMock {
      constructor(options) {
        this.options = options;
        this.handlers = new Map();
        this.path = options.path;
        createdPolygons.push(this);
      }

      getPath = vi.fn(() => this.path);

      off(event) {
        this.handlers.delete(event);
      }

      on(event, handler) {
        this.handlers.set(event, handler);
      }

      setMap = vi.fn();
      setPath = vi.fn((nextPath) => {
        this.path = nextPath;
      });
    }

    class PolyEditorMock {
      constructor(_map, polygon) {
        this.handlers = new Map();
        this.polygon = polygon;
        createdPolyEditors.push(this);
      }

      on(event, handler) {
        this.handlers.set(event, handler);
      }

      off(event) {
        this.handlers.delete(event);
      }

      close = vi.fn();
      open = vi.fn();
      setTarget = vi.fn();
    }

    class MapMock {
      add = vi.fn();
      destroy = vi.fn();
      panTo = vi.fn();
      setCenter = vi.fn();
      setFitView = vi.fn();
    }

    const AMap = {
      Map: MapMock,
      Marker: MarkerMock,
      Pixel: PixelMock,
      PolyEditor: PolyEditorMock,
      Polygon: PolygonMock
    };

    const controller = await initializeProjectMap({
      container: document.createElement("div"),
      editorState: {
        enabled: true,
        boundary: {
          geometry_gcj02: {
            coordinate_system: "gcj02",
            type: "Polygon",
            coordinates: [
              [
                [117.2, 39.1],
                [117.21, 39.1],
                [117.21, 39.11],
                [117.2, 39.11],
                [117.2, 39.1]
              ]
            ]
          }
        },
        boundaryDraft: {
          coordinate_system: "gcj02",
          type: "Polygon",
          coordinates: [
            [
              [117.2, 39.1],
              [117.21, 39.1],
              [117.21, 39.11],
              [117.2, 39.11],
              [117.2, 39.1]
            ]
          ]
        },
        boundaryToolMode: "edit_vertices",
        currentPoint: {
          longitude_gcj02: 117.2064,
          latitude_gcj02: 39.1011
        },
        draftPoint: {
          longitude_gcj02: 117.2064,
          latitude_gcj02: 39.1011
        },
        onBoundaryDraftChange,
        projectMarkerProject: {
          project_id: "project-1",
          display_name: "项目一",
          longitude_gcj02: 117.2,
          latitude_gcj02: 39.1
        },
        selectedBoundaryPartIndex: 0,
        pointCandidates: [],
        sourcePoint: {
          longitude_gcj02: 117.2064,
          latitude_gcj02: 39.1011
        }
      },
      loadAmapSdk: vi.fn(async () => AMap),
      projects: [
        {
          project_id: "project-1",
          display_name: "项目一",
          longitude_gcj02: 117.2,
          latitude_gcj02: 39.1
        }
      ]
    });

    const selectedBoundaryPolygon = createdPolygons.find(
      (polygon) => polygon.options.zIndex === 19
    );
    selectedBoundaryPolygon.path = [
      [117.2, 39.1],
      [117.212, 39.1],
      [117.212, 39.112],
      [117.2, 39.112],
      [117.2, 39.1]
    ];

    expect(createdPolyEditors).toHaveLength(1);
    createdPolyEditors[0].handlers.get("adjust")?.();

    expect(onBoundaryDraftChange).toHaveBeenCalledWith(
      expect.objectContaining({
        type: "Polygon"
      }),
      expect.objectContaining({
        selectedBoundaryPartIndex: 0
      })
    );

    controller.destroy();
  });

  it("translates the selected boundary part without persisting until the drag ends", async () => {
    const createdMaps = [];
    const createdPolygons = [];
    const onBoundaryDraftChange = vi.fn();

    class PixelMock {
      constructor(x, y) {
        this.x = x;
        this.y = y;
      }
    }

    class MarkerMock {
      constructor() {}

      on = vi.fn();
      off = vi.fn();
      setAnchor = vi.fn();
      setContent = vi.fn();
      setMap = vi.fn();
      setOffset = vi.fn();
      setTitle = vi.fn();
    }

    class PolygonMock {
      constructor(options) {
        this.options = options;
        this.handlers = new Map();
        this.path = options.path;
        createdPolygons.push(this);
      }

      getPath = vi.fn(() => this.path);

      off(event) {
        this.handlers.delete(event);
      }

      on(event, handler) {
        this.handlers.set(event, handler);
      }

      setMap = vi.fn();
      setPath = vi.fn((nextPath) => {
        this.path = nextPath;
      });
    }

    class MapMock {
      constructor() {
        this.handlers = new Map();
        createdMaps.push(this);
      }

      add = vi.fn();
      destroy = vi.fn();
      off(event) {
        this.handlers.delete(event);
      }
      on(event, handler) {
        this.handlers.set(event, handler);
      }
      panTo = vi.fn();
      setCenter = vi.fn();
      setFitView = vi.fn();
    }

    const AMap = {
      Map: MapMock,
      Marker: MarkerMock,
      Pixel: PixelMock,
      Polygon: PolygonMock
    };

    const controller = await initializeProjectMap({
      container: document.createElement("div"),
      editorState: {
        enabled: true,
        boundary: {
          geometry_gcj02: {
            coordinate_system: "gcj02",
            type: "Polygon",
            coordinates: [
              [
                [117.2, 39.1],
                [117.21, 39.1],
                [117.21, 39.11],
                [117.2, 39.11],
                [117.2, 39.1]
              ]
            ]
          }
        },
        boundaryDraft: {
          coordinate_system: "gcj02",
          type: "Polygon",
          coordinates: [
            [
              [117.2, 39.1],
              [117.21, 39.1],
              [117.21, 39.11],
              [117.2, 39.11],
              [117.2, 39.1]
            ]
          ]
        },
        boundaryToolMode: "translate",
        currentPoint: {
          longitude_gcj02: 117.2064,
          latitude_gcj02: 39.1011
        },
        draftPoint: {
          longitude_gcj02: 117.2064,
          latitude_gcj02: 39.1011
        },
        onBoundaryDraftChange,
        projectMarkerProject: {
          project_id: "project-1",
          display_name: "项目一",
          longitude_gcj02: 117.2,
          latitude_gcj02: 39.1
        },
        selectedBoundaryPartIndex: 0,
        pointCandidates: [],
        sourcePoint: {
          longitude_gcj02: 117.2064,
          latitude_gcj02: 39.1011
        }
      },
      loadAmapSdk: vi.fn(async () => AMap),
      projects: [
        {
          project_id: "project-1",
          display_name: "项目一",
          longitude_gcj02: 117.2,
          latitude_gcj02: 39.1
        }
      ]
    });

    const map = createdMaps[0];
    const selectedBoundaryPolygon = createdPolygons.find(
      (polygon) => polygon.options.zIndex === 19
    );

    selectedBoundaryPolygon.handlers.get("mousedown")?.({
      lnglat: [117.2, 39.1]
    });
    map.handlers.get("mousemove")?.({
      lnglat: [117.201, 39.101]
    });
    map.handlers.get("mouseup")?.({
      lnglat: [117.202, 39.102]
    });

    expect(selectedBoundaryPolygon.setPath).toHaveBeenCalled();
    expect(onBoundaryDraftChange).toHaveBeenCalledWith(
      expect.objectContaining({
        type: "Polygon"
      }),
      expect.objectContaining({
        selectedBoundaryPartIndex: 0
      })
    );

    controller.destroy();
  });

  it("lets translate mode drag a non-selected boundary part and promotes it to the active selection", async () => {
    const createdMaps = [];
    const createdPolygons = [];
    const onBoundaryDraftChange = vi.fn();

    class PixelMock {
      constructor(x, y) {
        this.x = x;
        this.y = y;
      }
    }

    class MarkerMock {
      constructor() {}

      on = vi.fn();
      off = vi.fn();
      setAnchor = vi.fn();
      setContent = vi.fn();
      setMap = vi.fn();
      setOffset = vi.fn();
      setTitle = vi.fn();
    }

    class PolygonMock {
      constructor(options) {
        this.options = options;
        this.handlers = new Map();
        this.path = options.path;
        createdPolygons.push(this);
      }

      getPath = vi.fn(() => this.path);

      off(event) {
        this.handlers.delete(event);
      }

      on(event, handler) {
        this.handlers.set(event, handler);
      }

      setMap = vi.fn();
      setPath = vi.fn((nextPath) => {
        this.path = nextPath;
      });
    }

    class MapMock {
      constructor() {
        this.handlers = new Map();
        createdMaps.push(this);
      }

      add = vi.fn();
      destroy = vi.fn();
      off(event) {
        this.handlers.delete(event);
      }
      on(event, handler) {
        this.handlers.set(event, handler);
      }
      panTo = vi.fn();
      setCenter = vi.fn();
      setFitView = vi.fn();
    }

    const AMap = {
      Map: MapMock,
      Marker: MarkerMock,
      Pixel: PixelMock,
      Polygon: PolygonMock
    };

    const controller = await initializeProjectMap({
      container: document.createElement("div"),
      editorState: {
        enabled: true,
        boundary: {
          geometry_gcj02: {
            coordinate_system: "gcj02",
            type: "MultiPolygon",
            coordinates: [
              [
                [
                  [117.2, 39.1],
                  [117.26, 39.1],
                  [117.26, 39.16],
                  [117.2, 39.16],
                  [117.2, 39.1]
                ]
              ],
              [
                [
                  [117.22, 39.12],
                  [117.24, 39.12],
                  [117.24, 39.14],
                  [117.22, 39.14],
                  [117.22, 39.12]
                ]
              ]
            ]
          }
        },
        boundaryDraft: {
          coordinate_system: "gcj02",
          type: "MultiPolygon",
          coordinates: [
            [
              [
                [117.2, 39.1],
                [117.26, 39.1],
                [117.26, 39.16],
                [117.2, 39.16],
                [117.2, 39.1]
              ]
            ],
            [
              [
                [117.22, 39.12],
                [117.24, 39.12],
                [117.24, 39.14],
                [117.22, 39.14],
                [117.22, 39.12]
              ]
            ]
          ]
        },
        boundaryToolMode: "translate",
        currentPoint: {
          longitude_gcj02: 117.23,
          latitude_gcj02: 39.13
        },
        draftPoint: {
          longitude_gcj02: 117.23,
          latitude_gcj02: 39.13
        },
        onBoundaryDraftChange,
        projectMarkerProject: {
          project_id: "project-1",
          display_name: "项目一",
          longitude_gcj02: 117.23,
          latitude_gcj02: 39.13
        },
        selectedBoundaryPartIndex: 0,
        pointCandidates: [],
        sourcePoint: {
          longitude_gcj02: 117.23,
          latitude_gcj02: 39.13
        }
      },
      loadAmapSdk: vi.fn(async () => AMap),
      projects: [
        {
          project_id: "project-1",
          display_name: "项目一",
          longitude_gcj02: 117.23,
          latitude_gcj02: 39.13
        }
      ]
    });

    const map = createdMaps[0];
    const draggedPolygon = createdPolygons.find(
      (polygon) => Array.isArray(polygon.options.path) && polygon.options.path[0]?.[0] === 117.22
    );

    draggedPolygon.handlers.get("mousedown")?.({
      lnglat: [117.22, 39.12]
    });
    map.handlers.get("mousemove")?.({
      lnglat: [117.221, 39.121]
    });
    map.handlers.get("mouseup")?.({
      lnglat: [117.222, 39.122]
    });

    expect(draggedPolygon.setPath).toHaveBeenCalled();
    expect(onBoundaryDraftChange).toHaveBeenCalledWith(
      expect.objectContaining({
        type: "MultiPolygon"
      }),
      expect.objectContaining({
        selectedBoundaryPartIndex: 1
      })
    );

    controller.destroy();
  });

  it("applies Copilot map overlays in replace semantics and ignores older overlay versions", async () => {
    const createdMarkers = [];
    const createdMaps = [];

    class MarkerMock {
      constructor(options) {
        this.options = options;
        createdMarkers.push(this);
      }

      on = vi.fn();
      off = vi.fn();
      setContent = vi.fn();
      setMap = vi.fn();
      setOffset = vi.fn();
      setTitle = vi.fn();
    }

    class PolylineMock {
      constructor(options) {
        this.options = options;
      }

      setMap = vi.fn();
    }

    class PixelMock {
      constructor(x, y) {
        this.x = x;
        this.y = y;
      }
    }

    class MapMock {
      constructor() {
        this.handlers = new Map();
        createdMaps.push(this);
      }

      add = vi.fn();
      destroy = vi.fn();
      off = vi.fn();
      on(eventName, handler) {
        this.handlers.set(eventName, handler);
      }
      panTo = vi.fn();
      setCenter = vi.fn();
      setFitView = vi.fn();
    }

    const controller = await initializeProjectMap({
      container: document.createElement("div"),
      loadAmapSdk: vi.fn(async () => ({
        Map: MapMock,
        Marker: MarkerMock,
        Pixel: PixelMock,
        Polyline: PolylineMock
      })),
      projects: []
    });

    const map = createdMaps[0];

    await controller.setCopilotOverlays({
      overlay_version: 100,
      points: [{ lng: 117.2, lat: 39.1, label: "点 1" }],
      route: null
    });

    expect(createdMarkers).toHaveLength(1);
    expect(map.add).toHaveBeenCalledTimes(1);

    await controller.setCopilotOverlays({
      overlay_version: 99,
      points: [{ lng: 117.21, lat: 39.11, label: "旧版本" }],
      route: null
    });

    expect(createdMarkers).toHaveLength(1);
    expect(map.add).toHaveBeenCalledTimes(1);

    await controller.setCopilotOverlays({
      overlay_version: 101,
      points: [{ lng: 117.22, lat: 39.12, label: "点 2" }],
      route: null
    });

    expect(createdMarkers).toHaveLength(2);
    expect(createdMarkers[0].setMap).toHaveBeenCalledWith(null);

    await controller.setCopilotOverlays({
      overlay_version: 102,
      points: [],
      route: null
    });

    expect(createdMarkers[1].setMap).toHaveBeenCalledWith(null);

    controller.destroy();
  });
});

describe("initializeDecisionSceneMap", () => {
  it("renders distinct marker states and routes candidate clicks through the selection callback", async () => {
    const createdMarkers = [];
    const onSelectProject = vi.fn();

    class PixelMock {
      constructor(x, y) {
        this.x = x;
        this.y = y;
      }
    }

    class MarkerMock {
      constructor(options) {
        this.options = options;
        this.handlers = new Map();
        createdMarkers.push(this);
      }

      on(eventName, handler) {
        this.handlers.set(eventName, handler);
      }

      off(eventName) {
        this.handlers.delete(eventName);
      }

      setMap = vi.fn();
    }

    class BoundsMock {
      constructor(southWest, northEast) {
        this.southWest = southWest;
        this.northEast = northEast;
      }
    }

    class LngLatMock {
      constructor(lng, lat) {
        this.lng = lng;
        this.lat = lat;
      }
    }

    class MapMock {
      add = vi.fn();
      destroy = vi.fn();
      getCenter = vi.fn(() => ({
        lat: 39.15,
        lng: 117.25
      }));
      getZoom = vi.fn(() => 11);
      off = vi.fn();
      on = vi.fn();
      panTo = vi.fn();
      setBounds = vi.fn();
      setCenter = vi.fn();
      setFitView = vi.fn();
      setZoom = vi.fn();
      setZoomAndCenter = vi.fn();
    }

    const AMap = {
      Bounds: BoundsMock,
      LngLat: LngLatMock,
      Map: MapMock,
      Marker: MarkerMock,
      Pixel: PixelMock
    };

    const controller = await initializeDecisionSceneMap({
      candidateProjects: [
        {
          display_name: "项目三",
          latitude_gcj02: 39.21,
          longitude_gcj02: 117.31,
          project_id: "project-3"
        }
      ],
      container: document.createElement("div"),
      loadAmapSdk: vi.fn(async () => AMap),
      onSelectProject,
      representedProjects: [
        {
          display_name: "项目二",
          latitude_gcj02: 39.2,
          longitude_gcj02: 117.3,
          project_id: "project-2"
        }
      ]
    });

    expect(createdMarkers).toHaveLength(2);
    expect(createdMarkers[0].options.content).toContain("scene-map-marker--candidate");
    expect(createdMarkers[1].options.content).toContain("scene-map-marker--scene-member");

    createdMarkers[0].handlers.get("click")?.();
    expect(onSelectProject).toHaveBeenCalledWith(
      expect.objectContaining({
        marker_state: "candidate",
        project_id: "project-3"
      })
    );

    createdMarkers[1].handlers.get("click")?.();
    expect(onSelectProject).toHaveBeenCalledTimes(1);

    controller.fitProjectIds(["project-2"]);
    expect(createdMarkers[0].setMap).not.toHaveBeenCalled();
  });
});
