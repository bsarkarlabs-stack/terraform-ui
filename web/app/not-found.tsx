import Link from "next/link";

export default function NotFound() {
  return (
    <div className="empty" role="alert">
      <h1 style={{ justifyContent: "center" }}>Page not found</h1>
      <p>The page or item you asked for does not exist in this portal.</p>
      <p>
        <Link className="btn primary" href="/">
          Go to the dashboard
        </Link>
      </p>
    </div>
  );
}
