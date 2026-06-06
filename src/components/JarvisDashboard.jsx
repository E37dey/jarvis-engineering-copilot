import React, { useEffect, useRef, useState } from 'react';

/*
 * JarvisDashboard — the full Iron-Man standby HUD: a ring of holographic panels
 * around the central arc-reactor. Pointer-events-none throughout, so it is a
 * living backdrop that never blocks the interactive windows floating above it.
 *
 * Real data where it exists (clock, CPU, MEM, uptime, link state); the rest is
 * thematic telemetry (biometrics, threat radar, signal) driven by smooth random
 * walks so the cockpit always feels alive. Replaces the old JarvisTelemetry.
 */

let os = null;
try { os = window.require ? window.require('os') : null; } catch (e) { os = null; }
let fs = null;
try { fs = window.require ? window.require('fs') : null; } catch (e) { fs = null; }

/* ---------- tiny animation hooks ---------- */
// Smooth random walk bounded to [min,max]; returns a live number.
function useDrift(initial, { min = 0, max = 100, step = 4, ms = 1500 } = {}) {
    const [v, setV] = useState(initial);
    useEffect(() => {
        const id = setInterval(() => {
            setV((p) => {
                const n = p + (Math.random() - 0.5) * step * 2;
                return Math.max(min, Math.min(max, n));
            });
        }, ms);
        return () => clearInterval(id);
    }, [min, max, step, ms]);
    return v;
}

// Scrolling series of length n for waveforms; pushes a new sample each tick.
function useSeries(n, gen, ms = 120) {
    const [arr, setArr] = useState(() => Array.from({ length: n }, (_, i) => gen(i)));
    const t = useRef(0);
    useEffect(() => {
        const id = setInterval(() => {
            t.current += 1;
            setArr((p) => [...p.slice(1), gen(t.current)]);
        }, ms);
        return () => clearInterval(id);
    }, [n, ms]);
    return arr;
}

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

/* ---------- gauges & charts ---------- */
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

function Wave({ data, color = '34,211,238', h = 36, w = 150, fill = false }) {
    const max = Math.max(...data, 1);
    const pts = data.map((d, i) => `${(i / (data.length - 1)) * w},${h - (d / max) * (h - 4) - 2}`).join(' ');
    return (
        <svg width="100%" height={h} viewBox={`0 0 ${w} ${h}`} preserveAspectRatio="none">
            {fill && <polygon points={`0,${h} ${pts} ${w},${h}`} fill={`rgba(${color},0.12)`} />}
            <polyline points={pts} fill="none" stroke={`rgb(${color})`} strokeWidth="1.2"
                style={{ filter: `drop-shadow(0 0 3px rgba(${color},0.8))` }} />
        </svg>
    );
}

/* world-map dotted backdrop (procedural blips) */
function WorldDots() {
    return (
        <svg viewBox="0 0 160 80" className="w-full h-[58px] opacity-80">
            {Array.from({ length: 130 }).map((_, i) => {
                const x = (i * 53) % 160, y = ((i * 29) % 70) + 4;
                // crude landmass mask: keep dots in a few bands
                const keep = (y < 30 && x > 10 && x < 70) || (y > 24 && y < 55 && x > 70 && x < 130) || (y > 40 && x > 40 && x < 90);
                if (!keep) return null;
                return <circle key={i} cx={x} cy={y} r="0.8" fill="rgba(34,211,238,0.5)" />;
            })}
            <circle cx="52" cy="22" r="1.6" fill="#22d3ee" className="j-blip" />
            <circle cx="104" cy="40" r="1.6" fill="#f5c451" className="j-blip" style={{ animationDelay: '0.8s' }} />
            <circle cx="78" cy="50" r="1.6" fill="#22d3ee" className="j-blip" style={{ animationDelay: '1.6s' }} />
        </svg>
    );
}

function Radar({ blips = [] }) {
    return (
        <div className="relative mx-auto" style={{ width: 96, height: 96 }}>
            {[40, 28, 16].map((rr) => (
                <div key={rr} className="absolute rounded-full border border-cyan-500/25"
                    style={{ width: rr * 2, height: rr * 2, left: 48 - rr, top: 48 - rr }} />
            ))}
            <div className="absolute left-1/2 top-0 h-1/2 w-px bg-cyan-500/20" />
            <div className="absolute top-1/2 left-0 w-full h-px bg-cyan-500/20" />
            <div className="j-radar-sweep absolute inset-0 rounded-full" />
            {blips.map((b, i) => (
                <span key={i} className="absolute rounded-full j-blip" style={{
                    left: 48 + b.x, top: 48 + b.y, width: 5, height: 5,
                    background: b.threat ? '#ff5b5b' : '#22d3ee',
                    boxShadow: `0 0 6px ${b.threat ? '#ff5b5b' : '#22d3ee'}`, animationDelay: `${i * 0.4}s`,
                }} />
            ))}
        </div>
    );
}

/* humanoid biometric silhouette */
function BodyFigure() {
    return (
        <svg viewBox="0 0 40 90" className="h-[88px] j-flicker" style={{ filter: 'drop-shadow(0 0 5px rgba(34,211,238,0.5))' }}>
            <g fill="none" stroke="rgba(34,211,238,0.7)" strokeWidth="1.2">
                <circle cx="20" cy="9" r="6" />
                <path d="M20 15 L20 50 M20 22 L7 38 M20 22 L33 38 M20 50 L11 84 M20 50 L29 84" />
            </g>
            <circle cx="20" cy="33" r="2.4" fill="#22d3ee" className="reactor-core" />
        </svg>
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
    const [memGb, setMemGb] = useState(0);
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
                setMem((used / total) * 100); setMemGb(used / 1073741824); setUptime(os.uptime());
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

    // thematic telemetry (no sensor available — smooth random walk)
    const gpu = useDrift(46, { min: 12, max: 96, step: 6 });
    const swap = useDrift(28, { min: 8, max: 55, step: 3, ms: 2500 });
    const hr = useDrift(78, { min: 64, max: 96, step: 3, ms: 1400 });
    const temp = useDrift(36.7, { min: 36.3, max: 37.2, step: 0.15, ms: 4000 });
    const o2 = useDrift(98, { min: 96, max: 99, step: 0.6, ms: 3500 });
    const signal = useDrift(92, { min: 70, max: 99, step: 4 });

    const ecg = useSeries(48, (t) => {
        const p = t % 12;
        return p === 3 ? 1 : p === 4 ? 0.15 : p === 5 ? 0.55 : 0.35 + Math.random() * 0.08;
    }, 90);
    const sig = useSeries(60, () => Math.random(), 110);
    const blips = useRef([
        { x: -22, y: -10, threat: false }, { x: 18, y: 22, threat: true },
        { x: 30, y: -18, threat: false }, { x: -12, y: 26, threat: false },
    ]).current;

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
                <Bar label="SWAP" value={swap} color="rgba(34,211,238,0.6)" />
            </Panel>

            {/* ===== TOP-CENTER — TIME ===== */}
            <div className="absolute top-3 left-1/2 -translate-x-1/2 text-center">
                <div className="font-display font-bold text-cyan-100 j-text-glow tracking-[0.18em]" style={{ fontSize: 30 }}>{clock}</div>
                <div className="font-data text-[8px] text-cyan-500/70 tracking-[0.3em] mt-0.5">{date}</div>
            </div>

            {/* ===== TOP-RIGHT — SYSTEM MONITOR ===== */}
            <Panel title="SYSTEM MONITOR" accent="gold" className="absolute top-3 right-3 w-[212px]">
                <div className="flex justify-between px-1 pt-0.5">
                    <ArcGauge value={cpu} label="CPU" />
                    <ArcGauge value={gpu} label="GPU" color="245,196,81" />
                    <ArcGauge value={mem} label="MEM" />
                    <ArcGauge value={disk} label="DISK" color="245,196,81" />
                </div>
            </Panel>

            {/* ===== MISSION OBJECTIVES (upper-right, below monitor) ===== */}
            <Panel title="MISSION OBJECTIVES" className="absolute top-[112px] right-3 w-[182px]">
                {objectives.map((o, i) => (
                    <div key={i} className="flex items-center gap-2 py-[3px]">
                        <span className="inline-block w-2.5 h-2.5 rounded-full border"
                            style={{ borderColor: o.done ? '#22d3ee' : 'rgba(34,211,238,0.3)', background: o.done ? 'rgba(34,211,238,0.6)' : 'transparent', boxShadow: o.done ? '0 0 6px #22d3ee' : 'none' }} />
                        <span className={`font-data text-[8px] tracking-wide ${o.done ? 'text-cyan-200/90' : 'text-cyan-500/60'}`}>{o.t}</span>
                    </div>
                ))}
            </Panel>

            {/* ===== MID-LEFT — BIOMETRIC FEED ===== */}
            <Panel title="BIOMETRIC FEED" className="absolute top-1/2 -translate-y-1/2 left-3 w-[196px]">
                <div className="flex gap-2">
                    <BodyFigure />
                    <div className="flex-1">
                        <div className="font-data text-[7px] text-cyan-600/70 tracking-widest">HEART RATE</div>
                        <div className="font-display font-bold text-cyan-100 text-[20px] leading-none j-text-glow">{Math.round(hr)}<span className="text-[8px] ml-0.5 text-cyan-500">BPM</span></div>
                        <Wave data={ecg} h={26} w={110} />
                        <div className="grid grid-cols-2 gap-x-2 mt-1">
                            <Mini label="BODY" value={`${temp.toFixed(1)}°C`} />
                            <Mini label="O₂" value={`${Math.round(o2)}%`} />
                        </div>
                    </div>
                </div>
            </Panel>

            {/* ===== MID-RIGHT — THREAT DETECTION ===== */}
            <Panel title="THREAT DETECTION" accent="red" className="absolute top-1/2 -translate-y-1/2 right-3 w-[172px]">
                <Radar blips={blips} />
                <div className="flex items-center justify-between mt-1">
                    <span className="font-data text-[7.5px] text-cyan-600/70 tracking-wider">THREAT LEVEL</span>
                    <span className="font-data text-[8px] text-emerald-400/90">LOW</span>
                </div>
            </Panel>

            {/* ===== BOTTOM-LEFT — NETWORK + SYSTEM LOG ===== */}
            <Panel title="NETWORK STATUS" className="absolute bottom-3 left-3 w-[214px]">
                <WorldDots />
                <div className="flex justify-between mt-1">
                    <Mini label="CONNECTIONS" value={isConnected ? '128' : '0'} />
                    <Mini label="IN" value="2.4 TB/s" />
                    <Mini label="OUT" value="1.8 TB/s" />
                </div>
                <div className="j-divider my-1.5" />
                <div className="font-data text-[8px] text-cyan-500/60 tracking-[0.25em] mb-1">SYSTEM LOG</div>
                {logLines.map((l, i) => (
                    <div key={i} className="flex gap-2 font-data text-[7.5px] leading-[1.5]">
                        <span className="text-amber-300/70 w-7">{l[0]}</span>
                        <span className="text-cyan-300/70">{l[1]}</span>
                    </div>
                ))}
            </Panel>

            {/* ===== BOTTOM-RIGHT — SIGNAL + AI CORE ===== */}
            <Panel title="SIGNAL STRENGTH" accent="gold" className="absolute bottom-3 right-3 w-[214px]">
                <div className="flex items-center justify-between">
                    <Wave data={sig} h={34} w={150} color="34,211,238" fill />
                    <span className="font-display font-bold text-cyan-100 text-[13px] j-text-glow">{Math.round(signal)}%</span>
                </div>
                <div className="j-divider my-1.5" />
                <div className="flex items-center justify-between">
                    <div>
                        <div className="font-data text-[7px] text-cyan-600/70 tracking-widest">AI CORE STATUS</div>
                        <div className="font-display text-[12px] j-gold-glow tracking-wider">J.A.R.V.I.S</div>
                    </div>
                    <div className="text-right">
                        <div className={`font-display text-[11px] tracking-wider ${isConnected ? 'text-emerald-300 j-text-glow' : 'text-cyan-600'}`}>{isConnected ? 'ONLINE' : 'STANDBY'}</div>
                        <div className="font-data text-[7px] text-cyan-500/60">UP {fmtUptime(uptime)}</div>
                    </div>
                </div>
            </Panel>

            {/* ===== BOTTOM-CENTER — holographic platform rings ===== */}
            <div className="absolute bottom-1 left-1/2 -translate-x-1/2 flex flex-col items-center" style={{ perspective: 500 }}>
                <div className="relative" style={{ transform: 'rotateX(70deg)', width: 260, height: 260 }}>
                    {[260, 200, 150, 100].map((d, i) => (
                        <div key={d} className={`reactor-ring ${i % 2 ? 'spin-cw' : 'spin-ccw'}`} style={{
                            width: d, height: d, left: (260 - d) / 2, top: (260 - d) / 2,
                            borderStyle: i % 2 ? 'dashed' : 'solid', borderColor: 'rgba(34,211,238,0.35)',
                        }} />
                    ))}
                </div>
            </div>
        </div>
    );
}

function Mini({ label, value }) {
    return (
        <div className="leading-tight">
            <div className="font-data text-[6.5px] text-cyan-600/70 tracking-widest">{label}</div>
            <div className="font-data text-[9px] text-cyan-200/90">{value}</div>
        </div>
    );
}

export default JarvisDashboard;
