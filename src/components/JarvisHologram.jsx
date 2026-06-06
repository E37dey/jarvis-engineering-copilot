import React, { useState } from 'react';

/*
 * JarvisHologram — central holographic figure built from a real image asset
 * (a 3D render reads far better than hand-drawn SVG). Drop a figure-on-black
 * image at  public/hologram.png  and it appears here, treated to feel like a
 * live projection:
 *   - mix-blend-screen drops the image's black background over our dark UI,
 *     so only the glowing figure shows (no hard rectangle).
 *   - cyan saturation + drop-shadow glow, gentle float + flicker.
 *   - a scan band sweeps down and faint scanlines ride over the figure.
 * Pointer-events-none at z-4: behind the dashboard panels and the live audio
 * Visualizer (whose reactor lands on the chest). If the asset is missing it
 * renders nothing — the rest of the cockpit is unaffected.
 */
const SRC = (import.meta.env.BASE_URL || '/') + 'hologram.png';

function JarvisHologram() {
    const [ok, setOk] = useState(true);
    if (!ok) return null;
    return (
        <div className="fixed inset-0 z-[4] pointer-events-none select-none flex items-end justify-center overflow-hidden">
            <div className="relative holo-figure" style={{ height: '94vh', maxHeight: 940 }}>
                <img
                    src={SRC}
                    alt=""
                    onError={() => setOk(false)}
                    className="h-full w-auto object-contain"
                    style={{
                        mixBlendMode: 'screen',
                        filter: 'saturate(1.5) brightness(1.12) drop-shadow(0 0 14px rgba(34,211,238,0.55)) drop-shadow(0 0 40px rgba(34,211,238,0.3))',
                    }}
                />
                {/* faint horizontal scanlines riding over the figure */}
                <div
                    className="absolute inset-0"
                    style={{
                        background: 'repeating-linear-gradient(to bottom, rgba(34,211,238,0.10) 0px, rgba(34,211,238,0.10) 1px, transparent 1px, transparent 4px)',
                        mixBlendMode: 'overlay',
                        WebkitMaskImage: `url(${SRC})`, maskImage: `url(${SRC})`,
                        WebkitMaskSize: 'contain', maskSize: 'contain',
                        WebkitMaskRepeat: 'no-repeat', maskRepeat: 'no-repeat',
                        WebkitMaskPosition: 'center', maskPosition: 'center',
                    }}
                />
                {/* bright scan band sweeping top→bottom, clipped to the figure */}
                <div
                    className="absolute left-0 right-0 holo-scanband"
                    style={{
                        height: '14%', top: 0,
                        background: 'linear-gradient(to bottom, transparent, rgba(120,230,255,0.35), transparent)',
                        mixBlendMode: 'screen',
                        WebkitMaskImage: `url(${SRC})`, maskImage: `url(${SRC})`,
                        WebkitMaskSize: 'contain', maskSize: 'contain',
                        WebkitMaskRepeat: 'no-repeat', maskRepeat: 'no-repeat',
                        WebkitMaskPosition: 'center', maskPosition: 'center',
                    }}
                />
            </div>
        </div>
    );
}

export default JarvisHologram;
