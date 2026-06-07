import React, { useEffect, useRef, useState } from 'react';

/*
 * JarvisDashboard — lightweight standby HUD backdrop.
 *
 * Shows REAL telemetry only (clock, CPU, MEM, DISK, uptime, link state) plus
 * mission status and the system log. The decorative fake panels (biometric feed,
 * threat radar, network throughput, signal strength) and their continuous
 * animations/intervals were removed to cut GPU/CPU load and visual clutter —
 * they were thematic-only and contributed to UI lag. pointer-events-none, so it
 * stays a backdrop beneath the interactive windows.
 */

let os = null;
try { os = window.require ? window.require('os') : null; } catch (e) { os = null; }
let fs = null;
try { fs = window.require ? window.require('fs') : null; } catch (e) { fs = null; }

/* ---------- shared chrome ---------- */
function Panel({ title, className = '', style, children, accent = 'cyan' }) {
    const color = accent === 'gold' ? 'text-amber-300/80' : accent === 'red' ? 'text-red-400/80' : 'text-cyan-400/70';
    return (
        <div className={`holo-panel hud-corner rounded-md px-3 py-2 ${className}`} style={style}>
            <div className={`font-data text-[8.5px] tracking-[0.28em] mb-1.5 ${color}`}>{title}</div>
            {children}
        </div>
    );
}

function ArcGauge({ value, label, color = '34,211,238', size = 52 }) {
    const r = (size - 8) / 2;
    const circ = Math.PI * r; // semicircle
    const pct = Math.max(0, Math.min(100, value));
    const off = circ - (pct / 100) * circ;
    return (
        <div className="flex flex-col items-center" style={{ width: size + 6 }}>
            <svg width={size} height={size / 2 + 6} className="overflow-visible">
                <path d={`M4 ${size / 2} A ${r} ${r} 0 0 1 ${size - 4} ${size / 2}`} fill="none"
                    stroke="rgba(34,211,238,0.12)" strokeWidth="3" />
                <path d={`M4 ${size / 2} A ${r} ${r} 0 0 1 ${size - 4} ${size / 2}`} fill="none"
                    stroke={`rgb(${color})`} strokeWidth="3" strokeLinecap="round"
                    strokeDasharray={circ} strokeDashoffset={off}
                    style={{ transition: 'stroke-dashoffset 0.7s ease', filter: `drop-shadow(0 0 3px rgba(${color},0.7))` }} />
            </svg>
            <span className="font-display font-bold text-cyan-100 text-[11px] -mt-1 leading-none">{Math.round(pct)}<span className="text-[7px]">%</span></span>
            <span className="font-data text-[7px] text-cyan-500/70 tracking-widest mt-0.5">{label}</span>
        </div>
    );
}

function Ring({ value, size = 70, color = '34,211,238' }) {
    const r = (size - 10) / 2;
    const c = 2 * Math.PI * r;
    const off = c - (Math.max(0, Math.min(100, value)) / 100) * c;
    return (
        <svg width={size} height={size} className="-rotate-90">
            <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke="rgba(34,211,238,0.1)" strokeWidth="3" strokeDasharray="2 3" />
            <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke={`rgb(${color})`} strokeWidth="3" strokeLinecap="round"
                strokeDasharray={c} strokeDashoffset={off}
                style={{ transition: 'stroke-dashoffset 0.8s ease', filter: `drop-shadow(0 0 4px rgba(${color},0.7))` }} />
        </svg>
    );
}

function Bar({ label, value, color = 'rgba(34,211,238,0.85)' }) {
    return (
        <div className="flex items-center gap-2 my-[3px]">
            <span className="font-data text-[7.5px] text-cyan-500/70 w-9 tracking-wide">{label}</span>
            <div className="flex-1 flex gap-[2px] h-[6px]">
                {Array.from({ length: 16 }).map((_, i) => (
                    <span key={i} className="flex-1 rounded-[1px]" style={{
                        background: i < Math.round(value / 100 * 16) ? color : 'rgba(34,211,238,0.1)',
                        boxShadow: i < Math.round(value / 100 * 16) ? `0 0 4px ${color}` : 'none',
                    }} />
                ))}
            </div>
            <span className="font-data text-[7.5px] text-cyan-200/80 w-6 text-right">{Math.round(value)}%</span>
        </div>
    );
}

function fmtUptime(sec) {
    const h = Math.floor(sec / 3600), m = Math.floor((sec % 3600) / 60), s = Math.floor(sec % 60);
    return `${String(h).padStart(2, '0')}:${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`;
}

/* ============================================================ */
function JarvisDashboard({ fps = 0, status = '', isConnected = false, isTalking = false, printerCount = 0 }) {
    // real telemetry
    const [cpu, setCpu] = useState(0);
    const [mem, setMem] = useState(0);
    const [uptime, setUptime] = useState(0);
    const [clock, setClock] = useState('--:--:--');
    const [date, setDate] = useState('');
    const [disk, setDisk] = useState(0);
    const lastCpu = useRef(null); const lastT = useRef(null);

    useEffect(() => {
        const cores = os ? (os.cpus()?.length || 1) : 1;
        const tick = () => {
            const d = new Date();
            setClock(d.toLocaleTimeString('en-GB'));
            setDate(d.toLocaleDateString('en-GB', { weekday: 'long', day: '2-digit', month: 'short', year: 'numeric' }).toUpperCase());
            if (os) {
                const total = os.totalmem(), free = os.freemem(), used = total - free;
                setMem((used / total) * 100); setUptime(os.uptime());
            }
            try {
                const now = performance.now(), cu = process.cpuUsage();
                if (lastCpu.current && lastT.current) {
                    const dU = cu.user - lastCpu.current.user, dS = cu.system - lastCpu.current.system;
                    const dW = (now - lastT.current) * 1000;
                    const pct = ((dU + dS) / dW) * 100 / cores;
                    setCpu((p) => p * 0.5 + Math.max(0, Math.min(100, pct)) * 0.5);
                }
                lastCpu.current = cu; lastT.current = now;
            } catch (e) { /* noop */ }
        };
        tick();
        const id = setInterval(tick, 1000);
        // Real disk usage (changes slowly) — sample every 15s via fs.statfs.
        const readDisk = () => {
            if (!fs || !fs.statfs) return;
            try {
                fs.statfs(os && os.platform() === 'win32' ? 'C:/' : '/', (err, s) => {
                    if (!err && s && s.blocks) setDisk(((s.blocks - s.bfree) / s.blocks) * 100);
                });
            } catch (e) { /* noop */ }
        };
        readDisk();
        const diskId = setInterval(readDisk, 15000);
        return () => { clearInterval(id); clearInterval(diskId); };
    }, []);

    const objectives = [
        { t: 'Engineering co-pilot online', done: true },
        { t: 'CAD / STEP pipeline ready', done: true },
        { t: 'Parts catalog linked', done: isConnected },
        { t: 'Awaiting directive, Sir', done: false },
    ];
    const logLines = [
        ['BOOT', 'core modules loaded'],
        ['LINK', isConnected ? 'gemini live connected' : 'link standby'],
        ['CAD', 'build123d + step-first ready'],
        ['AI', isTalking ? 'speaking…' : 'jarvis core online'],
    ];

    return (
        <div className="fixed inset-0 z-[6] pointer-events-none select-none font-ui text-cyan-100">

            {/* ===== TOP-LEFT — SYSTEM OVERVIEW ===== */}
            <Panel title="SYSTEM OVERVIEW" className="absolute top-3 left-3 w-[208px]">
                <div className="flex items-center gap-3">
                    <div className="relative">
                        <Ring value={cpu} size={64} />
                        <div className="absolute inset-0 flex flex-col items-center justify-center">
                            <span className="font-display font-bold text-cyan-100 text-[12px] leading-none">{Math.round(cpu)}<span className="text-[7px]">%</span></span>
                        </div>
                    </div>
                    <div className="flex-1">
                        <div className="font-data text-[7px] text-cyan-600/70 tracking-widest">STATUS</div>
                        <div className="font-display text-[12px] j-text-glow text-cyan-200 leading-tight">OPERATIONAL</div>
                        <div className="font-data text-[7px] text-emerald-400/80 mt-0.5 j-flicker">● ALL SYSTEMS NOMINAL</div>
                    </div>
                </div>
                <div className="j-divider my-1.5" />
                <Bar label="CPU" value={cpu} />
                <Bar label="RAM" value={mem} color="rgba(245,196,81,0.85)" />
            </Panel>

            {/* ===== TOP-CENTER — TIME ===== */}
            <div className="absolute top-3 left-1/2 -translate-x-1/2 text-center">
                <div className="font-display font-bold text-cyan-100 j-text-glow tracking-[0.18em]" style={{ fontSize: 30 }}>{clock}</div>
                <div className="font-data text-[8px] text-cyan-500/70 tracking-[0.3em] mt-0.5">{date}</div>
            </div>

            {/* ===== TOP-RIGHT — SYSTEM MONITOR (real CPU/MEM/DISK) ===== */}
            <Panel title="SYSTEM MONITOR" accent="gold" className="absolute top-3 right-3 w-[168px]">
                <div className="flex justify-between px-1 pt-0.5">
                    <ArcGauge value={cpu} label="CPU" />
                    <ArcGauge value={mem} label="MEM" />
                    <ArcGauge value={disk} label="DISK" color="245,196,81" />
                </div>
            </Panel>

            {/* ===== MISSION OBJECTIVES ===== */}
            <Panel title="MISSION OBJECTIVES" className="absolute top-[104px] right-3 w-[182px]">
                {objectives.map((o, i) => (
                    <div key={i} className="flex items-center gap-2 py-[3px]">
                        <span className="inline-block w-2.5 h-2.5 rounded-full border"
                            style={{ borderColor: o.done ? '#22d3ee' : 'rgba(34,211,238,0.3)', background: o.done ? 'rgba(34,211,238,0.6)' : 'transparent', boxShadow: o.done ? '0 0 6px #22d3ee' : 'none' }} />
                        <span className={`font-data text-[8px] tracking-wide ${o.done ? 'text-cyan-200/90' : 'text-cyan-500/60'}`}>{o.t}</span>
                    </div>
                ))}
            </Panel>

            {/* ===== BOTTOM-LEFT — SYSTEM LOG ===== */}
            <Panel title="SYSTEM LOG" className="absolute bottom-3 left-3 w-[214px]">
                {logLines.map((l, i) => (
                    <div key={i} className="flex gap-2 font-data text-[8px] leading-[1.6]">
                        <span className="text-amber-300/70 w-7">{l[0]}</span>
                        <span className="text-cyan-300/80">{l[1]}</span>
                    </div>
                ))}
            </Panel>

            {/* ===== BOTTOM-RIGHT — AI CORE ===== */}
            <Panel title="AI CORE" accent="gold" className="absolute bottom-3 right-3 w-[200px]">
                <div className="flex items-center justify-between">
                    <div>
                        <div className="font-data text-[7px] text-cyan-600/70 tracking-widest">AI CORE STATUS</div>
                        <div className="font-display text-[13px] j-gold-glow tracking-wider">J.A.R.V.I.S</div>
                    </div>
                    <div className="text-right">
                        <div className={`font-display text-[11px] tracking-wider ${isConnected ? 'text-emerald-300 j-text-glow' : 'text-cyan-600'}`}>{isConnected ? 'ONLINE' : 'STANDBY'}</div>
                        <div className="font-data text-[7px] text-cyan-500/60">UP {fmtUptime(uptime)}</div>
                    </div>
                </div>
            </Panel>

        </div>
    );
}

export default JarvisDashboard;
