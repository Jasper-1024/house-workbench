import test from "node:test";
import assert from "node:assert/strict";

import {
  enrichResultItems,
  parseBaiduMapAmendHref,
  parseBaiduMapViewport,
  selectBestResultIndex,
} from "../scripts/lib/baidu_project_page_capture_utils.mjs";

test("parseBaiduMapAmendHref parses uid and baidu coords", () => {
  const parsed = parseBaiduMapAmendHref(
    "http://tousu.baidu.com/map/add?place=%E4%B8%AD%E6%B5%B7%E5%A4%A9%E7%A9%BA%E4%B9%8B%E9%95%9C&lat=4701970&lng=13051900&uid=0c5de6174ee6428d2b3a9f03#1",
  );

  assert.deepEqual(parsed, {
    uid: "0c5de6174ee6428d2b3a9f03",
    baiduLng: 13051900,
    baiduLat: 4701970,
  });
});

test("parseBaiduMapViewport parses map viewport from page url", () => {
  const parsed = parseBaiduMapViewport(
    "https://map.baidu.com/search/%E4%B8%AD%E6%B5%B7/@13051802.7357801,4701951.798223,18z?querytype=s",
  );

  assert.deepEqual(parsed, {
    centerBaiduLng: 13051802.7357801,
    centerBaiduLat: 4701951.798223,
    zoom: 18,
  });
});

test("selectBestResultIndex prefers exact title match", () => {
  const index = selectBestResultIndex(
    [
      { title: "中海天空之镜二期" },
      { title: "中海天空之镜" },
      { title: "天津中海天空之镜营销中心" },
    ],
    "中海天空之镜",
  );

  assert.equal(index, 1);
});

test("enrichResultItems carries parsed uid and coords", () => {
  const enriched = enrichResultItems([
    {
      title: "中海天空之镜",
      amendHref: "http://tousu.baidu.com/map/add?lat=4701970&lng=13051900&uid=abc123#1",
    },
  ]);

  assert.deepEqual(enriched, [
    {
      index: 0,
      title: "中海天空之镜",
      amendHref: "http://tousu.baidu.com/map/add?lat=4701970&lng=13051900&uid=abc123#1",
      uid: "abc123",
      baiduLng: 13051900,
      baiduLat: 4701970,
    },
  ]);
});
