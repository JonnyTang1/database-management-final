import { Component, type ErrorInfo, type ReactNode } from "react";

interface Props {
  children: ReactNode;
}

interface State {
  error: Error | null;
}

/**
 * 頁面發生未預期的錯誤時顯示錯誤訊息，避免整頁空白。
 * 由 Layout 以目前路徑作為 key 使用，切換頁面時會自動重置。
 */
export default class ErrorBoundary extends Component<Props, State> {
  state: State = { error: null };

  static getDerivedStateFromError(error: Error): State {
    return { error };
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error("Page crashed:", error, info.componentStack);
  }

  render() {
    if (!this.state.error) return this.props.children;
    return (
      <section className="card crash">
        <h2>頁面發生錯誤</h2>
        <p className="muted">請重新整理頁面，若問題持續請回報以下訊息：</p>
        <pre className="small">{this.state.error.message}</pre>
        <button className="btn" onClick={() => window.location.reload()}>
          重新整理
        </button>
      </section>
    );
  }
}
