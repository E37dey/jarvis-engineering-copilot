import React, { useEffect, useRef, useState } from 'react';

/*
 * JarvisTelemetry — ambient side HUD showing REAL system stats.
 * Reads node `os` + `process.cpuUsage()` (available because the renderer runs
 * with nodeIntegration). Renders ring gauges (CPU, MEM) + text readouts
 * (uptime, net, fps, clock). Pointer-events-none so it never blocks the UI.
 */

// Lazily grab node os; guard in case it's unavailable.
let os = null;
try { os = window.require ? window.require('os') : null; } catch (e) { os = null; }

function RingGauge({ value, label, sub, color = '34,211,238', size = 86 }) {
    const r = (size - 12) / 2;
    const c = 2 * Math.PI * r;
    const pct = Math.max(0, Math.min(100, value));
    const offset = c - (pct / 100) * c;
    return (
        <div className="relative flex flex-col items-center" style={{ width: size }}>
            <svg width={size} height={size} className="-rotate-90">
                <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke="rgba(34,211,238,0.12)" strokeWidth="3" />
                <circle
                    cx={size / 2} cy={size / 2} r={r} fill="none"
                    stroke={`rgb(${color})`} strokeWidth="3" strokeLinecap="round"
                    strokeDasharray={c} strokeDashoffset={offset}
                    style={{ transition: 'stroke-dashoffset 0.8s ease', filter: `drop-shadow(0 0 4px rgba(${color},0.7))` }}
                />
            </svg>
            <div className="absolute inset-0 flex flex-col items-center justify-center">
                <span className="font-display font-bold text-cyan-100 text-sm leading-none">{Math.round(pct)}<span className="text-[9px]">%</span></span>
                <span className="font-data text-[8px] text-cyan-500/70 tracking-widest mt-0.5">{label}</span>
            </div>
            {sub && <span className="font-data text-[8px] text-cyan-600/60 mt-1">{sub}</span>}
        </div>
    );
}

function Readout({ label, value, glow }) {
    return (
        <div className="flex items-center justify-between gap-3 font-data text-[10px] py-1 border-b border-cyan-500/10">
            <span className="text-cyan-600/70 tracking-wider">{label}</span>
            <span className={glow ? 'j-gold-glow' : 'text-cyan-200/90'}>{value}</span>
        </div>
    );
}

function fmtUptime(sec) {
    const h = Math.floor(sec / 3600);
    const m = Math.floor((sec % 3600) / 60);
    const s = Math.floor(sec % 60);
    return `${String(h).padStart(2, '0')}:${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`;
}

function JarvisTelemetry({ fps = 0, status = '', isConnected = false, isMuted = true, isTalking = false, printerCount = 0 }) {
    const [cpu, setCpu] = useState(0);
    const [mem, setMem] = useState(0);
    const [memUsedGb, setMemUsedGb] = useState(0);
    const [uptime, setUptime] = useState(0);
    const lastCpuRef = useRef(null);
    const lastTimeRef = useRef(null);

    useEffect(() => {
        const cores = os ? (os.cpus()?.length || 1) : 1;
        const tick = () => {
            // Real memory
            if (os) {
                const total = os.totalmem();
                const free = os.freemem();
                const used = total - free;
                setMem((used / total) * 100);
                setMemUsedGb(used / 1024 / 1024 / 1024);
                setUptime(os.uptime());
            }
            // Real CPU via process.cpuUsage() delta
            try {
                const now = performance.now();
                const cu = process.cpuUsage(); // microseconds {user, system}
                if (lastCpuRef.current && lastTimeRef.current) {
                    const dUser = cu.user - lastCpuRef.current.user;
                    const dSys = cu.system - lastCpuRef.current.system;
                    const dWall = (now - lastTimeRef.current) * 1000; // ms -> us
                    const pct = ((dUser + dSys) / dWall) * 100 / cores;
                    setCpu((prev) => prev * 0.5 + Math.max(0, Math.min(100, pct)) * 0.5); // smooth
                }
                lastCpuRef.current = cu;
                lastTimeRef.current = now;
            } catch (e) { /* process.cpuUsage unavailable */ }
        };
        tick();
        const id = setInterval(tick, 1200);
        return () => clearInterval(id);
    }, []);

    const net = isConnected ? (status === 'Model Connected' ? 'LIVE LINK' : 'ONLINE') : 'OFFLINE';

    return (
        <>
            {/* LEFT RAIL — ring gauges */}
            <div className="fixed left-4 top-1/2 -translate-y-1/2 z-[6] pointer-events-none flex flex-col items-center gap-5">
                <RingGauge value={cpu} label="CORE" sub="CPU LOAD" />
                <RingGauge value={mem} label="MEM" sub={`${memUsedGb.toFixed(1)} GB`} color="245,196,81" />
            </div>

            {/* RIGHT RAIL — readouts */}
            <div className="fixed right-4 top-1/2 -translate-y-1/2 z-[6] pointer-events-none w-[150px] holo-panel hud-corner rounded-lg px-3 py-2">
                <div className="font-data text-[9px] text-cyan-500/60 tracking-[0.25em] mb-1.5">SYSTEM STATUS</div>
                <Readout label="NET" value={net} glow={net === 'LIVE LINK'} />
                <Readout label="MIC" value={isTalking ? 'TALKING' : 'PTT READY'} glow={isTalking} />
                <Readout label="FPS" value={fps || '--'} />
                <Readout label="PRINTERS" value={printerCount} />
                <Readout label="SYS UP" value={fmtUptime(uptime)} />
                <div className="font-data text-[8px] text-cyan-700/60 mt-2 tracking-wider j-flicker">● MONITORING</div>
            </div>
        </>
    );
}

export default JarvisTelemetry;
