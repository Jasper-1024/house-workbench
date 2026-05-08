function normalizeAliasToken(value) {
  if (value === null || value === undefined) {
    return "";
  }

  return String(value).trim();
}

export function parseProjectAliases(value) {
  if (Array.isArray(value)) {
    return Array.from(
      new Set(
        value
          .map((item) => normalizeAliasToken(item))
          .filter(Boolean)
      )
    );
  }

  const source = normalizeAliasToken(value);
  if (!source) {
    return [];
  }

  return Array.from(
    new Set(
      source
        .split(/[,\n，]+/)
        .map((item) => normalizeAliasToken(item))
        .filter(Boolean)
    )
  );
}

export function serializeProjectAliases(aliases) {
  return parseProjectAliases(aliases).join(",");
}

export function promoteAliasToDisplayName({ displayName, fangAlias }, alias) {
  const normalizedAlias = normalizeAliasToken(alias);
  const normalizedDisplayName = normalizeAliasToken(displayName);

  if (!normalizedAlias || normalizedAlias === normalizedDisplayName) {
    return {
      displayName: normalizedDisplayName,
      fangAlias: serializeProjectAliases(fangAlias)
    };
  }

  const nextAliases = parseProjectAliases(fangAlias).filter((item) => {
    return item !== normalizedAlias && item !== normalizedDisplayName;
  });

  if (normalizedDisplayName) {
    nextAliases.push(normalizedDisplayName);
  }

  return {
    displayName: normalizedAlias,
    fangAlias: serializeProjectAliases(nextAliases)
  };
}
