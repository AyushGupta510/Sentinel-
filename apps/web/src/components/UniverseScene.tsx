"use client";

import React, { useEffect, useRef, useState } from "react";

export type InteractiveTarget = "lighthouse" | "terminal" | "tower" | "platform";

interface UniverseSceneProps {
  healthState?: string;
  mode?: "hero" | "banner" | "ambient";
  interactive?: boolean;
  onSelectObject?: (target: InteractiveTarget) => void;
  className?: string;
}

const OBJECT_LABELS: Record<InteractiveTarget, { title: string; hint: string }> = {
  lighthouse: { title: "Health Lighthouse", hint: "Click to inspect system health" },
  terminal: { title: "Agent Terminal", hint: "Click to open investigations" },
  tower: { title: "Sentinel Spire", hint: "Click to view monitoring & costs" },
  platform: { title: "Model Observatory", hint: "Click to open model intelligence" },
};

/**
 * Full-resolution interactive Three.js 2.5D/3D Sentinel Universe combining the sunset ocean
 * lighthouse with a moonlit neon skyline, floating sci-fi platforms, and clickable objects.
 * Falls back cleanly to a sharp high-res Canvas2D scene when WebGL is unavailable or
 * prefers-reduced-motion is enabled.
 */
export function UniverseScene({
  healthState = "healthy",
  mode = "ambient",
  interactive = false,
  onSelectObject,
  className = "",
}: UniverseSceneProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const stateRef = useRef(healthState);
  const onSelectRef = useRef(onSelectObject);
  const [fallback, setFallback] = useState(false);
  const [hovered, setHovered] = useState<{ id: InteractiveTarget; x: number; y: number } | null>(null);

  useEffect(() => {
    stateRef.current = healthState;
  }, [healthState]);

  useEffect(() => {
    onSelectRef.current = onSelectObject;
  }, [onSelectObject]);

  useEffect(() => {
    const container = containerRef.current;
    if (!container) return;

    const prefersReduced =
      typeof window !== "undefined" &&
      window.matchMedia &&
      window.matchMedia("(prefers-reduced-motion: reduce)").matches;

    let disposed = false;
    let rafId = 0;

    function startCanvas2D() {
      if (!container) return;
      const canvas = document.createElement("canvas");
      const W = 1280;
      const H = 720;
      canvas.width = W;
      canvas.height = H;
      canvas.className = "h-full w-full block";
      canvas.style.objectFit = "cover";
      container.innerHTML = "";
      container.appendChild(canvas);
      const ctx = canvas.getContext("2d");
      if (!ctx) return;

      const stars = Array.from({ length: 85 }, (_, i) => ({
        x: (i * 223) % W,
        y: ((i * 113) % 280) + 14,
        phase: i * 1.19,
        size: i % 9 === 0 ? 3 : 2,
      }));

      const start = performance.now();
      const render = (now: number) => {
        if (disposed) return;
        const t = prefersReduced ? 0 : (now - start) / 1000;
        const st = (stateRef.current || "healthy").toLowerCase();

        const sky = ctx.createLinearGradient(0, 0, 0, 490);
        sky.addColorStop(0.0, "#10182B");
        sky.addColorStop(0.32, "#171B38");
        sky.addColorStop(0.58, "#251B42");
        sky.addColorStop(0.78, "#7D448E");
        sky.addColorStop(0.92, "#E77B99");
        sky.addColorStop(1.0, "#FF9C61");
        ctx.fillStyle = sky;
        ctx.fillRect(0, 0, W, 490);

        for (const s of stars) {
          const a = 0.45 + 0.45 * Math.abs(Math.sin(t * 2.1 + s.phase));
          ctx.fillStyle = `rgba(245, 247, 255, ${a.toFixed(2)})`;
          ctx.fillRect(s.x, s.y, s.size, s.size);
        }

        // Setting sun + subtle halo
        const sunX = 640;
        const sunY = 445;
        const halo = ctx.createRadialGradient(sunX, sunY, 22, sunX, sunY, 155);
        halo.addColorStop(0, "rgba(255, 198, 107, 0.45)");
        halo.addColorStop(0.55, "rgba(255, 156, 97, 0.16)");
        halo.addColorStop(1, "rgba(255, 156, 97, 0)");
        ctx.fillStyle = halo;
        ctx.beginPath();
        ctx.arc(sunX, sunY, 155, 0, Math.PI * 2);
        ctx.fill();
        ctx.fillStyle = "#FFC66B";
        ctx.beginPath();
        ctx.arc(sunX, sunY, 58, 0, Math.PI * 2);
        ctx.fill();

        // Neon skyline silhouettes
        ctx.fillStyle = "#171B38";
        [140, 200, 270, 910, 980, 1060, 1140].forEach((bx, i) => {
          const bh = 90 + (i % 3) * 48;
          ctx.fillRect(bx, 490 - bh, 52, bh);
          ctx.fillStyle = i % 2 === 0 ? "#54E6D0" : "#A779EF";
          ctx.fillRect(bx + 10, 490 - bh + 18, 8, 8);
          ctx.fillRect(bx + 26, 490 - bh + 40, 8, 8);
          ctx.fillStyle = "#171B38";
        });

        // Distant mountains
        ctx.fillStyle = "#251B42";
        ctx.beginPath();
        ctx.moveTo(0, 490);
        for (let x = 0; x <= W; x += 32) {
          ctx.lineTo(x, 490 - (48 + Math.sin(x * 0.008) * 32 + Math.cos(x * 0.019) * 16));
        }
        ctx.lineTo(W, 490);
        ctx.closePath();
        ctx.fill();

        // Ocean
        const sea = ctx.createLinearGradient(0, 490, 0, H);
        sea.addColorStop(0, "#1C2147");
        sea.addColorStop(1, "#10182B");
        ctx.fillStyle = sea;
        ctx.fillRect(0, 490, W, H - 490);

        for (let y = 496; y < H; y += 8) {
          const progress = (y - 490) / (H - 490);
          const wave = Math.sin(t * 1.7 + y * 0.1) * 12;
          const w = 68 + progress * 200;
          ctx.fillStyle = progress < 0.4 ? "rgba(255,198,107,0.45)" : "rgba(231,123,153,0.22)";
          ctx.fillRect(sunX - w / 2 + wave, y, w, 3);
        }

        // Lighthouse
        const beamCol = st === "critical" ? "#ff7a99" : st === "warning" ? "#FFC66B" : "#54E6D0";
        ctx.fillStyle = "#10182B";
        ctx.fillRect(675, 452, 92, 42);
        ctx.fillStyle = "#F5F7FF";
        ctx.fillRect(708, 356, 26, 98);
        ctx.fillStyle = "#E77B99";
        ctx.fillRect(708, 384, 26, 16);
        ctx.fillRect(708, 418, 26, 16);
        ctx.fillStyle = beamCol;
        ctx.fillRect(710, 342, 22, 14);

        if (!prefersReduced) {
          rafId = requestAnimationFrame(render);
        }
      };

      rafId = requestAnimationFrame(render);
    }

    async function startThree() {
      if (prefersReduced) {
        setFallback(true);
        startCanvas2D();
        return;
      }

      try {
        const THREE = await import("three");
        if (disposed || !container) return;

        const width = Math.max(container.clientWidth || window.innerWidth || 1280, 320);
        const height = Math.max(container.clientHeight || window.innerHeight || 720, 200);

        const renderer = new THREE.WebGLRenderer({
          antialias: true,
          alpha: false,
          powerPreference: "low-power",
        });
        renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
        renderer.setSize(width, height, true);
        renderer.domElement.className = "h-full w-full block";
        renderer.domElement.style.width = "100%";
        renderer.domElement.style.height = "100%";
        renderer.outputColorSpace = THREE.SRGBColorSpace;

        container.innerHTML = "";
        container.appendChild(renderer.domElement);

        const scene = new THREE.Scene();
        scene.background = new THREE.Color("#10182B");
        scene.fog = new THREE.Fog("#171B38", 17, 42);

        const camera = new THREE.PerspectiveCamera(42, width / height, 0.1, 100);
        camera.position.set(0, 2.35, 10.8);
        camera.lookAt(0, 1.45, -8);

        // --- Unified Sunset + Moonlit Twilight Sky Shader ---
        const skyGeo = new THREE.PlaneGeometry(56, 30);
        const skyMat = new THREE.ShaderMaterial({
          depthWrite: false,
          uniforms: {
            uTime: { value: 0 },
            uTint: { value: new THREE.Color("#69D7D2") },
            uAlert: { value: 0 },
          },
          vertexShader: `
            varying vec2 vUv;
            void main() {
              vUv = uv;
              gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
            }
          `,
          fragmentShader: `
            varying vec2 vUv;
            uniform float uTime;
            uniform vec3 uTint;
            uniform float uAlert;

            void main() {
              float y = vUv.y;
              vec3 cNavy = vec3(0.063, 0.094, 0.169);   // #10182B
              vec3 cIndigo = vec3(0.090, 0.106, 0.220); // #171B38
              vec3 cPurple = vec3(0.145, 0.106, 0.259); // #251B42
              vec3 cViolet = vec3(0.655, 0.475, 0.937); // #A779EF
              vec3 cCoral = vec3(0.906, 0.482, 0.600);  // #E77B99
              vec3 cSunset = vec3(1.000, 0.612, 0.380); // #FF9C61
              vec3 cGold = vec3(1.000, 0.776, 0.420);   // #FFC66B

              vec3 col = mix(cGold, cSunset, smoothstep(0.04, 0.18, y));
              col = mix(col, cCoral, smoothstep(0.16, 0.30, y));
              col = mix(col, cViolet * 0.62, smoothstep(0.28, 0.46, y));
              col = mix(col, cPurple, smoothstep(0.42, 0.60, y));
              col = mix(col, cIndigo, smoothstep(0.58, 0.78, y));
              col = mix(col, cNavy, smoothstep(0.76, 0.98, y));

              col = mix(col, uTint, uAlert * (0.10 + 0.05 * sin(uTime * 2.4)));

              // Setting Sun
              vec2 sunUv = (vUv - vec2(0.49, 0.17)) * vec2(2.05, 1.0);
              float d = length(sunUv);
              float disk = 1.0 - smoothstep(0.10, 0.108, d);
              col += cGold * (1.0 - smoothstep(0.10, 0.28, d)) * 0.26;
              col = mix(col, mix(vec3(1.0, 0.95, 0.78), cGold, smoothstep(0.0, 0.11, d)), disk);

              // Crescent moon upper-right
              vec2 mUv = (vUv - vec2(0.80, 0.74)) * vec2(2.05, 1.0);
              float mOuter = 1.0 - smoothstep(0.055, 0.06, length(mUv));
              float mCut = 1.0 - smoothstep(0.048, 0.053, length(mUv - vec2(0.022, 0.012)));
              col = mix(col, vec3(0.92, 0.95, 1.0), clamp(mOuter - mCut, 0.0, 1.0) * 0.9);

              // Crisp twinkling starfield
              vec2 starGrid = vUv * vec2(170.0, 86.0);
              vec2 cell = floor(starGrid);
              vec2 f = fract(starGrid) - 0.5;
              float rnd = fract(sin(dot(cell, vec2(127.1, 311.7))) * 43758.5453);
              if (vUv.y > 0.48 && rnd > 0.987) {
                float tw = 0.5 + 0.5 * sin(uTime * 2.3 + rnd * 90.0);
                float mask = 1.0 - smoothstep(0.10, 0.34, length(f));
                col = mix(col, vec3(0.96, 0.98, 1.0), mask * tw * 0.92);
              }

              gl_FragColor = vec4(col, 1.0);
            }
          `,
        });
        const sky = new THREE.Mesh(skyGeo, skyMat);
        sky.position.set(0, 6.2, -22);
        scene.add(sky);

        // --- Distant Futuristic Mountains ---
        const createRidge = (z: number, color: string, heightScale: number, seed: number) => {
          const shape = new THREE.Shape();
          shape.moveTo(-28, -1);
          const steps = 42;
          for (let i = 0; i <= steps; i++) {
            const x = -28 + (56 * i) / steps;
            const h =
              (0.95 +
                Math.abs(Math.sin(i * 0.35 + seed)) * 1.9 +
                Math.abs(Math.cos(i * 0.72 + seed * 1.6)) * 0.9) *
              heightScale;
            shape.lineTo(x, h);
          }
          shape.lineTo(28, -1);
          shape.closePath();
          const mesh = new THREE.Mesh(
            new THREE.ShapeGeometry(shape),
            new THREE.MeshBasicMaterial({ color })
          );
          mesh.position.set(0, 0, z);
          return mesh;
        };
        scene.add(createRidge(-18.8, "#251B42", 1.18, 0.6));
        scene.add(createRidge(-15.8, "#171B38", 0.72, 2.3));

        // --- Neon Skyline Towers (clickable spire!) ---
        const clickableObjects: { obj: any; id: InteractiveTarget }[] = [];
        const towerGroup = new THREE.Group();
        const bMat = new THREE.MeshBasicMaterial({ color: "#141A33" });
        const winCyan = new THREE.MeshBasicMaterial({ color: "#69D7D2" });
        const winViolet = new THREE.MeshBasicMaterial({ color: "#A779EF" });
        const winGold = new THREE.MeshBasicMaterial({ color: "#FFC66B" });
        const buildings = [
          { x: -10.2, h: 3.1, w: 1.0 },
          { x: -8.6, h: 4.4, w: 1.1 },
          { x: -7.1, h: 2.6, w: 0.9 },
          { x: 6.4, h: 3.2, w: 0.95 },
          { x: 7.9, h: 4.9, w: 1.2 },
          { x: 9.6, h: 3.4, w: 1.05 },
        ];
        buildings.forEach((b, i) => {
          const box = new THREE.Mesh(new THREE.BoxGeometry(b.w, b.h, 0.8), bMat);
          box.position.set(b.x, b.h / 2, -13.5);
          const cap = new THREE.Mesh(
            new THREE.BoxGeometry(b.w + 0.08, 0.09, 0.85),
            i % 3 === 0 ? winCyan : i % 3 === 1 ? winViolet : winGold
          );
          cap.position.set(b.x, b.h + 0.04, -13.5);
          towerGroup.add(box, cap);
          // Accent windows
          for (let row = 0; row < 3; row++) {
            const wMesh = new THREE.Mesh(
              new THREE.BoxGeometry(0.18, 0.22, 0.86),
              row % 2 === 0 ? winCyan : winGold
            );
            wMesh.position.set(b.x + (row - 1) * 0.24, b.h * 0.45 + row * 0.35, -13.5);
            towerGroup.add(wMesh);
          }
          if (i === 1 || i === 4) clickableObjects.push({ obj: box, id: "tower" });
        });
        scene.add(towerGroup);

        // --- Animated Ocean ---
        const waterGeo = new THREE.PlaneGeometry(48, 28, 64, 36);
        const waterMat = new THREE.ShaderMaterial({
          uniforms: {
            uTime: { value: 0 },
            uAccent: { value: new THREE.Color("#69D7D2") },
          },
          vertexShader: `
            varying vec2 vUv;
            uniform float uTime;
            void main() {
              vUv = uv;
              vec3 p = position;
              p.z += sin(p.x * 0.55 + uTime * 1.2) * 0.065 + cos(p.y * 0.95 + uTime * 1.5) * 0.04;
              gl_Position = projectionMatrix * modelViewMatrix * vec4(p, 1.0);
            }
          `,
          fragmentShader: `
            varying vec2 vUv;
            uniform float uTime;
            uniform vec3 uAccent;
            void main() {
              vec3 deep = vec3(0.063, 0.094, 0.169);
              vec3 mid = vec3(0.115, 0.125, 0.280);
              vec3 col = mix(deep, mid, smoothstep(0.0, 1.0, vUv.y));
              float center = 0.49 + sin(vUv.y * 38.0 + uTime * 1.8) * 0.012;
              float width = 0.036 + (1.0 - vUv.y) * 0.065;
              float dist = abs(vUv.x - center);
              float ripple = smoothstep(0.32, 0.52, sin(vUv.y * 92.0 - uTime * 1.8) * 0.5 + 0.5);
              float mask = (1.0 - smoothstep(width * 0.35, width, dist)) * ripple;
              vec3 reflCol = mix(vec3(0.90, 0.52, 0.48), vec3(1.0, 0.78, 0.46), vUv.y);
              col = mix(col, reflCol, mask * 0.58);
              float glint = smoothstep(0.95, 0.99, sin(vUv.x * 130.0 + uTime) * sin(vUv.y * 85.0 - uTime * 0.7));
              col = mix(col, uAccent, glint * 0.18);
              gl_FragColor = vec4(col, 1.0);
            }
          `,
        });
        const water = new THREE.Mesh(waterGeo, waterMat);
        water.rotation.x = -Math.PI / 2;
        water.position.set(0, -0.1, -3);
        scene.add(water);

        // --- Interactive Lighthouse ---
        const lhGroup = new THREE.Group();
        const cliffMat = new THREE.MeshBasicMaterial({ color: "#10182B" });
        const cliff1 = new THREE.Mesh(new THREE.BoxGeometry(3.4, 1.05, 2.2), cliffMat);
        cliff1.position.set(0, 0.3, 0);
        const towerBody = new THREE.Mesh(
          new THREE.BoxGeometry(0.64, 2.35, 0.64),
          new THREE.MeshBasicMaterial({ color: "#EEF3FA" })
        );
        towerBody.position.set(0.2, 2.0, 0);
        const stripe1 = new THREE.Mesh(
          new THREE.BoxGeometry(0.68, 0.42, 0.68),
          new THREE.MeshBasicMaterial({ color: "#E77B99" })
        );
        stripe1.position.set(0.2, 1.7, 0);
        const stripe2 = stripe1.clone();
        stripe2.position.set(0.2, 2.55, 0);
        const lampMat = new THREE.MeshBasicMaterial({ color: "#54E6D0" });
        const lamp = new THREE.Mesh(new THREE.BoxGeometry(0.56, 0.42, 0.56), lampMat);
        lamp.position.set(0.2, 3.4, 0);
        const roof = new THREE.Mesh(
          new THREE.BoxGeometry(0.84, 0.24, 0.84),
          new THREE.MeshBasicMaterial({ color: "#251B42" })
        );
        roof.position.set(0.2, 3.72, 0);
        const beamPivot = new THREE.Group();
        beamPivot.position.set(0.2, 3.4, 0);
        const beamMat = new THREE.MeshBasicMaterial({
          color: "#54E6D0",
          transparent: true,
          opacity: 0.14,
          side: THREE.DoubleSide,
          depthWrite: false,
        });
        const beamGeo = new THREE.ConeGeometry(1.2, 9.0, 8, 1, true);
        beamGeo.rotateZ(Math.PI / 2);
        beamGeo.translate(-4.5, 0, 0);
        beamPivot.add(new THREE.Mesh(beamGeo, beamMat));
        lhGroup.add(cliff1, towerBody, stripe1, stripe2, lamp, roof, beamPivot);
        lhGroup.position.set(1.2, 0.1, -11.5);
        scene.add(lhGroup);
        clickableObjects.push({ obj: towerBody, id: "lighthouse" }, { obj: lamp, id: "lighthouse" });

        // --- Floating Sci-Fi Platform with Holographic Ring (Model Observatory) ---
        const floatGroup = new THREE.Group();
        const platBase = new THREE.Mesh(
          new THREE.BoxGeometry(2.8, 0.36, 1.4),
          new THREE.MeshBasicMaterial({ color: "#22284F" })
        );
        const platGlow = new THREE.Mesh(
          new THREE.BoxGeometry(2.6, 0.08, 1.2),
          new THREE.MeshBasicMaterial({ color: "#54E6D0" })
        );
        platGlow.position.set(0, -0.22, 0);
        const holoRing = new THREE.Mesh(
          new THREE.TorusGeometry(0.62, 0.045, 8, 32),
          new THREE.MeshBasicMaterial({ color: "#FFC66B", transparent: true, opacity: 0.85 })
        );
        holoRing.position.set(0, 0.92, 0);
        const holoCore = new THREE.Mesh(
          new THREE.OctahedronGeometry(0.28, 0),
          new THREE.MeshBasicMaterial({ color: "#A779EF", wireframe: true })
        );
        holoCore.position.set(0, 0.92, 0);
        floatGroup.add(platBase, platGlow, holoRing, holoCore);
        floatGroup.position.set(-4.2, 3.0, -8.5);
        scene.add(floatGroup);
        clickableObjects.push({ obj: platBase, id: "platform" }, { obj: holoRing, id: "platform" });

        // --- Floating Agent Terminal Node (right mid-ground) ---
        const termGroup = new THREE.Group();
        const termBase = new THREE.Mesh(
          new THREE.BoxGeometry(1.7, 0.28, 1.0),
          new THREE.MeshBasicMaterial({ color: "#1A2040" })
        );
        const termScreen = new THREE.Mesh(
          new THREE.BoxGeometry(1.2, 0.72, 0.08),
          new THREE.MeshBasicMaterial({ color: "#69D7D2", transparent: true, opacity: 0.78 })
        );
        termScreen.position.set(0, 0.56, 0);
        const termFrame = new THREE.Mesh(
          new THREE.BoxGeometry(1.32, 0.82, 0.06),
          new THREE.MeshBasicMaterial({ color: "#779CFF" })
        );
        termFrame.position.set(0, 0.56, -0.02);
        termGroup.add(termBase, termFrame, termScreen);
        termGroup.position.set(4.5, 2.2, -7.8);
        scene.add(termGroup);
        clickableObjects.push({ obj: termScreen, id: "terminal" }, { obj: termBase, id: "terminal" });

        // --- Sailboat ---
        const boat = new THREE.Group();
        boat.add(
          new THREE.Mesh(new THREE.BoxGeometry(1.05, 0.22, 0.38), new THREE.MeshBasicMaterial({ color: "#10182B" }))
        );
        const mast = new THREE.Mesh(new THREE.BoxGeometry(0.06, 0.9, 0.06), new THREE.MeshBasicMaterial({ color: "#F5F7FF" }));
        mast.position.set(0, 0.5, 0);
        const sailMain = new THREE.Mesh(new THREE.BoxGeometry(0.42, 0.6, 0.05), new THREE.MeshBasicMaterial({ color: "#FFC66B" }));
        sailMain.position.set(0.22, 0.52, 0);
        const sailSub = new THREE.Mesh(new THREE.BoxGeometry(0.28, 0.4, 0.05), new THREE.MeshBasicMaterial({ color: "#E77B99" }));
        sailSub.position.set(-0.16, 0.42, 0);
        boat.add(mast, sailMain, sailSub);
        boat.position.set(-4.2, 0.08, -6.2);
        scene.add(boat);

        // --- Subtle Particles ---
        const pCount = mode === "ambient" ? 18 : 30;
        const pPositions = new Float32Array(pCount * 3);
        const pColors = new Float32Array(pCount * 3);
        const pal = [new THREE.Color("#69D7D2"), new THREE.Color("#FFC66B"), new THREE.Color("#A779EF")];
        for (let i = 0; i < pCount; i++) {
          pPositions[i * 3] = (Math.random() - 0.5) * 20;
          pPositions[i * 3 + 1] = 0.9 + Math.random() * 6.0;
          pPositions[i * 3 + 2] = -3 - Math.random() * 11;
          const c = pal[i % pal.length];
          pColors[i * 3] = c.r;
          pColors[i * 3 + 1] = c.g;
          pColors[i * 3 + 2] = c.b;
        }
        const pGeo = new THREE.BufferGeometry();
        pGeo.setAttribute("position", new THREE.BufferAttribute(pPositions, 3));
        pGeo.setAttribute("color", new THREE.BufferAttribute(pColors, 3));
        const particles = new THREE.Points(
          pGeo,
          new THREE.PointsMaterial({ size: 0.14, vertexColors: true, transparent: true, opacity: 0.65 })
        );
        scene.add(particles);

        // Interactive Raycasting
        const raycaster = new THREE.Raycaster();
        const pointer = new THREE.Vector2();
        let targetX = 0;
        let targetY = 0;

        const onPointerMove = (e: PointerEvent) => {
          const nx = e.clientX / Math.max(window.innerWidth, 1) - 0.5;
          const ny = e.clientY / Math.max(window.innerHeight, 1) - 0.5;
          targetX = nx * 0.65;
          targetY = -ny * 0.25;

          if (!interactive) return;
          const rect = renderer.domElement.getBoundingClientRect();
          if (e.clientX < rect.left || e.clientX > rect.right || e.clientY < rect.top || e.clientY > rect.bottom) {
            setHovered(null);
            return;
          }
          pointer.x = ((e.clientX - rect.left) / rect.width) * 2 - 1;
          pointer.y = -((e.clientY - rect.top) / rect.height) * 2 + 1;
          raycaster.setFromCamera(pointer, camera);
          const hits = raycaster.intersectObjects(clickableObjects.map((c) => c.obj), false);
          if (hits.length > 0) {
            const match = clickableObjects.find((c) => c.obj === hits[0].object);
            if (match) {
              setHovered({ id: match.id, x: e.clientX - rect.left, y: e.clientY - rect.top });
              renderer.domElement.style.cursor = "pointer";
              return;
            }
          }
          setHovered(null);
          renderer.domElement.style.cursor = "default";
        };

        const onClick = (e: MouseEvent) => {
          if (!interactive || !onSelectRef.current) return;
          const rect = renderer.domElement.getBoundingClientRect();
          pointer.x = ((e.clientX - rect.left) / rect.width) * 2 - 1;
          pointer.y = -((e.clientY - rect.top) / rect.height) * 2 + 1;
          raycaster.setFromCamera(pointer, camera);
          const hits = raycaster.intersectObjects(clickableObjects.map((c) => c.obj), false);
          if (hits.length > 0) {
            const match = clickableObjects.find((c) => c.obj === hits[0].object);
            if (match) onSelectRef.current(match.id);
          }
        };

        window.addEventListener("pointermove", onPointerMove, { passive: true });
        if (interactive) {
          renderer.domElement.addEventListener("click", onClick);
        }

        const onResize = () => {
          if (!container || disposed) return;
          const w = Math.max(container.clientWidth || window.innerWidth || 1280, 320);
          const h = Math.max(container.clientHeight || window.innerHeight || 720, 200);
          camera.aspect = w / h;
          camera.updateProjectionMatrix();
          renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
          renderer.setSize(w, h, true);
        };
        window.addEventListener("resize", onResize);

        const clock = new THREE.Clock();
        const tintHealthy = new THREE.Color("#54E6D0");
        const tintWarning = new THREE.Color("#FFC66B");
        const tintCritical = new THREE.Color("#ff7092");
        const tintWorking = new THREE.Color("#779CFF");

        const animate = () => {
          if (disposed) return;
          const t = clock.getElapsedTime();
          const st = (stateRef.current || "healthy").toLowerCase();
          const targetTint =
            st === "critical" ? tintCritical : st === "warning" ? tintWarning : st === "working" ? tintWorking : tintHealthy;
          const alertLevel = st === "critical" ? 1 : st === "warning" ? 0.5 : 0;

          skyMat.uniforms.uTime.value = t;
          skyMat.uniforms.uTint.value.lerp(targetTint, 0.04);
          skyMat.uniforms.uAlert.value += (alertLevel - skyMat.uniforms.uAlert.value) * 0.04;
          waterMat.uniforms.uTime.value = t;
          waterMat.uniforms.uAccent.value.lerp(targetTint, 0.04);

          lampMat.color.lerp(targetTint, 0.05);
          beamMat.color.lerp(targetTint, 0.05);
          beamPivot.rotation.y = Math.sin(t * (st === "critical" ? 1.8 : 0.48)) * 0.6;

          // Gentle floating sci-fi platforms & hologram rotation
          floatGroup.position.y = 3.0 + Math.sin(t * 1.1) * 0.16;
          holoRing.rotation.y = t * 0.8;
          holoCore.rotation.x = t * 0.6;
          holoCore.rotation.y = t * 0.9;
          termGroup.position.y = 2.2 + Math.cos(t * 1.25) * 0.14;

          boat.position.x += 0.007;
          if (boat.position.x > 11) boat.position.x = -11;
          boat.position.y = 0.08 + Math.sin(t * 1.9) * 0.03;

          particles.position.y = Math.sin(t * 0.4) * 0.18;

          camera.position.x += (targetX - camera.position.x) * 0.03;
          camera.position.y += (2.35 + targetY - camera.position.y) * 0.03;
          camera.lookAt(0, 1.45, -8);

          renderer.render(scene, camera);
          rafId = requestAnimationFrame(animate);
        };

        rafId = requestAnimationFrame(animate);

        return () => {
          window.removeEventListener("pointermove", onPointerMove);
          window.removeEventListener("resize", onResize);
          if (interactive) renderer.domElement.removeEventListener("click", onClick);
          cancelAnimationFrame(rafId);
          scene.traverse((obj: any) => {
            if (obj.geometry) obj.geometry.dispose();
            if (obj.material) {
              if (Array.isArray(obj.material)) obj.material.forEach((m: any) => m.dispose());
              else obj.material.dispose();
            }
          });
          renderer.dispose();
        };
      } catch {
        setFallback(true);
        startCanvas2D();
      }
    }

    let cleanupThree: (() => void) | undefined;
    startThree().then((fn) => {
      cleanupThree = fn;
    });

    return () => {
      disposed = true;
      cancelAnimationFrame(rafId);
      if (cleanupThree) cleanupThree();
    };
  }, [mode, interactive]);

  return (
    <div className={`relative select-none overflow-hidden bg-[#10182B] ${className}`}>
      <div
        ref={containerRef}
        data-renderer={fallback ? "canvas2d" : "webgl"}
        className={`h-full w-full ${interactive ? "" : "pointer-events-none"}`}
        aria-hidden={!interactive}
      />
      {interactive && hovered && (
        <div
          className="pointer-events-none absolute z-20 rounded-[6px] border border-[#69D7D2] bg-[#12172E] px-3 py-1.5 text-[13px] shadow-popover"
          style={{ left: Math.max(8, hovered.x + 12), top: Math.max(8, hovered.y - 44) }}
        >
          <div className="font-semibold text-[#F5F7FF]">{OBJECT_LABELS[hovered.id].title}</div>
          <div className="text-[#69D7D2]">{OBJECT_LABELS[hovered.id].hint}</div>
        </div>
      )}
    </div>
  );
}
