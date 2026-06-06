import React from 'react';
import { X, BrainCircuit, Trash2 } from 'lucide-react';

/*
 * MemoryPanel — shows JARVIS's long-term memory (Phase 2): preferences, facts,
 * and recently designed parts. `data` = { preferences:{}, facts:[], parts:[] }.
 */
function MemoryPanel({ data, onClose, onForget }) {
    if (!data) return null;
    const prefs = data.preferences || {};
    const facts = data.facts || [];
    const parts = data.parts || [];
    const empty = !Object.keys(prefs).length && !facts.length && !parts.length;

    return (
        <div className="fixed top-20 right-4 z-[80] w-[320px] max-w-[90vw] holo-panel hud-corner rounded-xl p-4 pointer-events-auto j-scroll"
             style={{ maxHeight: '72vh', overflowY: 'auto' }}>
            <div className="flex items-center justify-between mb-3">
                <div className="flex items-center gap-2">
                    <BrainCircuit size={16} className="text-cyan-400" />
                    <span className="font-display text-sm tracking-[0.25em] text-cyan-300 j-text-glow-soft">MEMORY</span>
                </div>
                <div className="flex items-center gap-2">
                    <button onClick={onForget} title="Forget everything"
                            className="text-cyan-600 hover:text-red-400 transition-colors"><Trash2 size={14} /></button>
                    <button onClick={onClose} className="text-cyan-600 hover:text-red-400 transition-colors"><X size={16} /></button>
                </div>
            </div>

            {empty ? (
                <div className="font-data text-cyan-500/60 text-xs py-6 text-center">
                    No memories yet. Tell JARVIS to remember something.
                </div>
            ) : (
                <div className="space-y-3">
                    {Object.keys(prefs).length > 0 && (
                        <Section label="PREFERENCES">
                            {Object.entries(prefs).map(([k, v]) => (
                                <div key={k} className="font-data text-xs text-cyan-100/85 flex justify-between gap-2">
                                    <span className="text-cyan-500/70">{k}</span><span>{String(v)}</span>
                                </div>
                            ))}
                        </Section>
                    )}
                    {facts.length > 0 && (
                        <Section label="FACTS">
                            {facts.map((f, i) => (
                                <div key={i} className="font-ui text-sm text-cyan-100/85 flex gap-2">
                                    <span className="text-cyan-500">•</span><span>{f}</span>
                                </div>
                            ))}
                        </Section>
                    )}
                    {parts.length > 0 && (
                        <Section label="DESIGNED PARTS">
                            {parts.slice().reverse().slice(0, 12).map((p, i) => (
                                <div key={i} className="font-ui text-sm text-cyan-100/75">{p.name}</div>
                            ))}
                        </Section>
                    )}
                </div>
            )}
        </div>
    );
}

function Section({ label, children }) {
    return (
        <div>
            <div className="font-data text-[10px] tracking-widest text-cyan-500/60 mb-1 border-b border-cyan-500/10 pb-1">{label}</div>
            <div className="space-y-1 mt-1">{children}</div>
        </div>
    );
}

export default MemoryPanel;
