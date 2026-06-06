import React from 'react';
import { Mic, MicOff, Settings, Power, Video, VideoOff, Hand, Lightbulb, Printer, Globe, Box, ScanSearch, BrainCircuit, FileText, ShieldCheck } from 'lucide-react';

const ToolsModule = ({
    isConnected,
    isMuted,
    isTalking,
    onPttStart,
    onPttStop,
    isVideoOn,
    isHandTrackingEnabled,
    showSettings,
    onTogglePower,
    onToggleMute,
    onToggleVideo,
    onToggleSettings,

    onToggleHand,
    onDiagnose,
    onAnalyzeDoc,
    onToggleMemory,
    showMemory,
    onToggleSecurity,
    showSecurity,
    onToggleKasa,
    showKasaWindow,
    onTogglePrinter,
    showPrinterWindow,
    onToggleCad,
    showCadWindow,
    onToggleBrowser,
    showBrowserWindow,
    activeDragElement,

    position,
    onMouseDown
}) => {
    return (
        <div
            id="tools"
            onMouseDown={onMouseDown}
            className={`absolute px-6 py-3 transition-all duration-200
                        holo-panel shadow-2xl rounded-full`}
            style={{
                left: position.x,
                top: position.y,
                transform: 'translate(-50%, -50%)',
                pointerEvents: 'auto'
            }}
        >
            <div className="flex justify-center gap-6 relative z-10">
                {/* Power Button */}
                <button
                    onClick={onTogglePower}
                    className={`p-3 rounded-full border-2 transition-all duration-300 ${isConnected
                        ? 'border-green-500 bg-green-500/10 text-green-500 hover:bg-green-500/20 shadow-[0_0_15px_rgba(34,197,94,0.3)]'
                        : 'border-gray-600 bg-gray-600/10 text-gray-500 hover:bg-gray-600/20'
                        } `}
                >
                    <Power size={24} />
                </button>

                {/* Push-to-Talk Button — HOLD to talk (mouse or Spacebar) */}
                <button
                    onMouseDown={(e) => { e.preventDefault(); onPttStart && onPttStart(); }}
                    onMouseUp={() => onPttStop && onPttStop()}
                    onMouseLeave={() => onPttStop && onPttStop()}
                    onTouchStart={(e) => { e.preventDefault(); onPttStart && onPttStart(); }}
                    onTouchEnd={() => onPttStop && onPttStop()}
                    disabled={!isConnected}
                    title="Hold to talk (or hold Spacebar)"
                    className={`relative p-3 rounded-full border-2 transition-all duration-150 select-none ${!isConnected
                        ? 'border-gray-800 text-gray-800 cursor-not-allowed'
                        : isTalking
                            ? 'border-cyan-300 bg-cyan-400/30 text-cyan-100 scale-110 shadow-[0_0_22px_rgba(34,211,238,0.8)]'
                            : 'border-cyan-700 text-cyan-500 hover:border-cyan-400 hover:text-cyan-300 hover:bg-cyan-500/10'
                        } `}
                >
                    {isTalking ? <Mic size={24} /> : <MicOff size={24} />}
                    {isTalking && (
                        <span className="absolute -top-6 left-1/2 -translate-x-1/2 font-data text-[9px] tracking-widest text-cyan-300 whitespace-nowrap">TALKING</span>
                    )}
                </button>

                {/* Video Button */}
                <button
                    onClick={onToggleVideo}
                    className={`p-3 rounded-full border-2 transition-all duration-300 ${isVideoOn
                        ? 'border-purple-500 bg-purple-500/10 text-purple-500 hover:bg-purple-500/20 shadow-[0_0_15px_rgba(168,85,247,0.3)]'
                        : 'border-cyan-900 text-cyan-700 hover:border-cyan-500 hover:text-cyan-500'
                        } `}
                >
                    {isVideoOn ? <Video size={24} /> : <VideoOff size={24} />}
                </button>

                {/* Settings Button */}
                <button
                    onClick={onToggleSettings}
                    className={`p-3 rounded-full border-2 transition-all ${showSettings ? 'border-cyan-400 text-cyan-400 bg-cyan-900/20' : 'border-cyan-900 text-cyan-700 hover:border-cyan-500 hover:text-cyan-500'
                        } `}
                >
                    <Settings size={24} />
                </button>

                {/* Hand Tracking Toggle */}
                <button
                    onClick={onToggleHand}
                    className={`p-3 rounded-full border-2 transition-all duration-300 ${isHandTrackingEnabled
                        ? 'border-orange-500 bg-orange-500/10 text-orange-500 hover:bg-orange-500/20 shadow-[0_0_15px_rgba(249,115,22,0.3)]'
                        : 'border-cyan-900 text-cyan-700 hover:border-cyan-500 hover:text-cyan-500'
                        } `}
                >
                    <Hand size={24} />
                </button>

                {/* Diagnose Broken Part (Phase 3) */}
                <button
                    onClick={onDiagnose}
                    disabled={!isConnected}
                    title="Diagnose a broken part (camera)"
                    className={`p-3 rounded-full border-2 transition-all duration-300 ${!isConnected
                        ? 'border-gray-800 text-gray-800 cursor-not-allowed'
                        : 'border-amber-600/60 text-amber-400 hover:border-amber-400 hover:text-amber-300 hover:bg-amber-500/10 hover:shadow-[0_0_15px_rgba(245,196,81,0.3)]'
                        } `}
                >
                    <ScanSearch size={24} />
                </button>

                {/* Document / datasheet ingestion (Phase 6c) */}
                <button
                    onClick={onAnalyzeDoc}
                    disabled={!isConnected}
                    title="Upload a document / datasheet for JARVIS to analyze"
                    className={`p-3 rounded-full border-2 transition-all duration-300 ${!isConnected
                        ? 'border-gray-800 text-gray-800 cursor-not-allowed'
                        : 'border-cyan-800 text-cyan-600 hover:border-cyan-400 hover:text-cyan-300 hover:bg-cyan-500/10'
                        } `}
                >
                    <FileText size={24} />
                </button>

                {/* Security / permissions */}
                <button
                    onClick={onToggleSecurity}
                    title="Security & permissions"
                    className={`p-3 rounded-full border-2 transition-all duration-300 ${showSecurity
                        ? 'border-green-300 bg-green-400/15 text-green-200 shadow-[0_0_15px_rgba(34,197,94,0.35)]'
                        : 'border-green-800/60 text-green-600 hover:border-green-400 hover:text-green-300 hover:bg-green-500/10'
                        } `}
                >
                    <ShieldCheck size={24} />
                </button>

                {/* Long-term Memory (Phase 2) */}
                <button
                    onClick={onToggleMemory}
                    title="JARVIS memory"
                    className={`p-3 rounded-full border-2 transition-all duration-300 ${showMemory
                        ? 'border-cyan-300 bg-cyan-400/20 text-cyan-200 shadow-[0_0_15px_rgba(34,211,238,0.4)]'
                        : 'border-cyan-800 text-cyan-600 hover:border-cyan-400 hover:text-cyan-300 hover:bg-cyan-500/10'
                        } `}
                >
                    <BrainCircuit size={24} />
                </button>

                {/* Kasa Light Control */}
                <button
                    onClick={onToggleKasa}
                    className={`p-3 rounded-full border-2 transition-all duration-300 ${showKasaWindow
                        ? 'border-yellow-300 bg-yellow-300/10 text-yellow-300 hover:bg-yellow-300/20 shadow-[0_0_15px_rgba(253,224,71,0.3)]'
                        : 'border-cyan-900 text-cyan-700 hover:border-cyan-500 hover:text-cyan-500'
                        } `}
                >
                    <Lightbulb size={24} />
                </button>

                {/* 3D Printer Control */}
                <button
                    onClick={onTogglePrinter}
                    className={`p-3 rounded-full border-2 transition-all duration-300 ${showPrinterWindow
                        ? 'border-green-400 bg-green-400/10 text-green-400 hover:bg-green-400/20'
                        : 'border-cyan-900 text-cyan-700 hover:border-green-500 hover:text-green-500'
                        } `}
                >
                    <Printer size={24} />
                </button>

                {/* CAD Agent Toggle */}
                <button
                    onClick={onToggleCad}
                    className={`p-3 rounded-full border-2 transition-all duration-300 ${showCadWindow
                        ? 'border-cyan-400 bg-cyan-400/10 text-cyan-400 hover:bg-cyan-400/20 shadow-[0_0_15px_rgba(34,211,238,0.3)]'
                        : 'border-cyan-900 text-cyan-700 hover:border-cyan-500 hover:text-cyan-500'
                        } `}
                >
                    <Box size={24} />
                </button>

                {/* Web Agent Toggle */}
                <button
                    onClick={onToggleBrowser}
                    className={`p-3 rounded-full border-2 transition-all duration-300 ${showBrowserWindow
                        ? 'border-blue-400 bg-blue-400/10 text-blue-400 hover:bg-blue-400/20 shadow-[0_0_15px_rgba(96,165,250,0.3)]'
                        : 'border-cyan-900 text-cyan-700 hover:border-blue-500 hover:text-blue-500'
                        } `}
                >
                    <Globe size={24} />
                </button>
            </div>
        </div>
    );
};

export default ToolsModule;
