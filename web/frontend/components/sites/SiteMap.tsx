"use client";

import "leaflet/dist/leaflet.css";
import L from "leaflet";
import { MapContainer, Marker, TileLayer } from "react-leaflet";

// A divIcon avoids Leaflet's default marker PNGs (which bundlers lose) and keeps
// the marker in the design system's primary colour.
const pin = L.divIcon({
  className: "",
  html: '<span style="display:block;width:14px;height:14px;border-radius:9999px;background:var(--primary);border:2px solid #fff;box-shadow:0 0 0 1px var(--primary)"></span>',
  iconSize: [14, 14],
  iconAnchor: [7, 7],
});

/** Small OpenStreetMap view of one site. Loaded client-side only (see SiteMapLazy). */
export default function SiteMap({ lat, lon, name }: { lat: number; lon: number; name: string }) {
  return (
    <MapContainer
      center={[lat, lon]}
      zoom={11}
      scrollWheelZoom={false}
      className="h-full w-full rounded-md"
      attributionControl
    >
      <TileLayer
        url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
        attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
      />
      <Marker position={[lat, lon]} icon={pin} title={name} />
    </MapContainer>
  );
}
