function normalizeText(value) {
  return String(value ?? "").trim().replace(/\s+/g, " ");
}

export function parseBaiduMapAmendHref(href) {
  if (typeof href !== "string" || href.trim() === "") {
    return {
      uid: null,
      baiduLng: null,
      baiduLat: null,
    };
  }

  try {
    const parsed = new URL(href, "https://map.baidu.com");
    const uid = parsed.searchParams.get("uid");
    const lngText = parsed.searchParams.get("lng");
    const latText = parsed.searchParams.get("lat");
    const baiduLng = lngText == null || lngText === "" || Number.isNaN(Number(lngText))
      ? null
      : Number(lngText);
    const baiduLat = latText == null || latText === "" || Number.isNaN(Number(latText))
      ? null
      : Number(latText);
    return {
      uid: uid || null,
      baiduLng,
      baiduLat,
    };
  } catch {
    return {
      uid: null,
      baiduLng: null,
      baiduLat: null,
    };
  }
}

export function parseBaiduMapViewport(url) {
  if (typeof url !== "string" || url.trim() === "") {
    return {
      centerBaiduLng: null,
      centerBaiduLat: null,
      zoom: null,
    };
  }

  const match = url.match(/@(-?\d+(?:\.\d+)?),(-?\d+(?:\.\d+)?),(\d+(?:\.\d+)?)z/);
  if (!match) {
    return {
      centerBaiduLng: null,
      centerBaiduLat: null,
      zoom: null,
    };
  }

  return {
    centerBaiduLng: Number(match[1]),
    centerBaiduLat: Number(match[2]),
    zoom: Number(match[3]),
  };
}

function scoreResultTitle(title, query) {
  const normalizedTitle = normalizeText(title);
  const normalizedQuery = normalizeText(query);
  if (!normalizedTitle) {
    return -1;
  }
  if (normalizedTitle === normalizedQuery) {
    return 100;
  }
  if (normalizedTitle.startsWith(normalizedQuery)) {
    return 80;
  }
  if (normalizedTitle.includes(normalizedQuery)) {
    return 60;
  }
  return 0;
}

export function selectBestResultIndex(items, query) {
  if (!Array.isArray(items) || items.length === 0) {
    return -1;
  }

  let bestIndex = 0;
  let bestScore = -1;

  for (let index = 0; index < items.length; index += 1) {
    const item = items[index] ?? {};
    const score = scoreResultTitle(item.title, query);
    if (score > bestScore) {
      bestScore = score;
      bestIndex = index;
    }
  }

  return bestIndex;
}

export function enrichResultItems(items) {
  return (Array.isArray(items) ? items : []).map((item, index) => {
    const amend = parseBaiduMapAmendHref(item?.amendHref);
    return {
      index,
      ...item,
      uid: amend.uid,
      baiduLng: amend.baiduLng,
      baiduLat: amend.baiduLat,
    };
  });
}
