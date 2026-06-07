import React from 'react'

/**
 * Top-level React error boundary. Without this, any uncaught render error
 * (e.g. inside the Three.js Visualizer / JarvisHologram or a panel) unmounts
 * the whole tree and leaves the Electron window blank with no recovery path.
 * Here we catch it, show a recoverable fallback, and keep the app alive.
 */
class ErrorBoundary extends React.Component {
    constructor(props) {
        super(props)
        this.state = { error: null }
    }

    static getDerivedStateFromError(error) {
        return { error }
    }

    componentDidCatch(error, info) {
        // Surface to the console (and Electron dev tools) for diagnosis.
        console.error('[JARVIS ErrorBoundary] Uncaught render error:', error, info)
    }

    handleReset = () => this.setState({ error: null })

    render() {
        if (!this.state.error) return this.props.children

        return (
            <div
                role="alert"
                style={{
                    position: 'fixed',
                    inset: 0,
                    display: 'flex',
                    flexDirection: 'column',
                    alignItems: 'center',
                    justifyContent: 'center',
                    gap: '1rem',
                    background: '#0a0e14',
                    color: '#e6edf3',
                    fontFamily: 'system-ui, sans-serif',
                    padding: '2rem',
                    textAlign: 'center',
                    zIndex: 99999,
                }}
            >
                <h1 style={{ margin: 0, color: '#ff6b6b', fontSize: '1.4rem' }}>
                    JARVIS hit a render error
                </h1>
                <p style={{ maxWidth: 540, opacity: 0.85, lineHeight: 1.5 }}>
                    The interface caught an exception and stopped this view from
                    crashing the whole app. You can try to recover, or reload.
                </p>
                <pre
                    style={{
                        maxWidth: 620,
                        maxHeight: 200,
                        overflow: 'auto',
                        background: '#11161f',
                        border: '1px solid #1f2630',
                        borderRadius: 8,
                        padding: '0.75rem 1rem',
                        fontSize: '0.8rem',
                        color: '#9aa7b4',
                        textAlign: 'left',
                        whiteSpace: 'pre-wrap',
                    }}
                >
                    {String(this.state.error?.stack || this.state.error)}
                </pre>
                <div style={{ display: 'flex', gap: '0.75rem' }}>
                    <button
                        onClick={this.handleReset}
                        style={btnStyle('#1f6feb')}
                        aria-label="Try to recover the interface"
                    >
                        Try to recover
                    </button>
                    <button
                        onClick={() => window.location.reload()}
                        style={btnStyle('#30363d')}
                        aria-label="Reload the application"
                    >
                        Reload app
                    </button>
                </div>
            </div>
        )
    }
}

function btnStyle(bg) {
    return {
        background: bg,
        color: '#fff',
        border: 'none',
        borderRadius: 6,
        padding: '0.55rem 1.1rem',
        fontSize: '0.9rem',
        cursor: 'pointer',
    }
}

export default ErrorBoundary
