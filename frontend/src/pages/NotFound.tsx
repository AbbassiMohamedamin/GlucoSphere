import { Link } from "react-router-dom";

import { SANS, SERIF } from "@/components/template/ui";

export default function NotFound() {
  return (
    <div
      style={{
        minHeight: "100vh",
        display: "grid",
        placeItems: "center",
        padding: 24,
        textAlign: "center",
        fontFamily: "'Plus Jakarta Sans', system-ui, sans-serif",
        background: "#F5F7FA",
        color: "#0B1F33",
      }}
    >
      <div>
        <p style={{ margin: 0, fontFamily: SANS, fontSize: 56, fontWeight: 800, color: "#1657C4" }}>
          404
        </p>
        <h1 style={{ margin: "8px 0 0", fontFamily: SERIF, fontWeight: 400, fontSize: 36 }}>
          Page not found
        </h1>
        <p style={{ margin: "8px 0 0", fontSize: 15, color: "#4B5B6E" }}>
          That link does not go anywhere.
        </p>
        <Link
          to="/dashboard"
          className="btn"
          style={{
            display: "inline-flex",
            alignItems: "center",
            minHeight: 46,
            marginTop: 24,
            padding: "0 18px",
            borderRadius: 10,
            background: "#1657C4",
            color: "#FFFFFF",
            fontWeight: 600,
            fontSize: 15,
            textDecoration: "none",
          }}
        >
          Back to your dashboard
        </Link>
      </div>
    </div>
  );
}
