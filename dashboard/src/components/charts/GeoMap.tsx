import L from "leaflet";
import "leaflet/dist/leaflet.css";
import { useEffect, useMemo } from "react";
import { AttributionControl, MapContainer, Marker, TileLayer, Tooltip, useMap } from "react-leaflet";
import { riskColor } from "../../lib/geo";
import type { GeoPoint } from "./GeoScatter";

interface GeoMapProps {
  points: GeoPoint[];
  height?: number;
}

// Roughly centers India in the default viewport before points are loaded.
const INDIA_CENTER: [number, number] = [22.5, 80];
const INDIA_ZOOM = 5;

function markerIcon(diameter: number, color: string) {
  return L.divIcon({
    html: `<span class="geo-marker" style="width:${diameter}px;height:${diameter}px;color:${color};display:block;"></span>`,
    className: "",
    iconSize: [diameter, diameter],
    iconAnchor: [diameter / 2, diameter / 2],
  });
}

export function GeoMap({ points, height = 480 }: GeoMapProps) {
  const maxCount = Math.max(1, ...points.map((p) => p.count));

  const markers = useMemo(
    () =>
      points.map((p) => ({
        ...p,
        diameter: 18 + Math.sqrt(p.count / maxCount) * 30,
        color: riskColor(p.riskAvg),
      })),
    [points, maxCount],
  );

  return (
    <div
      className="geo-map relative rounded-[16px]"
      style={{ "--geo-map-height": `${height}px` } as React.CSSProperties}
    >
      <MapContainer
        center={INDIA_CENTER}
        zoom={INDIA_ZOOM}
        minZoom={4}
        maxZoom={12}
        scrollWheelZoom
        attributionControl={false}
        style={{ height: "100%", width: "100%", background: "var(--color-subtle)" }}
      >
        <AttributionControl position="bottomleft" prefix={false} />
        {/* Esri "Dark Gray Canvas" (base fill + reference labels), chosen because its place-name
            labels are rendered in English worldwide, unlike OSM-derived tiles which follow local
            scripts. CARTO/Stadia's raster basemaps now require an API key we don't have. */}
        <TileLayer
          url="https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Base/MapServer/tile/{z}/{y}/{x}"
          attribution='&copy; <a href="https://www.esri.com" target="_blank" rel="noreferrer">Esri</a>, HERE, Garmin, &copy; <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noreferrer">OpenStreetMap</a> contributors, and the GIS user community'
          maxZoom={16}
        />
        <TileLayer
          url="https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Reference/MapServer/tile/{z}/{y}/{x}"
          maxZoom={16}
        />
        <FitToPoints points={points} />
        {markers.map((p) => (
          <Marker key={p.city} position={[p.lat, p.lon]} icon={markerIcon(p.diameter, p.color)}>
            <Tooltip direction="top" offset={[0, -diameterOffset(p.diameter)]} opacity={1}>
              <div className="font-data text-[12px] leading-snug">
                <div className="font-bold text-text">{p.city}</div>
                <div className="text-text-secondary">
                  {p.count.toLocaleString("en-IN")} txns · risk {(p.riskAvg * 100).toFixed(0)}%
                </div>
              </div>
            </Tooltip>
          </Marker>
        ))}
      </MapContainer>

      <Legend />
    </div>
  );
}

function diameterOffset(diameter: number) {
  return diameter / 2 + 2;
}

// Re-fits the viewport whenever the plotted point set changes (e.g. the
// "scheme-operator only" filter is toggled), instead of leaving the map
// framed on whatever the previous filter's spread was.
function FitToPoints({ points }: { points: GeoPoint[] }) {
  const map = useMap();

  useEffect(() => {
    if (points.length === 0) return;
    const bounds = L.latLngBounds(points.map((p) => [p.lat, p.lon] as [number, number]));
    map.fitBounds(bounds, { padding: [32, 32], maxZoom: 8 });
  }, [points, map]);

  return null;
}

function Legend() {
  return (
    <div className="absolute bottom-3 right-3 z-[1001] bg-card/95 border border-border rounded-[14px] px-3.5 py-2.5 shadow-[0_8px_24px_rgba(0,0,0,0.45)]">
      <div className="text-[10px] font-bold uppercase tracking-[0.1em] text-text-muted mb-1.5">
        Avg. risk
      </div>
      <div className="flex flex-col gap-1">
        <LegendRow color="var(--color-no)" label="Low" />
        <LegendRow color="var(--color-maybe)" label="Medium" />
        <LegendRow color="var(--color-yes)" label="High" />
      </div>
      <div className="mt-1.5 pt-1.5 border-t border-border-faint text-[10px] text-text-muted whitespace-nowrap">
        size = txn volume
      </div>
    </div>
  );
}

function LegendRow({ color, label }: { color: string; label: string }) {
  return (
    <div className="flex items-center gap-1.5 text-[11px] text-text-secondary">
      <span className="w-2 h-2 rounded-full shrink-0" style={{ background: color }} />
      {label}
    </div>
  );
}
