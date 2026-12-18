import { SearchX } from "lucide-react";
import { Link } from "react-router-dom";

export function NotFoundPage() {
  return (
    <div className="container">
      <section className="center-page">
        <div className="center-icon">
          <SearchX aria-hidden="true" />
        </div>
        <h1>Page not found</h1>
        <p>The page you are looking for does not exist.</p>
        <div className="actions">
          <Link to="/" className="btn btn-primary">
            Go to the home page
          </Link>
        </div>
      </section>
    </div>
  );
}
