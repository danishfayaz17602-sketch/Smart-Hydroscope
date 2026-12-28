import { useEffect } from "react";
import L from "leaflet";
import { GeoJSON, MapContainer, TileLayer, useMap } from "react-leaflet";

function FitBoundary({ geometry }) {
  const map = useMap();

  useEffect(() => {
    if (!geometry) return;
    const layer = L.geoJSON(geometry);
    const bounds = layer.getBounds();
    if (bounds.isValid()) map.fitBounds(bounds, { padding: [28, 28], maxZoom: 13 });
  }, [geometry, map]);

  return null;
}

export default function CatchmentMap({ geometry, watershed, streams }) {
  return (
    <div className="map-frame">
      <MapContainer center={[34.08, 74.88]} zoom={11} scrollWheelZoom className="leaflet-map">
        <TileLayer
          attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
          url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
        />
        {geometry && (
          <>
            <GeoJSON
              key={JSON.stringify(geometry)}
              data={geometry}
              style={() => ({
                color: "#2b83d6",
                weight: 3,
                fillColor: "#42b8a5",
                fillOpacity: 0.12,
              })}
            />
            <FitBoundary geometry={geometry} />
          </>
        )}
        {watershed && (
          <>
            <GeoJSON
              key={JSON.stringify(watershed)}
              data={watershed}
              style={() => ({
                color: "#e09b37",
                weight: 2,
                fillColor: "#e8b84d",
                fillOpacity: 0.32,
                dashArray: "5 4",
              })}
            />
            <FitBoundary geometry={watershed} />
          </>
        )}
        {streams && <GeoJSON key={JSON.stringify(streams)} data={streams}
          style={{ color: "#1076be", weight: 2.5, opacity: 0.95 }} />}
      </MapContainer>
      {!geometry && !watershed && (
        <div className="map-empty">
          <div className="map-empty-mark">⌖</div>
          <strong>Catchment workspace</strong>
          <span>Upload a WGS84 GeoJSON polygon to preview its boundary.</span>
        </div>
      )}
      <div className="map-attribution-note">Map tiles © OpenStreetMap contributors</div>
    </div>
  );
}
