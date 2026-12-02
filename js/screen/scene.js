// Complete 3D Windlesham Study scene builder, lighting, live shaders (fireplace flame,
// raindrops-on-glass, exterior rain, floating dust motes, volumetric light shafts, pipe smoke),
// and AgX + soft UnrealBloom + cinema film grain/vignette EffectComposer post-processing.

import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { RGBELoader } from 'three/addons/loaders/RGBELoader.js';
import { EffectComposer } from 'three/addons/postprocessing/EffectComposer.js';
import { RenderPass } from 'three/addons/postprocessing/RenderPass.js';
import { UnrealBloomPass } from 'three/addons/postprocessing/UnrealBloomPass.js';
import { ShaderPass } from 'three/addons/postprocessing/ShaderPass.js';
import { OutputPass } from 'three/addons/postprocessing/OutputPass.js';

import { ActorController } from './actors.js';
import { CameraDirector } from './cameras.js';

// Subtle cinema vignette + 2.5% animated 35mm film grain shader (§4)
const CinemaPostShader = {
  uniforms: {
    tDiffuse: { value: null },
    uTime: { value: 0 },
    uGrain: { value: 0.024 },
    uVignette: { value: 0.32 },
  },
  vertexShader: /* glsl */ `
    varying vec2 vUv;
    void main() {
      vUv = uv;
      gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
    }
  `,
  fragmentShader: /* glsl */ `
    uniform sampler2D tDiffuse;
    uniform float uTime;
    uniform float uGrain;
    uniform float uVignette;
    varying vec2 vUv;

    float hash(vec2 p) {
      return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453123);
    }

    void main() {
      vec4 col = texture2D(tDiffuse, vUv);
      // Warm-dark cinema vignette
      vec2 d = (vUv - 0.5) * vec2(1.45, 1.15);
      float vig = 1.0 - smoothstep(0.42, 1.18, length(d)) * uVignette;
      col.rgb *= vig;
      // Fine 35mm film grain
      float g = (hash(vUv * 820.0 + fract(uTime * 17.3)) - 0.5) * uGrain;
      col.rgb += g;
      gl_FragColor = col;
    }
  `,
};

// Live animated fireplace flame shader (smooth procedural dancing amber-gold fire!)
const FlameShader = {
  uniforms: {
    uTime: { value: 0 },
  },
  vertexShader: /* glsl */ `
    varying vec2 vUv;
    uniform float uTime;
    void main() {
      vUv = uv;
      vec3 p = position;
      float sway = sin(uTime * 5.2 + p.y * 7.5 + p.x * 4.0) * 0.045 * uv.y;
      p.x += sway;
      gl_Position = projectionMatrix * modelViewMatrix * vec4(p, 1.0);
    }
  `,
  fragmentShader: /* glsl */ `
    uniform float uTime;
    varying vec2 vUv;

    float hash(vec2 p) {
      return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453);
    }
    float noise(vec2 p) {
      vec2 i = floor(p);
      vec2 f = fract(p);
      vec2 u = f * f * (3.0 - 2.0 * f);
      return mix(
        mix(hash(i + vec2(0.0, 0.0)), hash(i + vec2(1.0, 0.0)), u.x),
        mix(hash(i + vec2(0.0, 1.0)), hash(i + vec2(1.0, 1.0)), u.x),
        u.y
      );
    }
    float fbm(vec2 p) {
      float v = 0.0;
      float a = 0.5;
      for (int i = 0; i < 4; i++) {
        v += a * noise(p);
        p *= 2.04;
        a *= 0.5;
      }
      return v;
    }

    void main() {
      vec2 uv = vUv;
      float n = fbm(vec2(uv.x * 3.8, uv.y * 2.6 - uTime * 2.6));
      float shape = sin(uv.x * 3.14159) * (1.0 - smoothstep(0.15, 0.98, uv.y));
      float mask = smoothstep(0.24, 0.72, shape + (n - 0.42) * 0.65);
      vec3 colHot = vec3(1.0, 0.90, 0.52);
      vec3 colMid = vec3(1.0, 0.42, 0.06);
      vec3 colTip = vec3(0.65, 0.09, 0.01);
      vec3 col = mix(colTip, colMid, smoothstep(0.0, 0.55, mask));
      col = mix(col, colHot, smoothstep(0.58, 0.95, mask * (1.0 - uv.y * 0.7)));
      float alpha = mask * 0.92;
      if (alpha < 0.02) discard;
      gl_FragColor = vec4(col * 1.6, alpha);
    }
  `,
};

// Live animated vertical raindrops-sliding-down-glass shader for the rainy Sussex study window!
const RainGlassShader = {
  uniforms: {
    uTime: { value: 0 },
  },
  vertexShader: /* glsl */ `
    varying vec2 vUv;
    void main() {
      vUv = uv;
      gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
    }
  `,
  fragmentShader: /* glsl */ `
    uniform float uTime;
    varying vec2 vUv;

    float hash(vec2 p) {
      return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453);
    }

    float dropLayer(vec2 uv, float cols, float speed) {
      vec2 grid = vec2(cols, cols * 0.36);
      vec2 st = uv * grid;
      float colId = floor(st.x);
      float colRand = hash(vec2(colId, 13.7));
      // Slide cleanly DOWNWARD (increasing st.y moves fixed cell downward in vUv.y!)
      st.y += uTime * speed * (0.65 + 0.65 * colRand) + colRand * 12.0;
      vec2 cell = floor(st);
      vec2 f = fract(st) - 0.5;
      float r = hash(cell);
      float xOff = (r - 0.5) * 0.48 + sin(st.y * 2.0 + r * 6.28) * 0.05;
      // Sleek vertical droplet bead (narrow horizontally, elongated vertically!)
      vec2 dp = (f - vec2(xOff, -0.22)) * vec2(5.2, 2.2);
      float bead = smoothstep(0.28, 0.04, length(dp));
      // Delicate slender wet trail above the bead
      float trail = smoothstep(0.055, 0.008, abs(f.x - xOff))
                  * smoothstep(-0.22, -0.05, f.y)
                  * smoothstep(0.48, -0.05, f.y) * 0.42;
      return max(bead, trail) * step(0.42, r);
    }

    void main() {
      float d1 = dropLayer(vUv, 26.0, 0.48);
      float d2 = dropLayer(vUv + vec2(0.41, 0.23), 42.0, 0.32);
      float drops = clamp(d1 + d2 * 0.65, 0.0, 1.0);
      vec3 baseGlass = vec3(0.06, 0.11, 0.20);
      vec3 dropGlow = vec3(0.54, 0.72, 0.94);
      vec3 col = mix(baseGlass, dropGlow, drops);
      float alpha = 0.10 + drops * 0.36;
      gl_FragColor = vec4(col, alpha);
    }
  `,
};

function makeSoftCircleTexture() {
  const c = document.createElement('canvas');
  c.width = 64;
  c.height = 64;
  const ctx = c.getContext('2d');
  const g = ctx.createRadialGradient(32, 32, 2, 32, 32, 30);
  g.addColorStop(0.0, 'rgba(255, 255, 255, 1.0)');
  g.addColorStop(0.42, 'rgba(255, 255, 255, 0.55)');
  g.addColorStop(1.0, 'rgba(255, 255, 255, 0.0)');
  ctx.fillStyle = g;
  ctx.fillRect(0, 0, 64, 64);
  const tex = new THREE.CanvasTexture(c);
  tex.needsUpdate = true;
  return tex;
}

export class StudyScene {
  constructor(container, { quality = 'high', onLoadProgress, onReady, onCutFade } = {}) {
    this.container = container;
    this.quality = quality;
    this.onLoadProgress = onLoadProgress || (() => {});
    this.onReady = onReady || (() => {});
    this.onCutFade = onCutFade || (() => {});

    this.scene = new THREE.Scene();
    this.scene.background = new THREE.Color(0x060911);
    this.scene.fog = new THREE.FogExp2(0x090c14, 0.042);

    this.camera = new THREE.PerspectiveCamera(38, window.innerWidth / window.innerHeight, 0.08, 45);

    this.renderer = new THREE.WebGLRenderer({
      antialias: true,
      powerPreference: 'high-performance',
    });
    this.renderer.setSize(window.innerWidth, window.innerHeight);
    this.renderer.outputColorSpace = THREE.SRGBColorSpace;
    this.renderer.toneMapping = THREE.AgXToneMapping;
    this.renderer.toneMappingExposure = 1.08;
    this.renderer.shadowMap.enabled = true;
    this.renderer.shadowMap.type = THREE.PCFSoftShadowMap;
    this.container.appendChild(this.renderer.domElement);

    // Post-processing composer (used in High quality; bypassed cleanly in Low quality for 60fps!)
    this.composer = new EffectComposer(this.renderer);
    this.composer.addPass(new RenderPass(this.scene, this.camera));
    this.bloomPass = new UnrealBloomPass(
      new THREE.Vector2(window.innerWidth, window.innerHeight),
      0.34, // gentle warm bloom on fire & lamp
      0.55,
      0.78
    );
    this.composer.addPass(this.bloomPass);
    this.composer.addPass(new OutputPass());
    this.cinemaPass = new ShaderPass(CinemaPostShader);
    this.composer.addPass(this.cinemaPass);

    this.cameraDirector = new CameraDirector(this.camera, { onCutFade: this.onCutFade });

    this.actors = { D: null, I: null };
    this.activeSpeaker = null;
    this.time = 0;
    this.pipeSmokeEnabled = false;
    this._customUpdate = null;

    this._setupLights();
    this._setupAtmosphere();
    this.setQuality(quality);

    window.addEventListener('resize', () => this._onResize());
    this._clock = new THREE.Clock();
    this._loaded = false;

    this._loadAllAssets();
    this._animate();
  }

  _setupLights() {
    // Soft low ambient floor so warm fire vs cool moonlight chiaroscuro dominates!
    const hemi = new THREE.HemisphereLight(0x3a5278, 0x26150b, 0.42);
    this.scene.add(hemi);

    // 1. WARM CRACKLING FIREPLACE KEY LIGHT (center-back hearth at (0, 0.65, -2.15))
    this.fireLight = new THREE.PointLight(0xff8432, 11.5, 9.5, 1.5);
    this.fireLight.position.set(0.0, 0.72, -2.02);
    this.fireLight.castShadow = true;
    this.fireLight.shadow.mapSize.set(1024, 1024);
    this.fireLight.shadow.bias = -0.0012;
    this.fireLight.shadow.radius = 3.5;
    this.scene.add(this.fireLight);

    // Warm frontal hearth fill-bounce illuminating both seated faces richly in golden firelight!
    this.warmBounceD = new THREE.SpotLight(0xff9848, 8.5, 6.5, Math.PI / 3.2, 0.65, 1.4);
    this.warmBounceD.position.set(0.15, 1.32, 0.75);
    this.warmBounceD.target.position.set(-1.02, 1.15, -0.42);
    this.scene.add(this.warmBounceD, this.warmBounceD.target);

    this.warmBounceI = new THREE.SpotLight(0xffa45a, 7.5, 6.5, Math.PI / 3.2, 0.65, 1.4);
    this.warmBounceI.position.set(-0.15, 1.32, 0.75);
    this.warmBounceI.target.position.set(1.02, 1.15, -0.42);
    this.scene.add(this.warmBounceI, this.warmBounceI.target);

    // 2. COOL MOONLIGHT DIRECTIONAL LIGHT streaming through the rainy right window (+X -> -X!)
    this.moonLight = new THREE.DirectionalLight(0x6fa2ff, 1.95);
    this.moonLight.position.set(6.8, 3.6, 0.8);
    this.moonLight.target.position.set(-0.5, 0.8, -0.4);
    this.moonLight.castShadow = true;
    this.moonLight.shadow.mapSize.set(1024, 1024);
    this.moonLight.shadow.camera.near = 1.0;
    this.moonLight.shadow.camera.far = 16.0;
    this.moonLight.shadow.camera.left = -4.2;
    this.moonLight.shadow.camera.right = 4.2;
    this.moonLight.shadow.camera.top = 3.8;
    this.moonLight.shadow.camera.bottom = -1.5;
    this.moonLight.shadow.bias = -0.001;
    this.scene.add(this.moonLight, this.moonLight.target);

    // 3. EMERALD-WARM BANKER'S LAMP LIGHT on left writing desk (tight radius so it warms desk without tinting Doyle's face green!)
    this.lampLight = new THREE.PointLight(0x74d878, 1.45, 2.5, 2.0);
    this.lampLight.position.set(-2.30, 1.08, -0.18);
    this.scene.add(this.lampLight);

    // 4. Subtle cool exterior moonlight illuminating the Windlesham house facade during intro!
    this.extMoon = new THREE.DirectionalLight(0x5584cc, 1.45);
    this.extMoon.position.set(15.0, 9.0, 5.0);
    this.extMoon.target.position.set(3.2, 2.0, -0.2);
    this.scene.add(this.extMoon, this.extMoon.target);
  }

  _setupAtmosphere() {
    // 1. Live Dancing Fireplace Flame Planes (3 crossed planes at hearth (0, 0.48, -2.42))
    this.flameMat = new THREE.ShaderMaterial({
      uniforms: THREE.UniformsUtils.clone(FlameShader.uniforms),
      vertexShader: FlameShader.vertexShader,
      fragmentShader: FlameShader.fragmentShader,
      transparent: true,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
      side: THREE.DoubleSide,
    });
    const flameGroup = new THREE.Group();
    flameGroup.position.set(0.0, 0.56, -2.42);
    for (const [ox, oz, ry, sc] of [
      [0.0, 0.0, 0.0, 1.0],
      [-0.14, 0.04, 0.42, 0.78],
      [0.14, 0.03, -0.38, 0.82],
    ]) {
      const m = new THREE.Mesh(new THREE.PlaneGeometry(0.62 * sc, 0.72 * sc, 8, 8), this.flameMat);
      m.position.set(ox, 0, oz);
      m.rotation.y = ry;
      flameGroup.add(m);
    }
    this.scene.add(flameGroup);

    // Soft circular particle sprite texture (turns harsh square WebGL points into organic fire embers, dust & wispy pipe smoke!)
    const softDot = makeSoftCircleTexture();

    // 2. Rising Glowing Fireplace Sparks (55 ember particles)
    const sparkCount = 55;
    const sparkPos = new Float32Array(sparkCount * 3);
    this._sparkSeeds = new Float32Array(sparkCount * 3);
    for (let i = 0; i < sparkCount; i++) {
      this._sparkSeeds[i * 3 + 0] = (Math.random() - 0.5) * 0.65;
      this._sparkSeeds[i * 3 + 1] = Math.random();
      this._sparkSeeds[i * 3 + 2] = (Math.random() - 0.5) * 0.28;
    }
    const sparkGeo = new THREE.BufferGeometry();
    sparkGeo.setAttribute('position', new THREE.BufferAttribute(sparkPos, 3));
    const sparkMat = new THREE.PointsMaterial({
      color: 0xffa842,
      map: softDot,
      size: 0.036,
      transparent: true,
      opacity: 0.85,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
    });
    this.sparks = new THREE.Points(sparkGeo, sparkMat);
    this.sparks.position.set(0.0, 0.25, -2.40);
    this.scene.add(this.sparks);

    // 3. Floating Golden Dust Motes inside the warm study
    const dustCount = 110;
    const dustPos = new Float32Array(dustCount * 3);
    this._dustBase = new Float32Array(dustCount * 3);
    for (let i = 0; i < dustCount; i++) {
      const x = (Math.random() - 0.5) * 5.2;
      const y = 0.4 + Math.random() * 2.6;
      const z = -2.1 + Math.random() * 3.8;
      dustPos[i * 3] = this._dustBase[i * 3] = x;
      dustPos[i * 3 + 1] = this._dustBase[i * 3 + 1] = y;
      dustPos[i * 3 + 2] = this._dustBase[i * 3 + 2] = z;
    }
    const dustGeo = new THREE.BufferGeometry();
    dustGeo.setAttribute('position', new THREE.BufferAttribute(dustPos, 3));
    const dustMat = new THREE.PointsMaterial({
      color: 0xf4cf8e,
      map: softDot,
      size: 0.024,
      transparent: true,
      opacity: 0.28,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
    });
    this.dustMotes = new THREE.Points(dustGeo, dustMat);
    this.scene.add(this.dustMotes);

    // 4. Exterior Falling Rain Streaks outside right window (visible in study & 12s intro!)
    const rainCount = 450;
    const rainPos = new Float32Array(rainCount * 6); // line segments
    this._rainDrops = [];
    for (let i = 0; i < rainCount; i++) {
      this._rainDrops.push({
        x: 3.35 + Math.random() * 9.5,
        y: Math.random() * 7.2,
        z: -5.5 + Math.random() * 11.0,
        spd: 7.5 + Math.random() * 3.5,
      });
    }
    const rainGeo = new THREE.BufferGeometry();
    rainGeo.setAttribute('position', new THREE.BufferAttribute(rainPos, 3));
    const rainMat = new THREE.LineBasicMaterial({
      color: 0x8bb4e8,
      transparent: true,
      opacity: 0.28,
    });
    this.exteriorRain = new THREE.LineSegments(rainGeo, rainMat);
    this.scene.add(this.exteriorRain);

    // 5. Soft Feathered Volumetric God-Ray Shafts slanting in from the moonlit rainy window (zero hard plane edges!)
    const rayCanvas = document.createElement('canvas');
    rayCanvas.width = 128;
    rayCanvas.height = 256;
    const rctx = rayCanvas.getContext('2d');
    const rgX = rctx.createLinearGradient(0, 0, 128, 0);
    rgX.addColorStop(0.0, 'rgba(130, 178, 255, 0.0)');
    rgX.addColorStop(0.5, 'rgba(130, 178, 255, 1.0)');
    rgX.addColorStop(1.0, 'rgba(130, 178, 255, 0.0)');
    rctx.fillStyle = rgX;
    rctx.fillRect(0, 0, 128, 256);
    rctx.globalCompositeOperation = 'destination-in';
    const rgY = rctx.createLinearGradient(0, 0, 0, 256);
    rgY.addColorStop(0.0, 'rgba(255, 255, 255, 0.0)');
    rgY.addColorStop(0.25, 'rgba(255, 255, 255, 0.85)');
    rgY.addColorStop(0.75, 'rgba(255, 255, 255, 0.55)');
    rgY.addColorStop(1.0, 'rgba(255, 255, 255, 0.0)');
    rctx.fillStyle = rgY;
    rctx.fillRect(0, 0, 128, 256);
    const rayTex = new THREE.CanvasTexture(rayCanvas);

    const rayGeo = new THREE.PlaneGeometry(1.85, 3.05);
    const rayMat = new THREE.MeshBasicMaterial({
      color: 0x76a6ec,
      map: rayTex,
      transparent: true,
      opacity: 0.085,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
      side: THREE.DoubleSide,
    });
    for (let i = 0; i < 3; i++) {
      const ray = new THREE.Mesh(rayGeo, rayMat);
      ray.position.set(2.05 - i * 0.32, 1.65 - i * 0.14, -0.22 + (i - 1) * 0.42);
      ray.rotation.set(0, Math.PI * 0.5, -0.45);
      this.scene.add(ray);
    }

    // 6. Doyle Pipe Smoke Puffs (subtle, boosted during Finale!)
    const smokeCount = 26;
    const smokePos = new Float32Array(smokeCount * 3);
    this._smokeAges = new Float32Array(smokeCount);
    for (let i = 0; i < smokeCount; i++) this._smokeAges[i] = Math.random();
    const smokeGeo = new THREE.BufferGeometry();
    smokeGeo.setAttribute('position', new THREE.BufferAttribute(smokePos, 3));
    this.pipeSmokeMat = new THREE.PointsMaterial({
      color: 0xd8dce4,
      map: softDot,
      size: 0.14,
      transparent: true,
      opacity: 0.0,
      depthWrite: false,
    });
    this.pipeSmoke = new THREE.Points(smokeGeo, this.pipeSmokeMat);
    this.pipeSmoke.position.set(-1.12, 1.00, -0.10);
    this.scene.add(this.pipeSmoke);
  }

  async _loadAllAssets() {
    const gltfLoader = new GLTFLoader();
    const rgbeLoader = new RGBELoader();

    const loadGLB = (url, weightStart, weightSpan) =>
      new Promise((resolve, reject) => {
        gltfLoader.load(
          url,
          (gltf) => {
            this.onLoadProgress(weightStart + weightSpan);
            resolve(gltf);
          },
          (xhr) => {
            if (xhr.total) {
              this.onLoadProgress(weightStart + (xhr.loaded / xhr.total) * weightSpan);
            }
          },
          reject
        );
      });

    try {
      // Load subtle fireplace HDRI for realistic brass/leather/eye reflections
      rgbeLoader.load(
        './assets/hdri/fireplace_1k.hdr',
        (hdrTex) => {
          hdrTex.mapping = THREE.EquirectangularReflectionMapping;
          const pmrem = new THREE.PMREMGenerator(this.renderer);
          const envRT = pmrem.fromEquirectangular(hdrTex);
          this.scene.environment = envRT.texture;
          this.scene.environmentIntensity = 0.28;
          hdrTex.dispose();
          pmrem.dispose();
        },
        undefined,
        () => {}
      );

      // Load study + both characters in parallel!
      const [studyGltf, doyleGltf, interviewerGltf] = await Promise.all([
        loadGLB('./assets/study.glb', 0.0, 0.30),
        loadGLB('./assets/doyle.glb', 0.30, 0.42),
        loadGLB('./assets/interviewer.glb', 0.72, 0.28),
      ]);

      // Add Windlesham Study & upgrade Window_RainGlass with live animated rain shader!
      this.studyRoot = studyGltf.scene;
      this.rainGlassMat = new THREE.ShaderMaterial({
        uniforms: THREE.UniformsUtils.clone(RainGlassShader.uniforms),
        vertexShader: RainGlassShader.vertexShader,
        fragmentShader: RainGlassShader.fragmentShader,
        transparent: true,
        depthWrite: false,
        side: THREE.DoubleSide,
      });

      this.studyRoot.traverse((obj) => {
        if (obj.isMesh) {
          obj.receiveShadow = true;
          if (!obj.name.startsWith('Wall_') && !obj.name.startsWith('Study_Floor') && !obj.name.startsWith('Ext_')) {
            obj.castShadow = true;
          }
          if (obj.name === 'Window_RainGlass') {
            obj.material = this.rainGlassMat;
            obj.castShadow = false;
            obj.receiveShadow = false;
          }
        }
      });
      this.scene.add(this.studyRoot);

      // Place Doyle & Interviewer seated precisely in their tufted Chesterfield armchairs!
      const doylePos = new THREE.Vector3(-1.02, 0.0, -0.42);
      const interPos = new THREE.Vector3(1.02, 0.0, -0.42);
      const wideCamPos = this.cameraDirector.getShot('WIDE').pos;

      this.actors.D = new ActorController('D', doyleGltf, {
        position: doylePos,
        rotationY: THREE.MathUtils.degToRad(36),
        partnerWorldPos: interPos,
        cameraWorldPos: wideCamPos,
      });
      this.actors.I = new ActorController('I', interviewerGltf, {
        position: interPos,
        rotationY: THREE.MathUtils.degToRad(-36),
        partnerWorldPos: doylePos,
        cameraWorldPos: wideCamPos,
      });

      this.scene.add(this.actors.D.root);
      this.scene.add(this.actors.I.root);

      this._loaded = true;
      this.onLoadProgress(1.0);
      this.onReady();
    } catch (err) {
      console.error('Failed to load 3D study assets:', err);
    }
  }

  setQuality(mode) {
    this.quality = mode === 'low' ? 'low' : 'high';
    const dpr = this.quality === 'high' ? Math.min(window.devicePixelRatio || 1, 1.5) : 1.0;
    this.renderer.setPixelRatio(dpr);
    this.composer.setPixelRatio(dpr);
    this.renderer.shadowMap.enabled = true;
    this.fireLight.castShadow = true;
    this.moonLight.castShadow = (this.quality === 'high');
    this.exteriorRain.visible = true;
    this.dustMotes.visible = (this.quality === 'high');
  }

  setCustomUpdate(fn) {
    this._customUpdate = fn;
  }

  setPipeSmoke(enabled) {
    this.pipeSmokeEnabled = Boolean(enabled);
  }

  setSpeaker(role, wordCount = 15, lineNumber = 0) {
    this.activeSpeaker = role;
    if (this.actors.D) this.actors.D.setSpeaking(role === 'D', lineNumber);
    if (this.actors.I) this.actors.I.setSpeaking(role === 'I', lineNumber);
    this.cameraDirector.onSpeakerChange(role, wordCount);
  }

  setVoiceLevel(role, v) {
    const actor = this.actors[role];
    if (actor) actor.setVoiceLevel(v);
  }

  onText(role, text) {
    const actor = this.actors[role];
    if (actor) actor.onTextUpdate(text);
  }

  onSpokenWord(role, word) {
    const actor = this.actors[role];
    if (actor) actor.pushSpokenWord(word);
  }

  setCamera(shotName) {
    if (shotName === 'WIDE') {
      this.activeSpeaker = null;
      if (this.actors.D) this.actors.D.setSpeaking(false);
      if (this.actors.I) this.actors.I.setSpeaking(false);
    }
    this.cameraDirector.goToShot(shotName);
  }

  _onResize() {
    const w = window.innerWidth;
    const h = window.innerHeight;
    this.camera.aspect = w / h;
    this.camera.updateProjectionMatrix();
    this.renderer.setSize(w, h);
    this.composer.setSize(w, h);
  }

  _updateAtmosphere(dt) {
    const t = this.time;

    // Flickering warm fireplace light & shader
    if (this.flameMat) this.flameMat.uniforms.uTime.value = t;
    if (this.rainGlassMat) this.rainGlassMat.uniforms.uTime.value = t;
    const flick = 1.0 + 0.12 * Math.sin(t * 7.3) + 0.08 * Math.sin(t * 13.7) + 0.05 * Math.cos(t * 21.1);
    this.fireLight.intensity = 11.2 * flick;
    this.warmBounceD.intensity = 8.4 * (0.94 + 0.06 * flick);
    this.warmBounceI.intensity = 7.4 * (0.94 + 0.06 * flick);

    // Rising fireplace ember sparks
    const spArr = this.sparks.geometry.attributes.position.array;
    for (let i = 0; i < this._sparkSeeds.length / 3; i++) {
      const sx = this._sparkSeeds[i * 3];
      const phase = (this._sparkSeeds[i * 3 + 1] + t * 0.36) % 1.0;
      const sz = this._sparkSeeds[i * 3 + 2];
      spArr[i * 3] = sx + Math.sin(t * 3.5 + i) * 0.06 * phase;
      spArr[i * 3 + 1] = phase * 0.92;
      spArr[i * 3 + 2] = sz + Math.cos(t * 2.8 + i) * 0.04 * phase;
    }
    this.sparks.geometry.attributes.position.needsUpdate = true;

    // Floating dust motes
    if (this.dustMotes.visible) {
      const dm = this.dustMotes.geometry.attributes.position.array;
      for (let i = 0; i < dm.length / 3; i++) {
        dm[i * 3] = this._dustBase[i * 3] + Math.sin(t * 0.25 + i) * 0.08;
        dm[i * 3 + 1] = this._dustBase[i * 3 + 1] + Math.cos(t * 0.19 + i * 1.3) * 0.06;
      }
      this.dustMotes.geometry.attributes.position.needsUpdate = true;
    }

    // Falling exterior rain lines
    const rArr = this.exteriorRain.geometry.attributes.position.array;
    for (let i = 0; i < this._rainDrops.length; i++) {
      const d = this._rainDrops[i];
      d.y -= d.spd * dt;
      d.z -= 0.9 * dt;
      if (d.y < -0.2) {
        d.y = 6.8 + Math.random() * 0.8;
        d.z = -5.5 + Math.random() * 11.0;
      }
      const idx = i * 6;
      rArr[idx] = d.x;
      rArr[idx + 1] = d.y;
      rArr[idx + 2] = d.z;
      rArr[idx + 3] = d.x - 0.03;
      rArr[idx + 4] = d.y - 0.28;
      rArr[idx + 5] = d.z - 0.04;
    }
    this.exteriorRain.geometry.attributes.position.needsUpdate = true;

    // Gentle pipe smoke wisps (super subtle during interview, richer during Finale!)
    const targetSmokeOpacity = this.pipeSmokeEnabled ? 0.26 : 0.07;
    this.pipeSmokeMat.opacity += (targetSmokeOpacity - this.pipeSmokeMat.opacity) * Math.min(1, dt * 1.8);
    if (this.pipeSmokeMat.opacity > 0.01) {
      const sm = this.pipeSmoke.geometry.attributes.position.array;
      for (let i = 0; i < this._smokeAges.length; i++) {
        this._smokeAges[i] = (this._smokeAges[i] + dt * 0.28) % 1.0;
        const a = this._smokeAges[i];
        sm[i * 3] = Math.sin(t * 1.5 + i) * 0.04 * a;
        sm[i * 3 + 1] = a * 0.42;
        sm[i * 3 + 2] = Math.cos(t * 1.2 + i) * 0.03 * a;
      }
      this.pipeSmoke.geometry.attributes.position.needsUpdate = true;
    }
  }

  _animate() {
    requestAnimationFrame(() => this._animate());
    const dt = Math.min(0.05, this._clock.getDelta());
    this.time += dt;

    this._updateAtmosphere(dt);

    if (this.actors.D) {
      this.actors.D.update(dt, this.activeSpeaker === 'I', this.camera.position);
    }
    if (this.actors.I) {
      this.actors.I.update(dt, this.activeSpeaker === 'D', this.camera.position);
    }

    if (this._customUpdate) {
      this._customUpdate(dt);
    } else {
      let eyeTarget = null;
      if (this.cameraDirector.activeShotName === 'CU_D' && this.actors.D) {
        eyeTarget = this.actors.D.getEyeWorldPosition();
      } else if (this.cameraDirector.activeShotName === 'CU_I' && this.actors.I) {
        eyeTarget = this.actors.I.getEyeWorldPosition();
      }
      this.cameraDirector.update(dt, eyeTarget);
    }

    if (this.quality === 'high') {
      this.cinemaPass.uniforms.uTime.value = this.time;
      this.composer.render();
    } else {
      this.renderer.render(this.scene, this.camera);
    }
  }
}
