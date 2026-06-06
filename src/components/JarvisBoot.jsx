import React, { useEffect, useRef, useState } from 'react';

/*
 * JarvisBoot — cinematic startup overlay.
 * Shows an arc reactor + animated system-check log + progress bar, then fades
 * out and calls onComplete(). Purely cosmetic; it never blocks the real app
 * (the app mounts underneath and is ready the moment the overlay clears).
 */
const BOOT_LINES = [
    'INITIALIZING NEURAL CORE',
    'MOUNTING CAD ENGINE  ::  build123d',
    'ESTABLISHING GEMINI LIVE LINK',
    'CALIBRATING OPTICAL SENSORS',
    'LOADING ENGINEERING KNOWLEDGE BASE',
    'SYNCING 3D PRINT SUBSYSTEMS',
    'ALL SYSTEMS NOMINAL',
];

function JarvisBoot({ onComplete }) {
    const [visibleLines, setVisibleLines] = useState([]);
    const [progress, setProgress] = useState(0);
    const [fading, setFading] = useState(false);
    const onCompleteRef = useRef(onComplete);
    onCompleteRef.current = onComplete;

    useEffect(() => {
        const timers = [];
        // Reveal each boot line in sequence
        BOOT_LINES.forEach((line, i) => {
            timers.push(setTimeout(() => {
                setVisibleLines((prev) => [...prev, line]);
                setProgress(Math.round(((i + 1) / BOOT_LINES.length) * 100));
            }, 350 + i * 480));
        });

        const total = 350 + BOOT_LINES.length * 480 + 700;
        // Begin fade-out, then unmount via onComplete
        timers.push(setTimeout(() => setFading(true), total));
        timers.push(setTimeout(() => onCompleteRef.current?.(), total + 800));

        return () => timers.forEach(clearTimeout);
    }, []);

    return (
        <div
            className={`fixed inset-0 z-[200] flex flex-col items-center justify-center bg-[#02060a] overflow-hidden ${fading ? 'boot-fade-out' : ''}`}
        >
            {/* Ambient grid + sweep */}
            <div className="absolute inset-0 hud-grid opacity-60" />
            <div className="scan-sweep" />

            {/* Arc reactor */}
            <div className="relative w-56 h-56 mb-10 flex items-center justify-center">
                <div className="reactor-ring spin-cw" style={{ inset: 0 }} />
                <div className="reactor-ring spin-ccw" style={{ inset: 18, borderStyle: 'dashed', borderColor: 'rgba(34,211,238,0.35)' }} />
                <div className="reactor-ring spin-cw-fast" style={{ inset: 40, borderColor: 'rgba(245,196,81,0.4)' }} />
                <div
                    className="reactor-core w-20 h-20 rounded-full"
                    style={{ background: 'radial-gradient(circle, rgba(180,245,255,0.95) 0%, rgba(34,211,238,0.8) 40%, rgba(6,182,212,0.2) 75%, transparent 100%)' }}
                />
                {/* Tick marks */}
                <div className="absolute inset-2 rounded-full border border-cyan-500/10" />
            </div>

            {/* Title */}
            <h1 className="font-display text-5xl md:text-6xl font-black tracking-[0.4em] text-cyan-300 j-text-glow boot-title-in pl-[0.4em]">
                J.A.R.V.I.S
            </h1>
            <p className="font-ui text-cyan-500/70 tracking-[0.35em] text-xs md:text-sm mt-3 uppercase">
                Just A Rather Very Intelligent System
            </p>

            {/* System-check log */}
            <div className="font-data text-[11px] md:text-xs w-[340px] md:w-[420px] mt-10 h-[150px]">
                {visibleLines.map((line, i) => {
                    const last = i === visibleLines.length - 1;
                    const done = i < BOOT_LINES.length - 1 || progress === 100;
                    return (
                        <div key={i} className="type-line flex items-center justify-between py-0.5 text-cyan-200/80">
                            <span className="tracking-wider">{line}</span>
                            <span className={last && line === 'ALL SYSTEMS NOMINAL' ? 'j-gold-glow' : 'text-green-400'}>
                                {line === 'ALL SYSTEMS NOMINAL' ? '✓ READY' : '[ OK ]'}
                            </span>
                        </div>
                    );
                })}
            </div>

            {/* Progress bar */}
            <div className="w-[340px] md:w-[420px] mt-4">
                <div className="flex justify-between font-data text-[10px] text-cyan-500/60 mb-1">
                    <span>SYSTEM BOOT</span>
                    <span>{progress}%</span>
                </div>
                <div className="h-[3px] w-full bg-cyan-950/60 rounded overflow-hidden">
                    <div
                        className="h-full bg-gradient-to-r from-cyan-500 to-cyan-300 j-box-glow transition-all duration-500 ease-out"
                        style={{ width: `${progress}%` }}
                    />
                </div>
            </div>
        </div>
    );
}

export default JarvisBoot;
