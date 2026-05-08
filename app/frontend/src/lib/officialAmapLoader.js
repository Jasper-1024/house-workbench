import AMapLoader from "@amap/amap-jsapi-loader";
import { readAmapSdkConfig } from "./amapSdkConfig.js";

export async function loadOfficialAmapSdk(env = import.meta.env) {
  const config = readAmapSdkConfig(env);

  window._AMapSecurityConfig = {
    securityJsCode: config.securityJsCode
  };

  return AMapLoader.load({
    key: config.key,
    plugins: [
      "AMap.Driving",
      "AMap.MarkerCluster",
      "AMap.MouseTool",
      "AMap.PolyEditor",
      "AMap.PlaceSearch"
    ],
    version: "2.0"
  });
}
