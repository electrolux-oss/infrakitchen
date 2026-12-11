import { useCallback, useRef } from "react";

/** Distance from the bottom (px) that counts as back at the end. */
const NEAR_END_PX = 48;

/**
 * Whether an element between the wheel's target and the container can scroll
 * up (e.g. a long tool result): the wheel then scrolls it, not the container.
 */
const scrollsUpInside = (
  target: EventTarget | null,
  container: HTMLElement,
) => {
  for (
    let node = target instanceof Element ? target : null;
    node && node !== container;
    node = node.parentElement
  ) {
    if (node.scrollTop > 0) return true;
  }
  return false;
};

/**
 * Keeps a scroll container at its end while content is added, like a chat
 * following a streamed answer, but lets the user scroll up to read: following
 * stops as soon as they scroll up and resumes when they scroll back to the end.
 *
 * Put `ref` on the scrolling element and call `scrollToEnd()` after content
 * was added. `scrollToEnd(true)` goes to the end and follows again whatever the
 * user did, e.g. after they sent a message.
 */
export const useFollowScrollEnd = () => {
  const elementRef = useRef<HTMLElement | null>(null);
  const followingRef = useRef(true);
  const lastTopRef = useRef(0);

  const ref = useCallback((element: HTMLElement | null) => {
    if (!element) return;
    elementRef.current = element;
    lastTopRef.current = element.scrollTop;

    const onScroll = () => {
      const top = element.scrollTop;
      const distance = element.scrollHeight - top - element.clientHeight;
      if (distance <= 1) {
        // at the very end, also when content above shrank and the browser
        // moved the position up to keep it in range
        followingRef.current = true;
      } else if (top < lastTopRef.current) {
        // moved up, even a little (the first steps of a smooth scroll): reading
        followingRef.current = false;
      } else if (distance <= NEAR_END_PX) {
        followingRef.current = true;
      }
      lastTopRef.current = top;
    };
    // a wheel turn upwards stops following before the browser scrolls, so a
    // streamed update in between can't pull the view back down
    const onWheel = (event: WheelEvent) => {
      if (
        event.deltaY < 0 &&
        element.scrollTop > 0 &&
        !scrollsUpInside(event.target, element)
      ) {
        followingRef.current = false;
      }
    };

    element.addEventListener("scroll", onScroll, { passive: true });
    element.addEventListener("wheel", onWheel, { passive: true });
    return () => {
      element.removeEventListener("scroll", onScroll);
      element.removeEventListener("wheel", onWheel);
      if (elementRef.current === element) elementRef.current = null;
    };
  }, []);

  const scrollToEnd = useCallback((force = false) => {
    const element = elementRef.current;
    if (!element || (!force && !followingRef.current)) return;
    element.scrollTop = element.scrollHeight;
    followingRef.current = true;
    lastTopRef.current = element.scrollTop;
  }, []);

  return { ref, scrollToEnd };
};
