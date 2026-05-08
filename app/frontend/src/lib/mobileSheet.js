import { useCallback, useEffect, useMemo, useRef, useState } from "react";

export const MOBILE_VIEWPORT_FALLBACK_HEIGHT = 844;
export const MOBILE_SHEET_COLLAPSED_BASE_HEIGHT = 108;
export const MOBILE_SHEET_DEFAULT_RATIO = 0.382;
export const MOBILE_SHEET_EXPANDED_RATIO = 1;

export function readMobileSafeAreaBottom() {
  if (typeof window === "undefined" || typeof document === "undefined") {
    return 0;
  }

  try {
    const value = window
      .getComputedStyle(document.documentElement)
      .getPropertyValue("--safe-area-bottom");
    const parsed = Number.parseFloat(value);

    return Number.isFinite(parsed) && parsed > 0 ? parsed : 0;
  } catch {
    return 0;
  }
}

export function readMobileViewportHeight() {
  if (typeof window === "undefined") {
    return MOBILE_VIEWPORT_FALLBACK_HEIGHT;
  }

  const visualViewportHeight = Number(window.visualViewport?.height);
  if (Number.isFinite(visualViewportHeight) && visualViewportHeight > 0) {
    return visualViewportHeight;
  }

  return window.innerHeight || MOBILE_VIEWPORT_FALLBACK_HEIGHT;
}

export function buildMobileSheetHeights(
  viewportHeight,
  safeAreaBottom = 0,
  measuredCollapsedHeight = null
) {
  const safeViewportHeight = Math.max(Number(viewportHeight) || 0, 640);
  const fallbackCollapsedHeight =
    MOBILE_SHEET_COLLAPSED_BASE_HEIGHT + Math.max(Number(safeAreaBottom) || 0, 0);
  const collapsed = Math.max(
    fallbackCollapsedHeight,
    Math.ceil(Number(measuredCollapsedHeight) || 0)
  );
  const medium = Math.max(
    collapsed + 48,
    Math.round(safeViewportHeight * MOBILE_SHEET_DEFAULT_RATIO)
  );
  const expanded = Math.max(
    medium + 96,
    Math.round(safeViewportHeight * MOBILE_SHEET_EXPANDED_RATIO)
  );

  return {
    collapsed,
    medium,
    expanded
  };
}

export function resolveMobileSheetSnapState(height, sheetHeights) {
  if (!sheetHeights) {
    return "medium";
  }

  if (height <= sheetHeights.collapsed + 1) {
    return "collapsed";
  }

  if (height >= sheetHeights.expanded - 1) {
    return "expanded";
  }

  return "medium";
}

export function clampMobileSheetHeight(height, sheetHeights) {
  if (!sheetHeights) {
    return height;
  }

  return Math.min(
    Math.max(height, sheetHeights.collapsed),
    sheetHeights.expanded
  );
}

export function resolveNearestMobileSheetHeight(height, sheetHeights) {
  if (!sheetHeights) {
    return height;
  }

  const candidates = [
    sheetHeights.collapsed,
    sheetHeights.medium,
    sheetHeights.expanded
  ];

  return candidates.reduce((closest, candidate) => {
    return Math.abs(candidate - height) < Math.abs(closest - height)
      ? candidate
      : closest;
  }, candidates[0]);
}

export function useMobileSheetController({
  enabled = true,
  height = null,
  measuredCollapsedHeight = null,
  onHeightChange,
  safeAreaBottom = 0,
  viewportHeight = MOBILE_VIEWPORT_FALLBACK_HEIGHT
}) {
  const [dragging, setDragging] = useState(false);
  const dragRef = useRef(null);
  const bodyPullRef = useRef(null);
  const sheetRef = useRef(null);
  const heightFrameRef = useRef(null);
  const dragReleaseFrameRef = useRef(null);
  const pendingHeightRef = useRef(null);
  const pendingPreviewBaseHeightRef = useRef(null);
  const pendingHeightModeRef = useRef("state");

  const heights = useMemo(
    () =>
      buildMobileSheetHeights(
        viewportHeight,
        safeAreaBottom,
        measuredCollapsedHeight
      ),
    [measuredCollapsedHeight, safeAreaBottom, viewportHeight]
  );
  const currentHeight = clampMobileSheetHeight(height ?? heights.medium, heights);
  const snapState = resolveMobileSheetSnapState(currentHeight, heights);

  const writeHeight = useCallback(
    (nextHeight) => {
      if (typeof onHeightChange !== "function") {
        return;
      }

      onHeightChange((current) => (current === nextHeight ? current : nextHeight));
    },
    [onHeightChange]
  );

  useEffect(() => {
    if (dragging) {
      return;
    }

    if (sheetRef.current) {
      sheetRef.current.style.height = `${currentHeight}px`;
      sheetRef.current.style.transform = "";
    }
  }, [currentHeight, dragging]);

  useEffect(() => {
    if (enabled) {
      return;
    }

    setDragging(false);
    dragRef.current = null;
    bodyPullRef.current = null;
    pendingHeightRef.current = null;
    pendingPreviewBaseHeightRef.current = null;
    pendingHeightModeRef.current = "state";
    if (sheetRef.current) {
      sheetRef.current.style.transform = "";
    }
  }, [enabled]);

  useEffect(
    () => () => {
      if (heightFrameRef.current !== null) {
        window.cancelAnimationFrame(heightFrameRef.current);
        heightFrameRef.current = null;
      }
      if (dragReleaseFrameRef.current !== null) {
        window.cancelAnimationFrame(dragReleaseFrameRef.current);
        dragReleaseFrameRef.current = null;
      }
      pendingHeightRef.current = null;
      pendingPreviewBaseHeightRef.current = null;
      pendingHeightModeRef.current = "state";
    },
    []
  );

  const scheduleHeight = useCallback(
    (
      nextHeight,
      { previewBaseHeight = null, previewOnly = false, previewTranslate = false } = {}
    ) => {
      pendingHeightRef.current = nextHeight;
      pendingPreviewBaseHeightRef.current = previewBaseHeight;
      pendingHeightModeRef.current = previewOnly
        ? previewTranslate
          ? "preview-transform"
          : "preview-height"
        : "state";
      if (heightFrameRef.current !== null) {
        return;
      }

      heightFrameRef.current = window.requestAnimationFrame(() => {
        heightFrameRef.current = null;
        const pendingHeight = pendingHeightRef.current;
        const previewBaseHeight = pendingPreviewBaseHeightRef.current;
        const pendingMode = pendingHeightModeRef.current;
        pendingHeightRef.current = null;
        pendingPreviewBaseHeightRef.current = null;
        pendingHeightModeRef.current = "state";
        if (pendingHeight === null) {
          return;
        }

        if (pendingMode === "preview-transform") {
          if (sheetRef.current) {
            const baseHeight = Number.isFinite(previewBaseHeight)
              ? previewBaseHeight
              : pendingHeight;
            const translateY = Math.max(baseHeight - pendingHeight, 0);
            sheetRef.current.style.height = `${baseHeight}px`;
            sheetRef.current.style.transform = `translate3d(0, ${translateY}px, 0)`;
          }
          return;
        }

        if (pendingMode === "preview-height") {
          if (sheetRef.current) {
            sheetRef.current.style.height = `${pendingHeight}px`;
            sheetRef.current.style.transform = "";
          }
          return;
        }

        writeHeight(pendingHeight);
      });
    },
    [writeHeight]
  );

  const commitHeight = useCallback(
    (nextHeight) => {
      if (heightFrameRef.current !== null) {
        window.cancelAnimationFrame(heightFrameRef.current);
        heightFrameRef.current = null;
      }
      pendingHeightRef.current = null;
      pendingPreviewBaseHeightRef.current = null;
      pendingHeightModeRef.current = "state";
      if (sheetRef.current) {
        sheetRef.current.style.height = `${nextHeight}px`;
        sheetRef.current.style.transform = "";
      }
      writeHeight(nextHeight);
    },
    [writeHeight]
  );

  const finishDragCommit = useCallback(
    (nextHeight) => {
      commitHeight(nextHeight);
      if (dragReleaseFrameRef.current !== null) {
        window.cancelAnimationFrame(dragReleaseFrameRef.current);
      }
      dragReleaseFrameRef.current = window.requestAnimationFrame(() => {
        dragReleaseFrameRef.current = null;
        setDragging(false);
      });
    },
    [commitHeight]
  );

  const handlePointerDown = useCallback(
    (event) => {
      if (!enabled) {
        return;
      }

      if (dragReleaseFrameRef.current !== null) {
        window.cancelAnimationFrame(dragReleaseFrameRef.current);
        dragReleaseFrameRef.current = null;
      }

      const startHeight = currentHeight;
      dragRef.current = {
        pointerId: event.pointerId,
        previewOnly: snapState !== "collapsed",
        startClientY: event.clientY,
        startHeight,
        lastHeight: startHeight
      };
      setDragging(true);
      event.currentTarget.setPointerCapture?.(event.pointerId);
    },
    [currentHeight, enabled, snapState]
  );

  const handlePointerMove = useCallback(
    (event) => {
      const dragState = dragRef.current;
      if (!dragState || dragState.pointerId !== event.pointerId) {
        return;
      }

      const deltaY = dragState.startClientY - event.clientY;
      const nextHeight = clampMobileSheetHeight(
        dragState.startHeight + deltaY,
        heights
      );
      dragState.lastHeight = nextHeight;
      scheduleHeight(nextHeight, {
        previewBaseHeight: dragState.startHeight,
        previewOnly: Boolean(dragState.previewOnly),
        previewTranslate: nextHeight < dragState.startHeight
      });
    },
    [heights, scheduleHeight]
  );

  const handlePointerEnd = useCallback(
    (event) => {
      const dragState = dragRef.current;
      if (!dragState || dragState.pointerId !== event.pointerId) {
        return;
      }

      const snappedHeight = resolveNearestMobileSheetHeight(
        dragState.lastHeight,
        heights
      );
      finishDragCommit(snappedHeight);
      dragRef.current = null;
      event.currentTarget.releasePointerCapture?.(event.pointerId);
    },
    [finishDragCommit, heights]
  );

  const beginBodyPull = useCallback(
    (clientY) => {
      if (!enabled || snapState === "collapsed") {
        return;
      }

      bodyPullRef.current = {
        captured: false,
        lastHeight: currentHeight,
        previewOnly: true,
        startClientY: clientY,
        startHeight: currentHeight
      };
    },
    [currentHeight, enabled, snapState]
  );

  const updateBodyPull = useCallback(
    (scrollContainer, clientY) => {
      const dragState = bodyPullRef.current;
      if (!dragState) {
        return false;
      }

      const deltaY = clientY - dragState.startClientY;
      if (!dragState.captured) {
        if ((scrollContainer?.scrollTop || 0) > 0 || deltaY <= 6) {
          return false;
        }

        dragState.captured = true;
        setDragging(true);
      }

      const nextHeight = clampMobileSheetHeight(
        dragState.startHeight - deltaY,
        heights
      );
      dragState.lastHeight = nextHeight;
      scheduleHeight(nextHeight, {
        previewBaseHeight: dragState.startHeight,
        previewOnly: Boolean(dragState.previewOnly),
        previewTranslate: nextHeight < dragState.startHeight
      });
      return true;
    },
    [heights, scheduleHeight]
  );

  const finishBodyPull = useCallback(() => {
    const dragState = bodyPullRef.current;
    if (!dragState) {
      return false;
    }

    if (dragState.captured) {
      const snappedHeight = resolveNearestMobileSheetHeight(
        dragState.lastHeight,
        heights
      );
      finishDragCommit(snappedHeight);
      bodyPullRef.current = null;
      return true;
    }

    bodyPullRef.current = null;
    return false;
  }, [finishDragCommit, heights]);

  const handleBodyPointerDown = useCallback(
    (event) => {
      if (event.pointerType === "touch") {
        return;
      }

      beginBodyPull(event.clientY);
      if (bodyPullRef.current) {
        bodyPullRef.current.pointerId = event.pointerId;
      }
    },
    [beginBodyPull]
  );

  const handleBodyPointerMove = useCallback(
    (event) => {
      if (event.pointerType === "touch") {
        return;
      }

      const dragState = bodyPullRef.current;
      if (!dragState || dragState.pointerId !== event.pointerId) {
        return;
      }

      const captured = updateBodyPull(event.currentTarget, event.clientY);
      if (!captured) {
        return;
      }

      if (!dragState.pointerCaptured) {
        dragState.pointerCaptured = true;
        event.currentTarget.setPointerCapture?.(event.pointerId);
      }

      event.preventDefault();
      event.stopPropagation();
    },
    [updateBodyPull]
  );

  const handleBodyPointerEnd = useCallback((event) => {
    if (event.pointerType === "touch") {
      return;
    }

    const dragState = bodyPullRef.current;
    if (!dragState || dragState.pointerId !== event.pointerId) {
      return;
    }

    if (finishBodyPull()) {
      event.preventDefault();
      event.stopPropagation();
      event.currentTarget.releasePointerCapture?.(event.pointerId);
    }
  }, [finishBodyPull]);

  const handleBodyTouchStart = useCallback(
    (event) => {
      const touch = event.touches?.[0];
      if (!touch) {
        return;
      }

      beginBodyPull(touch.clientY);
    },
    [beginBodyPull]
  );

  const handleBodyTouchMove = useCallback(
    (event) => {
      const touch = event.touches?.[0];
      if (!touch) {
        return;
      }

      if (updateBodyPull(event.currentTarget, touch.clientY)) {
        event.preventDefault();
        event.stopPropagation();
      }
    },
    [updateBodyPull]
  );

  const handleBodyTouchEnd = useCallback(
    (event) => {
      if (finishBodyPull()) {
        event.preventDefault();
        event.stopPropagation();
      }
    },
    [finishBodyPull]
  );

  const handleBodyWheel = useCallback(
    (event) => {
      if (!enabled || snapState !== "expanded") {
        return;
      }

      if (event.deltaY >= 0) {
        return;
      }

      if (event.currentTarget.scrollTop > 0) {
        return;
      }

      event.preventDefault();
      event.stopPropagation();
      commitHeight(heights.medium);
    },
    [commitHeight, enabled, heights.medium, snapState]
  );

  const ensureMinimumHeight = useCallback(
    (minimumHeight) => {
      commitHeight(
        clampMobileSheetHeight(Math.max(currentHeight, minimumHeight), heights)
      );
    },
    [commitHeight, currentHeight, heights]
  );

  return {
    bodyProps: {
      onPointerCancel: handleBodyPointerEnd,
      onPointerDown: handleBodyPointerDown,
      onPointerMove: handleBodyPointerMove,
      onPointerUp: handleBodyPointerEnd,
      onTouchEnd: handleBodyTouchEnd,
      onTouchMove: handleBodyTouchMove,
      onTouchStart: handleBodyTouchStart,
      onWheel: handleBodyWheel
    },
    clampHeight: useCallback(
      (nextHeight) => clampMobileSheetHeight(nextHeight, heights),
      [heights]
    ),
    currentHeight,
    dragZoneProps: {
      onPointerCancel: handlePointerEnd,
      onPointerDown: handlePointerDown,
      onPointerMove: handlePointerMove,
      onPointerUp: handlePointerEnd
    },
    dragging,
    ensureMinimumHeight,
    footerProps: {
      onPointerCancel: handlePointerEnd,
      onPointerDown: snapState === "collapsed" ? handlePointerDown : undefined,
      onPointerMove: handlePointerMove,
      onPointerUp: handlePointerEnd
    },
    heights,
    sheetRef,
    snapState
  };
}
