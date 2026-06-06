import React from 'react';
import { X, ScanSearch } from 'lucide-react';

/*
 * DiagnosisPanel — shows the result of a broken-part diagnosis (Phase 3).
 * `data` is either { status: 'analyzing' } or the full Diagnosis object
 * { status:'done', part_name, material_guess, damage_type, severity, approach,
 *   spoken_summary, fix_steps[], cad_prompt }.
 */
const SEV = { low: 'text-green-400', medium: 'text-yellow-400', high: 'text-red-400' };
const APPROACH_LABEL = {
    advice: 'ADVICE',
    repair_aid: 'REPAIR AID — printing',
    replacement: 'REPLACEMENT — printing',
};

function DiagnosisPanel({ data, onClose }) {
    if (!data) return null;
    const analyzing = data.status === 'analyzing';

    return (
        <div
            className="fixed top-20 left-1/2 -translate-x-1/2 z-[80] w-[460px] max-w-[92vw] holo-panel hud-corner rounded-xl p-4 pointer-events-auto j-scroll"
            style={{ maxHeight: '70vh', overflowY: 'auto' }}
        >
            <div className="flex items-center justify-between mb-3">
                <div className="flex items-center gap-2">
                    <ScanSearch size={16} className="text-cyan-400" />
                    <span className="font-display text-sm tracking-[0.25em] text-cyan-300 j-text-glow-soft">DIAGNOSIS</span>
                </div>
                <button onClick={onClose} className="text-cyan-600 hover:text-red-400 transition-colors"><X size={16} /></button>
            </div>

            {analyzing ? (
                <div className="font-data text-cyan-300/80 text-sm py-6 text-center j-flicker">
                    ▰▰▰ ANALYSING COMPONENT ▰▰▰
                </div>
            ) : (
                <div className="space-y-3">
                    <div className="grid grid-cols-2 gap-2 font-data text-xs">
                        <Field label="PART" value={data.part_name} />
                        <Field label="MATERIAL" value={data.material_guess} />
                        <Field label="DAMAGE" value={data.damage_type} />
                        <Field label="SEVERITY" value={(data.severity || '').toUpperCase()} cls={SEV[data.severity] || 'text-cyan-200'} />
                    </div>

                    <div className="font-data text-[10px] tracking-widest text-cyan-500/70">RECOMMENDATION</div>
                    <div className="font-ui text-cyan-100/90 text-sm leading-relaxed border-l-2 border-cyan-500/50 pl-3">
                        {data.spoken_summary}
                    </div>

                    <div className="inline-block font-data text-[10px] j-gold-glow border border-yellow-700/40 px-2 py-0.5 rounded">
                        {APPROACH_LABEL[data.approach] || data.approach}
                    </div>

                    {Array.isArray(data.fix_steps) && data.fix_steps.length > 0 && (
                        <div>
                            <div className="font-data text-[10px] tracking-widest text-cyan-500/70 mt-2 mb-1">FIX STEPS</div>
                            <ol className="space-y-1">
                                {data.fix_steps.map((s, i) => (
                                    <li key={i} className="font-ui text-cyan-100/80 text-sm flex gap-2">
                                        <span className="text-cyan-500 font-data">{i + 1}.</span>
                                        <span>{s}</span>
                                    </li>
                                ))}
                            </ol>
                        </div>
                    )}

                    {data.cad_prompt && (
                        <div className="font-data text-[10px] text-cyan-500/60 mt-2 border-t border-cyan-500/10 pt-2">
                            ⚙ Generating model… it will appear in the CAD window.
                        </div>
                    )}
                </div>
            )}
        </div>
    );
}

function Field({ label, value, cls = 'text-cyan-200' }) {
    return (
        <div>
            <div className="text-cyan-600/60 text-[9px] tracking-widest">{label}</div>
            <div className={`${cls} font-ui text-sm`}>{value || '—'}</div>
        </div>
    );
}

export default DiagnosisPanel;
