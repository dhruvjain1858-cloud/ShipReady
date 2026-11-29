// Flat line-and-block illustrations drawn for ShipReady. No stock imagery.

const BOX = ["#2E5A43", "#9A5B34", "#C9C2B4", "#3E5068", "#B98A4A", "#5F7A68"];

// A loaded container vessel alongside the quay, under a gantry crane.
export function PortScene({ className = "" }) {
  const stacks = [];
  for (let col = 0; col < 13; col++) {
    const height = [3, 4, 4, 5, 5, 4, 5, 4, 3, 4, 5, 3, 2][col];
    for (let row = 0; row < height; row++) {
      const color = BOX[(col * 7 + row * 3) % BOX.length];
      stacks.push(<rect key={`${col}-${row}`} x={176 + col * 33} y={126 - row * 15} width="31" height="13.5"
                        fill={color} />);
    }
  }
  return (
    <svg className={`port-scene ${className}`} viewBox="0 0 960 190" role="img"
         aria-label="A container vessel loaded alongside the quay under a gantry crane">
      {/* water */}
      <rect x="0" y="160" width="960" height="30" fill="#D5DBDB" />
      <path d="M40 172h60 M160 178h90 M520 174h70 M700 181h110 M860 172h50" stroke="#B8C2C3" strokeWidth="2" />
      {/* quay */}
      <rect x="0" y="152" width="960" height="8" fill="#B5AEA1" />
      {/* hull */}
      <path d="M140 140h520l-28 22H176Z" fill="#17263A" />
      <rect x="150" y="156" width="476" height="3" fill="#A3322A" />
      {/* deck cargo */}
      {stacks}
      {/* accommodation block at the stern */}
      <rect x="610" y="88" width="34" height="52" fill="#FBFAF7" stroke="#17263A" strokeWidth="2" />
      <path d="M614 96h26 M614 104h26" stroke="#17263A" strokeWidth="2" />
      <rect x="622" y="74" width="10" height="14" fill="#17263A" />
      {/* gantry crane */}
      <g stroke="#2E5A43" strokeWidth="5" fill="none" strokeLinecap="square">
        <path d="M720 152V40 M780 152V40 M712 40H560 M780 40h40 M720 92h60" />
        <path d="M720 40l60 52 M780 40l-60 52" strokeWidth="2.5" />
      </g>
      <rect x="610" y="34" width="34" height="12" fill="#2E5A43" />
      <path d="M627 46v42" stroke="#2E5A43" strokeWidth="1.5" />
      {/* quay stacks */}
      <rect x="830" y="124" width="31" height="13.5" fill="#9A5B34" />
      <rect x="830" y="138" width="31" height="13.5" fill="#2E5A43" />
      <rect x="862" y="138" width="31" height="13.5" fill="#C9C2B4" />
      <rect x="896" y="138" width="31" height="13.5" fill="#3E5068" />
    </svg>
  );
}

// A container in side view, filled to the share of its volume an order or group uses.
export function ContainerOutline({ type, fillPct, cbm, note, compact = false }) {
  const len = type === "20ft" ? 150 : 290;
  const tall = type === "40ft HC" ? 66 : 58;
  const inner = len - 14;
  const fillW = Math.max(2, Math.round((inner * Math.min(fillPct, 100)) / 100));
  const ribs = [];
  for (let x = 12; x < len - 10; x += 9) ribs.push(<path key={x} d={`M${x} 4v${tall - 8}`} />);
  return (
    <figure className="container-fig">
    <svg className="container-outline" viewBox={`0 0 ${len + 4} ${tall + 4}`} style={{ maxWidth: compact ? (len === 150 ? 105 : 200) : (len === 150 ? 220 : 420) }}
         role="img" aria-label={`${type} container, ${fillPct}% full`}>
      <rect x="2" y="2" width={len} height={tall} rx="2" fill="#FBFAF7" stroke="#17263A" strokeWidth="2" />
      <rect x="9" y="6" width={fillW} height={tall - 8} fill="#2E5A43" opacity="0.22" />
      <g stroke="#17263A" strokeOpacity="0.18" strokeWidth="1.5">{ribs}</g>
      <path d={`M${len - 18} 6v${tall - 8} M${len - 10} 6v${tall - 8}`} stroke="#17263A" strokeWidth="1.5" />
    </svg>
      <figcaption>{type} <span>{cbm !== undefined ? `${cbm} m³, ` : ""}{fillPct}% full{note ? `, ${note}` : ""}</span></figcaption>
    </figure>
  );
}

// Brand mark: three containers stacked, offset like a terminal stack.
export function BrandMark({ size = 28 }) {
  return (
    <svg width={size} height={size} viewBox="0 0 28 28" aria-hidden="true">
      <rect x="2" y="16" width="14" height="9" fill="#2E5A43" />
      <rect x="12" y="16" width="14" height="9" fill="#9A5B34" />
      <rect x="7" y="5" width="14" height="9" fill="#FBFAF7" stroke="#FBFAF7" />
      <path d="M10 5v9 M14 5v9 M18 5v9" stroke="#17263A" strokeWidth="1" />
    </svg>
  );
}
