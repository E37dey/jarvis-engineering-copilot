import React, { useEffect, useRef } from 'react';
import { motion } from 'framer-motion';

/*
 * Visualizer — JARVIS arc-reactor core.
 * Audio-reactive: maps the AI voice frequency bins (audioData) to radial bars
 * around concentric rotating rings, with a pulsing glow core. Falls back to a
 * calm "breathing" state when idle.
 */
const Visualizer = ({ audioData, isListening, intensity = 0, width = 600, height = 400 }) => {
    const canvasRef = useRef(null);
    const audioDataRef = useRef(audioData);
    const intensityRef = useRef(intensity);
    const isListeningRef = useRef(isListening);

    useEffect(() => {
        audioDataRef.current = audioData;
        intensityRef.current = intensity;
        isListeningRef.current = isListening;
    }, [audioData, intensity, isListening]);

    useEffect(() => {
        const canvas = canvasRef.current;
        if (!canvas) return;

        canvas.width = width;
        canvas.height = height;
        const ctx = canvas.getContext('2d');
        let animationId;

        const CYAN = '34, 211, 238';
        const GOLD = '245, 196, 81';

        // Symmetric, temporally-smoothed bars (persists across frames).
        const BARS = 72;
        const smooth = new Array(BARS).fill(0.1);

        const draw = () => {
            const w = canvas.width;
            const h = canvas.height;
            const cx = w / 2;
            const cy = h / 2;
            const t = Date.now() / 1000;

            const data = audioDataRef.current || [];
            const listening = isListeningRef.current;
            const amp = data.length ? data.reduce((a, b) => a + b, 0) / data.length / 255 : 0;
            const pulse = intensityRef.current || amp;

            const base = Math.min(w, h) * 0.22;

            ctx.clearRect(0, 0, w, h);
            ctx.lineCap = 'round';

            // --- Outer rotating tick ring ---
            const ticks = 60;
            const tickR = base * 1.7;
            for (let i = 0; i < ticks; i++) {
                const a = (i / ticks) * Math.PI * 2 + t * 0.15;
                const long = i % 5 === 0;
                const len = long ? 12 : 6;
                const x1 = cx + Math.cos(a) * tickR;
                const y1 = cy + Math.sin(a) * tickR;
                const x2 = cx + Math.cos(a) * (tickR + len);
                const y2 = cy + Math.sin(a) * (tickR + len);
                ctx.beginPath();
                ctx.strokeStyle = `rgba(${CYAN}, ${long ? 0.6 : 0.25})`;
                ctx.lineWidth = long ? 2 : 1;
                ctx.moveTo(x1, y1);
                ctx.lineTo(x2, y2);
                ctx.stroke();
            }

            // --- Radial frequency bars (the "voice") ---
            // Mirror-symmetric about the vertical axis (pairs i / BARS-1-i share a
            // frequency bin) so the reactor stays balanced no matter where the audio
            // energy sits — never the lopsided wedge. Length clamped well inside.
            const bins = data.length;
            const innerR = base * 1.02;
            const half = BARS / 2;
            const maxLen = base * 0.42;
            ctx.shadowBlur = 4;
            ctx.shadowColor = `rgba(${CYAN}, 0.7)`;
            for (let i = 0; i < BARS; i++) {
                const idx = i < half ? i : BARS - 1 - i;          // fold -> symmetry
                let v;
                if (bins) {
                    const bin = Math.floor((idx / half) * (bins - 1));
                    v = (data[bin] || 0) / 255;
                } else {
                    v = 0.12 + 0.06 * Math.sin(t * 1.6 + idx * 0.45);  // calm idle breathing
                }
                smooth[i] += (v - smooth[i]) * 0.22;                // temporal smoothing
                const sv = Math.min(1, smooth[i]);
                const barLen = 4 + sv * maxLen;
                const angle = (i / BARS) * Math.PI * 2 - Math.PI / 2 + t * 0.04;
                const x1 = cx + Math.cos(angle) * innerR;
                const y1 = cy + Math.sin(angle) * innerR;
                const x2 = cx + Math.cos(angle) * (innerR + barLen);
                const y2 = cy + Math.sin(angle) * (innerR + barLen);
                ctx.beginPath();
                ctx.strokeStyle = `rgba(${CYAN}, ${0.35 + sv * 0.5})`;
                ctx.lineWidth = 2;
                ctx.moveTo(x1, y1);
                ctx.lineTo(x2, y2);
                ctx.stroke();
            }
            ctx.shadowBlur = 0;

            // --- Concentric rings ---
            const drawRing = (r, color, lw, dash, rot) => {
                ctx.save();
                ctx.translate(cx, cy);
                ctx.rotate(rot);
                ctx.beginPath();
                ctx.setLineDash(dash);
                ctx.strokeStyle = color;
                ctx.lineWidth = lw;
                ctx.arc(0, 0, r, 0, Math.PI * 2);
                ctx.stroke();
                ctx.restore();
            };
            drawRing(base * 0.95, `rgba(${CYAN}, 0.5)`, 2, [], t * 0.3);
            drawRing(base * 0.78, `rgba(${GOLD}, 0.45)`, 1.5, [4, 8], -t * 0.5);
            drawRing(base * 0.6, `rgba(${CYAN}, 0.3)`, 1, [2, 6], t * 0.8);

            // --- Glow core ---
            const coreR = base * 0.42 + pulse * 14 + (listening ? Math.sin(t * 4) * 3 : Math.sin(t * 1.5) * 4);
            const grad = ctx.createRadialGradient(cx, cy, 0, cx, cy, coreR);
            grad.addColorStop(0, `rgba(200, 250, 255, ${0.9})`);
            grad.addColorStop(0.4, `rgba(${CYAN}, ${0.55 + pulse * 0.3})`);
            grad.addColorStop(1, `rgba(${CYAN}, 0)`);
            ctx.beginPath();
            ctx.fillStyle = grad;
            ctx.arc(cx, cy, coreR, 0, Math.PI * 2);
            ctx.fill();

            animationId = requestAnimationFrame(draw);
        };

        draw();
        return () => cancelAnimationFrame(animationId);
    }, [width, height]);

    return (
        <div className="relative" style={{ width, height }}>
            {/* Central wordmark */}
            <div className="absolute inset-0 flex flex-col items-center justify-center z-10 pointer-events-none">
                <motion.div
                    animate={{ scale: isListening ? [1, 1.06, 1] : 1, opacity: isListening ? [0.9, 1, 0.9] : 0.85 }}
                    transition={{ duration: 2, repeat: Infinity, ease: 'easeInOut' }}
                    className="font-display font-black tracking-[0.35em] text-cyan-100 j-text-glow pl-[0.35em]"
                    style={{ fontSize: Math.min(width, height) * 0.085 }}
                >
                    JARVIS
                </motion.div>
                <div className="font-data text-cyan-400/60 tracking-[0.3em] uppercase mt-1"
                     style={{ fontSize: Math.min(width, height) * 0.022 }}>
                    {isListening ? 'LISTENING' : 'STANDBY'}
                </div>
            </div>

            <canvas ref={canvasRef} style={{ width: '100%', height: '100%' }} />
        </div>
    );
};

export default Visualizer;
