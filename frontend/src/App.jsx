import { useEffect, useState } from "react";
import { api } from "./api.js";
import { APP_NAME, TAGLINE } from "./config.js";
import Brief from "./pages/Brief.jsx";
import Orders from "./pages/Orders.jsx";
import OrderDetail from "./pages/OrderDetail.jsx";
import Reports from "./pages/Reports.jsx";
import Copilot from "./pages/Copilot.jsx";
import Import from "./pages/Import.jsx";
import AiLog from "./pages/AiLog.jsx";

// Tiny hash router: #/orders/EO-2701 -> ["orders", "EO-2701"]
function useRoute() {
  const read = () => window.location.hash.replace(/^#\/?/, "").split("/").filter(Boolean).map(decodeURIComponent);
  const [route, setRoute] = useState(read());
  useEffect(() => {
    const onChange = () => setRoute(read());
    window.addEventListener("hashchange", onChange);
    return () => window.removeEventListener("hashchange", onChange);
  }, []);
  return route;
}

const NAV = [["", "Today"], ["orders", "Orders"], ["reports", "Reports"], ["copilot", "Ask AI"], ["ai-log", "AI log"], ["import", "Import"]];

export default function App() {
  const [page, id] = useRoute();
  const [meta, setMeta] = useState(null);
  useEffect(() => { api.meta().then(setMeta).catch(() => {}); }, []);

  let content;
  if (page === "orders" && id) content = <OrderDetail id={id} />;
  else if (page === "orders") content = <Orders />;
  else if (page === "reports") content = <Reports />;
  else if (page === "copilot") content = <Copilot />;
  else if (page === "import") content = <Import />;
  else if (page === "ai-log") content = <AiLog />;
  else content = <Brief />;

  return (
    <div className="shell">
      <header>
        <div>
          <a href="#/" className="brand">{APP_NAME}</a>
          <span className="tagline">{TAGLINE}</span>
        </div>
        <nav>
          {NAV.map(([path, label]) => (
            <a key={path} href={`#/${path}`} className={(page || "") === path ? "active" : ""}>{label}</a>
          ))}
        </nav>
      </header>
      {meta?.data === "synthetic" && (
        <div className="banner">Demo data: synthetic orders, dated as of {meta.today}. Not real company data.</div>
      )}
      <main>{content}</main>
    </div>
  );
}
