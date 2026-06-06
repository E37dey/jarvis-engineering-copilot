import React from 'react';
import { X, Layers, AlertTriangle, CheckCircle2 } from 'lucide-react';

/*
 * PrintReadinessPanel — Phase 4 DFM / print-readiness readout for the last
 * generated model. `data` = analyze_stl() output.
 */
function PrintReadinessPanel({ data, onClose }) {
    if (!data || data.error) return null;
    const d = data.dimensions_mm || [0, 0, 0];
    const warnings = data.warnings || [];
    const ok = warnings.length === 0;

    return (
        <div className="fixed bottom-28 right-4 z-[80] w-[300px] max-w-[90vw] holo-panel hud-corner rounded-xl p-4 pointer-events-auto">
            <div className="flex items-center justify-between mb-3">
                <div className="flex items-center gap-2">
                    <Layers size={16} className="text-cyan-400" />
                    <span className="font-display text-sm tracking-[0.2em] text-cyan-300 j-text-glow-soft">PRINT CHECK</span>
                </div>
                <button onClick={onClose} className="text-cyan-600 hover:text-red-400 transition-colors"><X size={16} /></button>
            </div>

            <div className="grid grid-cols-2 gap-2 font-data text-xs mb-3">
                <Metric label="SIZE" value={`${d[0]}×${d[1]}×${d[2]}mm`} />
                <Metric label="MATERIAL" value={`${data.mass_g}g ${data.material}`} />
                <Metric label="COST" value={`$${data.cost}`} glow />
                <Metric label="TIME" value={`~${data.est_time_min}min`} />
                <Metric label="VOLUME" value={`${data.volume_cm3}cm³`} />
                <Metric label="SUPPORTS" value={data.needs_supports ? `${data.overhang_pct}% ⚠` : 'none'}
                        cls={data.needs_supports ? 'text-amber-400' : 'text-green-400'} />
            </div>

            <div className={`flex items-start gap-2 text-xs rounded-lg p-2 border ${ok
                ? 'border-green-500/30 bg-green-500/5 text-green-300'
                : 'border-amber-500/30 bg-amber-500/5 text-amber-200'}`}>
                {ok ? <CheckCircle2 size={14} className="mt-0.5 shrink-0" />
                    : <AlertTriangle size={14} className="mt-0.5 shrink-0" />}
                <div className="font-ui leading-snug">
                    {ok ? 'No print issues detected.' : warnings.map((w, i) => <div key={i}>{w}</div>)}
                </div>
            </div>
        </div>
    );
}

function Metric({ label, value, cls = 'text-cyan-100/90', glow }) {
    return (
        <div>
            <div className="text-cyan-600/60 text-[9px] tracking-widest">{label}</div>
            <div className={`${glow ? 'j-gold-glow' : cls} font-ui text-sm`}>{value}</div>
        </div>
    );
}

export default PrintReadinessPanel;
