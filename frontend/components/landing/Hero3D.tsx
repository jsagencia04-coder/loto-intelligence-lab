"use client";

// Constelação 3D: as 25 dezenas da Lotofácil distribuídas numa esfera (espiral de Fibonacci), todas com o mesmo
// tamanho — representação visual da equiprobabilidade (P = 0,6 para cada dezena). Nenhuma dezena é "destacada".
import { Canvas, useFrame } from "@react-three/fiber";
import { useMemo, useRef } from "react";
import * as THREE from "three";

const N = 25;
const COLORS = ["#00e5a0", "#38bdf8", "#795cff"];

function points(r: number) {
  const out: THREE.Vector3[] = [];
  const g = Math.PI * (3 - Math.sqrt(5));
  for (let i = 0; i < N; i++) {
    const y = 1 - (i / (N - 1)) * 2;
    const rad = Math.sqrt(1 - y * y);
    out.push(new THREE.Vector3(Math.cos(g * i) * rad * r, y * r, Math.sin(g * i) * rad * r));
  }
  return out;
}

function Constellation({ still }: { still: boolean }) {
  const group = useRef<THREE.Group>(null);
  const pts = useMemo(() => points(2.1), []);
  const lines = useMemo(() => {
    const pos: number[] = [];
    for (let i = 0; i < N; i++)
      for (let j = i + 1; j < N; j++) if (pts[i].distanceTo(pts[j]) < 1.45) pos.push(...pts[i].toArray(), ...pts[j].toArray());
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
    return g;
  }, [pts]);
  const dust = useMemo(() => {
    const pos = new Float32Array(600 * 3);
    for (let i = 0; i < 600; i++) {
      const v = new THREE.Vector3().randomDirection().multiplyScalar(2.6 + Math.random() * 2.4);
      pos.set(v.toArray(), i * 3);
    }
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.BufferAttribute(pos, 3));
    return g;
  }, []);
  useFrame((s, dt) => {
    if (still || !group.current) return;
    group.current.rotation.y += dt * 0.12;
    group.current.rotation.x = Math.sin(s.clock.elapsedTime * 0.15) * 0.18;
  });
  return (
    <group ref={group} rotation={[0.25, 0.4, 0]}>
      <lineSegments geometry={lines}>
        <lineBasicMaterial color="#38bdf8" transparent opacity={0.22} />
      </lineSegments>
      {pts.map((p, i) => (
        <mesh key={i} position={p}>
          <sphereGeometry args={[0.11, 24, 24]} />
          <meshStandardMaterial color={COLORS[i % 3]} emissive={COLORS[i % 3]} emissiveIntensity={1.4} roughness={0.3} />
        </mesh>
      ))}
      <mesh>
        <icosahedronGeometry args={[1.25, 1]} />
        <meshBasicMaterial color="#795cff" wireframe transparent opacity={0.12} />
      </mesh>
      <points geometry={dust}>
        <pointsMaterial color="#94a3b8" size={0.018} transparent opacity={0.6} />
      </points>
    </group>
  );
}

export default function Hero3D({ still = false }: { still?: boolean }) {
  return (
    <Canvas camera={{ position: [0, 0, 6.2], fov: 45 }} dpr={[1, 1.75]} gl={{ antialias: true, alpha: true, powerPreference: "low-power" }}
      frameloop={still ? "demand" : "always"} aria-hidden="true">
      <ambientLight intensity={0.4} />
      <pointLight position={[4, 4, 6]} intensity={30} color="#38bdf8" />
      <pointLight position={[-5, -3, 2]} intensity={20} color="#795cff" />
      <Constellation still={still} />
    </Canvas>
  );
}
