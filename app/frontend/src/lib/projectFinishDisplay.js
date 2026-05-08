function parseFinishYearMonth(finishDate) {
  if (typeof finishDate !== "string") {
    return null;
  }

  const trimmed = finishDate.trim();
  const matched = trimmed.match(/^(\d{4})-(\d{1,2})(?:-(\d{1,2}))?$/);

  if (!matched) {
    return null;
  }

  const [, year, month] = matched;
  return `${year}.${month.padStart(2, "0")}`;
}

export function formatProjectFinishDisplay(project, suffix = "") {
  const formattedYearMonth = parseFinishYearMonth(project?.finish_date);

  if (formattedYearMonth) {
    return suffix ? `${formattedYearMonth} ${suffix}` : formattedYearMonth;
  }

  const finishYear = project?.finish_year;
  if (finishYear === null || finishYear === undefined || finishYear === "") {
    return "";
  }

  return suffix ? `${finishYear} ${suffix}` : String(finishYear);
}

