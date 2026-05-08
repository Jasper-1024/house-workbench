export const DEFAULT_PROJECT_API_BASE_URL = "http://127.0.0.1:8010";

function normalizeRelativeBaseUrl(value) {
  if (!value.startsWith("/")) {
    throw new Error("relative api base must start with /");
  }

  return value === "/" ? "" : value.replace(/\/+$/, "");
}

export function readProjectApiConfig(env = import.meta.env) {
  const rawBaseUrl = env?.VITE_API_BASE_URL?.trim();
  const baseUrl = rawBaseUrl || DEFAULT_PROJECT_API_BASE_URL;

  try {
    if (baseUrl.startsWith("/")) {
      return {
        baseUrl: normalizeRelativeBaseUrl(baseUrl)
      };
    }

    const normalized = new URL(baseUrl);
    return {
      baseUrl: normalized.toString().replace(/\/$/, "")
    };
  } catch (error) {
    throw new Error(
      `项目 API 配置无效：VITE_API_BASE_URL=${baseUrl}。请检查 app/frontend/.env.local，开发环境可使用绝对 URL，部署环境可使用 /api。`
    );
  }
}
