import { useEffect, useState } from "react";
import ThemeToggle from "./components/ThemeToggle.jsx";
import Home from "./pages/Home.jsx";
import Report from "./pages/Report.jsx";
import Share from "./pages/Share.jsx";

// Three routes, so a tiny router instead of a dependency: /, /a/:id, /share/:token
export function navigate(path) {
  history.pushState(null, "", path);
  dispatchEvent(new PopStateEvent("popstate"));
}

export default function App() {
  const [path, setPath] = useState(location.pathname);
  useEffect(() => {
    const onPop = () => { setPath(location.pathname); scrollTo(0, 0); };
    addEventListener("popstate", onPop);
    return () => removeEventListener("popstate", onPop);
  }, []);

  const [, page, arg] = path.split("/");
  const shared = page === "share";
  return (
    <div className="col">
      <header className="top">
        {shared
          ? <span className="brand"><h1>omelo</h1><span>gait report · shared</span></span>
          : <a className="brand" href="/" onClick={(e) => { e.preventDefault(); navigate("/"); }}><h1>omelo</h1><span>gait</span></a>}
        <ThemeToggle />
      </header>
      {page === "a" && arg ? <Report id={arg} key={arg} />
        : shared && arg ? <Share token={arg} />
        : <Home />}
    </div>
  );
}
