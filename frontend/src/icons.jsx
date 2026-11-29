// Line icons drawn for ShipReady: one 24px grid, 1.6px stroke, square-ish industrial forms.
const P = {
  cutting: "M12 3a9 9 0 1 1 0 18 9 9 0 0 1 0-18Z M12 9.5a2.5 2.5 0 1 1 0 5 2.5 2.5 0 0 1 0-5Z M12 3v2.5 M12 18.5V21 M3 12h2.5 M18.5 12H21 M5.6 5.6l1.8 1.8 M16.6 16.6l1.8 1.8 M5.6 18.4l1.8-1.8 M16.6 7.4l1.8-1.8",
  carving: "M4 20l8-8 M12 12l5.5-5.5a2.1 2.1 0 0 1 3 3L15 15 M12 12l3 3 M3 21l2-2",
  polishing: "M4 18.5a8 2.5 0 0 0 16 0 M4 18.5V17h16v1.5 M8.5 17v-5h7v5 M10 12V6.5a2 2 0 0 1 4 0V12 M15.5 9.5H19",
  finishing: "M13 3.5l7.5 7.5 M11.5 5l7.5 7.5-4.5 4.5L7 9.5 11.5 5Z M9.5 12l-4 4c-1.2 1.2-1.5 3.2-.5 4.5 1.3 1 3.3.7 4.5-.5l4-4",
  qc: "M10.5 4a6.5 6.5 0 1 1 0 13 6.5 6.5 0 0 1 0-13Z M15.5 15.5 21 21 M7.5 10.5l2 2 4-4",
  packing: "M3 7l9-4 9 4v10l-9 4-9-4V7Z M3 7l9 4 9-4 M12 11v10 M7.5 5l9 4",
  container: "M2 7h20v11H2z M6 7v11 M10 7v11 M14 7v11 M18 7v11",
  vessel: "M2 15h20l-2.5 5H4.5L2 15Z M5 15v-4h5v4 M10 15V9h5v6 M15 15v-3h4v3 M12 4v5",
  crane: "M5 21V5h14 M5 5l14 0-3 4 M14 5v7 M12.5 12h3v3h-3z M3 21h6",
  warehouse: "M3 21V9l9-5 9 5v12 M7 21v-8h10v8 M7 16h10",
  route: "M5 19a2 2 0 1 1 0-4 2 2 0 0 1 0 4Z M19 9a2 2 0 1 1 0-4 2 2 0 0 1 0 4Z M7 17h8a3 3 0 0 0 0-6H9a3 3 0 0 1 0-6h8",
  orders: "M7 3h10l3 3v15H4V3h3Z M8 9h8 M8 13h8 M8 17h5",
  reports: "M4 20V4 M4 20h16 M8 16v-5 M12 16V8 M16 16v-3",
  assistant: "M4 5h16v11H9l-5 4V5Z M8 10h8 M8 13h5",
  import: "M12 3v12 M7 10l5 5 5-5 M4 17v4h16v-4",
  alert: "M12 3 2 20h20L12 3Z M12 10v4 M12 17v.5",
  clock: "M12 3a9 9 0 1 1 0 18 9 9 0 0 1 0-18Z M12 7v5l3 2",
  anchor: "M12 7a2 2 0 1 0 0-4 2 2 0 0 0 0 4Z M12 7v14 M5 13a7 7 0 0 0 14 0 M8 10h8",
  check: "M5 12l4 4 10-10",
  material: "M4 7h16v4H4z M4 11v8h16v-8 M9 15h6",
};

export default function Icon({ name, size = 20, className = "", title }) {
  return (
    <svg className={`icon ${className}`} width={size} height={size} viewBox="0 0 24 24" fill="none"
         stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round"
         aria-hidden={title ? undefined : true} role={title ? "img" : undefined}>
      {title && <title>{title}</title>}
      <path d={P[name] || P.container} />
    </svg>
  );
}
