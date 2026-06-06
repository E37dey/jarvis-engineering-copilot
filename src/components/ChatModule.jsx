import React, { useEffect, useRef } from 'react';

const ChatModule = ({
    messages,
    inputValue,
    setInputValue,
    handleSend,
    isModularMode,
    activeDragElement,
    position,
    width = 672, // default max-w-2xl
    height,
    onMouseDown
}) => {
    const messagesEndRef = useRef(null);

    const scrollToBottom = () => {
        messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
    };

    useEffect(() => {
        scrollToBottom();
    }, [messages]);

    return (
        <div
            id="chat"
            onMouseDown={onMouseDown}
            className={`absolute px-6 py-4 pointer-events-auto transition-all duration-200
            holo-panel hud-corner shadow-2xl rounded-xl
            ${isModularMode ? (activeDragElement === 'chat' ? 'ring-2 ring-green-500' : 'ring-1 ring-yellow-500/30') : ''}
        `}
            style={{
                left: position.x,
                top: position.y,
                transform: 'translate(-50%, 0)', // Aligned top-center
                width: width,
                height: height
            }}
        >
            {/* Header label */}
            <div className="absolute top-2 left-6 font-data text-[9px] tracking-[0.3em] text-cyan-500/50 pointer-events-none">COMMS LOG</div>

            <div
                role="log"
                aria-live="polite"
                aria-label="Conversation log"
                className="flex flex-col gap-3 overflow-y-auto mb-4 scrollbar-hide mask-image-gradient relative z-10 mt-3"
                style={{ height: height ? `calc(${height}px - 70px)` : '15rem' }}
            >
                {messages.slice(-5).map((msg, i) => {
                    const isJarvis = msg.sender !== 'You';
                    return (
                        <div key={i} className={`text-sm border-l-2 pl-3 py-1 ${isJarvis ? 'border-cyan-500/60' : 'border-yellow-600/50'}`}>
                            <span className="text-cyan-600/70 font-data text-[10px]">[{msg.time}]</span>{' '}
                            <span className={`font-bold font-display text-xs tracking-wider ${isJarvis ? 'text-cyan-300 j-text-glow-soft' : 'j-gold-glow'}`}>
                                {msg.sender === 'You' ? 'YOU' : msg.sender === 'System' ? 'SYSTEM' : 'JARVIS'}
                            </span>
                            <div className="text-cyan-100/80 mt-1 leading-relaxed">{msg.text}</div>
                        </div>
                    );
                })}
                <div ref={messagesEndRef} />
            </div>

            <div className="flex items-center gap-2 z-10 absolute bottom-4 left-6 right-6">
                <span className="font-data text-cyan-400 j-text-glow-soft select-none" aria-hidden="true">&gt;</span>
                <input
                    type="text"
                    value={inputValue}
                    onChange={(e) => setInputValue(e.target.value)}
                    onKeyDown={handleSend}
                    placeholder="INITIALIZE COMMAND..."
                    aria-label="Type a command for JARVIS"
                    className="flex-1 bg-black/50 border border-cyan-700/30 rounded-lg p-3 font-data text-cyan-50 focus:outline-none focus:border-cyan-400 focus:ring-1 focus:ring-cyan-400/40 focus:shadow-[0_0_14px_rgba(34,211,238,0.25)] transition-all placeholder-cyan-800/60 backdrop-blur-sm"
                />
            </div>
            {isModularMode && <div className={`absolute -top-6 left-0 text-xs font-bold tracking-widest ${activeDragElement === 'chat' ? 'text-green-500' : 'text-yellow-500/50'}`}>CHAT MODULE</div>}
        </div>
    );
};

export default ChatModule;
