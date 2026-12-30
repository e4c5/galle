export function ErrorAlert({ children }) {
  if (!children) return null;
  return (
    <div className="alert alert-danger" role="alert">
      {children}
    </div>
  );
}

export function Notice({ children }) {
  if (!children) return null;
  return (
    <div className="alert alert-success" role="status">
      {children}
    </div>
  );
}

export function LoginHint() {
  return <p className="text-body-secondary">Log in to make changes</p>;
}

export function Loading() {
  return (
    <p className="text-body-secondary" role="status">
      Loading…
    </p>
  );
}
