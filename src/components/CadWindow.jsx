import React, { useMemo, useState, useEffect, useRef } from 'react';
import { Canvas, useLoader, useFrame } from '@react-three/fiber';
import { OrbitControls, Center, Stage, Grid, Edges, Float, ContactShadows } from '@react-three/drei';
import * as THREE from 'three';
import { STLLoader } from 'three/examples/jsm/loaders/STLLoader';
import { Printer, Maximize2, Minimize2 } from 'lucide-react';

// Holographic part: solid cyan-metal body + (for simple parts) glowing edges.
// Edges are skipped on high-poly meshes (lattice / topology-optimized) where they
// turn into an unreadable wireframe mess.
const GeometryModel = ({ geometry, showEdges }) => {
    return (
        <mesh geometry={geometry} castShadow receiveShadow>
            <meshStandardMaterial
                color="#5ec8e8"
                roughness={0.4}
                metalness={0.6}
                emissive="#0a2e3a"
                emissiveIntensity={0.35}
                flatShading={false}
            />
            {showEdges && <Edges threshold={35} scale={1.001} color="#22d3ee" />}
        </mesh>
    );
};

const LoadingCube = () => {
    const meshRef = React.useRef();
    useFrame((state, delta) => {
        meshRef.current.rotation.x += delta;
        meshRef.current.rotation.y += delta;
    });
    return (
        <mesh ref={meshRef}>
            <boxGeometry args={[10, 10, 10]} />
            <meshStandardMaterial wireframe color="cyan" transparent opacity={0.5} />
        </mesh>
    );
};

const CadWindow = ({ data, thoughts, retryInfo = {}, onClose, socket }) => {
    // data format: { format: "stl", data: "base64..." }
    const [isIterating, setIsIterating] = useState(false);
    const [prompt, setPrompt] = useState("");
    const [isSending, setIsSending] = useState(false);
    const [autoRotate, setAutoRotate] = useState(false);
    const [downloading, setDownloading] = useState("");
    const [isMaximized, setIsMaximized] = useState(false);
    const thoughtsEndRef = useRef(null);

    // Debug log
    useEffect(() => {
        if (data) console.log("CadWindow Data:", data.format);
    }, [data]);

    // Auto-scroll thoughts panel
    useEffect(() => {
        if (thoughtsEndRef.current) {
            thoughtsEndRef.current.scrollIntoView({ behavior: 'smooth' });
        }
    }, [thoughts]);

    const geometry = useMemo(() => {
        if (!data || data.format !== 'stl' || !data.data) return null;

        try {
            // Convert Base64 to ArrayBuffer
            const byteCharacters = atob(data.data);
            const byteNumbers = new Array(byteCharacters.length);
            for (let i = 0; i < byteCharacters.length; i++) {
                byteNumbers[i] = byteCharacters.charCodeAt(i);
            }
            const byteArray = new Uint8Array(byteNumbers);

            // Parse directly using THREE.STLLoader
            const loader = new STLLoader();
            const geom = loader.parse(byteArray.buffer);
            geom.center();
            geom.computeVertexNormals();   // smooth shading (STL facets otherwise look harsh)

            // Normalize size so any part (5mm or 500mm) fits the view consistently.
            geom.computeBoundingBox();
            const size = new THREE.Vector3();
            geom.boundingBox.getSize(size);
            const maxDim = Math.max(size.x, size.y, size.z) || 1;
            const scale = 4 / maxDim;
            geom.scale(scale, scale, scale);

            const triangles = (geom.attributes.position?.count || 0) / 3;
            geom.userData.triangles = triangles;
            return geom;
        } catch (e) {
            console.error("Failed to decode/parse STL:", e);
            return null;
        }
    }, [data]);

    // Edges only help on simple parts; on dense meshes they become noise.
    const showEdges = useMemo(() => (geometry?.userData?.triangles || 0) < 4000, [geometry]);

    // Downloadable formats: STL always (client-side) + any exported by the backend.
    const formats = useMemo(() => {
        const set = ['stl'];
        if (data?.exports) for (const f of Object.keys(data.exports)) if (!set.includes(f)) set.push(f);
        return set;
    }, [data]);

    // --- downloads -------------------------------------------------------
    const saveBlob = (bytes, name, mime) => {
        const blob = new Blob([bytes], { type: mime });
        const url = URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url; a.download = name; a.click();
        setTimeout(() => URL.revokeObjectURL(url), 1000);
    };
    const downloadSTLClient = () => {
        if (!data?.data) return;
        const bin = atob(data.data);
        const arr = new Uint8Array(bin.length);
        for (let i = 0; i < bin.length; i++) arr[i] = bin.charCodeAt(i);
        saveBlob(arr, 'model.stl', 'model/stl');
    };
    const requestDownload = (fmt) => {
        if (fmt === 'stl') return downloadSTLClient();
        if (!socket) return;
        setDownloading(fmt);
        socket.emit('download_cad', { format: fmt });
    };
    useEffect(() => {
        if (!socket) return;
        const onFile = (payload) => {
            setDownloading("");
            if (!payload || payload.error || !payload.data) {
                console.warn('cad_download:', payload?.error || 'no data');
                return;
            }
            const bin = atob(payload.data);
            const arr = new Uint8Array(bin.length);
            for (let i = 0; i < bin.length; i++) arr[i] = bin.charCodeAt(i);
            saveBlob(arr, payload.name || `model.${payload.format}`, 'application/octet-stream');
        };
        socket.on('cad_download', onFile);
        return () => socket.off('cad_download', onFile);
    }, [socket]);

    const handleGenerate = () => {
        if (!prompt.trim()) return;
        setIsSending(true);
        if (socket) {
            socket.emit('generate_cad', { prompt });
        } else {
            console.error("Socket not available in CadWindow");
        }
        setPrompt("");
        // NOTE: We don't clear isSending immediately here if we want to show loading state until data arrives.
        // But for UI responsiveness we might want to just show global loading or similar.
        // For now, let's timeout or rely on parent updates.
        // Actually, let's just keep isSending true until we get an update? 
        // But we don't listen to socket here.
        // Let's reset it after a short delay so user knows it was sent.
        setTimeout(() => setIsSending(false), 2000);
    };

    const handleIterate = () => {
        if (!prompt.trim()) return;
        setIsSending(true);
        // Assuming socket is passed as prop or available globally. 
        // If not, we might need to emit via window event or refactor App.jsx to pass it.
        // For now, looking at App.jsx structure, socket might not be prop. 
        // If socket is missing, we can use window.socket if available or emit a custom event.

        if (socket) {
            socket.emit('iterate_cad', { prompt });
        } else {
            console.error("Socket not available in CadWindow");
        }

        setIsIterating(false);
        setPrompt("");
        setIsSending(false);
    };

    return (
        <div className={isMaximized
            ? "fixed inset-3 z-[100] group bg-gray-900 rounded-lg overflow-hidden border border-cyan-500/50 shadow-[0_0_40px_rgba(6,182,212,0.35)]"
            : "w-full h-full relative group bg-gray-900 rounded-lg overflow-hidden border border-cyan-500/30"}>
            {/* Enlarge + Close Buttons */}
            <div className="absolute top-2 right-2 z-30 opacity-0 group-hover:opacity-100 transition-opacity flex gap-2">
                <button
                    onClick={() => setIsMaximized((v) => !v)}
                    title={isMaximized ? "Restore window" : "Enlarge window"}
                    className="bg-cyan-500/20 hover:bg-cyan-500/50 text-cyan-300 p-1 rounded"
                >
                    {isMaximized ? <Minimize2 size={14} /> : <Maximize2 size={14} />}
                </button>
                <button onClick={onClose} className="bg-red-500/20 hover:bg-red-500/50 text-red-500 p-1 rounded">X</button>
            </div>

            {/* Top Toolbar */}
            <div className="absolute top-2 left-2 z-10 opacity-0 group-hover:opacity-100 transition-opacity flex gap-2">
                <button
                    onClick={() => setIsIterating(true)}
                    className="bg-cyan-500/20 hover:bg-cyan-500/50 text-cyan-400 text-xs px-2 py-1 rounded border border-cyan-500/30 backdrop-blur-sm"
                >
                    ITERATE
                </button>
                <button
                    onClick={() => {
                        // Trigger print from current available data if possible, or just open printer window
                        // Since slicing requires backend file, we ideally emit an event or show UI
                        // For now we'll rely on voice or tool window, but user requested button here.
                        // Best approach: Open Printer Window + Auto-populate / Trigger
                        if (socket) socket.emit('request_print_window');
                    }}
                    className="bg-green-500/20 hover:bg-green-500/50 text-green-400 text-xs px-2 py-1 rounded border border-green-500/30 backdrop-blur-sm flex items-center gap-1"
                >
                    <Printer size={12} /> PRINT
                </button>
            </div>

            {/* Iteration / Generation Overlay */}
            {/* Show if iterating OR if no data exists (and not loading) */}
            {(isIterating || (!data && data?.format !== 'loading')) && (
                <div className={`absolute inset-0 z-20 ${!data ? 'bg-gray-900' : 'bg-black/80'} flex items-center justify-center p-4`}>
                    <div className="bg-gray-800 border border-cyan-500/50 rounded p-4 w-full max-w-sm pointer-events-auto shadow-[0_0_20px_rgba(6,182,212,0.2)]">
                        <h4 className="text-cyan-400 text-sm mb-2 font-mono">
                            {!data ? "New Design" : "Refine Design"}
                        </h4>
                        <textarea
                            value={prompt}
                            onChange={(e) => setPrompt(e.target.value)}
                            placeholder={!data ? "Describe what you want to create..." : "e.g., Make the wheels bigger..."}
                            className="w-full bg-gray-900 border border-gray-700 rounded p-2 text-white text-sm mb-3 focus:outline-none focus:border-cyan-500 h-24 resize-none"
                            autoFocus
                            onKeyDown={(e) => {
                                if (e.key === 'Enter' && !e.shiftKey) {
                                    e.preventDefault();
                                    !data ? handleGenerate() : handleIterate();
                                }
                            }}
                        />
                        <div className="flex justify-end gap-2">
                            {/* Only show cancel if we have data to go back to */}
                            {data && (
                                <button
                                    onClick={() => setIsIterating(false)}
                                    className="text-gray-400 text-xs hover:text-white px-2 py-1"
                                >
                                    Cancel
                                </button>
                            )}
                            <button
                                onClick={!data ? handleGenerate : handleIterate}
                                disabled={isSending}
                                className="bg-cyan-600 hover:bg-cyan-500 text-white text-xs px-3 py-1 rounded"
                            >
                                {isSending ? "Generating..." : (!data ? "Generate" : "Update")}
                            </button>
                        </div>
                    </div>
                </div>
            )}

            <Canvas shadows camera={{ position: [5, 4, 6], fov: 42 }}>
                <color attach="background" args={['#03070b']} />
                <fog attach="fog" args={['#03070b', 12, 30]} />

                {/* Lighting — cyan key + warm rim for a holo-tech look */}
                <ambientLight intensity={0.35} />
                <directionalLight position={[6, 10, 6]} intensity={1.1} color="#bfefff" castShadow />
                <directionalLight position={[-6, 3, -4]} intensity={0.5} color="#f5c451" />
                <pointLight position={[0, 6, 0]} intensity={0.6} color="#22d3ee" />

                {data?.format === 'loading' ? (
                    <LoadingCube />
                ) : (
                    geometry && (
                        <Center top>
                            <GeometryModel geometry={geometry} showEdges={showEdges} />
                        </Center>
                    )
                )}

                {/* Holographic platform */}
                {geometry && data?.format !== 'loading' && (
                    <>
                        <Grid
                            position={[0, -0.01, 0]}
                            args={[40, 40]}
                            cellSize={1}
                            cellColor="#0e4a5a"
                            sectionSize={5}
                            sectionColor="#22d3ee"
                            fadeDistance={26}
                            fadeStrength={2}
                            infiniteGrid
                            followCamera={false}
                        />
                        <ContactShadows position={[0, 0, 0]} opacity={0.45} scale={20} blur={2.2} far={12} color="#22d3ee" />
                    </>
                )}

                <OrbitControls
                    makeDefault
                    enableDamping
                    dampingFactor={0.08}
                    enablePan
                    autoRotate={autoRotate && !isIterating}
                    autoRotateSpeed={1.2}
                    minDistance={2}
                    maxDistance={40}
                />
            </Canvas>

            {/* Streaming Thoughts Panel */}
            {data?.format === 'loading' && (
                <div className="absolute inset-y-0 right-0 w-2/5 p-4 bg-black/70 backdrop-blur-sm border-l border-green-500/30 overflow-hidden flex flex-col">
                    <div className="flex items-center justify-between mb-2">
                        <h4 className="text-green-400 text-xs font-mono tracking-widest uppercase flex items-center gap-2">
                            <span className="w-2 h-2 bg-green-500 rounded-full animate-pulse"></span>
                            Designer Thinking...
                        </h4>
                        {retryInfo.attempt && (
                            <span className={`text-xs font-mono px-2 py-0.5 rounded ${retryInfo.error ? 'bg-yellow-500/20 text-yellow-400' : 'bg-cyan-500/20 text-cyan-400'}`}>
                                Attempt {retryInfo.attempt}/{retryInfo.maxAttempts || 3}
                            </span>
                        )}
                    </div>
                    {retryInfo.error && (
                        <div className="mb-2 p-2 bg-red-500/10 border border-red-500/30 rounded text-red-400 text-xs font-mono">
                            <span className="text-red-500 font-bold">⚠ Error:</span> {retryInfo.error}
                        </div>
                    )}
                    <div className="flex-1 overflow-y-auto text-green-400/80 text-xs font-mono whitespace-pre-wrap leading-relaxed scrollbar-thin scrollbar-thumb-green-500/30">
                        {thoughts}
                        <div ref={thoughtsEndRef} />
                    </div>
                </div>
            )}

            {/* Download + view toolbar (visible whenever a model is shown) */}
            {geometry && data?.format !== 'loading' && !isIterating && (
                <div className="absolute bottom-2 left-1/2 -translate-x-1/2 z-20 flex items-center gap-1.5 bg-black/55 backdrop-blur-md border border-cyan-500/25 rounded-full px-2 py-1 pointer-events-auto">
                    <span className="text-[9px] text-cyan-500/60 font-mono tracking-widest pl-1 pr-0.5">SAVE</span>
                    {formats.map((f) => (
                        <button
                            key={f}
                            onClick={() => requestDownload(f)}
                            disabled={downloading === f}
                            title={`Download ${f.toUpperCase()}`}
                            className="text-[10px] font-mono tracking-wider px-2 py-0.5 rounded-full border border-cyan-500/30 text-cyan-300 hover:bg-cyan-500/20 hover:border-cyan-400 transition-colors disabled:opacity-40"
                        >
                            {downloading === f ? '…' : f.toUpperCase()}
                        </button>
                    ))}
                    <span className="w-px h-3 bg-cyan-500/20 mx-0.5" />
                    <button
                        onClick={() => setAutoRotate((v) => !v)}
                        title="Toggle auto-rotate"
                        className={`text-[10px] font-mono tracking-wider px-2 py-0.5 rounded-full border transition-colors ${autoRotate ? 'border-cyan-400 bg-cyan-500/20 text-cyan-200' : 'border-cyan-500/30 text-cyan-300 hover:bg-cyan-500/20'}`}
                    >
                        ↻ SPIN
                    </button>
                </div>
            )}

            <div className="absolute bottom-2 left-2 text-[10px] text-cyan-500/50 font-mono tracking-widest pointer-events-none">
                {geometry ? `${Math.round(geometry.userData?.triangles || 0).toLocaleString()} tris` : (data?.format?.toUpperCase() || "READY")}
            </div>
        </div>
    );
};

export default CadWindow;
