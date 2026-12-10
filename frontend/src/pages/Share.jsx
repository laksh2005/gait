import { useEffect, useState } from "react";
import { api, sharedVideoUrl } from "../api.js";
import ReportView from "../components/ReportView.jsx";

// Read-only report for a vet: one version, no review, no re-run, no questions, no other analyses.
export default function Share({ token }) {
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  useEffect(() => {
    Promise.all([api.shared(token), api.sharedTracks(token)])
      .then(([d, t]) => setData({ ...d, tracks: t }))
      .catch((e) => setError(e.message));
  }, [token]);

  if (error) return <div className="card verdict warn enter"><b>This link isn't available</b><p className="dim" style={{ marginBottom: 0 }}>{error}</p></div>;
  if (!data) return <p className="dim">Loading…</p>;
  return <ReportView analysis={data.analysis} tracks={data.tracks} videoSrc={sharedVideoUrl(token)} summary={data.summary} readOnly />;
}
