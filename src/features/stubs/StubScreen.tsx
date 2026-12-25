import { hrefFor } from '../../app/router';
import './stub-screen.css';

export interface StubProps {
  readonly title: string;
  readonly body: string;
  readonly planned: readonly string[];
}

export function StubScreen({ title, body, planned }: StubProps) {
  return (
    <section aria-labelledby="stub-title">
      <h1 id="stub-title" className="stub__title">
        {title}
      </h1>
      <p className="stub__body">{body}</p>
      <div className="card">
        <h2 className="card__title">ما سيفعله لاحقًا</h2>
        <ul className="plain-list">
          {planned.map((item) => (
            <li key={item}>{item}</li>
          ))}
        </ul>
      </div>
      <p className="stub__back">
        <a href={hrefFor('/')}>العودة إلى الرئيسية</a>
      </p>
    </section>
  );
}
