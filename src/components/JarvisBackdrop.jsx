import React from 'react';

/*
 * JarvisBackdrop — full-screen holographic cockpit image as the living backdrop.
 * When public/jarvis-bg.png exists, App renders this instead of the generated
 * HUD layers so the interface matches the reference render exactly, with the
 * real interactive controls (dock, comms, CAD) floating on top.
 *
 * Kept alive (not a dead screenshot) with a slow breathing zoom, a scan sweep,
 * faint scanlines, and an edge vignette to seat it into the dark chrome. All
 * pointer-events-none at z-1, beneath every interactive layer. Honours
 * prefers-reduced-motion via the global rule.
 */
const SRC = (import.meta.env.BASE_URL || '/') + 'jarvis-bg.png';

function JarvisBackdrop() {
    return (
        <div className="fixed inset-0 z-[1] pointer-events-none select-none overflow-hidden bg-black">
            <img
                src={SRC}
                alt=""
                className="bg-breathe absolute inset-0 w-full h-full object-cover object-center"
                style={{ filter: 'saturate(1.12) brightness(1.04)' }}
            />
            {/* subtle scanlines for a live-projection feel */}
            <div
                className="absolute inset-0 opacity-40"
                style={{ background: 'repeating-linear-gradient(to bottom, rgba(34,211,238,0.05) 0px, rgba(34,211,238,0.05) 1px, transparent 1px, transparent 4px)' }}
            />
            {/* travelling scan line + sweep */}
            <div className="scan-line" />
            <div className="scan-sweep" />
            {/* edge vignette to seat the image into the chrome */}
            <div className="absolute inset-0" style={{ background: 'radial-gradient(ellipse at center, transparent 60%, rgba(0,0,0,0.55) 100%)' }} />
        </div>
    );
}

export default JarvisBackdrop;
