import ambulanceSvg from "lucide-static/icons/ambulance.svg?raw";
import carSvg from "lucide-static/icons/car-front.svg?raw";
import dropletSvg from "lucide-static/icons/droplet.svg?raw";
import helicopterSvg from "lucide-static/icons/helicopter.svg?raw";
import hospitalSvg from "lucide-static/icons/hospital.svg?raw";
import personSvg from "lucide-static/icons/person-standing.svg?raw";
import shieldSvg from "lucide-static/icons/shield.svg?raw";
import tentSvg from "lucide-static/icons/tent.svg?raw";
import usersSvg from "lucide-static/icons/users.svg?raw";
import flameSvg from "lucide-static/icons/flame.svg?raw";

const bridgeSvg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M3 17h18"/><path d="M4 17c0-6 3.6-10 8-10s8 4 8 10"/><path d="M12 7v10M7.2 17v-4.2M16.8 17v-4.2"/></svg>`;
const closureSvg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"><path d="M4 7h16M4 12h16M4 17h16M8 7v10M16 7v10"/></svg>`;

type Glyph = { name: string; svg: string; fill: string; ink: string; turn: number; plate?: boolean };

const GLYPHS: Glyph[] = [
  { name: "mover-car", svg: carSvg, fill: "#e7eef5", ink: "#1c2833", turn: 0 },
  { name: "mover-ambulance", svg: ambulanceSvg, fill: "#ff5d5d", ink: "#fffaf4", turn: -Math.PI / 2 },
  { name: "mover-people", svg: personSvg, fill: "#79b8ff", ink: "#0b1016", turn: 0 },
  { name: "mover-helicopter", svg: helicopterSvg, fill: "#f0b429", ink: "#241c0c", turn: -Math.PI / 2 },
  { name: "mark-demand", svg: usersSvg, fill: "#79b8ff", ink: "#0b1016", turn: 0 },
  { name: "mark-shelter", svg: tentSvg, fill: "#3ecf8e", ink: "#0b1016", turn: 0 },
  { name: "mark-water-available", svg: dropletSvg, fill: "#3ecf8e", ink: "#0b1016", turn: 0 },
  { name: "mark-water-low", svg: dropletSvg, fill: "#f0b429", ink: "#241c0c", turn: 0 },
  { name: "mark-water-dry", svg: dropletSvg, fill: "#ff5d5d", ink: "#fffaf4", turn: 0 },
  { name: "mark-hospital-public", svg: hospitalSvg, fill: "#ff8b7a", ink: "#241c0c", turn: 0 },
  { name: "mark-hospital-private", svg: hospitalSvg, fill: "#d7b4ff", ink: "#241c0c", turn: 0 },
  { name: "mark-cordon", svg: shieldSvg, fill: "#7eb6ff", ink: "#102033", turn: 0 },
  { name: "mark-fire", svg: flameSvg, fill: "#ef6c00", ink: "#fffaf4", turn: 0 },
  { name: "mark-bridge", svg: bridgeSvg, fill: "#f0c14a", ink: "#1a1406", turn: 0, plate: true },
  { name: "mark-closure", svg: closureSvg, fill: "#ff5d5d", ink: "#1a0808", turn: 0, plate: true },
];

let ready: Promise<Record<string, ImageData>> | null = null;

export function mapGlyphs(): Promise<Record<string, ImageData>> {
  ready ??= Promise.all(GLYPHS.map(async (glyph) => [glyph.name, await drawGlyph(glyph)] as const)).then(
    (pairs) => Object.fromEntries(pairs),
  );
  return ready;
}

function drawGlyph(glyph: Glyph): Promise<ImageData> {
  const size = 64;
  const canvas = document.createElement("canvas");
  canvas.width = size;
  canvas.height = size;
  const context = canvas.getContext("2d");
  if (!context) return Promise.resolve(new ImageData(size, size));
  context.clearRect(0, 0, size, size);
  context.fillStyle = glyph.fill;
  context.strokeStyle = "#0b1016";
  context.lineWidth = 4;
  if (glyph.plate) {
    context.fillRect(6, 6, 52, 52);
    context.strokeRect(6, 6, 52, 52);
  } else {
    context.beginPath();
    context.arc(32, 32, 28, 0, Math.PI * 2);
    context.fill();
    context.stroke();
  }
  const colored = glyph.svg.replaceAll("currentColor", glyph.ink);
  const url = URL.createObjectURL(new Blob([colored], { type: "image/svg+xml" }));
  const image = new Image();
  return new Promise((resolve) => {
    image.onload = () => {
      context.save();
      context.translate(32, 32);
      context.rotate(glyph.turn);
      context.drawImage(image, -15, -15, 30, 30);
      context.restore();
      URL.revokeObjectURL(url);
      resolve(context.getImageData(0, 0, size, size));
    };
    image.onerror = () => {
      URL.revokeObjectURL(url);
      resolve(context.getImageData(0, 0, size, size));
    };
    image.src = url;
  });
}
