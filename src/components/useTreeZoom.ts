"use client";

import { useCallback, useEffect, useRef, useState, type RefObject } from "react";
import { select, zoom, zoomIdentity, type ZoomBehavior } from "d3";

export interface ZoomState {
  k: number;
  x: number;
  y: number;
}

const IDENTITY: ZoomState = { k: 1, x: 0, y: 0 };
export const MAX_ZOOM = 12;

/**
 * Wheel / pinch zoom and drag pan for an SVG with a square viewBox of
 * half-width `half` centered on the origin. Returns the transform to apply to
 * the drawing group and the actions behind the buttons and keys.
 *
 * A one-finger touch pans only once the tree is zoomed in, so that at 1× a
 * swipe still scrolls the page.
 */
export function useTreeZoom(svgRef: RefObject<SVGSVGElement | null>, half: number) {
  const [state, setState] = useState<ZoomState>(IDENTITY);
  const behavior = useRef<ZoomBehavior<SVGSVGElement, unknown> | null>(null);
  const scale = useRef(1);

  useEffect(() => {
    const el = svgRef.current;
    if (!el) return;
    const z = zoom<SVGSVGElement, unknown>()
      .scaleExtent([1, MAX_ZOOM])
      .extent([[-half, -half], [half, half]])
      .translateExtent([[-half, -half], [half, half]])
      .filter((event: Event) => {
        const e = event as MouseEvent & TouchEvent;
        if (e.type === "wheel") return true;
        if (e.type.startsWith("touch")) return e.touches.length > 1 || scale.current > 1;
        return !e.ctrlKey && !e.button;
      })
      .on("zoom", (event) => {
        const { k, x, y } = event.transform;
        scale.current = k;
        setState({ k, x, y });
      });
    const svg = select(el);
    svg.call(z).on("dblclick.zoom", null);
    behavior.current = z;
    return () => {
      svg.on(".zoom", null);
      behavior.current = null;
    };
  }, [svgRef, half]);

  const run = useCallback(
    (action: (z: ZoomBehavior<SVGSVGElement, unknown>, svg: ReturnType<typeof select<SVGSVGElement, unknown>>) => void) => {
      const el = svgRef.current;
      const z = behavior.current;
      if (el && z) action(z, select<SVGSVGElement, unknown>(el));
    },
    [svgRef],
  );

  const zoomBy = useCallback((factor: number) => run((z, svg) => z.scaleBy(svg, factor)), [run]);
  /** Pan by a fraction of the visible width/height. */
  const panBy = useCallback(
    (dx: number, dy: number) =>
      run((z, svg) => z.translateBy(svg, (dx * 2 * half) / scale.current, (dy * 2 * half) / scale.current)),
    [run, half],
  );
  const reset = useCallback(() => run((z, svg) => z.transform(svg, zoomIdentity)), [run]);

  return {
    state,
    transform: `translate(${state.x},${state.y}) scale(${state.k})`,
    zoomed: state.k !== 1 || state.x !== 0 || state.y !== 0,
    zoomBy,
    panBy,
    reset,
  };
}
