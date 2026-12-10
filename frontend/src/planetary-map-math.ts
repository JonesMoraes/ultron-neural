/**
 * Planetary Map HUD Math & Telemetry Utilities
 * Jones Moraes - ULTRON Neural
 */

export interface LatLon {
  latitude: number;
  longitude: number;
}

export interface Vector3D {
  x: number;
  y: number;
  z: number;
}

/**
 * Converte latitude e longitude em coordenadas cartesianas 3D sobre a esfera de raio R.
 * Convenção NASA / Three.js UV Sphere:
 * - Latitude: -90° (Pólo Sul) a +90° (Pólo Norte)
 * - Longitude: -180° a +180° (Meridiano de Greenwich em 0°)
 */
export function latLonToVector3(lat: number, lon: number, radius: number): Vector3D {
  const phi = (90 - lat) * (Math.PI / 180);
  const theta = (lon + 180) * (Math.PI / 180);
  
  const x = -(radius * Math.sin(phi) * Math.cos(theta));
  const z = radius * Math.sin(phi) * Math.sin(theta);
  const y = radius * Math.cos(phi);
  
  return {
    x: Math.abs(x) < 1e-10 ? 0 : x,
    y: Math.abs(y) < 1e-10 ? 0 : y,
    z: Math.abs(z) < 1e-10 ? 0 : z,
  };
}

/**
 * Formata latitude e longitude em graus, minutos e segundos (DMS) com hemisfério.
 * Exemplo: -27.5967, -48.5492 -> "27°35'48\"S • 48°32'57\"W"
 */
export function formatDmsCoordinates(lat: number, lon: number): string {
  const latDir = lat >= 0 ? "N" : "S";
  const lonDir = lon >= 0 ? "E" : "W";

  const absLat = Math.abs(lat);
  const latDeg = Math.floor(absLat);
  const latMin = Math.floor((absLat - latDeg) * 60);
  const latSec = Math.round(((absLat - latDeg) * 60 - latMin) * 60);

  const absLon = Math.abs(lon);
  const lonDeg = Math.floor(absLon);
  const lonMin = Math.floor((absLon - lonDeg) * 60);
  const lonSec = Math.round(((absLon - lonDeg) * 60 - lonMin) * 60);

  return `${latDeg}°${latMin.toString().padStart(2, "0")}'${latSec.toString().padStart(2, "0")}"${latDir} • ${lonDeg}°${lonMin.toString().padStart(2, "0")}'${lonSec.toString().padStart(2, "0")}"${lonDir}`;
}

/**
 * Formata a hora local atual com base no identificador IANA de Fuso Horário (ex: "America/Sao_Paulo", "Asia/Tokyo").
 */
export function calculateLocalTime(timezone?: string): string {
  try {
    const tz = timezone || "America/Sao_Paulo";
    const formatter = new Intl.DateTimeFormat("pt-BR", {
      timeZone: tz,
      hour: "2-digit",
      minute: "2-digit",
      hour12: false,
    });
    return formatter.format(new Date());
  } catch {
    const fallback = new Date();
    return `${String(fallback.getHours()).padStart(2, "0")}:${String(fallback.getMinutes()).padStart(2, "0")}`;
  }
}

/**
 * Calcula a distância ortodrômica (em km) sobre a Terra entre duas coordenadas.
 */
export function calculateGreatCircleDistanceKm(lat1: number, lon1: number, lat2: number, lon2: number): number {
  const R = 6371; // Raio médio da Terra em km
  const dLat = (lat2 - lat1) * (Math.PI / 180);
  const dLon = (lon2 - lon1) * (Math.PI / 180);
  
  const a =
    Math.sin(dLat / 2) * Math.sin(dLat / 2) +
    Math.cos(lat1 * (Math.PI / 180)) * Math.cos(lat2 * (Math.PI / 180)) *
    Math.sin(dLon / 2) * Math.sin(dLon / 2);
  
  const c = 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
  return Math.round(R * c);
}

/**
 * Calcula o ponto médio elevado para o arco de voo 3D entre dois pontos.
 */
export function computeFlightArcMidpoint(p1: Vector3D, p2: Vector3D, elevationRatio: number = 1.35): Vector3D {
  const mx = (p1.x + p2.x) / 2;
  const my = (p1.y + p2.y) / 2;
  const mz = (p1.z + p2.z) / 2;
  
  const len = Math.sqrt(mx * mx + my * my + mz * mz);
  if (len < 1e-6) {
    // Pontos antípodas: elevar perpendicularmente
    return { x: 0, y: p1.x > 0 ? 3.5 : -3.5, z: 0 };
  }
  
  const baseRadius = Math.sqrt(p1.x * p1.x + p1.y * p1.y + p1.z * p1.z);
  const targetRadius = baseRadius * elevationRatio;
  
  return {
    x: (mx / len) * targetRadius,
    y: (my / len) * targetRadius,
    z: (mz / len) * targetRadius,
  };
}
