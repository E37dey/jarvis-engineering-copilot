import React from 'react';
import { X, ShieldCheck, Ban, CheckCircle2 } from 'lucide-react';

/*
 * SecurityPanel — shows JARVIS's data-protection posture and the audit log of
 * sensitive actions (allowed + blocked). data = { events: [{ts, kind, detail, allowed}] }.
 */
const PROTECTIONS = [
    'Destructive commands blocked (rm -rf, format, shutdown…)',
    'Secret files protected (.env, keys, credentials)',
    'Secrets redacted from all command output',
    'Every system action requires your confirmation',
];

function SecurityPanel({ data, onClose }) {
    const events = (data && data.events) ? data.events.slice().reverse() : [];
    return (
        <div className="fixed top-20 right-4 z-[80] w-[360px] max-w-[92vw] holo-panel hud-corner rounded-xl p-4 pointer-events-auto j-scroll"
             style={{ maxHeight: '74vh', overflowY: 'auto' }}>
            <div className="flex items-center justify-between mb-3">
                <div className="flex items-center gap-2">
                    <ShieldCheck size={16} className="text-cyan-400" />
                    <span className="font-display text-sm tracking-[0.25em] text-cyan-300 j-text-glow-soft">SECURITY</span>
                </div>
                <button onClick={onClose} className="text-cyan-600 hover:text-red-400 transition-colors"><X size={16} /></button>
            </div>

            <div className="font-data text-[10px] tracking-widest text-cyan-500/60 mb-1">ACTIVE PROTECTIONS</div>
            <div className="space-y-1 mb-3">
                {PROTECTIONS.map((p, i) => (
                    <div key={i} className="flex items-start gap-2 font-ui text-xs text-green-300/90">
                        <CheckCircle2 size={12} className="mt-0.5 shrink-0 text-green-400" /><span>{p}</span>
                    </div>
                ))}
            </div>

            <div className="j-divider my-2" />
            <div className="font-data text-[10px] tracking-widest text-cyan-500/60 mb-1">ACTION LOG</div>
            {events.length === 0 ? (
                <div className="font-data text-cyan-600/50 text-xs py-3 text-center">No sensitive actions yet.</div>
            ) : (
                <div className="space-y-1">
                    {events.slice(0, 30).map((e, i) => (
                        <div key={i} className="flex items-start gap-2 font-data text-[11px]">
                            {e.allowed
                                ? <CheckCircle2 size={11} className="mt-0.5 shrink-0 text-cyan-400" />
                                : <Ban size={11} className="mt-0.5 shrink-0 text-red-400" />}
                            <div className="min-w-0">
                                <span className={e.allowed ? 'text-cyan-300' : 'text-red-400'}>{e.kind}</span>
                                <div className="text-cyan-100/60 truncate">{e.detail}</div>
                            </div>
                        </div>
                    ))}
                </div>
            )}
        </div>
    );
}

export default SecurityPanel;
