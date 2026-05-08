export function validateProjectDataset(projects) {
  if (!Array.isArray(projects)) {
    throw new Error("Demo 数据必须是项目数组。");
  }

  const discardedMessages = [];
  const validProjects = projects.flatMap((project, index) => {
    const displayName =
      project.display_name ??
      project.project_name ??
      project.marketing_name ??
      `项目 ${index + 1}`;
    const rawLongitude = project.longitude_gcj02;
    const rawLatitude = project.latitude_gcj02;

    if (
      rawLongitude === null ||
      rawLongitude === undefined ||
      rawLongitude === "" ||
      rawLatitude === null ||
      rawLatitude === undefined ||
      rawLatitude === ""
    ) {
      discardedMessages.push(
        `项目「${displayName}」缺少合法的 GCJ-02 坐标，已从点位验证页中排除。`
      );
      return [];
    }

    const longitude = Number(rawLongitude);
    const latitude = Number(rawLatitude);

    if (!Number.isFinite(longitude) || !Number.isFinite(latitude)) {
      discardedMessages.push(
        `项目「${displayName}」缺少合法的 GCJ-02 坐标，已从点位验证页中排除。`
      );
      return [];
    }

    return [{
      ...project,
      display_name: displayName,
      latitude_gcj02: latitude,
      longitude_gcj02: longitude
    }];
  });

  if (discardedMessages.length > 0) {
    console.error(discardedMessages.join("\n"));
  }

  return validProjects;
}

export function summarizeProjectDataset(projects) {
  return {
    districtCount: new Set(
      projects
        .map((project) => project.district)
        .filter((district) => district !== null && district !== undefined && district !== "")
    ).size,
    projectCount: projects.length
  };
}
