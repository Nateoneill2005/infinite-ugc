/** Global error boundary — catches unhandled React errors and shows a recovery UI. */
import { Component, type ReactNode } from "react";
import { AlertTriangle, RefreshCw } from "lucide-react";

interface Props {
  children: ReactNode;
}

interface State {
  hasError: boolean;
  error: Error | null;
}

export class ErrorBoundary extends Component<Props, State> {
  state: State = { hasError: false, error: null };

  static getDerivedStateFromError(error: Error): State {
    return { hasError: true, error };
  }

  componentDidCatch(error: Error, info: React.ErrorInfo) {
    console.error("[ErrorBoundary]", error, info.componentStack);
  }

  handleReset = () => {
    this.setState({ hasError: false, error: null });
  };

  render() {
    if (!this.state.hasError) return this.props.children;

    return (
      <div className="flex flex-col items-center justify-center h-full min-h-[400px] px-6 text-center">
        <div className="relative mb-4">
          <div className="absolute inset-0 bg-rose-500/10 blur-2xl rounded-full" />
          <div className="relative inline-flex p-4 rounded-2xl bg-zinc-50 ring-1 ring-rose-500/20 text-rose-400">
            <AlertTriangle className="h-8 w-8" />
          </div>
        </div>
        <h2 className="text-lg font-semibold text-zinc-900 mt-2">Something went wrong</h2>
        <p className="text-sm text-zinc-500 mt-1 max-w-md">
          {this.state.error?.message || "An unexpected error occurred. Please try again."}
        </p>
        <button
          onClick={this.handleReset}
          className="mt-5 flex items-center gap-2 px-4 py-2 rounded-xl bg-gradient-to-r from-zinc-900 to-zinc-800 text-sm font-medium text-white shadow-md transition-all hover:scale-[1.02] active:scale-[0.98]"
        >
          <RefreshCw className="h-3.5 w-3.5" />
          Try again
        </button>
        {this.state.error && (
          <details className="mt-4 max-w-lg text-left">
            <summary className="text-[11px] text-zinc-600 cursor-pointer hover:text-zinc-400">
              Technical details
            </summary>
            <pre className="mt-2 text-[10px] text-zinc-600 bg-zinc-50 p-3 rounded-lg overflow-auto max-h-40 ring-1 ring-zinc-200">
              {this.state.error.stack}
            </pre>
          </details>
        )}
      </div>
    );
  }
}
