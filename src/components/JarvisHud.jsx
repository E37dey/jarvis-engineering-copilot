import React from 'react';

/*
 * JarvisHud — ambient holographic frame rendered above the background but below
 * all interactive UI. Entirely pointer-events-none so it never blocks clicks.
 * Pure decoration: corner brackets, drifting grid, scanline sweep, edge ticks.
 */
function JarvisHud() {
    return (
        <div className="fixed inset-0 z-[5] pointer-events-none select-none overflow-hidden">
            {/* Pulsing ambient core glow */}
            <div className="hud-core-glow absolute top-1/2 left-1/2" style={{
                width: '70vw', height: '70vw', borderRadius: '9999px',
                background: 'radial-gradient(circle, rgba(34,211,238,0.12) 0%, rgba(34,211,238,0.04) 40%, transparent 70%)',
            }} />

            {/* Drifting starfield + perspective grid + 3D floor */}
            <div className="absolute inset-0 hud-stars opacity-70" />
            <div className="absolute inset-0 hud-grid" />
            <div className="hud-floor" />

            {/* Radial vignette to focus the center */}
            <div
                className="absolute inset-0"
                style={{ background: 'radial-gradient(ellipse at center, transparent 45%, rgba(0,0,0,0.55) 100%)' }}
            />

            {/* Scanline texture + moving sweeps */}
            <div className="absolute inset-0 scanlines" />
            <div className="scan-sweep" />
            <div className="scan-line" />

            {/* Corner brackets */}
            <Corner className="top-3 left-3 border-t-2 border-l-2" />
            <Corner className="top-3 right-3 border-t-2 border-r-2" />
            <Corner className="bottom-3 left-3 border-b-2 border-l-2" />
            <Corner className="bottom-3 right-3 border-b-2 border-r-2" />

            {/* Left / right edge tick rails */}
            <EdgeTicks side="left" />
            <EdgeTicks side="right" />
        </div>
    );
}

function Corner({ className }) {
    return (
        <div
            className={`absolute w-12 h-12 border-cyan-400/70 corner-pulse ${className}`}
        />
    );
}

function EdgeTicks({ side }) {
    return (
        <div
            className={`absolute top-1/2 -translate-y-1/2 flex flex-col gap-2 ${side === 'left' ? 'left-2 items-start' : 'right-2 items-end'}`}
        >
            {Array.from({ length: 9 }).map((_, i) => (
                <div
                    key={i}
                    className="bg-cyan-400/40"
                    style={{ height: '1.5px', width: i % 3 === 0 ? '16px' : '8px' }}
                />
            ))}
        </div>
    );
}

export default JarvisHud;
