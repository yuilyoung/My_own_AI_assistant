import {
  CanvasTexture,
  DirectionalLight,
  Group,
  HemisphereLight,
  Material,
  Mesh,
  MeshLambertMaterial,
  MeshBasicMaterial,
  MeshPhysicalMaterial,
  MeshStandardMaterial,
  NeutralToneMapping,
  PCFSoftShadowMap,
  PlaneGeometry,
  Scene,
  ShadowMaterial,
  SkinnedMesh,
  Texture,
  TextureLoader,
  WebGLRenderer,
} from "three";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import type { Cast3DId } from "./CastModel3D";
import { createPortraitCamera } from "./CastModel3DCamera";
import { bindCastRig, movementStyle } from "./CastModel3DRig";
import { bindFullBodyRig } from "./FullBodyRig";
import { gestureFrameRate } from "./authored-gestures";
import type { NarrationInput } from "./narration-motion";

// Window direction and white balance match each photographed environment.
const windowLight = {
  hana: { x: 2.7, color: 0xfff1df },
  isol: { x: -2.7, color: 0xfff5df },
  seorin: { x: 2.4, color: 0xeef4ff },
  doyun: { x: -2.7, color: 0xffedd8 },
  jihu: { x: -2.5, color: 0xffefdc },
  hyeonu: { x: -2.7, color: 0xffe9d3 },
} as const;

const modelUrls = import.meta.glob<string>("./models3d/*.glb", {
  query: "?url",
  import: "default",
  eager: true,
});

const physicalMaterials = new WeakMap<Group, Set<Material>>();

function applyDiffuseLighting(model: Group) {
  if (physicalMaterials.has(model)) return;
  const replacements = new Map<Material, MeshLambertMaterial>();
  function replace(material: Material) {
    if (!(material instanceof MeshStandardMaterial)) return material;
    if (material instanceof MeshPhysicalMaterial && material.transmission > 0)
      return material;
    const shared = replacements.get(material);
    if (shared) return shared;
    const diffuse = new MeshLambertMaterial({
      name: material.name,
      map: material.map,
      color: material.color,
      emissive: material.emissive,
      emissiveMap: material.emissiveMap,
      emissiveIntensity: material.emissiveIntensity,
      vertexColors: material.vertexColors,
      alphaMap: material.alphaMap,
      alphaTest: material.alphaTest,
      opacity: material.opacity,
      transparent: material.transparent,
      side: material.side,
      depthWrite: material.depthWrite,
    });
    replacements.set(material, diffuse);
    return diffuse;
  }
  model.traverse((object) => {
    if (!(object instanceof Mesh)) return;
    // The fitted eyes have a fully textured iris and a separate clear tear film.
    // The refraction pass renders the whole body a second time even when that
    // transparent shell covers just a few pixels on a software GPU.
    if (
      model.userData.companionHeight &&
      /cornea|lacrimal.?film/i.test(object.name + " " + object.geometry.name)
    ) {
      object.visible = false;
    }
    object.material = Array.isArray(object.material)
      ? object.material.map(replace)
      : replace(object.material);
  });
  physicalMaterials.set(model, new Set(replacements.keys()));
}

function disposeModel(model: Group) {
  const materials = physicalMaterials.get(model) ?? new Set<Material>();
  physicalMaterials.delete(model);
  const textures = new Set<Texture>();
  const skeletons = new Set<SkinnedMesh["skeleton"]>();
  model.traverse((object) => {
    if (!(object instanceof Mesh)) return;
    object.geometry.dispose();
    if (object instanceof SkinnedMesh) skeletons.add(object.skeleton);
    for (const material of [object.material].flat()) materials.add(material);
  });
  for (const material of materials) {
    for (const value of Object.values(material)) {
      if (value instanceof Texture) textures.add(value);
    }
    material.dispose();
  }
  for (const texture of textures) texture.dispose();
  for (const skeleton of skeletons) skeleton.dispose();
}

function softwareGL(gl: WebGLRenderingContext | WebGL2RenderingContext) {
  const info = gl.getExtension("WEBGL_debug_renderer_info");
  return (
    !!info &&
    /swiftshader|llvmpipe|softpipe|software rasterizer/i.test(
      String(gl.getParameter(info.UNMASKED_RENDERER_WEBGL)),
    )
  );
}

let rasterizedOnCpu: boolean | undefined;
function supportsHardwareAntialiasing() {
  if (rasterizedOnCpu === undefined) {
    // Multisampling is immutable once the real canvas has a context.
    const probe = document.createElement("canvas").getContext("webgl2");
    rasterizedOnCpu = !probe || softwareGL(probe);
    probe?.getExtension("WEBGL_lose_context")?.loseContext();
  }
  return !rasterizedOnCpu;
}

export function createCastStage(canvas: HTMLCanvasElement) {
  const renderer = new WebGLRenderer({
    canvas,
    alpha: true,
    antialias: supportsHardwareAntialiasing(),
  });
  let compact = softwareGL(renderer.getContext());
  let compactPixels = 288;
  let samples = 0;
  let lateFrames = 0;
  let frameWindowMs = 0;
  let comfortableFrames = 0;
  let lastResolutionChange = 0;
  renderer.setClearColor(0x000000, 0);
  renderer.toneMapping = NeutralToneMapping;
  renderer.shadowMap.enabled = !compact;
  renderer.shadowMap.type = PCFSoftShadowMap;
  const scene = new Scene();
  const shadowCanvas = document.createElement("canvas");
  shadowCanvas.width = shadowCanvas.height = 128;
  const shade = shadowCanvas.getContext("2d")!;
  const falloff = shade.createRadialGradient(64, 64, 3, 64, 64, 63);
  falloff.addColorStop(0, "rgba(62,48,38,.55)");
  falloff.addColorStop(0.48, "rgba(62,48,38,.25)");
  falloff.addColorStop(1, "rgba(62,48,38,0)");
  shade.fillStyle = falloff;
  shade.fillRect(0, 0, 128, 128);
  const floorTexture = new CanvasTexture(shadowCanvas);
  const floor = new Mesh(
    new PlaneGeometry(0.72, 0.55),
    new MeshBasicMaterial({
      map: floorTexture,
      transparent: true,
      depthWrite: false,
    }),
  );
  floor.rotation.x = -Math.PI / 2;
  floor.position.y = 0.001;
  floor.visible = false;
  const ground = new Mesh(
    new PlaneGeometry(6, 6),
    new ShadowMaterial({ color: 0x332e2b, opacity: 0.27, depthWrite: false }),
  );
  ground.rotation.x = -Math.PI / 2;
  ground.receiveShadow = true;
  ground.visible = false;
  scene.add(floor, ground);
  scene.add(new HemisphereLight(0xfffaf4, 0xd3c8bd, 1.9));
  const key = new DirectionalLight(0xfff2e4, 1.75);
  key.position.set(-2.7, 4.4, 4.0);
  key.target.position.set(0, 1.18, 0);
  key.castShadow = true;
  key.shadow.mapSize.set(512, 512);
  Object.assign(key.shadow.camera, {
    near: 0.5,
    far: 9,
    left: -1.15,
    right: 1.15,
    top: 1.1,
    bottom: -1.1,
  });
  key.shadow.camera.updateProjectionMatrix();
  key.shadow.bias = -0.0007;
  key.shadow.normalBias = 0.003;
  const rim = new DirectionalLight(0xe7efff, 0.88);
  rim.position.set(2.4, 2.3, -2);
  // A broad frontal fill preserves the eye sockets and the colour of the
  // photographed skin beneath the fringe independently of the window side.
  const fill = new DirectionalLight(0xfff7f0, 0.64);
  fill.position.set(0, 1.9, 3.8);
  fill.target.position.set(0, 1.45, 0);
  scene.add(key, key.target, rim, fill, fill.target);
  const portrait = createPortraitCamera(canvas);

  let model: Group | undefined;
  let bodyHeight = 0;
  type Pose = ReturnType<typeof bindCastRig>;
  let pose:
    | ((
        ...args: Parameters<Pose>
      ) => ReturnType<Pose> & { torsoInclination?: number })
    | undefined;
  let input: NarrationInput = { gesture: "idle", emotion: "neutral", level: 0 };
  let focus: NarrationInput["focus"];
  let disposed = false;
  let visible = true;
  let request = 0;
  let previousTime = 0;
  let frameCount = 0;
  let still = false;
  let lastStillKey = "";
  const reduced = window.matchMedia("(prefers-reduced-motion: reduce)");
  const loader = new GLTFLoader().register((parser) => {
    // Embedded GLB images use blob: URLs. Decode via the app's img-src policy
    // so they work under the Gateway's same-origin network policy.
    parser.textureLoader = new TextureLoader(parser.options.manager);
    return { name: "CompanionEmbeddedImages" };
  });

  function clearModel() {
    if (model) {
      scene.remove(model);
      disposeModel(model);
    }
    model = undefined;
    bodyHeight = 0;
    still = false;
    lastStillKey = "";
    canvas.dataset.still = "false";
    floor.visible = false;
    ground.visible = false;
    canvas.parentElement?.classList.remove(
      "cast-model-view--full-body",
      "cast-model-view--close",
    );
    portrait.fitBody(0);
    pose = undefined;
    portrait.followHand(undefined);
    canvas.dataset.fullBody = "false";
    frameCount = 0;
    canvas.dataset.renderedFrames = "0";
    canvas.dataset.meshCount = "0";
    canvas.dataset.textureCount = "0";
    canvas.dataset.mouthOpen = "0";
    canvas.dataset.armLift = "0";
    canvas.dataset.torsoInclination = "0";
    renderer.clear();
  }

  function draw(time: number) {
    if (!pose) return;
    const dt = previousTime ? Math.max(0, (time - previousTime) / 1000) : 0;
    previousTime = time;
    const stationary = bodyHeight > 0 && reduced.matches && input.level === 0;
    if (stationary !== still) {
      still = stationary;
      lastStillKey = "";
      resize();
    }
    if (still) {
      const key = [
        canvas.width,
        canvas.height,
        portrait.camera.fov,
        canvas.dataset.cameraYaw,
        input.emotion,
        focus?.x,
        focus?.y,
      ].join("/");
      if (key === lastStillKey) return;
      lastStillKey = key;
    }
    const frame = pose(dt, { ...input, focus }, reduced.matches);
    portrait.frameHand(dt);
    renderer.render(scene, portrait.camera);
    canvas.dataset.still = String(still);
    canvas.dataset.renderedFrames = String(++frameCount);
    canvas.dataset.gesture = input.gesture;
    canvas.dataset.mouthOpen = frame.mouthOpen.toFixed(3);
    canvas.dataset.armLift = frame.armLift.toFixed(3);
    if (frame.torsoInclination !== undefined)
      canvas.dataset.torsoInclination = frame.torsoInclination.toFixed(2);
  }

  function animate(time: number) {
    if (previousTime && model && !still) {
      samples++;
      const frameMs = time - previousTime;
      frameWindowMs += frameMs;
      if (bodyHeight && compact && compactPixels < 384 && frameMs < 22)
        comfortableFrames++;
      else comfortableFrames = 0;
      if (comfortableFrames >= 90 && time - lastResolutionChange > 8000) {
        compactPixels = 384;
        comfortableFrames = 0;
        lastResolutionChange = time;
        resize();
      }
      // Ignore isolated long frames and allow a little jitter around the target frame interval.
      if (frameMs > (1000 / gestureFrameRate) * 1.08) lateFrames++;
      if (samples >= 15) {
        if (
          (lateFrames >= 5 ||
            (compact && bodyHeight > 0 && frameWindowMs / samples > 28)) &&
          (!compact || compactPixels > (bodyHeight ? 272 : 232))
        ) {
          if (!compact) {
            compact = true;
            renderer.shadowMap.enabled = false;
            ground.visible = false;
            const active = model;
            applyDiffuseLighting(active);
            void simplify(active, () => model === active && !disposed);
          } else {
            compactPixels = bodyHeight
              ? compactPixels > 312
                ? 312
                : 272
              : 232;
          }
          lastResolutionChange = time;
          resize();
        }
        samples = 0;
        frameWindowMs = 0;
        lateFrames = 0;
      }
    }
    draw(time);
    request = requestAnimationFrame(animate);
  }
  function syncLoop() {
    cancelAnimationFrame(request);
    previousTime = 0;
    comfortableFrames = 0;
    samples = 0;
    frameWindowMs = 0;
    lateFrames = 0;
    if (visible && !document.hidden && model && !disposed) {
      request = requestAnimationFrame(animate);
    }
  }
  function resize() {
    const width = Math.max(1, canvas.clientWidth);
    const height = Math.max(1, canvas.clientHeight);
    portrait.resize(width / height);
    const dpr = window.devicePixelRatio || 1;
    const pixelRatio = compact
      ? Math.min(
          still ? Math.max(dpr, 1.5) : dpr,
          (still ? 900 : compactPixels) / Math.max(width, height),
        )
      : Math.max(1.25, Math.min(dpr, 1.6));
    renderer.setPixelRatio(pixelRatio);
    renderer.setSize(width, height, false);
  }

  async function simplify(group: Group, current: () => boolean) {
    // A browser without WebAssembly can still render the full mesh at the smaller viewport.
    try {
      const { fitCastDetail } = await import("./CastModel3DDetail");
      await fitCastDetail(group, current);
    } catch {
      return;
    }
  }
  function pointer(event: PointerEvent) {
    const bounds = canvas.getBoundingClientRect();
    focus = {
      x: (2 * (event.clientX - bounds.left)) / bounds.width - 1,
      y: (2 * (event.clientY - bounds.top)) / bounds.height - 1,
    };
  }
  function blur() {
    focus = undefined;
  }
  const sizeObserver = new ResizeObserver(resize);
  sizeObserver.observe(canvas);
  const observer = new IntersectionObserver(([entry]) => {
    visible = entry.isIntersecting;
    syncLoop();
  });
  observer.observe(canvas);
  document.addEventListener("visibilitychange", syncLoop);
  canvas.addEventListener("pointermove", pointer);
  canvas.addEventListener("pointerleave", blur);
  resize();

  return {
    hasFullBody() {
      return bodyHeight > 0;
    },
    setCloseView(value: boolean) {
      canvas.parentElement?.classList.toggle("cast-model-view--close", value);
      portrait.setClose(value);
      resize();
    },
    setInput(next: NarrationInput) {
      input = next;
    },
    async load(character: Cast3DId, signal: AbortSignal) {
      clearModel();
      syncLoop();
      if (renderer.getContext().isContextLost())
        throw new Error("3D context lost");
      const url = modelUrls["./models3d/" + character + ".glb"];
      if (!url) throw new Error("Missing cast model: " + character);
      const response = await fetch(url, { signal });
      if (!response.ok) throw new Error("Model HTTP " + response.status);
      const bytes = await response.arrayBuffer();
      signal.throwIfAborted();
      const gltf = await loader.parseAsync(bytes, "");
      const next = gltf.scene;
      try {
        if (compact) {
          applyDiffuseLighting(next);
          await simplify(next, () => !signal.aborted && !disposed);
        }
        signal.throwIfAborted();
        if (disposed) throw new Error("3D scene disposed");
        bodyHeight = Number(next.userData.companionHeight) || 0;
        compactPixels = bodyHeight ? 384 : 288;
        pose = bodyHeight
          ? bindFullBodyRig(next, gltf.animations, movementStyle[character])
          : bindCastRig(next, character);
      } catch (error) {
        disposeModel(next);
        throw error;
      }
      model = next;
      key.position.x = windowLight[character].x;
      key.color.setHex(windowLight[character].color);
      rim.position.x = -windowLight[character].x;
      scene.add(model);
      portrait.followHand(model.getObjectByName("HandR"));
      portrait.fitBody(bodyHeight);
      floor.visible = bodyHeight > 0;
      ground.visible = floor.visible && renderer.shadowMap.enabled;
      canvas.parentElement?.classList.toggle(
        "cast-model-view--full-body",
        floor.visible,
      );
      canvas.dataset.fullBody = String(floor.visible);
      portrait.reset();
      let meshes = 0;
      const textures = new Set<Texture>();
      model.traverse((object) => {
        if (object instanceof Mesh) {
          meshes++;
          object.castShadow = true;
          object.receiveShadow = true;
          for (const material of [object.material].flat()) {
            for (const value of Object.values(material)) {
              if (value instanceof Texture) textures.add(value);
            }
          }
        }
      });
      canvas.dataset.meshCount = String(meshes);
      canvas.dataset.textureCount = String(textures.size);
      resize();
      draw(performance.now());
      syncLoop();
    },
    dispose() {
      disposed = true;
      cancelAnimationFrame(request);
      observer.disconnect();
      sizeObserver.disconnect();
      document.removeEventListener("visibilitychange", syncLoop);
      canvas.removeEventListener("pointermove", pointer);
      canvas.removeEventListener("pointerleave", blur);
      clearModel();
      portrait.dispose();
      floor.geometry.dispose();
      floor.material.dispose();
      floorTexture.dispose();
      ground.geometry.dispose();
      ground.material.dispose();
      key.shadow.dispose();
      renderer.dispose();
      renderer.forceContextLoss();
    },
  };
}

export type CastStage = ReturnType<typeof createCastStage>;
