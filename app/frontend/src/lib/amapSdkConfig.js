export const AMAP_SDK_ENV_KEYS = [
  "VITE_AMAP_KEY",
  "VITE_AMAP_SECURITY_JS_CODE",
  "VITE_AMAP_POI_SEARCH_CITY",
  "VITE_AMAP_POI_SEARCH_CITY_LIMIT"
];

export function readAmapSdkConfig(env) {
  const key = env?.VITE_AMAP_KEY?.trim();
  const securityJsCode = env?.VITE_AMAP_SECURITY_JS_CODE?.trim();

  if (!key || !securityJsCode) {
    throw new Error(
      "缺少高德官方配置：VITE_AMAP_KEY, VITE_AMAP_SECURITY_JS_CODE。请在 app/frontend/.env.local 中补齐。"
    );
  }

  return {
    key,
    securityJsCode
  };
}

function isEnabledFlag(value) {
  if (value === true) {
    return true;
  }
  const raw = String(value ?? "").trim().toLowerCase();
  return raw === "1" || raw === "true" || raw === "yes";
}

export function readAmapPoiSearchConfig(env) {
  const city = env?.VITE_AMAP_POI_SEARCH_CITY?.trim() || "";
  const hasConfiguredCity = city.length > 0;
  const configuredLimit = env?.VITE_AMAP_POI_SEARCH_CITY_LIMIT;
  const cityLimit =
    hasConfiguredCity && configuredLimit !== undefined
      ? isEnabledFlag(configuredLimit)
      : hasConfiguredCity;

  return {
    city: hasConfiguredCity ? city : null,
    cityLimit
  };
}
