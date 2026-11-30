export function HomePage() {
  return (
    <section className="holding" aria-labelledby="holding-title">
      <span className="wip-pill">
        <span className="wip-dot" aria-hidden="true" />
        Work in progress
      </span>
      <h1 id="holding-title" className="holding-title">
        Something new for <span className="holding-accent">AI evaluation</span> is on the way
      </h1>
      <p className="holding-sub">
        SafeRank AI is an early-stage research project by CAIR-Nepal on the evaluation of large language models.
        We’ll share more once our work is ready.
      </p>
      <a
        className="button button-primary"
        href="https://www.cair-nepal.org/research/projects/saferank-reliable-and-robust-evaluation-of-large-language-models/"
        target="_blank"
        rel="noopener noreferrer"
      >
        Learn more about the project ↗
      </a>
    </section>
  )
}
