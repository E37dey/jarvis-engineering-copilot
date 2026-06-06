import React from 'react';

/*
 * JarvisHologram — the central holographic Iron-Man wireframe bust that anchors
 * the cockpit (the figure in the reference render). Pure SVG: glowing cyan line
 * work, lit eye slits, an arc-reactor chest, holographic mesh contours, and a
 * scan band that sweeps down the body. Pointer-events-none, sits behind the
 * dashboard panels and the live audio Visualizer (whose reactor lands on the
 * chest), so it reads as a projection the rest of the UI floats over.
 */
function JarvisHologram() {
    const cyan = '#22d3ee';
    return (
        <div className="fixed inset-0 z-[4] pointer-events-none select-none flex items-end justify-center overflow-hidden">
            <svg
                className="holo-figure"
                viewBox="0 0 240 360"
                style={{ height: '92vh', maxHeight: 900, opacity: 0.55 }}
                fill="none"
                stroke={cyan}
                strokeWidth="1"
                strokeLinejoin="round"
                strokeLinecap="round"
            >
                <defs>
                    <linearGradient id="holoFade" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="0%" stopColor={cyan} stopOpacity="0.95" />
                        <stop offset="62%" stopColor={cyan} stopOpacity="0.7" />
                        <stop offset="100%" stopColor={cyan} stopOpacity="0.05" />
                    </linearGradient>
                    <radialGradient id="reactorGrad" cx="50%" cy="50%" r="50%">
                        <stop offset="0%" stopColor="#ffffff" stopOpacity="1" />
                        <stop offset="35%" stopColor="#bdf3ff" stopOpacity="0.95" />
                        <stop offset="100%" stopColor={cyan} stopOpacity="0.1" />
                    </radialGradient>
                    <clipPath id="figClip">
                        <path d="M120 20 C 96 20 82 36 80 62 C 79 88 84 108 92 122 C 98 134 107 144 120 151
                                 C 133 144 142 134 148 122 C 156 108 161 88 160 62 C 158 36 144 20 120 20 Z" />
                        <path d="M112 164 C 92 168 66 178 52 200 C 60 250 66 300 86 330 L120 344 L154 330
                                 C 174 300 180 250 188 200 C 174 178 148 168 128 164 Z" />
                    </clipPath>
                </defs>

                {/* ===================== HEAD / HELMET ===================== */}
                <g stroke="url(#holoFade)">
                    {/* helmet outline */}
                    <path d="M120 20 C 96 20 82 36 80 62 C 79 88 84 108 92 122 C 98 134 107 144 120 151
                             C 133 144 142 134 148 122 C 156 108 161 88 160 62 C 158 36 144 20 120 20 Z" />
                    {/* faceplate mask */}
                    <path d="M120 151 C 109 143 101 132 98 114 L99 78 C 104 70 112 66 120 66
                             C 128 66 136 70 141 78 L142 114 C 139 132 131 143 120 151 Z" strokeOpacity="0.8" />
                    {/* center seam */}
                    <path d="M120 22 L120 66 M120 151 L120 164" strokeOpacity="0.5" />
                    {/* brow */}
                    <path d="M99 84 C 110 78 130 78 141 84" strokeOpacity="0.7" />
                    {/* temple panels */}
                    <path d="M80 62 L99 84 M160 62 L141 84" strokeOpacity="0.45" />
                    <path d="M84 96 L98 104 M156 96 L142 104" strokeOpacity="0.4" />
                    {/* cheek lines */}
                    <path d="M99 114 L108 132 M141 114 L132 132" strokeOpacity="0.45" />
                    {/* mouth vents */}
                    <g strokeOpacity="0.6">
                        <path d="M112 128 L112 140 M116 130 L116 142 M120 131 L120 143 M124 130 L124 142 M128 128 L128 140" />
                    </g>
                </g>

                {/* glowing eyes */}
                <g className="holo-eye" fill="#bdf3ff" stroke="none"
                    style={{ filter: 'drop-shadow(0 0 5px #22d3ee) drop-shadow(0 0 9px #22d3ee)' }}>
                    <path d="M103 92 L120 97 L120 105 L104 103 Z" />
                    <path d="M137 92 L120 97 L120 105 L136 103 Z" />
                </g>

                {/* ===================== TORSO ===================== */}
                <g stroke="url(#holoFade)">
                    {/* neck */}
                    <path d="M108 151 L106 164 M132 151 L134 164" strokeOpacity="0.6" />
                    {/* torso outline */}
                    <path d="M112 164 C 92 168 66 178 52 200 C 60 250 66 300 86 330 L120 344 L154 330
                             C 174 300 180 250 188 200 C 174 178 148 168 128 164" strokeOpacity="0.75" />
                    {/* shoulders */}
                    <path d="M112 164 C 100 168 92 178 90 192 M128 164 C 140 168 148 178 150 192" strokeOpacity="0.55" />
                    {/* pectoral plates */}
                    <path d="M112 168 C 100 174 92 184 90 198 C 98 212 108 218 118 217 L118 176 Z" strokeOpacity="0.5" />
                    <path d="M128 168 C 140 174 148 184 150 198 C 142 212 132 218 122 217 L122 176 Z" strokeOpacity="0.5" />
                    {/* center sternum line */}
                    <path d="M120 217 L120 250" strokeOpacity="0.45" />
                    {/* shoulder pauldron contours */}
                    <path d="M52 200 C 64 196 78 196 90 202 M188 200 C 176 196 162 196 150 202" strokeOpacity="0.4" />
                    {/* abdominal segments (mesh) */}
                    <g strokeOpacity="0.4">
                        <path d="M92 250 Q120 260 148 250" />
                        <path d="M90 270 Q120 280 150 270" />
                        <path d="M92 290 Q120 300 148 290" />
                        <path d="M96 310 Q120 318 144 310" />
                    </g>
                    {/* side mesh ribs */}
                    <g strokeOpacity="0.3">
                        <path d="M70 220 Q88 224 96 232 M170 220 Q152 224 144 232" />
                        <path d="M64 248 Q86 252 96 260 M176 248 Q154 252 144 260" />
                    </g>
                </g>

                {/* vertical hologram mesh lines (the projected look) */}
                <g stroke={cyan} strokeOpacity="0.12" clipPath="url(#figClip)">
                    {Array.from({ length: 13 }).map((_, i) => (
                        <line key={i} x1={64 + i * 12} y1="20" x2={64 + i * 12} y2="344" />
                    ))}
                </g>

                {/* ===================== ARC REACTOR ===================== */}
                <g style={{ transformOrigin: '120px 200px' }}>
                    <circle cx="120" cy="200" r="17" fill="none" stroke={cyan} strokeOpacity="0.6" />
                    <circle cx="120" cy="200" r="11" fill="none" stroke="#bdf3ff" strokeOpacity="0.8" />
                    <circle className="reactor-core" cx="120" cy="200" r="8" fill="url(#reactorGrad)" stroke="none" />
                    {/* triangular coils */}
                    <g stroke="#bdf3ff" strokeOpacity="0.5" strokeWidth="0.8">
                        <path d="M120 191 L127 205 L113 205 Z" />
                    </g>
                </g>

                {/* scan band sweeping down (clipped to the figure) */}
                <g clipPath="url(#figClip)">
                    <rect className="holo-scanband" x="40" y="14" width="160" height="10"
                        fill={cyan} fillOpacity="0.22" stroke="none"
                        style={{ filter: 'blur(2px)' }} />
                </g>
            </svg>
        </div>
    );
}

export default JarvisHologram;
