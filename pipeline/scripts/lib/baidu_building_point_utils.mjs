const HAN_VARIANT_TRANSLATION = new Map([
  ["蘭", "兰"],
  ["雲", "云"],
  ["峯", "峰"],
  ["錦", "锦"],
  ["龍", "龙"],
  ["悅", "悦"],
  ["華", "华"],
  ["璽", "玺"],
  ["國", "国"],
  ["潤", "润"],
  ["灣", "湾"],
  ["滙", "汇"],
  ["臺", "台"],
  ["園", "园"],
  ["廣", "广"],
  ["萬", "万"],
  ["東", "东"],
  ["號", "号"],
  ["門", "门"],
  ["鈺", "钰"],
  ["體", "体"],
]);

const AUXILIARY_PATTERNS = [
  /营销中心/u,
  /营销体验中心/u,
  /接待中心/u,
  /售楼处/u,
  /展示中心/u,
  /城市展厅/u,
  /展厅/u,
  /停车场/u,
  /地上停车场/u,
  /地下停车场/u,
  /北门/u,
  /南门/u,
  /东门/u,
  /西门/u,
];

function translateHanVariants(value) {
  return Array.from(String(value ?? ""))
    .map((character) => HAN_VARIANT_TRANSLATION.get(character) ?? character)
    .join("");
}

export function normalizeMatchText(value, { keepHash = false } = {}) {
  const translated = translateHanVariants(value).toLowerCase();
  const pattern = keepHash
    ? /[\s·•．・\-—_()（）\[\]【】,.，、:：/\\|｜]/gu
    : /[\s·•．・\-—_()（）\[\]【】,.，、:：/#＃\\|｜]/gu;
  return translated.replace(pattern, "");
}

export function normalizeProjectAliases(values) {
  const seen = new Set();
  const aliases = [];
  for (const rawValue of Array.isArray(values) ? values : []) {
    const normalized = normalizeMatchText(rawValue, { keepHash: false });
    if (!normalized || seen.has(normalized)) {
      continue;
    }
    seen.add(normalized);
    aliases.push(normalized);
  }
  return aliases;
}

export function extractBuildingNumber(value) {
  if (typeof value !== "string" || value.trim() === "") {
    return null;
  }
  const translated = translateHanVariants(value);
  const matched = translated.match(/(\d{1,3})\s*(?:#|＃|号楼|号|栋|幢)/u);
  if (!matched) {
    return null;
  }
  return String(Number(matched[1]));
}

function buildBuildingTokens(buildingNumber) {
  if (!buildingNumber) {
    return [];
  }
  return [
    `${buildingNumber}号楼`,
    `${buildingNumber}号`,
    `${buildingNumber}栋`,
    `${buildingNumber}幢`,
    `${buildingNumber}#`,
  ];
}

function looksLikeAuxiliaryResult(...values) {
  const joined = values
    .filter((value) => typeof value === "string" && value.trim())
    .join(" ");
  if (!joined) {
    return false;
  }
  return AUXILIARY_PATTERNS.some((pattern) => pattern.test(joined));
}

export function scoreBuildingResult(item, matcher = {}) {
  const projectAliases = normalizeProjectAliases(matcher.projectAliases ?? []);
  const buildingNumber = typeof matcher.buildingNumber === "string" && matcher.buildingNumber
    ? matcher.buildingNumber
    : extractBuildingNumber(matcher.buildingName ?? "");

  const title = String(item?.title ?? "");
  const address = String(item?.address ?? "");
  const text = String(item?.text ?? "");
  const combined = [title, address, text].filter(Boolean).join(" ");

  const normalizedTitle = normalizeMatchText(title, { keepHash: true });
  const normalizedCombined = normalizeMatchText(combined, { keepHash: true });

  const hasProjectInTitle = projectAliases.some(
    (alias) => alias && normalizedTitle.includes(alias),
  );
  const hasProjectInCombined = projectAliases.some(
    (alias) => alias && normalizedCombined.includes(alias),
  );

  if (buildingNumber) {
    const buildingTokens = buildBuildingTokens(buildingNumber);
    const hasBuildingInTitle = buildingTokens.some(
      (token) => normalizedTitle.includes(token),
    );
    const hasBuildingInCombined = buildingTokens.some(
      (token) => normalizedCombined.includes(token),
    );

    if (!(hasProjectInCombined && hasBuildingInCombined)) {
      return {
        score: -1,
        accepted: false,
        reasons: [
          hasProjectInCombined ? "building-missing" : "project-or-building-missing",
        ],
      };
    }

    let score = 0;
    if (hasProjectInTitle) {
      score += 45;
    } else {
      score += 25;
    }
    if (hasBuildingInTitle) {
      score += 45;
    } else {
      score += 30;
    }
    if (looksLikeAuxiliaryResult(title, address, text)) {
      score -= 60;
    }
    return {
      score,
      accepted: score >= 70,
      reasons: [
        hasProjectInTitle ? "project-title" : "project-combined",
        hasBuildingInTitle ? "building-title" : "building-combined",
      ],
    };
  }

  if (!hasProjectInCombined) {
    return {
      score: -1,
      accepted: false,
      reasons: ["project-missing"],
    };
  }

  let score = hasProjectInTitle ? 90 : 70;
  if (looksLikeAuxiliaryResult(title, address, text)) {
    score -= 40;
  }
  return {
    score,
    accepted: score >= 60,
    reasons: [hasProjectInTitle ? "project-title" : "project-combined"],
  };
}

export function selectBestBuildingResult(items, matcher = {}) {
  if (!Array.isArray(items) || items.length === 0) {
    return {
      index: -1,
      score: -1,
      accepted: false,
      reasons: ["empty-results"],
    };
  }

  let bestIndex = -1;
  let bestScore = -1;
  let bestReasons = ["no-match"];
  let accepted = false;

  for (let index = 0; index < items.length; index += 1) {
    const scored = scoreBuildingResult(items[index], matcher);
    if (scored.score > bestScore) {
      bestIndex = index;
      bestScore = scored.score;
      bestReasons = scored.reasons;
      accepted = scored.accepted;
    }
  }

  return {
    index: accepted ? bestIndex : -1,
    score: bestScore,
    accepted,
    reasons: bestReasons,
  };
}
