import { useEffect, useReducer, useRef } from "react";

/**
 * The template's page logic was written against a tiny "DCLogic" base class:
 * React-like `state`, `setState`, `renderVals()` and lifecycle hooks. This is
 * that class, so the template's own code (the landing slider, Bloodstream Run)
 * runs here unchanged instead of being rewritten.
 */
export class DCLogic {
  props: Record<string, unknown>;
  state: Record<string, unknown> = {};
  _notify: (() => void) | null = null;
  onState?: (next: Record<string, unknown>) => void;

  constructor(props: Record<string, unknown> = {}) {
    this.props = props;
  }

  setState(patch: Record<string, unknown>) {
    this.state = { ...this.state, ...patch };
    this.onState?.(this.state);
    this._notify?.();
  }

  componentDidMount?(): void;
  componentWillUnmount?(): void;
  renderVals(): Record<string, unknown> {
    return {};
  }
}

type LogicClass<T extends DCLogic> = new (props: Record<string, unknown>) => T;

/** Instantiate a template logic class once and re-render when it changes. */
export function useDcLogic<T extends DCLogic>(
  Logic: LogicClass<T>,
  onState?: (state: Record<string, unknown>) => void,
): { logic: T; vals: Record<string, any> } {
  const [, bump] = useReducer((n: number) => n + 1, 0);
  const ref = useRef<T | null>(null);
  if (ref.current === null) ref.current = new Logic({});
  const logic = ref.current;
  logic.onState = onState;

  useEffect(() => {
    logic._notify = bump;
    logic.componentDidMount?.();
    return () => {
      logic._notify = null;
      logic.componentWillUnmount?.();
    };
    // The class instance lives for the page's lifetime.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return { logic, vals: logic.renderVals() };
}
