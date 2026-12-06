import { useEffect, useState } from "react";
import { isUgcBuildActive, UGC_BUILD_ACTIVE_EVENT } from "@/lib/api";

/** True while a UGC Studio build may be in flight (survives navigation away from Build UI). */
export function useUgcBuildActive(): boolean {
  const [active, setActive] = useState(() => isUgcBuildActive());

  useEffect(() => {
    const sync = () => setActive(isUgcBuildActive());
    window.addEventListener(UGC_BUILD_ACTIVE_EVENT, sync);
    const onStorage = (e: StorageEvent) => {
      if (e.key === "ds:ugc-build-active") sync();
    };
    window.addEventListener("storage", onStorage);
    return () => {
      window.removeEventListener(UGC_BUILD_ACTIVE_EVENT, sync);
      window.removeEventListener("storage", onStorage);
    };
  }, []);

  return active;
}
