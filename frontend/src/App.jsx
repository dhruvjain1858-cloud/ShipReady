import { useEffect, useState } from "react";
import { api } from "./api.js";
import { APP_NAME } from "./config.js";
import { ORIGIN } from "./domain.js";
import Icon from "./icons.jsx";
import { BrandMark } from "./illustrations.jsx";
import { day } from "./components.jsx";
import Brief from "./pages/Brief.jsx";
import Orders from "./pages/Orders.jsx";
import OrderDetail from "./pages/OrderDetail.jsx";
import Reports from "./pages/Reports.jsx";
import Copilot from "./pages/Copilot.jsx";
import Import from "./pages/Import.jsx";

// Tiny hash router: #/orders/EO-2701 -> ["orders", "EO-2701"]
function useRoute() {
  const read = () => window.location.hash.replace(/^#\/?/, "").split("/").filter(Boolean).map(decodeURIComponent);
  const [route, setRoute] = useState(read());
  useEffect(() => {
    const onChange = () => { setRoute(read()); window.scrollTo(0, 0); };
    window.addEventListener("hashchange", onChange);
    return () => window.removeEventListener("hashchange", onChange);
  }, []);
  return route;
}

const NAV = [
  ["", "Command centre", "vessel"],
  ["orders", "Export orders", "orders"],
  ["reports", "Performance", "reports"],
  ["copilot", "Ops assistant", "assistant"],
  ["import", "Import order book", "import"],
];

export default function App() {
  const [page, id] = useRoute();
  const [meta, setMeta] = useState(null);
  useEffect(() => { api.meta().then(setMeta).catch(() => {}); }, []);

  let content;
  if (page === "orders" && id) content = <OrderDetail id={id} today={meta?.today} />;
  else if (page === "orders") content = <Orders today={meta?.today} />;
  else if (page === "reports") content = <Reports />;
  else if (page === "copilot") content = <Copilot meta={meta} />;
  else if (page === "import") content = <Import />;
  else content = <Brief today={meta?.today} />;

  return (
    <div className="shell">
      <nav className="rail" aria-label="Main">
        <a href="#/" className="brand"><BrandMark /><b>{APP_NAME}</b></a>
        {NAV.map(([path, label, icon]) => (
          <a key={path} href={`#/${path}`} className={`nav ${(page || "") === path ? "active" : ""}`}
             aria-current={(page || "") === path ? "page" : undefined}>
            <Icon name={icon} />{label}
          </a>
        ))}
        <div className="rail-foot">
          Port of loading<br /><span className="mono">{ORIGIN.code}</span> {ORIGIN.name}, {ORIGIN.country}
        </div>
      </nav>
      <div className="main">
        <div className="topbar">
          <span className="where"><Icon name="warehouse" size={18} /> Export operations, handicraft and furniture works</span>
          {meta?.data === "synthetic" && (
            <span className="demo-flag">Demo company with synthetic orders, as of {day(meta.today)}</span>
          )}
        </div>
        <main>{content}</main>
      </div>
    </div>
  );
}
