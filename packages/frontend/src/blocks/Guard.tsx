import { Component } from "react";
import type { ReactNode } from "react";

interface Props {
  /** What stands there when a part inside could not be shown. */
  instead: ReactNode;
  children: ReactNode;
}

interface State {
  failed: boolean;
}

/**
 * Keeps the rest of the page when a part of it cannot be shown.
 *
 * Without a guard React removes the whole page when one part throws an error. A guard
 * tries its part again only under another `key`. React has this for classes alone.
 */
export class Guard extends Component<Props, State> {
  override state: State = { failed: false };

  static getDerivedStateFromError(): State {
    return { failed: true };
  }

  override render() {
    return this.state.failed ? this.props.instead : this.props.children;
  }
}
