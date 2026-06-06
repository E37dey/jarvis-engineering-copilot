import React from 'react';

/*
 * JarvisHud — ambient holographic frame rendered above the background but below
 * all interactive UI. Entirely pointer-events-none so it never blocks clicks.
 * Pure decoration: corner brackets, drifting grid, scanline sweep, edge ticks.
 */
function JarvisHud() {
    return (
        <div className="fixed inset-0 z-[5] pointer-events-none select-none">
            {/* Drifting perspective grid */}
            <div className="absolute inset-0 hud-grid" />

            {/* Radial vignette to focus the center */}
            <div
                className="absolute inset-0"
                style={{ background: 'radial-gradient(ellipse at center, transparent 45%, rgba(0,0,0,0.55) 100%)' }}
            />

            {/* Scanline texture + moving sweep */}
            <div className="absolute inset-0 scanlines" />
            <div className="scan-sweep" />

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
            className={`absolute w-10 h-10 border-cyan-400/60 ${className}`}
            style={{ filter: 'drop-shadow(0 0 6px rgba(34,211,238,0.5))' }}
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
