import type { Transition, Variants } from "motion/react";

/**
 * Shared Framer-inspired motion choreography for Sentinel.
 * Restrained, physical, zero excessive bounce — respects reduced motion via <MotionConfig reducedMotion="user">.
 */
export const SENTINEL_EASE: [number, number, number, number] = [0.22, 1, 0.36, 1];

export const SENTINEL_SPRING: Transition = {
  type: "spring",
  stiffness: 380,
  damping: 30,
  mass: 0.72,
};

export const SENTINEL_QUICK: Transition = {
  duration: 0.24,
  ease: SENTINEL_EASE,
};

export const SENTINEL_VIEWPORT = {
  once: true,
  amount: "some" as const,
};

export const fadeUpVariant: Variants = {
  hidden: { opacity: 0, y: 12 },
  visible: (delay = 0) => ({
    opacity: 1,
    y: 0,
    transition: { duration: 0.36, delay, ease: SENTINEL_EASE },
  }),
};

export const staggerContainerVariant: Variants = {
  hidden: {},
  visible: {
    transition: { staggerChildren: 0.05, delayChildren: 0.02 },
  },
};

export const staggerItemVariant: Variants = {
  hidden: { opacity: 0, y: 12 },
  visible: {
    opacity: 1,
    y: 0,
    transition: { duration: 0.32, ease: SENTINEL_EASE },
  },
};

export const markerSweepVariant: Variants = {
  hidden: { scaleX: 0 },
  visible: (delay = 0.14) => ({
    scaleX: 1,
    transition: { duration: 0.42, delay, ease: SENTINEL_EASE },
  }),
};
