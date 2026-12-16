/**
 * 3D Holographic Planetary Map HUD
 * ULTRON Neural
 * 
 * Features:
 * - Interactive 3D Earth Globe rendered natively via Three.js WebGL.
 * - Slerp quaternion camera flight to target city coordinates (lat/lon).
 * - Smooth in-place navigation when new cities are called without closing or flickering the card.
 * - 3D pulsing radar marker, atmospheric rim glow, and great-circle flight arcs.
 * - Cyberpunk glassmorphism telemetry HUD overlays.
 * - Zero API cost / 100% open-source geodata.
 */

import * as THREE from 'three';
import 'leaflet/dist/leaflet.css';
import {
  latLonToVector3,
  formatDmsCoordinates,
  calculateLocalTime,
  calculateGreatCircleDistanceKm,
  computeFlightArcMidpoint,
  Vector3D,
} from './planetary-map-math.js';

export interface PlanetaryMapHudData {
  type: "planetary_map_hud";
  location: string;
  name: string;
  latitude: number;
  longitude: number;
  country?: string;
  state?: string;
  timezone?: string;
  elevation?: number;
  population?: number;
  mode?: "globe" | "satellite" | "external" | "day" | "night";
  query?: string;
  zoom?: number;
}

const GLOBE_RADIUS = 2.5;

export class PlanetaryMapController {
  private canvasWrap: HTMLElement;
  private streetWrap: HTMLElement;
  private googleWrap: HTMLElement;
  private googleIframe: HTMLIFrameElement;
  private card: HTMLElement;
  private renderer!: THREE.WebGLRenderer;
  private scene!: THREE.Scene;
  private camera!: THREE.PerspectiveCamera;
  
  private earthGroup!: THREE.Group;
  private earthMesh!: THREE.Mesh;
  private atmosphereMesh!: THREE.Mesh;
  private markerGroup!: THREE.Group;
  private flightArcGroup!: THREE.Group;
  private readonly lifetime = new AbortController();
  private readonly idleRotation = new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0, 1, 0), 0.0006);
  private arcFrame?: number;
  private arcTimer?: number;
  private resizeTimer?: number;
  
  private nightTexture: THREE.Texture | null = null;
  private dayTexture: THREE.Texture | null = null;
  private isNightView: boolean = false;
  private currentZoomLevel: number = 12; // Calibrado matematicamente para visão da cidade inteira em 1060x580
  
  private leafletMap: any = null;
  private leafletMarker: any = null;
  
  private animFrameId: number | null = null;
  
  // Navigation / Slerp animation
  private isTransitioning: boolean = false;
  private transitionStartTime: number = 0;
  private transitionDuration: number = 1800; // ms
  private startQuaternion: THREE.Quaternion = new THREE.Quaternion();
  private targetQuaternion: THREE.Quaternion = new THREE.Quaternion();
  private startCameraDistance: number = 6.8;
  private targetCameraDistance: number = 6.8;
  
  // Interaction
  private isPointerDown: boolean = false;
  private lastPointerX: number = 0;
  private lastPointerY: number = 0;
  private userInteracting: boolean = false;
  private userInteractTimeout: number | null = null;
  
  // Current & previous locations
  private currentLocation: PlanetaryMapHudData;
  private previousLocation: PlanetaryMapHudData | null = null;
  
  // Marker pulsing
  private pulseRingMesh: THREE.Mesh | null = null;
  private pulseBeaconMesh: THREE.Mesh | null = null;

  constructor(card: HTMLElement, initialData: PlanetaryMapHudData) {
    this.card = card;
    this.currentLocation = initialData;
    this.canvasWrap = card.querySelector('.hud-planetary-canvas-wrap') as HTMLElement;
    this.streetWrap = card.querySelector('.hud-planetary-street-wrap') as HTMLElement;
    this.googleWrap = card.querySelector('.hud-planetary-google-wrap') as HTMLElement;
    this.googleIframe = card.querySelector('.hud-planetary-google-iframe') as HTMLIFrameElement;
    
    this.initThreeScene();
    this.setupEvents();
    this.navigateToLocation(initialData, true);
    this.startLoop();
  }

  private initThreeScene(): void {
    const width = this.canvasWrap.clientWidth || 700;
    const height = this.canvasWrap.clientHeight || 420;

    this.scene = new THREE.Scene();
    this.camera = new THREE.PerspectiveCamera(45, width / height, 0.1, 100);
    this.camera.position.set(0, 0, this.startCameraDistance);

    this.renderer = new THREE.WebGLRenderer({
      antialias: true,
      alpha: true,
      powerPreference: "high-performance",
    });
    this.renderer.setSize(width, height);
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    this.renderer.toneMapping = THREE.ACESFilmicToneMapping;
    this.renderer.toneMappingExposure = 1.15;
    this.canvasWrap.appendChild(this.renderer.domElement);

    // Lights
    const ambientLight = new THREE.AmbientLight(0xd4eaff, 0.65);
    this.scene.add(ambientLight);

    const dirLight = new THREE.DirectionalLight(0xffffff, 1.85);
    dirLight.position.set(8, 5, 8);
    this.scene.add(dirLight);

    const blueBackLight = new THREE.DirectionalLight(0x00d9ff, 1.1);
    blueBackLight.position.set(-8, -4, -6);
    this.scene.add(blueBackLight);

    // Earth Group
    this.earthGroup = new THREE.Group();
    this.scene.add(this.earthGroup);

    // Texture Loading
    const textureLoader = new THREE.TextureLoader();
    this.dayTexture = textureLoader.load('/earth-blue-marble.jpg', () => {
      if (this.earthMesh && !this.isNightView) {
        (this.earthMesh.material as THREE.MeshStandardMaterial).map = this.dayTexture;
        (this.earthMesh.material as THREE.MeshStandardMaterial).needsUpdate = true;
      }
    });
    this.nightTexture = textureLoader.load('/earth-night.jpg', () => {
      if (this.earthMesh && this.isNightView) {
        (this.earthMesh.material as THREE.MeshStandardMaterial).map = this.nightTexture;
        (this.earthMesh.material as THREE.MeshStandardMaterial).needsUpdate = true;
      }
    });

    // Earth Sphere Mesh
    const sphereGeo = new THREE.SphereGeometry(GLOBE_RADIUS, 64, 64);
    const sphereMat = new THREE.MeshStandardMaterial({
      map: this.dayTexture || undefined,
      color: 0xffffff,
      roughness: 0.8,
      metalness: 0.12,
    });
    this.earthMesh = new THREE.Mesh(sphereGeo, sphereMat);
    this.earthGroup.add(this.earthMesh);

    // Atmosphere Glow Halo
    const atmosGeo = new THREE.SphereGeometry(GLOBE_RADIUS * 1.026, 64, 64);
    const atmosMat = new THREE.MeshBasicMaterial({
      color: 0x00e5ff,
      transparent: true,
      opacity: 0.14,
      side: THREE.BackSide,
      blending: THREE.AdditiveBlending,
    });
    this.atmosphereMesh = new THREE.Mesh(atmosGeo, atmosMat);
    this.earthGroup.add(this.atmosphereMesh);

    // Starfield particles in background
    this.createStarfield();

    // Flight Arcs Group
    this.flightArcGroup = new THREE.Group();
    this.earthGroup.add(this.flightArcGroup);

    // Marker Group
    this.markerGroup = new THREE.Group();
    this.earthGroup.add(this.markerGroup);
    this.createTargetMarker();
  }

  private createStarfield(): void {
    const starCount = 380;
    const geometry = new THREE.BufferGeometry();
    const positions = new Float32Array(starCount * 3);
    const colors = new Float32Array(starCount * 3);

    for (let i = 0; i < starCount; i++) {
      const theta = Math.random() * Math.PI * 2;
      const phi = Math.acos(Math.random() * 2 - 1);
      const r = 24 + Math.random() * 30;

      positions[i * 3] = r * Math.sin(phi) * Math.cos(theta);
      positions[i * 3 + 1] = r * Math.cos(phi);
      positions[i * 3 + 2] = r * Math.sin(phi) * Math.sin(theta);

      const colorIntensity = 0.4 + Math.random() * 0.6;
      colors[i * 3] = 0.5 * colorIntensity;
      colors[i * 3 + 1] = 0.85 * colorIntensity;
      colors[i * 3 + 2] = 1.0 * colorIntensity;
    }

    geometry.setAttribute('position', new THREE.BufferAttribute(positions, 3));
    geometry.setAttribute('color', new THREE.BufferAttribute(colors, 3));

    const starMat = new THREE.PointsMaterial({
      size: 0.16,
      vertexColors: true,
      transparent: true,
      opacity: 0.75,
      blending: THREE.AdditiveBlending,
    });

    const starPoints = new THREE.Points(geometry, starMat);
    this.scene.add(starPoints);
  }

  private createTargetMarker(): void {
    // Center glowing pin
    const pinGeo = new THREE.SphereGeometry(0.048, 16, 16);
    const pinMat = new THREE.MeshBasicMaterial({
      color: 0x00ffcc,
    });
    const pinMesh = new THREE.Mesh(pinGeo, pinMat);
    this.markerGroup.add(pinMesh);

    // Radar pulse ring
    const ringGeo = new THREE.RingGeometry(0.04, 0.08, 32);
    const ringMat = new THREE.MeshBasicMaterial({
      color: 0x00ffcc,
      transparent: true,
      opacity: 0.85,
      side: THREE.DoubleSide,
      blending: THREE.AdditiveBlending,
    });
    this.pulseRingMesh = new THREE.Mesh(ringGeo, ringMat);
    this.pulseRingMesh.rotation.x = Math.PI / 2;
    this.markerGroup.add(this.pulseRingMesh);

    // Vertical holographic beacon beam
    const beaconGeo = new THREE.CylinderGeometry(0.012, 0.035, 0.55, 16);
    beaconGeo.translate(0, 0.275, 0); // Origin at base
    const beaconMat = new THREE.MeshBasicMaterial({
      color: 0x00ffff,
      transparent: true,
      opacity: 0.75,
      blending: THREE.AdditiveBlending,
    });
    this.pulseBeaconMesh = new THREE.Mesh(beaconGeo, beaconMat);
    this.markerGroup.add(this.pulseBeaconMesh);
  }

  public navigateToLocation(data: PlanetaryMapHudData, isFirst: boolean = false): void {
    this.previousLocation = isFirst ? null : this.currentLocation;
    this.currentLocation = data;

    // 1. Update Target Coordinates Vector
    const targetPos = latLonToVector3(data.latitude, data.longitude, GLOBE_RADIUS);
    const targetVec = new THREE.Vector3(targetPos.x, targetPos.y, targetPos.z);

    // Position marker at the target position and orient normal to the globe surface
    this.markerGroup.position.copy(targetVec);
    this.markerGroup.quaternion.setFromUnitVectors(
      new THREE.Vector3(0, 1, 0),
      targetVec.clone().normalize()
    );

    // 2. Compute Target Rotation Quaternion
    // We want targetVec to rotate to face the camera forward direction (0, 0, 1)
    const desiredFacing = new THREE.Vector3(0, 0, 1);
    const targetQuat = new THREE.Quaternion().setFromUnitVectors(
      targetVec.clone().normalize(),
      desiredFacing
    );

    // 3. Draw Flight Arc if coming from a previous location
    if (this.previousLocation && !isFirst) {
      const prevPos = latLonToVector3(this.previousLocation.latitude, this.previousLocation.longitude, GLOBE_RADIUS);
      const prevVec = new THREE.Vector3(prevPos.x, prevPos.y, prevPos.z);
      this.drawFlightArc(prevVec, targetVec, prevPos, targetPos);
    }

    // 4. Start smooth transition animation
    this.startQuaternion.copy(this.earthGroup.quaternion);
    this.targetQuaternion.copy(targetQuat);
    this.transitionStartTime = performance.now();
    this.isTransitioning = true;
    this.startCameraDistance = this.camera.position.z;
    this.targetCameraDistance = 6.6;

    // 5. Update HTML Telemetry Overlay Badges
    this.updateTelemetryOverlay(data);

    // 6. Update Leaflet Map if initialized
    if (typeof data.zoom === "number" && data.zoom >= 3 && data.zoom <= 19) {
      this.currentZoomLevel = data.zoom;
    }

    if (this.leafletMap) {
      this.leafletMap.flyTo([data.latitude, data.longitude], this.currentZoomLevel, {
        animate: true,
        duration: 1.8,
      });
      if (this.leafletMarker) {
        this.leafletMarker.setLatLng([data.latitude, data.longitude]);
      }
    }

    // 7. Update Google Satellite iframe if loaded
    if (this.googleIframe) {
      const queryTarget = data.query || `${data.latitude},${data.longitude}`;
      const googleUrl = `https://maps.google.com/maps?q=${encodeURIComponent(queryTarget)}&t=k&z=${this.currentZoomLevel}&ie=UTF8&iwloc=&output=embed`;
      if (this.googleWrap && !this.googleWrap.classList.contains('is-hidden')) {
        this.googleIframe.src = googleUrl;
      }
    }

    // 8. Handle mode commands (satellite, external, day, night, globe)
    if (data.mode === "satellite") {
      this.showGoogleSatelliteView();
    } else if (data.mode === "external") {
      // Backend já executa abertura nativa com dedup guard; evita abertura duplicada pelo WebSocket
    } else if (data.mode === "night") {
      if (!this.isNightView) this.toggleViewMode();
    } else if (data.mode === "day") {
      if (this.isNightView) this.toggleViewMode();
    } else if (data.mode === "globe") {
      this.showGlobeView();
    }
  }

  private clearFlightArc(): void {
    if (this.arcFrame !== undefined) cancelAnimationFrame(this.arcFrame);
    if (this.arcTimer !== undefined) clearTimeout(this.arcTimer);
    this.arcFrame = this.arcTimer = undefined;
    for (const child of [...this.flightArcGroup.children]) {
      this.flightArcGroup.remove(child);
      this.disposeObject(child);
    }
  }

  private disposeObject(child: THREE.Object3D): void {
    if (child instanceof THREE.Mesh || child instanceof THREE.Line || child instanceof THREE.Points) {
      child.geometry.dispose();
      const materials = Array.isArray(child.material) ? child.material : [child.material];
      for (const material of materials) material.dispose();
    }
  }

  private drawFlightArc(p1: THREE.Vector3, p2: THREE.Vector3, rawP1: Vector3D, rawP2: Vector3D): void {
    this.clearFlightArc();

    // Compute elevated midpoint
    const midPointRaw = computeFlightArcMidpoint(rawP1, rawP2, 1.38);
    const midPoint = new THREE.Vector3(midPointRaw.x, midPointRaw.y, midPointRaw.z);

    // Create Quadratic Bezier curve
    const curve = new THREE.QuadraticBezierCurve3(p1, midPoint, p2);
    const points = curve.getPoints(50);
    const geometry = new THREE.BufferGeometry().setFromPoints(points);

    const material = new THREE.LineBasicMaterial({
      color: 0x00ffcc,
      transparent: true,
      opacity: 0.88,
      linewidth: 2,
    });

    const flightLine = new THREE.Line(geometry, material);
    this.flightArcGroup.add(flightLine);

    // Create a pulsing traveling photon packet along the arc
    const pulseGeo = new THREE.SphereGeometry(0.045, 12, 12);
    const pulseMat = new THREE.MeshBasicMaterial({
      color: 0xb22222,
      blending: THREE.AdditiveBlending,
    });
    const pulseMesh = new THREE.Mesh(pulseGeo, pulseMat);
    this.flightArcGroup.add(pulseMesh);

    // Animate photon along the curve during the transition
    const arcStartTime = performance.now();
    const arcDuration = this.transitionDuration;
    
    const animatePhoton = () => {
      const elapsed = performance.now() - arcStartTime;
      const progress = Math.min(1, elapsed / arcDuration);
      const point = curve.getPoint(progress);
      pulseMesh.position.copy(point);

      if (progress < 1 && this.flightArcGroup.children.includes(pulseMesh)) {
        this.arcFrame = requestAnimationFrame(animatePhoton);
      } else {
        this.arcTimer = window.setTimeout(() => this.clearFlightArc(), 3500);
      }
    };
    animatePhoton();
  }

  private updateTelemetryOverlay(data: PlanetaryMapHudData): void {
    const headingEl = this.card.querySelector('.hud-planetary-heading');
    if (headingEl) {
      headingEl.textContent = `MAPA PLANETÁRIO 3D • ${data.name.toUpperCase()}`;
    }

    const cityBadgeEl = this.card.querySelector('.hud-planetary-city-val');
    if (cityBadgeEl) {
      const statePart = data.state ? `${data.state}, ` : "";
      cityBadgeEl.textContent = `${data.name}, ${statePart}${data.country || "Terra"}`;
    }

    const coordsEl = this.card.querySelector('.hud-planetary-coords-val');
    if (coordsEl) {
      coordsEl.textContent = formatDmsCoordinates(data.latitude, data.longitude);
    }

    const timeEl = this.card.querySelector('.hud-planetary-time-val');
    if (timeEl) {
      const localTime = calculateLocalTime(data.timezone);
      timeEl.textContent = `${localTime} (${data.timezone || "UTC"})`;
    }

    const elevationEl = this.card.querySelector('.hud-planetary-elevation-val');
    if (elevationEl) {
      elevationEl.textContent = data.elevation != null ? `${Math.round(data.elevation)} m acima do mar` : "Nível do mar";
    }

    const populationEl = this.card.querySelector('.hud-planetary-population-val');
    if (populationEl) {
      populationEl.textContent = data.population != null
        ? `${Number(data.population).toLocaleString('pt-BR')} habitantes`
        : "Dados metropolitanos";
    }

    const statusPill = this.card.querySelector('.hud-planetary-status-text');
    if (statusPill) {
      if (this.previousLocation) {
        const distKm = calculateGreatCircleDistanceKm(
          this.previousLocation.latitude,
          this.previousLocation.longitude,
          data.latitude,
          data.longitude
        );
        statusPill.textContent = `Trajetória Concluída • Voo de ${distKm.toLocaleString('pt-BR')} km desde ${this.previousLocation.name}`;
      } else {
        statusPill.textContent = "Órbita Sincronizada • Alvo Travado";
      }
    }
  }

  public toggleViewMode(): void {
    this.isNightView = !this.isNightView;
    const activeTex = this.isNightView ? this.nightTexture : this.dayTexture;
    if (this.earthMesh && activeTex) {
      (this.earthMesh.material as THREE.MeshStandardMaterial).map = activeTex;
      (this.earthMesh.material as THREE.MeshStandardMaterial).needsUpdate = true;
    }
    const modeBtn = this.card.querySelector('.hud-planetary-toggle-tex-btn');
    if (modeBtn) {
      modeBtn.textContent = this.isNightView ? "☀️ Dia" : "🌙 Noite";
    }
  }

  public reCenterTarget(): void {
    if (this.googleWrap && !this.googleWrap.classList.contains('is-hidden') && this.googleIframe) {
      this.currentZoomLevel = 12; // Retorna ao zoom ideal calibrado da cidade inteira
      this.updateGoogleSatelliteUrl();
      return;
    }
    if (this.streetWrap && !this.streetWrap.classList.contains('is-hidden') && this.leafletMap) {
      this.leafletMap.setView([this.currentLocation.latitude, this.currentLocation.longitude], 12);
      return;
    }

    const targetPos = latLonToVector3(this.currentLocation.latitude, this.currentLocation.longitude, GLOBE_RADIUS);
    const targetVec = new THREE.Vector3(targetPos.x, targetPos.y, targetPos.z);
    const desiredFacing = new THREE.Vector3(0, 0, 1);
    const targetQuat = new THREE.Quaternion().setFromUnitVectors(
      targetVec.clone().normalize(),
      desiredFacing
    );

    this.startQuaternion.copy(this.earthGroup.quaternion);
    this.targetQuaternion.copy(targetQuat);
    this.transitionStartTime = performance.now();
    this.isTransitioning = true;
    this.startCameraDistance = this.camera.position.z;
    this.targetCameraDistance = 6.6;
  }

  public zoomCamera(delta: number): void {
    const newDist = Math.max(3.6, Math.min(10.5, this.camera.position.z + delta));
    this.camera.position.z = newDist;
  }

  public zoomIn(): void {
    if (this.googleWrap && !this.googleWrap.classList.contains('is-hidden') && this.googleIframe) {
      this.currentZoomLevel = Math.min(19, this.currentZoomLevel + 2);
      this.updateGoogleSatelliteUrl();
    } else if (this.streetWrap && !this.streetWrap.classList.contains('is-hidden') && this.leafletMap) {
      this.leafletMap.zoomIn(2);
    } else {
      this.zoomCamera(-1.0);
    }
  }

  public zoomOut(): void {
    if (this.googleWrap && !this.googleWrap.classList.contains('is-hidden') && this.googleIframe) {
      this.currentZoomLevel = Math.max(3, this.currentZoomLevel - 2);
      this.updateGoogleSatelliteUrl();
    } else if (this.streetWrap && !this.streetWrap.classList.contains('is-hidden') && this.leafletMap) {
      this.leafletMap.zoomOut(2);
    } else {
      this.zoomCamera(1.0);
    }
  }

  public setZoom(level: number): void {
    this.currentZoomLevel = Math.max(3, Math.min(19, level));
    if (this.googleWrap && !this.googleWrap.classList.contains('is-hidden') && this.googleIframe) {
      this.updateGoogleSatelliteUrl();
    } else if (this.streetWrap && !this.streetWrap.classList.contains('is-hidden') && this.leafletMap) {
      this.leafletMap.setZoom(this.currentZoomLevel);
    }
  }

  private updateGoogleSatelliteUrl(): void {
    if (!this.googleIframe) return;
    const queryTarget = this.currentLocation?.query || `${this.currentLocation.latitude},${this.currentLocation.longitude}`;
    this.googleIframe.src = `https://maps.google.com/maps?q=${encodeURIComponent(queryTarget)}&t=k&z=${this.currentZoomLevel}&ie=UTF8&iwloc=&output=embed`;
  }

  public showGoogleSatelliteView(): void {
    this.canvasWrap.style.display = 'none';
    if (this.streetWrap) this.streetWrap.classList.add('is-hidden');
    if (this.googleWrap) {
      this.googleWrap.classList.remove('is-hidden');
      this.updateGoogleSatelliteUrl();
    }
    const modeBtn = this.card.querySelector('.hud-planetary-toggle-mode-btn');
    if (modeBtn) {
      modeBtn.textContent = '🌐 Globo 3D';
      modeBtn.setAttribute('title', 'Retornar ao globo 3D holográfico');
    }
  }

  public showGlobeView(): void {
    if (this.googleWrap) this.googleWrap.classList.add('is-hidden');
    if (this.streetWrap) this.streetWrap.classList.add('is-hidden');
    this.canvasWrap.style.display = '';
    const modeBtn = this.card.querySelector('.hud-planetary-toggle-mode-btn');
    if (modeBtn) {
      modeBtn.textContent = '🛰️ Satélite Aqui';
      modeBtn.setAttribute('title', 'Projetar imagem de satélite do Google dentro desta janela');
    }
    this.handleResize();
  }

  public toggleSatelliteView(): void {
    const isCurrentlyGoogle = this.googleWrap && !this.googleWrap.classList.contains('is-hidden');
    if (!isCurrentlyGoogle) {
      this.showGoogleSatelliteView();
    } else {
      this.showGlobeView();
    }
  }

  public async toggleStreetView(): Promise<void> {
    this.toggleSatelliteView();
  }

  public async initLeafletMap(): Promise<void> {
    if (this.leafletMap) return;

    // Dynamically import Leaflet safely
    const L = (window as any).L || (await import('leaflet')).default || (await import('leaflet'));

    if (this.lifetime.signal.aborted || this.leafletMap) return;
    this.streetWrap.innerHTML = '';
    const mapDiv = document.createElement('div');
    mapDiv.style.width = '100%';
    mapDiv.style.height = '100%';
    this.streetWrap.appendChild(mapDiv);

    this.leafletMap = L.map(mapDiv, {
      center: [this.currentLocation.latitude, this.currentLocation.longitude],
      zoom: 15,
      zoomControl: false,
      attributionControl: false,
    });

    // 1. Esri World Imagery (High-Resolution Satellite Orthophoto)
    // 100% free, zero API key required, public CORS
    L.tileLayer(
      'https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}',
      {
        maxZoom: 19,
        subdomains: ['server', 'services'],
      }
    ).addTo(this.leafletMap);

    // 2. OpenStreetMap Street Reference / Labels Layer (Overlay for roads, street names, borders)
    L.tileLayer(
      'https://{s}.basemaps.cartocdn.com/rastertiles/voyager_only_labels/{z}/{x}/{y}{r}.png',
      {
        maxZoom: 19,
        subdomains: 'abcd',
      }
    ).addTo(this.leafletMap);

    // 3. Custom Futuristic Holographic Marker
    const icon = L.divIcon({
      className: 'hud-leaflet-pin',
      html: '<div class="hud-leaflet-pulse"></div>',
      iconSize: [14, 14],
      iconAnchor: [7, 7],
    });

    this.leafletMarker = L.marker([this.currentLocation.latitude, this.currentLocation.longitude], {
      icon,
    }).addTo(this.leafletMap);

    this.resizeTimer = window.setTimeout(() => {
      if (this.leafletMap) {
        this.leafletMap.invalidateSize();
      }
    }, 200);
  }

  public openGoogleEarth(): void {
    const lat = this.currentLocation.latitude;
    const lon = this.currentLocation.longitude;
    const query = this.currentLocation.query || `${lat},${lon}`;
    const mapsUrl = `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(query)}`;
    
    // Dispara via backend nativo para abrir diretamente no Google Chrome / Navegador padrão com dedup guard
    fetch('/api/open-external-url', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ url: mapsUrl }),
    }).then(res => {
      if (!res.ok) {
        try {
          window.open(mapsUrl, '_blank', 'noopener,noreferrer');
        } catch {}
      }
    }).catch(() => {
      try {
        window.open(mapsUrl, '_blank', 'noopener,noreferrer');
      } catch {}
    });
  }

  private setupEvents(): void {
    const canvas = this.renderer.domElement;

    // Mouse / Touch drag to spin
    const onPointerDown = (e: MouseEvent | TouchEvent) => {
      this.isPointerDown = true;
      this.userInteracting = true;
      if (this.userInteractTimeout) clearTimeout(this.userInteractTimeout);

      const clientX = 'touches' in e ? e.touches[0].clientX : e.clientX;
      const clientY = 'touches' in e ? e.touches[0].clientY : e.clientY;
      this.lastPointerX = clientX;
      this.lastPointerY = clientY;
    };

    const onPointerMove = (e: MouseEvent | TouchEvent) => {
      if (!this.isPointerDown) return;
      const clientX = 'touches' in e ? e.touches[0].clientX : e.clientX;
      const clientY = 'touches' in e ? e.touches[0].clientY : e.clientY;

      const deltaX = clientX - this.lastPointerX;
      const deltaY = clientY - this.lastPointerY;
      this.lastPointerX = clientX;
      this.lastPointerY = clientY;

      // Rotate globe according to drag
      const rotSpeed = 0.005;
      const rotY = new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0, 1, 0), deltaX * rotSpeed);
      const rotX = new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(1, 0, 0), deltaY * rotSpeed);

      this.earthGroup.quaternion.multiplyQuaternions(rotY, this.earthGroup.quaternion);
      this.earthGroup.quaternion.multiplyQuaternions(rotX, this.earthGroup.quaternion);
    };

    const onPointerUp = () => {
      this.isPointerDown = false;
      this.userInteractTimeout = window.setTimeout(() => {
        this.userInteracting = false;
      }, 5000);
    };

    const { signal } = this.lifetime;
    canvas.addEventListener('mousedown', onPointerDown, { signal });
    window.addEventListener('mousemove', onPointerMove, { signal });
    window.addEventListener('mouseup', onPointerUp, { signal });

    canvas.addEventListener('touchstart', onPointerDown, { signal, passive: true });
    window.addEventListener('touchmove', onPointerMove, { signal, passive: true });
    window.addEventListener('touchend', onPointerUp, { signal });

    // Wheel zoom
    canvas.addEventListener('wheel', (e: WheelEvent) => {
      e.preventDefault();
      this.zoomCamera(e.deltaY * 0.004);
    }, { signal, passive: false });

    // Window / Container resize
    const resizeObserver = new ResizeObserver(() => {
      this.handleResize();
    });
    resizeObserver.observe(this.canvasWrap);
    signal.addEventListener("abort", () => resizeObserver.disconnect(), { once: true });
  }

  private handleResize(): void {
    if (!this.renderer || !this.camera || !this.canvasWrap) return;
    const width = this.canvasWrap.clientWidth || 700;
    const height = this.canvasWrap.clientHeight || 420;

    this.camera.aspect = width / height;
    this.camera.updateProjectionMatrix();
    this.renderer.setSize(width, height);
  }

  private startLoop(): void {
    const loop = (now: number) => {
      if (!this.canvasWrap.isConnected) {
        this.dispose();
        if (activePlanetaryMapController === this) activePlanetaryMapController = null;
        return;
      }
      if (this.canvasWrap.style.display === "none") {
        this.animFrameId = requestAnimationFrame(loop);
        return;
      }

      // 1. Handle Slerp Transition
      if (this.isTransitioning) {
        const elapsed = now - this.transitionStartTime;
        const progress = Math.min(1, elapsed / this.transitionDuration);
        
        // EaseInOutCubic easing
        const ease = progress < 0.5
          ? 4 * progress * progress * progress
          : 1 - Math.pow(-2 * progress + 2, 3) / 2;

        this.earthGroup.quaternion.copy(this.startQuaternion).slerp(this.targetQuaternion, ease);

        // Cinematic zoom out during flight and zoom in on arrival
        const arcZoom = Math.sin(progress * Math.PI) * 0.75; // Zooms back mid-flight
        this.camera.position.z = THREE.MathUtils.lerp(this.startCameraDistance, this.targetCameraDistance, ease) + arcZoom;

        if (progress >= 1) {
          this.isTransitioning = false;
        }
      } else if (!this.userInteracting) {
        // Subtle majestic idle rotation
        this.earthGroup.quaternion.multiplyQuaternions(this.idleRotation, this.earthGroup.quaternion);
      }

      // 2. Animate Marker Radar Pulse
      if (this.pulseRingMesh) {
        const pulseCycle = (now % 1600) / 1600; // 0 to 1
        const scale = 1 + pulseCycle * 4.2;
        this.pulseRingMesh.scale.set(scale, scale, 1);
        (this.pulseRingMesh.material as THREE.MeshBasicMaterial).opacity = Math.max(0, 0.9 * (1 - pulseCycle));
      }

      if (this.pulseBeaconMesh) {
        const beaconPulse = 0.6 + 0.4 * Math.sin(now * 0.005);
        (this.pulseBeaconMesh.material as THREE.MeshBasicMaterial).opacity = beaconPulse;
      }

      // 3. Render
      this.renderer.render(this.scene, this.camera);
      this.animFrameId = requestAnimationFrame(loop);
    };

    this.animFrameId = requestAnimationFrame(loop);
  }

  public dispose(): void {
    if (this.lifetime.signal.aborted) return;
    this.lifetime.abort();
    if (this.userInteractTimeout !== null) clearTimeout(this.userInteractTimeout);
    if (this.resizeTimer !== undefined) clearTimeout(this.resizeTimer);
    this.clearFlightArc();
    this.scene.traverse(child => this.disposeObject(child));
    if (this.animFrameId !== null) {
      cancelAnimationFrame(this.animFrameId);
      this.animFrameId = null;
    }

    if (this.renderer) {
      this.renderer.dispose();
      const dom = this.renderer.domElement;
      if (dom && dom.parentElement) {
        dom.parentElement.removeChild(dom);
      }
    }

    if (this.nightTexture) this.nightTexture.dispose();
    if (this.dayTexture) this.dayTexture.dispose();

    if (this.leafletMap) {
      this.leafletMap.remove();
      this.leafletMap = null;
      this.leafletMarker = null;
    }
  }
}

// ── Singleton Global Controller ──────────────────────────────────────────────
let activePlanetaryMapController: PlanetaryMapController | null = null;
let planetaryMapExitTimer: number | null = null;

export function showHolographicPlanetaryMap(data: PlanetaryMapHudData): void {
  const container = document.getElementById("hud-media-container");
  if (!container) return;

  // CRITICAL REQUIREMENT: If the Planetary Map card is ALREADY open,
  // do NOT destroy or reopen it; smoothly update and navigate the globe in place!
  const existingCard = document.getElementById("hud-planetary-map-card");
  if (existingCard && activePlanetaryMapController) {
    if (planetaryMapExitTimer) {
      clearTimeout(planetaryMapExitTimer);
      planetaryMapExitTimer = null;
    }
    existingCard.classList.remove("is-exiting");
    activePlanetaryMapController.navigateToLocation(data);
    return;
  }

  // Otherwise, create the card
  if (planetaryMapExitTimer) {
    clearTimeout(planetaryMapExitTimer);
    planetaryMapExitTimer = null;
  }

  // Clear previous non-planetary HUDs
  const otherHuds = container.querySelectorAll(".hud-server-telemetry-card, .hud-top-ram-card, .hud-smart-home-card, .hud-music-card, .hud-image-card");
  otherHuds.forEach(el => el.remove());

  const card = document.createElement("div");
  card.id = "hud-planetary-map-card";
  card.className = "hud-server-telemetry-card hud-planetary-map-card";

  const statePart = data.state ? `${data.state}, ` : "";
  const locationLabel = `${data.name}, ${statePart}${data.country || "Terra"}`;
  const coordsLabel = formatDmsCoordinates(data.latitude, data.longitude);
  const localTime = calculateLocalTime(data.timezone);
  const elevLabel = data.elevation != null ? `${Math.round(data.elevation)} m` : "Nível do mar";
  const popLabel = data.population != null ? Number(data.population).toLocaleString('pt-BR') : "Metrópole";

  card.innerHTML = `
    <div class="hud-telemetry-grid-bg" aria-hidden="true"></div>
    <span class="hud-tech-corner tl" aria-hidden="true"></span>
    <span class="hud-tech-corner tr" aria-hidden="true"></span>
    <span class="hud-tech-corner bl" aria-hidden="true"></span>
    <span class="hud-tech-corner br" aria-hidden="true"></span>

    <div class="hud-telemetry-topbar">
      <div class="hud-telemetry-brand">
        <span class="hud-telemetry-live-dot"></span>
        <span class="hud-telemetry-heading hud-planetary-heading">MAPA PLANETÁRIO 3D • ${data.name.toUpperCase()}</span>
      </div>
      <div class="hud-telemetry-top-actions">
        <button type="button" class="hud-planetary-action-btn hud-planetary-toggle-mode-btn" title="Projetar imagem de satélite do Google dentro desta janela">🛰️ Satélite Aqui</button>
        <button type="button" class="hud-planetary-action-btn hud-planetary-zoom-in-btn" title="Aproximar zoom (+)">➕ Zoom</button>
        <button type="button" class="hud-planetary-action-btn hud-planetary-zoom-out-btn" title="Afastar zoom (-)">➖ Afastar</button>
        <button type="button" class="hud-planetary-action-btn hud-planetary-toggle-tex-btn" title="Alternar visão noturna / diurna">🌙 Noite</button>
        <button type="button" class="hud-planetary-action-btn hud-planetary-recenter-btn" title="Re-centralizar na cidade">🎯 Alvo</button>
        <button type="button" class="hud-planetary-action-btn hud-planetary-earth-btn" title="Abrir no Google Maps em nova aba externa">🚀 Nova Janela</button>
        <span class="hud-telemetry-phase-pill">ÓRBITA HOLOGRÁFICA</span>
        <button type="button" class="hud-telemetry-close-btn hud-planetary-close-btn" aria-label="Fechar mapa">×</button>
      </div>
    </div>

    <div class="hud-planetary-canvas-container">
      <div class="hud-planetary-canvas-wrap"></div>
      <div class="hud-planetary-google-wrap is-hidden">
        <iframe
          class="hud-planetary-google-iframe"
          title="Google Maps Satélite"
          loading="lazy"
          allowfullscreen
          referrerpolicy="no-referrer-when-downgrade"
        ></iframe>
      </div>
      <div class="hud-planetary-street-wrap is-hidden"></div>
      
      <!-- Floating Holographic Telemetry Badges -->
      <div class="hud-planetary-floating-overlay">
        <div class="hud-planetary-chip top-left">
          <div class="hud-chip-header">
            <span class="hud-chip-dot"></span>
            <span class="hud-chip-kicker">COORDENADAS DE ALVO</span>
          </div>
          <div class="hud-chip-body">
            <div class="hud-planetary-city-val">${locationLabel}</div>
            <div class="hud-planetary-coords-val">${coordsLabel}</div>
          </div>
        </div>

        <div class="hud-planetary-chip top-right">
          <div class="hud-chip-header">
            <span class="hud-chip-dot yellow"></span>
            <span class="hud-chip-kicker">HORA LOCAL & FUSO</span>
          </div>
          <div class="hud-chip-body">
            <div class="hud-planetary-time-val">${localTime} (${data.timezone || "UTC"})</div>
            <div class="hud-chip-sub">Sincronizado via Open-Meteo</div>
          </div>
        </div>

        <div class="hud-planetary-chip bottom-left">
          <div class="hud-chip-header">
            <span class="hud-chip-dot cyan"></span>
            <span class="hud-chip-kicker">GEOMETRIA & RELEVO</span>
          </div>
          <div class="hud-chip-body">
            <div class="hud-planetary-meta-row">
              <span>Altitude:</span>
              <strong class="hud-planetary-elevation-val">${elevLabel}</strong>
            </div>
            <div class="hud-planetary-meta-row">
              <span>População:</span>
              <strong class="hud-planetary-population-val">${popLabel}</strong>
            </div>
          </div>
        </div>

        <div class="hud-planetary-nav-hint">
          <span>Arraste para girar • Role para zoom • Clique no Alvo para centralizar</span>
        </div>
      </div>
    </div>

    <div class="hud-telemetry-bottombar">
      <div class="hud-smart-status-wrap">
        <span class="hud-smart-pulse-dot" style="background: #00ffcc;"></span>
        <span class="hud-planetary-status-text">Órbita Sincronizada • Alvo Travado</span>
      </div>
      <span class="hud-telemetry-sig">ULTRON NEURAL // PLANET-HUD</span>
    </div>
  `;

  // Attach Button Handlers
  const closeBtn = card.querySelector(".hud-planetary-close-btn");
  if (closeBtn) {
    closeBtn.addEventListener("click", () => closeHolographicPlanetaryMap());
  }

  const toggleModeBtn = card.querySelector(".hud-planetary-toggle-mode-btn");
  if (toggleModeBtn) {
    toggleModeBtn.addEventListener("click", () => activePlanetaryMapController?.toggleSatelliteView());
  }

  const zoomInBtn = card.querySelector(".hud-planetary-zoom-in-btn");
  if (zoomInBtn) {
    zoomInBtn.addEventListener("click", () => activePlanetaryMapController?.zoomIn());
  }

  const zoomOutBtn = card.querySelector(".hud-planetary-zoom-out-btn");
  if (zoomOutBtn) {
    zoomOutBtn.addEventListener("click", () => activePlanetaryMapController?.zoomOut());
  }

  const toggleTexBtn = card.querySelector(".hud-planetary-toggle-tex-btn");
  if (toggleTexBtn) {
    toggleTexBtn.addEventListener("click", () => activePlanetaryMapController?.toggleViewMode());
  }

  const recenterBtn = card.querySelector(".hud-planetary-recenter-btn");
  if (recenterBtn) {
    recenterBtn.addEventListener("click", () => activePlanetaryMapController?.reCenterTarget());
  }

  const earthBtn = card.querySelector(".hud-planetary-earth-btn");
  if (earthBtn) {
    earthBtn.addEventListener("click", () => activePlanetaryMapController?.openGoogleEarth());
  }

  container.appendChild(card);

  // Initialize Three.js Controller
  activePlanetaryMapController = new PlanetaryMapController(card, data);

  if (data.mode === "satellite") {
    activePlanetaryMapController.showGoogleSatelliteView();
  } else if (data.mode === "external") {
    // Backend já acionou abertura no navegador com dedup guard; evita abertura redundante
  } else if (data.mode === "night") {
    activePlanetaryMapController.toggleViewMode();
  }
}

export function closeHolographicPlanetaryMap(): void {
  const card = document.getElementById("hud-planetary-map-card");
  if (!card) return;

  card.classList.add("is-exiting");

  if (activePlanetaryMapController) {
    activePlanetaryMapController.dispose();
    activePlanetaryMapController = null;
  }

  if (planetaryMapExitTimer) clearTimeout(planetaryMapExitTimer);
  planetaryMapExitTimer = window.setTimeout(() => {
    card.remove();
    planetaryMapExitTimer = null;
  }, 500);
}

export function adjustPlanetaryMapZoom(action: string, zoomLevel?: number): void {
  if (!activePlanetaryMapController) return;
  if (zoomLevel != null) {
    activePlanetaryMapController.setZoom(zoomLevel);
    return;
  }
  const act = (action || "in").toLowerCase();
  if (act === "zoom_in" || act === "in") {
    activePlanetaryMapController.zoomIn();
  } else if (act === "zoom_out" || act === "out") {
    activePlanetaryMapController.zoomOut();
  } else if (act === "zoom_city" || act === "city") {
    activePlanetaryMapController.setZoom(12);
  } else if (act === "zoom_street" || act === "street") {
    activePlanetaryMapController.setZoom(16);
  }
}
