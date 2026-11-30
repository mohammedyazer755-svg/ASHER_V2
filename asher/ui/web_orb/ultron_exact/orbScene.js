import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { EffectComposer } from "three/addons/postprocessing/EffectComposer.js";
import { RenderPass } from "three/addons/postprocessing/RenderPass.js";
import { UnrealBloomPass } from "three/addons/postprocessing/UnrealBloomPass.js";
import { ShaderPass } from "three/addons/postprocessing/ShaderPass.js";
import { OutputPass } from "three/addons/postprocessing/OutputPass.js";
import { createPresentationEnvelope } from "../motion.js";

                              
                                                                        
                                                       
                                                                              
                               
                 
                  
                    
                  
 

const HOME_POSITION = new THREE.Vector3(0, 0.5, 5.5);
const MIN_DISTANCE = 0.6;
const MAX_DISTANCE = 40;

export function createOrbScene(container             )              {
  const width = Math.max(1, container.clientWidth);
  const height = Math.max(1, container.clientHeight);

  // ——— SCENE ———
  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(55, width / height, 0.1, 500);
  camera.position.copy(HOME_POSITION);

  const renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: false });
  renderer.setSize(width, height);
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.5));
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 0.72;
  container.appendChild(renderer.domElement);

  const onContextLost = (event) => {
    event.preventDefault();
    console.warn("WebGL context lost event received");
    if (window._bridge && typeof window._bridge.rendererError === "function") {
      window._bridge.rendererError("WebGL context lost");
    }
  };
  const onContextRestored = () => {
    console.info("WebGL context restored");
    onResize();
  };
  renderer.domElement.addEventListener("webglcontextlost", onContextLost, false);
  renderer.domElement.addEventListener("webglcontextrestored", onContextRestored, false);

  // ——— POST PROCESSING ———
  const composer = new EffectComposer(renderer);
  composer.addPass(new RenderPass(scene, camera));

  const bloom = new UnrealBloomPass(
    new THREE.Vector2(width, height),
    0.46, // Match the idle envelope from the first frame.
    0.4, // radius
    0.2, // threshold
  );
  composer.addPass(bloom);

  // Chromatic aberration + color grade shader
  const chromaticShader = {
    uniforms: {
      tDiffuse: { value: null },
      uTime: { value: 0 },
      uIntensity: { value: 0.003 },
    },
    vertexShader: `
      varying vec2 vUv;
      void main() {
        vUv = uv;
        gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
      }
    `,
    fragmentShader: `
      uniform sampler2D tDiffuse;
      uniform float uTime;
      uniform float uIntensity;
      varying vec2 vUv;
      void main() {
        vec2 dir = vUv - vec2(0.5);
        float d = length(dir);
        float offset = uIntensity * d;
        // Stable chromatic response without high-frequency flicker
        float flicker = 1.0;
        vec4 cr = texture2D(tDiffuse, vUv + dir * offset);
        vec4 cg = texture2D(tDiffuse, vUv);
        vec4 cb = texture2D(tDiffuse, vUv - dir * offset * 0.5);
        gl_FragColor = vec4(cr.r, cg.g * 1.05, cb.b * 0.6, 1.0) * flicker;
        // ASHER electric-blue remap. Same ULTRON shader behavior;
        // only the RGB identity changes.
        gl_FragColor.rgb = mix(gl_FragColor.rgb, gl_FragColor.rgb * vec3(0.60, 0.78, 1.22), 0.3);
      }
    `,
  };
  const chromaticPass = new ShaderPass(chromaticShader);
  composer.addPass(chromaticPass);
  // Map the combined HDR bloom to display range instead of clipping to white.
  composer.addPass(new OutputPass());

  // Controls
  const controls = new OrbitControls(camera, renderer.domElement);
  controls.enableDamping = true;
  controls.dampingFactor = 0.04;
  controls.minDistance = MIN_DISTANCE;
  controls.maxDistance = MAX_DISTANCE;
  controls.zoomSpeed = 1.4;
  controls.enablePan = false;

  // ——— COLORS ———
  const C_BRIGHT = 0x4f9dff;
  const C_MID = 0x2367d1;
  const C_DIM = 0x123f8a;
  const C_FAINT = 0x081d3d;
  const C_HOT = 0xaed5ff;

  // ——— ORB ROOT ———
  // Every part of the orb (shells, core, orbiting debris, text, dust, rings)
  // lives under this group.
  const orbGroup = new THREE.Group();
  orbGroup.position.y = 0.12;
  scene.add(orbGroup);

  // ——— MATERIAL HELPERS ———
  function lineMat(color        , opacity = 1) {
    return new THREE.LineBasicMaterial({
      color,
      transparent: true,
      opacity,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
    });
  }

  // ——— UTILITY: Create ring at latitude ———
  function latRing(radius        , lat        , segs = 120) {
    const r = radius * Math.cos(lat);
    const y = radius * Math.sin(lat);
    const pts                  = [];
    for (let i = 0; i <= segs; i++) {
      const a = (i / segs) * Math.PI * 2;
      pts.push(new THREE.Vector3(r * Math.cos(a), y, r * Math.sin(a)));
    }
    return new THREE.BufferGeometry().setFromPoints(pts);
  }

  // ——— UTILITY: Create meridian ———
  function meridian(radius        , lon        , segs = 120) {
    const pts                  = [];
    for (let i = 0; i <= segs; i++) {
      const lat = (i / segs) * Math.PI - Math.PI / 2;
      pts.push(
        new THREE.Vector3(
          radius * Math.cos(lat) * Math.cos(lon),
          radius * Math.sin(lat),
          radius * Math.cos(lat) * Math.sin(lon),
        ),
      );
    }
    return new THREE.BufferGeometry().setFromPoints(pts);
  }

  // ═══════════════════════════════════════════════
  // LAYER 1: OUTER SHELL — dense wireframe grid
  // ═══════════════════════════════════════════════
  const outerShell = new THREE.Group();
  const R1 = 2.0;

  // Dense latitude rings (30+)
  for (let i = -15; i <= 15; i++) {
    const lat = (i / 15) * (Math.PI / 2) * 0.95;
    const opacity = i % 3 === 0 ? 0.5 : 0.12;
    const color = i % 3 === 0 ? C_MID : C_FAINT;
    outerShell.add(new THREE.Line(latRing(R1, lat), lineMat(color, opacity)));
  }

  // Dense meridians (24)
  for (let i = 0; i < 24; i++) {
    const lon = (i / 24) * Math.PI * 2;
    const isMajor = i % 6 === 0;
    outerShell.add(
      new THREE.Line(
        meridian(R1, lon),
        lineMat(isMajor ? C_MID : C_FAINT, isMajor ? 0.6 : 0.1),
      ),
    );
  }

  // 4 bright cross meridians (the "plus" shape) — wide bands
  const CROSS_LINES = 18;
  const CROSS_SPREAD = 0.25; // radians total width
  for (let i = 0; i < 4; i++) {
    const lon = (i / 4) * Math.PI * 2;
    for (let j = 0; j < CROSS_LINES; j++) {
      const t = (j / (CROSS_LINES - 1)) * 2 - 1; // -1 to 1
      const offset = (t * CROSS_SPREAD) / 2;
      const falloff = 1 - Math.abs(t) * 0.7; // brighter at center, dimmer at edges
      const opacity = 0.85 * falloff;
      const color = Math.abs(t) < 0.3 ? C_BRIGHT : C_MID;
      outerShell.add(
        new THREE.Line(meridian(R1, lon + offset, 200), lineMat(color, opacity)),
      );
    }
  }

  // Bright equator band — wide
  const EQ_LINES = 20;
  const EQ_SPREAD = 0.35;
  for (let j = 0; j < EQ_LINES; j++) {
    const t = (j / (EQ_LINES - 1)) * 2 - 1;
    const offset = (t * EQ_SPREAD) / 2;
    const falloff = 1 - Math.abs(t) * 0.65;
    const opacity = 0.8 * falloff;
    const color = Math.abs(t) < 0.3 ? C_BRIGHT : C_MID;
    outerShell.add(
      new THREE.Line(latRing(R1, offset, 200), lineMat(color, opacity)),
    );
  }

  orbGroup.add(outerShell);

  // ═══════════════════════════════════════════════
  // LAYER 2: GRID PANELS on the sphere surface
  // ═══════════════════════════════════════════════
  const panelGroup = new THREE.Group();

  function createSpherePanel(
    latCenter        ,
    lonCenter        ,
    latSpan        ,
    lonSpan        ,
    radius        ,
    divisions = 4,
  ) {
    const group = new THREE.Group();
    const mat = lineMat(C_DIM, 0.25);

    // horizontal lines
    for (let i = 0; i <= divisions; i++) {
      const lat = latCenter - latSpan / 2 + (i / divisions) * latSpan;
      const pts                  = [];
      for (let j = 0; j <= divisions * 4; j++) {
        const lon = lonCenter - lonSpan / 2 + (j / (divisions * 4)) * lonSpan;
        pts.push(
          new THREE.Vector3(
            radius * Math.cos(lat) * Math.cos(lon),
            radius * Math.sin(lat),
            radius * Math.cos(lat) * Math.sin(lon),
          ),
        );
      }
      group.add(new THREE.Line(new THREE.BufferGeometry().setFromPoints(pts), mat));
    }

    // vertical lines
    for (let j = 0; j <= divisions; j++) {
      const lon = lonCenter - lonSpan / 2 + (j / divisions) * lonSpan;
      const pts                  = [];
      for (let i = 0; i <= divisions * 4; i++) {
        const lat = latCenter - latSpan / 2 + (i / (divisions * 4)) * latSpan;
        pts.push(
          new THREE.Vector3(
            radius * Math.cos(lat) * Math.cos(lon),
            radius * Math.sin(lat),
            radius * Math.cos(lat) * Math.sin(lon),
          ),
        );
      }
      group.add(new THREE.Line(new THREE.BufferGeometry().setFromPoints(pts), mat));
    }

    return group;
  }

  // Scatter panels across the sphere
  for (let i = 0; i < 30; i++) {
    const lat = (Math.random() - 0.5) * Math.PI * 0.8;
    const lon = Math.random() * Math.PI * 2;
    const size = 0.15 + Math.random() * 0.25;
    const panel = createSpherePanel(
      lat,
      lon,
      size,
      size,
      R1 + 0.01,
      3 + Math.floor(Math.random() * 3),
    );
    panelGroup.add(panel);
  }
  orbGroup.add(panelGroup);

  // ═══════════════════════════════════════════════
  // LAYER 3: SECONDARY SHELL — offset, partial arcs
  // ═══════════════════════════════════════════════
  const shell2 = new THREE.Group();
  const R2 = 2.12;

  // Partial arcs at random latitudes
  for (let i = 0; i < 16; i++) {
    const lat = (Math.random() - 0.5) * Math.PI * 0.85;
    const startLon = Math.random() * Math.PI * 2;
    const arcLen = 0.3 + Math.random() * 1.2;
    const pts                  = [];
    const segs = 60;
    const r = R2 * Math.cos(lat);
    const y = R2 * Math.sin(lat);
    for (let j = 0; j <= segs; j++) {
      const a = startLon + (j / segs) * arcLen;
      pts.push(new THREE.Vector3(r * Math.cos(a), y, r * Math.sin(a)));
    }
    shell2.add(
      new THREE.Line(
        new THREE.BufferGeometry().setFromPoints(pts),
        lineMat(C_MID, 0.2 + Math.random() * 0.3),
      ),
    );
  }

  // Partial meridian arcs
  for (let i = 0; i < 12; i++) {
    const lon = Math.random() * Math.PI * 2;
    const startLat = (Math.random() - 0.5) * Math.PI * 0.8;
    const arcLen = 0.3 + Math.random() * 0.8;
    const pts                  = [];
    const segs = 40;
    for (let j = 0; j <= segs; j++) {
      const lat = startLat + (j / segs) * arcLen;
      pts.push(
        new THREE.Vector3(
          R2 * Math.cos(lat) * Math.cos(lon),
          R2 * Math.sin(lat),
          R2 * Math.cos(lat) * Math.sin(lon),
        ),
      );
    }
    shell2.add(
      new THREE.Line(
        new THREE.BufferGeometry().setFromPoints(pts),
        lineMat(C_DIM, 0.15 + Math.random() * 0.2),
      ),
    );
  }
  orbGroup.add(shell2);

  // ═══════════════════════════════════════════════
  // LAYER 4: INNER CORE — spiral geodesic
  // ═══════════════════════════════════════════════
  const innerCore = new THREE.Group();
  const R3 = 0.9;

  // Dense spirals
  for (let s = 0; s < 8; s++) {
    const pts                  = [];
    const turns = 3 + Math.random() * 2;
    const segs = 300;
    const phase = (s / 8) * Math.PI * 2;
    for (let i = 0; i <= segs; i++) {
      const t = i / segs;
      const lat = t * Math.PI - Math.PI / 2;
      const lon = t * turns * Math.PI * 2 + phase;
      pts.push(
        new THREE.Vector3(
          R3 * Math.cos(lat) * Math.cos(lon),
          R3 * Math.sin(lat),
          R3 * Math.cos(lat) * Math.sin(lon),
        ),
      );
    }
    innerCore.add(
      new THREE.Line(
        new THREE.BufferGeometry().setFromPoints(pts),
        lineMat(C_BRIGHT, 0.3 + Math.random() * 0.2),
      ),
    );
  }

  // Inner latitude rings
  for (let i = -6; i <= 6; i++) {
    const lat = (i / 6) * (Math.PI / 2) * 0.9;
    innerCore.add(new THREE.Line(latRing(R3, lat, 80), lineMat(C_DIM, 0.2)));
  }

  // Inner meridians
  for (let i = 0; i < 12; i++) {
    const lon = (i / 12) * Math.PI * 2;
    innerCore.add(new THREE.Line(meridian(R3, lon, 80), lineMat(C_DIM, 0.15)));
  }

  orbGroup.add(innerCore);

  // ═══════════════════════════════════════════════
  // LAYER 5: INNERMOST CORE — bright hot center
  // ═══════════════════════════════════════════════
  const coreR = 0.25;

  // Icosahedron wireframe core
  const icoGeo = new THREE.IcosahedronGeometry(coreR, 1);
  const icoEdges = new THREE.EdgesGeometry(icoGeo);
  const icoWireMat = lineMat(C_HOT, 0.9);
  const icoWire = new THREE.LineSegments(icoEdges, icoWireMat);
  orbGroup.add(icoWire);

  // Glowing center sphere — subtle, see-through
  const coreSphereMat = new THREE.MeshBasicMaterial({
    color: C_HOT,
    transparent: true,
    opacity: 0.15,
    blending: THREE.AdditiveBlending,
  });
  const coreSphere = new THREE.Mesh(new THREE.SphereGeometry(0.15, 16, 16), coreSphereMat);
  orbGroup.add(coreSphere);

  // Larger faint glow — very subtle
  const glowSphereMat = new THREE.MeshBasicMaterial({
    color: C_MID,
    transparent: true,
    opacity: 0.04,
    blending: THREE.AdditiveBlending,
  });
  const glowSphere = new THREE.Mesh(new THREE.SphereGeometry(0.5, 16, 16), glowSphereMat);
  orbGroup.add(glowSphere);

  // ═══════════════════════════════════════════════
  // CODE TEXT — tiny, dense, scattered
  // ═══════════════════════════════════════════════
  const codeSnippets = [
    "sys.init()", "0xFF3A", "malloc()", ">> SCAN", "void*", "ACK",
    "SYNC OK", "ptr_ref", "exec()", "hash256", "::bind", "core.0",
    "01101001", "10110100", ">>> RDY", "HEAP 4K", "TCP/SYN",
    "mutex.lk", "IRQ 0x7", "DMA xfer", "REG EAX", "FAULT 0",
    "kernel.d", "pipe |>", "chmod +x", "fork()", "SIGTERM",
    "eth0: UP", "AES-256", "RSA 4096", "TLS 1.3", "HTTP/2",
    "latency", "200 OK", "PATCH /", "fn main", "use std",
    "impl Orb", "async {}", "spawn()", "arc::new", ".unwrap",
  ];

                         
                
                  
              
                  
   

  function makeTextSprite(text        , size = 0.08) {
    const c = document.createElement("canvas");
    c.width = 256;
    c.height = 32;
    const ctx = c.getContext("2d") ;
    ctx.font = "bold 14px Courier New";
    const alpha = 0.35 + Math.random() * 0.55;
    ctx.fillStyle = `rgba(${(60 + Math.random() * 50) | 0}, ${(120 + Math.random() * 50) | 0}, 255, ${alpha})`;
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText(text, 128, 16);
    const tex = new THREE.CanvasTexture(c);
    tex.minFilter = THREE.LinearFilter;
    const s = new THREE.Sprite(
      new THREE.SpriteMaterial({
        map: tex,
        transparent: true,
        blending: THREE.AdditiveBlending,
        depthWrite: false,
      }),
    );
    s.scale.set(size * 5, size * 0.7, 1);
    return s;
  }

  function scatterText(count        , sizeFn              , rFn              , speedScale                  ) {
    const group = new THREE.Group();
    for (let i = 0; i < count; i++) {
      const sp = makeTextSprite(
        codeSnippets[Math.floor(Math.random() * codeSnippets.length)],
        sizeFn(),
      );
      const phi = Math.acos(2 * Math.random() - 1);
      const theta = Math.random() * Math.PI * 2;
      const r = rFn();
      sp.position.set(
        r * Math.sin(phi) * Math.cos(theta),
        r * Math.cos(phi),
        r * Math.sin(phi) * Math.sin(theta),
      );
      sp.userData = {
        phi,
        theta,
        r,
        speed:
          (speedScale[0] + Math.random() * speedScale[1]) *
          (Math.random() > 0.5 ? 1 : -1),
      }                      ;
      group.add(sp);
    }
    return group;
  }

  // On outer sphere — dense text coverage
  const textOuter = scatterText(
    1200,
    () => 0.04 + Math.random() * 0.04,
    () => R1 + 0.03 + Math.random() * 0.08,
    [0.0002, 0.0008],
  );
  orbGroup.add(textOuter);

  // On inner core — more text
  const textInner = scatterText(
    100,
    () => 0.03 + Math.random() * 0.03,
    () => R3 + 0.02,
    [0.0005, 0.001],
  );
  orbGroup.add(textInner);

  // Floating ambient text between shells
  const textAmbient = scatterText(
    400,
    () => 0.03,
    () => R3 + 0.2 + Math.random() * (R1 - R3 - 0.3),
    [0.0003, 0.0006],
  );
  orbGroup.add(textAmbient);

  // ═══════════════════════════════════════════════
  // ORBITING DEBRIS / ROCKS
  // ═══════════════════════════════════════════════
  // Shared geometries for performance — reuse across 250 satellites
  const debrisGeos = [
    new THREE.IcosahedronGeometry(0.012, 0),
    new THREE.IcosahedronGeometry(0.02, 0),
    new THREE.IcosahedronGeometry(0.03, 1),
    new THREE.IcosahedronGeometry(0.008, 0),
    new THREE.TetrahedronGeometry(0.015, 0),
    new THREE.OctahedronGeometry(0.018, 0),
  ];
                         
                   
                  
                  
                  
                  
   
  const debris               = [];
  for (let i = 0; i < 250; i++) {
    const geo = debrisGeos[Math.floor(Math.random() * debrisGeos.length)];
    const mat = new THREE.MeshBasicMaterial({
      color: Math.random() > 0.7 ? C_BRIGHT : C_MID,
      transparent: true,
      opacity: 0.3 + Math.random() * 0.6,
      blending: THREE.AdditiveBlending,
    });
    const mesh = new THREE.Mesh(geo, mat);
    const orbitR = 1.2 + Math.random() * 4.0;
    const speed = (0.08 + Math.random() * 0.6) * (Math.random() > 0.5 ? 1 : -1);
    const tiltX = (Math.random() - 0.5) * Math.PI * 0.9;
    const tiltZ = (Math.random() - 0.5) * Math.PI * 0.5;
    const phase = Math.random() * Math.PI * 2;
    mesh.userData = { orbitR, speed, tiltX, tiltZ, phase }                      ;
    debris.push(mesh);
    orbGroup.add(mesh);

    // ~15% get a faint trailing line
    if (Math.random() > 0.85) {
      const trailPts                  = [];
      for (let j = 0; j <= 15; j++) {
        const a = -(j / 15) * 0.3;
        trailPts.push(
          new THREE.Vector3(
            orbitR * Math.cos(a + phase),
            orbitR * 0.08 * Math.sin(a * 3),
            orbitR * Math.sin(a + phase),
          ),
        );
      }
      const trail = new THREE.Line(
        new THREE.BufferGeometry().setFromPoints(trailPts),
        lineMat(C_FAINT, 0.08),
      );
      mesh.add(trail);
    }
  }

  // ═══════════════════════════════════════════════
  // DUST PARTICLES — lots of them
  // ═══════════════════════════════════════════════
  const dustCount = 2000;
  const dustBasePosition = new Float32Array(dustCount * 3);
  const dustPos = new Float32Array(dustCount * 3);
  const dustRadialDirection = new Float32Array(dustCount * 3);
  const dustSpreadAmount = new Float32Array(dustCount);
  const dustTwinklePhase = new Float32Array(dustCount);
  const dustTwinkleFrequency = new Float32Array(dustCount);
  const dustBaseBrightness = new Float32Array(dustCount);
  const dustTwinkleMultiplier = new Float32Array(dustCount);
  const dustTint = new Float32Array(dustCount);
  const dustColors = new Float32Array(dustCount * 3);

  for (let i = 0; i < dustCount; i++) {
    // Concentrate near the sphere, sparse further out
    const rr = 0.5 + Math.pow(Math.random(), 0.6) * 7;
    const theta = Math.random() * Math.PI * 2;
    const phi = Math.acos(2 * Math.random() - 1);
    const index = i * 3;
    const x = rr * Math.sin(phi) * Math.cos(theta);
    const y = rr * Math.cos(phi);
    const z = rr * Math.sin(phi) * Math.sin(theta);

    dustBasePosition[index] = dustPos[index] = x;
    dustBasePosition[index + 1] = dustPos[index + 1] = y;
    dustBasePosition[index + 2] = dustPos[index + 2] = z;
    dustRadialDirection[index] = x / rr;
    dustRadialDirection[index + 1] = y / rr;
    dustRadialDirection[index + 2] = z / rr;

    // Generate stable energy properties once. The animation loop only
    // evaluates deterministic movement and twinkle functions.
    dustSpreadAmount[i] = 1.2 + Math.pow(Math.random(), 0.7) * 4.2;
    dustTwinklePhase[i] = Math.random() * Math.PI * 2;
    dustTwinkleFrequency[i] = 0.8 + Math.random() * 1.6;
    dustBaseBrightness[i] = 0.82 + Math.random() * 0.18;
    dustTwinkleMultiplier[i] = 0.7 + Math.random() * 0.6;
    dustTint[i] = Math.pow(Math.random(), 2.2);

    const brightness = dustBaseBrightness[i];
    const tint = dustTint[i];
    dustColors[index] = brightness * (0.31 + tint * 0.37);
    dustColors[index + 1] = brightness * (0.62 + tint * 0.21);
    dustColors[index + 2] = brightness;
  }

  const dustGeo = new THREE.BufferGeometry();
  dustGeo.setAttribute("position", new THREE.Float32BufferAttribute(dustPos, 3));
  dustGeo.setAttribute("color", new THREE.Float32BufferAttribute(dustColors, 3));

  // Soft dot texture
  const dotC = document.createElement("canvas");
  dotC.width = dotC.height = 64;
  const dCtx = dotC.getContext("2d") ;
  const g = dCtx.createRadialGradient(32, 32, 0, 32, 32, 32);
  g.addColorStop(0, "rgba(100,170,255,1)");
  g.addColorStop(0.2, "rgba(45,110,235,0.6)");
  g.addColorStop(0.5, "rgba(20,65,160,0.15)");
  g.addColorStop(1, "rgba(5,25,70,0)");
  dCtx.fillStyle = g;
  dCtx.fillRect(0, 0, 64, 64);

  const dustMat = new THREE.PointsMaterial({
    map: new THREE.CanvasTexture(dotC),
    size: 0.04,
    transparent: true,
    opacity: 0.5,
    blending: THREE.AdditiveBlending,
    depthWrite: false,
    sizeAttenuation: true,
    color: 0xffffff,
    vertexColors: true,
  });
  const dustPoints = new THREE.Points(dustGeo, dustMat);
  orbGroup.add(dustPoints);

  const DUST_IDLE_TWINKLE = 0.025;
  const DUST_EXPANDED_TWINKLE = 0.24;
  const DUST_EXPANSION_RESPONSE_TIME = 0.085;
  const dustPositionAttribute = dustGeo.getAttribute("position");
  const dustColorAttribute = dustGeo.getAttribute("color");
  dustPositionAttribute.setUsage(THREE.DynamicDrawUsage);
  dustColorAttribute.setUsage(THREE.DynamicDrawUsage);
  let targetExpansion = 0;
  let displayedExpansion = 0;
  let appliedExpansion = 0;
  let lastParticleTime = 0;

  function setExpansion(value        ) {
    const number = Number(value);
    targetExpansion = Number.isFinite(number)
      ? THREE.MathUtils.clamp(number, 0, 1)
      : 0;
  }

  function getExpansion() {
    return displayedExpansion;
  }

  function updateParticleField(time        ) {
    const dt = lastParticleTime > 0
      ? THREE.MathUtils.clamp(time - lastParticleTime, 0, 0.05)
      : 1 / 60;
    lastParticleTime = time;

    const response = 1 - Math.exp(-dt / DUST_EXPANSION_RESPONSE_TIME);
    displayedExpansion += (targetExpansion - displayedExpansion) * response;
    if (Math.abs(targetExpansion - displayedExpansion) < 0.0001) {
      displayedExpansion = targetExpansion;
    }

    const positionChanged = Math.abs(displayedExpansion - appliedExpansion) > 0.000001;
    const twinkleAmount = DUST_IDLE_TWINKLE
      + (DUST_EXPANDED_TWINKLE - DUST_IDLE_TWINKLE) * displayedExpansion;

    for (let i = 0; i < dustCount; i++) {
      const index = i * 3;
      if (positionChanged) {
        const spread = dustSpreadAmount[i] * displayedExpansion;
        dustPos[index] = dustBasePosition[index] + dustRadialDirection[index] * spread;
        dustPos[index + 1] = dustBasePosition[index + 1]
          + dustRadialDirection[index + 1] * spread;
        dustPos[index + 2] = dustBasePosition[index + 2]
          + dustRadialDirection[index + 2] * spread;
      }

      const brightness = THREE.MathUtils.clamp(
        dustBaseBrightness[i]
          + Math.sin(time * dustTwinkleFrequency[i] + dustTwinklePhase[i])
            * twinkleAmount
            * dustTwinkleMultiplier[i],
        0.12,
        1.15,
      );
      const tint = dustTint[i];
      dustColors[index] = brightness * (0.31 + tint * 0.37);
      dustColors[index + 1] = brightness * (0.62 + tint * 0.21);
      dustColors[index + 2] = brightness;
    }

    if (positionChanged) {
      dustPositionAttribute.needsUpdate = true;
      appliedExpansion = displayedExpansion;
    }
    dustColorAttribute.needsUpdate = true;
  }

  // ═══════════════════════════════════════════════
  // SCANNING RINGS
  // ═══════════════════════════════════════════════
  function makeScanRing(radius        , thickness = 0.015) {
    const geo = new THREE.RingGeometry(radius - thickness, radius + thickness, 120);
    const mat = new THREE.MeshBasicMaterial({
      color: C_BRIGHT,
      transparent: true,
      opacity: 0,
      blending: THREE.AdditiveBlending,
      side: THREE.DoubleSide,
      depthWrite: false,
    });
    const mesh = new THREE.Mesh(geo, mat);
    mesh.rotation.x = Math.PI / 2;
    return mesh;
  }

  const scanRing1 = makeScanRing(R1, 0.01);
  const scanRing2 = makeScanRing(R1 * 0.7, 0.008);
  orbGroup.add(scanRing1, scanRing2);

  // ═══════════════════════════════════════════════
  // HEXAGONAL NODES — small tech details
  // ═══════════════════════════════════════════════
  for (let i = 0; i < 15; i++) {
    const phi = Math.acos(2 * Math.random() - 1);
    const theta = Math.random() * Math.PI * 2;
    const r = R1 + 0.02;
    const hexGeo = new THREE.CircleGeometry(0.03 + Math.random() * 0.02, 6);
    const hexEdges = new THREE.EdgesGeometry(hexGeo);
    const hex = new THREE.LineSegments(hexEdges, lineMat(C_MID, 0.5));
    hex.position.set(
      r * Math.sin(phi) * Math.cos(theta),
      r * Math.cos(phi),
      r * Math.sin(phi) * Math.sin(theta),
    );
    hex.lookAt(0, 0, 0);
    outerShell.add(hex);
  }

  // ═══════════════════════════════════════════════
  // CINEMATIC TILTED ORBITAL RINGS (TARGET SPEC)
  // ═══════════════════════════════════════════════
  const orbitalRingsGroup = new THREE.Group();

  // Primary prominent tilted ring (cyan & gold dual tracks at ~40 deg inclination)
  const ring1Group = new THREE.Group();
  ring1Group.rotation.x = 0.68;
  ring1Group.rotation.y = 0.22;
  ring1Group.rotation.z = -0.15;

  const R_RING1 = 2.75;
  // Outer gold track
  ring1Group.add(new THREE.Line(latRing(R_RING1, 0, 180), lineMat(0xff9500, 0.75)));
  // Mid cyan track
  ring1Group.add(new THREE.Line(latRing(R_RING1 * 0.97, 0, 180), lineMat(0x00e5ff, 0.65)));
  // Inner thin gold track
  ring1Group.add(new THREE.Line(latRing(R_RING1 * 0.94, 0, 180), lineMat(0xffb800, 0.4)));

  // Dashed accent segments along Ring 1
  for (let i = 0; i < 12; i++) {
    const startA = (i / 12) * Math.PI * 2;
    const arcLen = 0.12;
    const pts = [];
    for (let j = 0; j <= 10; j++) {
      const a = startA + (j / 10) * arcLen;
      pts.push(new THREE.Vector3(R_RING1 * 1.02 * Math.cos(a), 0, R_RING1 * 1.02 * Math.sin(a)));
    }
    const dashCol = i % 2 === 0 ? 0x00e5ff : 0xff9500;
    ring1Group.add(new THREE.Line(new THREE.BufferGeometry().setFromPoints(pts), lineMat(dashCol, 0.85)));
  }

  // Secondary orbital ring tilted at opposing angle
  const ring2Group = new THREE.Group();
  ring2Group.rotation.x = -0.52;
  ring2Group.rotation.y = -0.35;
  ring2Group.rotation.z = 0.38;

  const R_RING2 = 2.55;
  ring2Group.add(new THREE.Line(latRing(R_RING2, 0, 180), lineMat(0x00e5ff, 0.6)));
  ring2Group.add(new THREE.Line(latRing(R_RING2 * 0.96, 0, 180), lineMat(0xff8800, 0.45)));

  orbitalRingsGroup.add(ring1Group, ring2Group);
  orbGroup.add(orbitalRingsGroup);

  // ═══════════════════════════════════════════════
  // INTERTWINING BLUE & GOLD ENERGY RIBBONS
  // ═══════════════════════════════════════════════
  const ribbonGroup = new THREE.Group();
  function makeEnergyRibbon(color, p, q, rBase, turns, radius = 0.024, segs = 320) {
    const pts = [];
    for (let i = 0; i <= segs; i++) {
      const u = (i / segs) * Math.PI * 2 * turns;
      const r = rBase * (1.0 + 0.22 * Math.sin(q * u));
      const x = r * Math.sin(p * u) * Math.cos(u);
      const y = r * Math.cos(p * u) * 0.98;
      const z = r * Math.sin(p * u) * Math.sin(u);
      pts.push(new THREE.Vector3(x, y, z));
    }
    const curve = new THREE.CatmullRomCurve3(pts, true);
    const tubeGeo = new THREE.TubeGeometry(curve, 160, radius, 6, true);
    const tubeMat = new THREE.MeshBasicMaterial({
      color: color,
      transparent: true,
      opacity: 0.30,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
    });
    const tubeMesh = new THREE.Mesh(tubeGeo, tubeMat);
    const line = new THREE.Line(new THREE.BufferGeometry().setFromPoints(pts), lineMat(color, 0.45));
    tubeMesh.add(line);
    return tubeMesh;
  }

  const ribbonGold1 = makeEnergyRibbon(0xff9500, 2, 3, 1.70, 1, 0.030);
  const ribbonGold2 = makeEnergyRibbon(0xffa000, 3, 2, 1.60, 1, 0.026);
  const ribbonGold3 = makeEnergyRibbon(0xffb800, 2, 5, 1.50, 1, 0.028);
  const ribbonGold4 = makeEnergyRibbon(0xff8800, 4, 3, 1.75, 1, 0.032);
  const ribbonCyan1 = makeEnergyRibbon(0x00e5ff, 2, 5, 1.75, 1, 0.024);
  const ribbonCyan2 = makeEnergyRibbon(0x4f9dff, 3, 4, 1.45, 1, 0.024);

  ribbonGroup.add(ribbonGold1, ribbonGold2, ribbonGold3, ribbonGold4, ribbonCyan1, ribbonCyan2);
  orbGroup.add(ribbonGroup);

  // ═══════════════════════════════════════════════
  // LUMINOUS VORTEX PARTICLES (GOLD & CYAN DENSE SWARM)
  // ═══════════════════════════════════════════════
  const VORTEX_COUNT = 3200;
  const vortexPositions = new Float32Array(VORTEX_COUNT * 3);
  const vortexColors = new Float32Array(VORTEX_COUNT * 3);
  const vortexAngles = new Float32Array(VORTEX_COUNT);
  const vortexRadii = new Float32Array(VORTEX_COUNT);
  const vortexHeights = new Float32Array(VORTEX_COUNT);
  const vortexSpeeds = new Float32Array(VORTEX_COUNT);
  const vortexTypes = new Uint8Array(VORTEX_COUNT);

  for (let i = 0; i < VORTEX_COUNT; i++) {
    const isGold = i % 2 === 0;
    vortexTypes[i] = isGold ? 0 : 1;
    const theta = Math.random() * Math.PI * 2;
    vortexAngles[i] = theta;
    const r = 0.35 + Math.pow(Math.random(), 0.7) * 1.7;
    vortexRadii[i] = r;
    const h = (Math.random() - 0.5) * 2.2 * Math.sqrt(Math.max(0, 1 - (r * r) / 4.0));
    vortexHeights[i] = h;
    vortexSpeeds[i] = (0.2 + Math.random() * 0.8) * (isGold ? 1 : -0.85);

    const idx = i * 3;
    vortexPositions[idx] = r * Math.cos(theta);
    vortexPositions[idx + 1] = h;
    vortexPositions[idx + 2] = r * Math.sin(theta);

    if (isGold) {
      vortexColors[idx] = 1.0;
      vortexColors[idx + 1] = 0.58 + Math.random() * 0.22;
      vortexColors[idx + 2] = 0.05 + Math.random() * 0.15;
    } else {
      vortexColors[idx] = 0.05 + Math.random() * 0.2;
      vortexColors[idx + 1] = 0.85 + Math.random() * 0.15;
      vortexColors[idx + 2] = 1.0;
    }
  }

  const vortexGeo = new THREE.BufferGeometry();
  vortexGeo.setAttribute("position", new THREE.Float32BufferAttribute(vortexPositions, 3));
  vortexGeo.setAttribute("color", new THREE.Float32BufferAttribute(vortexColors, 3));
  const vortexMat = new THREE.PointsMaterial({
    map: new THREE.CanvasTexture(dotC),
    size: 0.045,
    transparent: true,
    opacity: 0.85,
    blending: THREE.AdditiveBlending,
    depthWrite: false,
    sizeAttenuation: true,
    vertexColors: true,
  });
  const vortexPoints = new THREE.Points(vortexGeo, vortexMat);
  orbGroup.add(vortexPoints);

  // ═══════════════════════════════════════════════
  // HOLOGRAPHIC EMITTER PEDESTAL (BASE PLATFORM)
  // ═══════════════════════════════════════════════
  const pedestalGroup = new THREE.Group();
  pedestalGroup.position.y = -1.65;

  const pedRadii = [
    { r: 2.8, col: 0x00e5ff, op: 0.5 },
    { r: 2.5, col: 0xff9500, op: 0.6 },
    { r: 2.1, col: 0x00e5ff, op: 0.45 },
    { r: 1.6, col: 0x4f9dff, op: 0.7 },
    { r: 1.1, col: 0x00e5ff, op: 0.55 },
    { r: 0.6, col: 0xff9500, op: 0.8 },
  ];
  for (const pr of pedRadii) {
    const pts = [];
    const segs = 120;
    for (let i = 0; i <= segs; i++) {
      const a = (i / segs) * Math.PI * 2;
      pts.push(new THREE.Vector3(pr.r * Math.cos(a), 0, pr.r * Math.sin(a)));
    }
    pedestalGroup.add(new THREE.Line(new THREE.BufferGeometry().setFromPoints(pts), lineMat(pr.col, pr.op)));
  }

  for (let i = 0; i < 48; i++) {
    const a = (i / 48) * Math.PI * 2;
    const isMajor = i % 4 === 0;
    const innerR = isMajor ? 2.3 : 2.45;
    const outerR = isMajor ? 2.85 : 2.75;
    const pts = [
      new THREE.Vector3(innerR * Math.cos(a), 0, innerR * Math.sin(a)),
      new THREE.Vector3(outerR * Math.cos(a), 0, outerR * Math.sin(a)),
    ];
    const col = isMajor ? 0xff9500 : 0x00e5ff;
    const op = isMajor ? 0.75 : 0.35;
    pedestalGroup.add(new THREE.Line(new THREE.BufferGeometry().setFromPoints(pts), lineMat(col, op)));
  }

  for (let i = 0; i < 16; i++) {
    const a = (i / 16) * Math.PI * 2;
    const pr = 1.6 + (i % 3) * 0.4;
    const pts = [
      new THREE.Vector3(pr * Math.cos(a), 0, pr * Math.sin(a)),
      new THREE.Vector3(pr * 0.85 * Math.cos(a), 0.75, pr * 0.85 * Math.sin(a)),
    ];
    pedestalGroup.add(new THREE.Line(new THREE.BufferGeometry().setFromPoints(pts), lineMat(0x00e5ff, 0.22)));
  }

  orbGroup.add(pedestalGroup);

  // ═══════════════════════════════════════════════
  // GESTURE / PROGRAMMATIC CAMERA CONTROL
  // ═══════════════════════════════════════════════
  const sphericalScratch = new THREE.Spherical();
  const offsetScratch = new THREE.Vector3();

  function rotateBy(deltaTheta        , deltaPhi        ) {
    offsetScratch.copy(camera.position).sub(controls.target);
    sphericalScratch.setFromVector3(offsetScratch);
    sphericalScratch.theta -= deltaTheta;
    sphericalScratch.phi = THREE.MathUtils.clamp(
      sphericalScratch.phi - deltaPhi,
      0.05,
      Math.PI - 0.05,
    );
    sphericalScratch.makeSafe();
    offsetScratch.setFromSpherical(sphericalScratch);
    camera.position.copy(controls.target).add(offsetScratch);
    camera.lookAt(controls.target);
  }

  function zoomBy(factor        ) {
    offsetScratch.copy(camera.position).sub(controls.target);
    const dist = THREE.MathUtils.clamp(
      offsetScratch.length() * factor,
      MIN_DISTANCE,
      MAX_DISTANCE,
    );
    offsetScratch.setLength(dist);
    camera.position.copy(controls.target).add(offsetScratch);
  }

  function resetView() {
    camera.position.copy(HOME_POSITION);
    controls.target.set(0, 0, 0);
    camera.lookAt(controls.target);
    controls.update();
  }

  // ═══════════════════════════════════════════════
  // ANIMATION
  // ═══════════════════════════════════════════════
  const clock = new THREE.Clock();
  let rafId = 0;
  let disposed = false;
  let renderingActive = false;
  let motionIntensity = 1;
  let assistantPhase = 'idle';
  let assistantState = 'standby';
  let elapsedTime = 0;
  let liveAudioLevel = 0.0;
  const envelope = createPresentationEnvelope();
  let lastFrameAt = 0;
  let frameCount = 0;
  let frameTimeMax = 0;
  let frameTimeTotal = 0;
  let resizeCount = 0;
  let viewportWidth = width;
  let viewportHeight = height;

  function requestStaticFrame() {
    if (disposed || !renderingActive || motionIntensity > 0 || rafId) return;
    rafId = requestAnimationFrame(() => {
      rafId = 0;
      if (!disposed && renderingActive && motionIntensity === 0) composer.render();
    });
  }

  function setActive(value) {
    const next = Boolean(value) && !disposed;
    if (next === renderingActive) return;
    renderingActive = next;
    cancelAnimationFrame(rafId);
    rafId = 0;
    if (renderingActive && !disposed) {
      lastFrameAt = 0;
      clock.start();
      if (motionIntensity > 0) rafId = requestAnimationFrame(animate);
      else requestStaticFrame();
    } else clock.stop();
  }

  function setMotion(value) {
    const next = Math.max(0, Math.min(1, Number(value) || 0));
    if (motionIntensity === next) return;
    motionIntensity = next;
    chromaticPass.uniforms.uIntensity.value = motionIntensity ? 0.003 : 0;
    if (renderingActive) {
      renderingActive = false;
      setActive(true);
    }
  }

  function setAudioLevel(level) {
    const num = Number(level);
    liveAudioLevel = Number.isFinite(num) ? Math.max(0, Math.min(1, num)) : 0.0;
  }

  function updateCoreColors() {
    if (!coreSphereMat || !glowSphereMat) return;
    if (assistantState === 'error' || assistantPhase === 'error') {
      coreSphereMat.color.setHex(0xff3322);
      glowSphereMat.color.setHex(0xff5533);
    } else {
      coreSphereMat.color.setHex(C_HOT);
      glowSphereMat.color.setHex(C_MID);
    }
  }

  function setAssistantState(value) {
    assistantState = String(value ?? 'standby').trim().toLowerCase() || 'standby';
    updateCoreColors();
    requestStaticFrame();
  }

  function setAssistantPhase(value) {
    const validPhases = ['idle', 'listening', 'thinking', 'speaking', 'working', 'error', 'paused', 'locked'];
    assistantPhase = validPhases.includes(value) ? value : 'idle';
    updateCoreColors();
    requestStaticFrame();
  }

  function animate(now) {
    if (disposed || !renderingActive || motionIntensity <= 0) return;
    rafId = requestAnimationFrame(animate);
    // Bound rendering load while speech/local inference also need the GPU.
    if (lastFrameAt && now - lastFrameAt < 1000 / 45) return;
    if (lastFrameAt) {
      const interval = now - lastFrameAt;
      frameTimeMax = Math.max(frameTimeMax, interval);
      frameTimeTotal += interval;
    }
    lastFrameAt = now;
    frameCount += 1;
    const speedMap = {
      idle: 0.35,
      listening: 0.7,
      thinking: 1.15,
      speaking: 0.9,
      working: 1.25,
      error: 0.25,
      paused: 0.15,
      locked: 0.0,
    };
    let currentKey = assistantPhase;
    if (assistantState === 'error' || assistantState === 'locked' || assistantState === 'paused') {
      currentKey = assistantState;
    }
    const speed = speedMap[currentKey] ?? speedMap[assistantPhase] ?? 0.35;
    const dt = Math.min(.05, clock.getDelta());
    const step = dt * 60 * speed * motionIntensity;
    elapsedTime += step / 60;
    const t = elapsedTime;

    // Audio envelope modulation
    const presentation = envelope.advance(assistantPhase, liveAudioLevel, dt, motionIntensity);
    const audioBoost = presentation.level * 0.25;

    // Outer shell rotation
    outerShell.rotation.y += 0.0015 * step;
    outerShell.rotation.x = Math.sin(t * 0.08) * 0.05;

    // Panel group follows shell but with slight offset
    panelGroup.rotation.y += 0.0018 * step;
    panelGroup.rotation.x = Math.sin(t * 0.08 + 0.5) * 0.04;

    // Secondary shell counter-rotates slowly
    shell2.rotation.y -= 0.001 * step;
    shell2.rotation.z = Math.sin(t * 0.12) * 0.03;

    // Inner core — opposite, faster
    innerCore.rotation.y -= 0.005 * step;
    innerCore.rotation.z += 0.002 * step;
    innerCore.rotation.x = Math.cos(t * 0.1) * 0.08;

    // Innermost wireframe
    icoWire.rotation.x += 0.008 * step;
    icoWire.rotation.y += 0.012 * step;

    // Core pulse — smooth breathing modulated by audio, no abrupt flash or blackout
    const breathe = Math.sin(t * 1.2) * 0.015 * motionIntensity;
    const coreScale = presentation.coreScale + breathe;
    coreSphere.scale.setScalar(coreScale);
    coreSphereMat.opacity = presentation.coreOpacity;
    glowSphere.scale.setScalar(1.0 + breathe * 0.6 + audioBoost * 0.3);
    glowSphereMat.opacity = presentation.glowOpacity;
    icoWire.scale.setScalar(1.0 + breathe * 0.4);
    icoWireMat.opacity = Math.min(0.85, 0.45 + breathe * 0.1);

    // Debris orbits
    debris.forEach((d) => {
      const u = d.userData               ;
      const a = t * u.speed + u.phase;
      d.position.set(
        u.orbitR * Math.cos(a) * Math.cos(u.tiltX),
        u.orbitR * Math.sin(u.tiltX) * Math.sin(a * 0.8) + Math.sin(a * 0.3 + u.tiltZ) * 0.2,
        u.orbitR * Math.sin(a) * Math.cos(u.tiltZ),
      );
      d.rotation.x += 0.015 * step;
      d.rotation.z += 0.01 * step;
    });

    // Text drift
    const driftGroups                          = [
      [textOuter, 1],
      [textInner, 2],
      [textAmbient, 1.2],
    ];
    for (const [group, mult] of driftGroups) {
      group.children.forEach((sp) => {
        const u = sp.userData               ;
        u.theta += u.speed * mult * step;
        sp.position.set(
          u.r * Math.sin(u.phi) * Math.cos(u.theta),
          u.r * Math.cos(u.phi),
          u.r * Math.sin(u.phi) * Math.sin(u.theta),
        );
      });
    }

    // Scan rings sweeping
    const scanY1 = Math.sin(t * 0.4) * R1;
    scanRing1.position.y = scanY1;
    const scanS1 = Math.sqrt(Math.max(0, R1 * R1 - scanY1 * scanY1)) / R1;
    scanRing1.scale.set(scanS1, scanS1, 1);
    (scanRing1.material                           ).opacity = 0.2 * scanS1;

    const scanY2 = Math.sin(t * 0.6 + 2) * R3;
    scanRing2.position.y = scanY2;
    const scanS2 = Math.sqrt(Math.max(0, R3 * R3 - scanY2 * scanY2)) / R3;
    scanRing2.scale.set(scanS2, scanS2, 1);
    (scanRing2.material                           ).opacity = 0.15 * scanS2;

    // Dust movement and glitter use immutable origins plus the absolute,
    // continuously smoothed expansion value.
    updateParticleField(t);

    // Dust rotation
    dustPoints.rotation.y += 0.0002 * step;

    // Luminous vortex particle swirl & oscillation
    const vPos = vortexGeo.attributes.position.array;
    for (let i = 0; i < VORTEX_COUNT; i++) {
      vortexAngles[i] += vortexSpeeds[i] * 0.015 * step;
      const ang = vortexAngles[i];
      const r = vortexRadii[i] * (1.0 + 0.08 * Math.sin(t * 1.5 + i));
      const idx = i * 3;
      vPos[idx] = r * Math.cos(ang);
      vPos[idx + 1] = vortexHeights[i] + 0.12 * Math.sin(t * 2.0 + ang * 2.0);
      vPos[idx + 2] = r * Math.sin(ang);
    }
    vortexGeo.attributes.position.needsUpdate = true;

    // Tilted orbital rings rotation
    ring1Group.rotation.z += 0.0016 * step;
    ring2Group.rotation.y -= 0.0014 * step;

    // Energy ribbons rotation & undulation dynamically modulated by audio
    ribbonGroup.rotation.y += (0.003 + audioBoost * 0.008) * step;
    ribbonGroup.rotation.x = Math.sin(t * 0.2) * 0.08;
    ribbonGroup.rotation.z = Math.cos(t * 0.15) * (0.06 + audioBoost * 0.04);

    // Dynamic particle swarm size modulation
    if (vortexMat) {
      vortexMat.size = 0.045 + audioBoost * 0.035;
    }

    // Holographic pedestal subtle rotation
    pedestalGroup.rotation.y += 0.0005 * step;

    // Fixed brightness per state, smoothly transitioned; no audio bloom pulse.
    bloom.strength = presentation.bloom;

    // Update chromatic aberration time
    chromaticPass.uniforms.uTime.value = t;

    controls.update();
    composer.render();
  }

  // Rendering starts only after Python and document visibility allow it.

  // ——— RESIZE ———
  function onResize() {
    const w = Math.max(1, container.clientWidth);
    const h = Math.max(1, container.clientHeight);
    if (w === viewportWidth && h === viewportHeight) return;
    viewportWidth = w; viewportHeight = h; resizeCount += 1;
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
    renderer.setSize(w, h);
    composer.setSize(w, h);
    // Resizing reallocates the canvas even when animation is disabled.
    requestStaticFrame();
  }
  window.addEventListener("resize", onResize);
  const resizeObserver = new ResizeObserver(onResize);
  resizeObserver.observe(container);

  // ——— CLEANUP ———
  function dispose() {
    if (disposed) return;
    disposed = true;
    cancelAnimationFrame(rafId);
    window.removeEventListener("resize", onResize);
    resizeObserver.disconnect();
    controls.dispose();
    renderer.domElement.removeEventListener("webglcontextlost", onContextLost);
    renderer.domElement.removeEventListener("webglcontextrestored", onContextRestored);
    scene.traverse((obj) => {
      const mesh = obj              ;
      if (mesh.geometry) mesh.geometry.dispose();
      const mats = Array.isArray(mesh.material) ? mesh.material : [mesh.material];
      for (const mat of mats) {
        if (!mat) continue;
        const anyMat = mat                                            ;
        anyMat.map?.dispose();
        mat.dispose();
      }
    });
    // Exactly-once disposal of postprocessing passes
    const disposedPasses = new Set();
    if (composer && composer.passes) {
      for (const pass of composer.passes) {
        if (pass && typeof pass.dispose === "function" && !disposedPasses.has(pass) && pass !== composer) {
          disposedPasses.add(pass);
          try { pass.dispose(); } catch (_) {}
        }
      }
    }
    if (bloom && typeof bloom.dispose === "function" && !disposedPasses.has(bloom)) {
      disposedPasses.add(bloom);
      try { bloom.dispose(); } catch (_) {}
    }
    composer.dispose();
    renderer.dispose();
    renderer.domElement.remove();
  }

  return {
    diagnostics: () => Object.freeze({frameCount, frameTimeMax,
      meanFrameTime: frameCount > 1 ? frameTimeTotal / (frameCount - 1) : 0,
      resizeCount, bloom: bloom.strength, renderingActive, motionIntensity,
      pixelRatio: renderer.getPixelRatio()}),
    setActive,
    setMotion,
    setAssistantPhase,
    setAssistantState,
    setAudioLevel,
    rotateBy,
    setExpansion,
    getExpansion,
    zoomBy,
    zoomIn: () => zoomBy(0.65),
    zoomOut: () => zoomBy(1.55),
    resetView,
    dispose,
  };
}
