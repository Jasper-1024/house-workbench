export function StatusBanner({ detail, title, tone = "warning" }) {
  return (
    <article className={`status-banner status-banner--${tone}`} role="alert">
      <strong>{title}</strong>
      <p>{detail}</p>
    </article>
  );
}
