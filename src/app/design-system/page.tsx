import styles from './page.module.css';

const colors = [
  'accent', 'accent-pressed', 'on-accent', 'bg', 'surface', 'surface-2',
  'text', 'text-secondary', 'link', 'border', 'success', 'overlay',
];

export default function DesignSystem() {
  return (
    <main className={styles.page}>
      <h1 className={styles.h1}>Design system</h1>
      <h2 className={styles.h2}>Colors</h2>
      <ul className={styles.swatches}>
        {colors.map((c) => (
          <li key={c} className={styles.swatch}>
            <span className={styles.chip} style={{ background: `var(--color-${c})` }} />
            --color-{c}
          </li>
        ))}
      </ul>
      <h2 className={styles.h2}>Typography</h2>
      <h1 className={styles.h1}>Heading 1 — Kallisto</h1>
      <h2 className={styles.h2}>Heading 2 — Kallisto</h2>
      <p>Body — Inter. Delivering your mail with the power of flight.</p>
      <p className={styles.caption}>Caption — secondary text</p>
      <h2 className={styles.h2}>Radii</h2>
      <div className={styles.radii}>
        {['s', 'm', 'l', 'pill'].map((r) => (
          <span key={r} className={styles.radius} style={{ borderRadius: `var(--radius-${r})` }}>{r}</span>
        ))}
      </div>
    </main>
  );
}
