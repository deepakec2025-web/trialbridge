"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";

type StudyContextValue = {
  selectedNctId: string;
  selectStudy: (nctId: string) => void;
};

const StudyContext = createContext<StudyContextValue | null>(null);

export function StudyProvider({ children }: { children: ReactNode }) {
  const [selectedNctId, setSelectedNctId] = useState("");

  useEffect(() => {
    queueMicrotask(() =>
      setSelectedNctId(
        localStorage.getItem("trialbridge:selected-study") ?? "",
      ),
    );
  }, []);

  const selectStudy = useCallback((nctId: string) => {
    const normalized = nctId.trim().toUpperCase();
    setSelectedNctId(normalized);
    if (normalized) localStorage.setItem("trialbridge:selected-study", normalized);
    else localStorage.removeItem("trialbridge:selected-study");
  }, []);

  const value = useMemo(
    () => ({ selectedNctId, selectStudy }),
    [selectedNctId, selectStudy],
  );

  return <StudyContext.Provider value={value}>{children}</StudyContext.Provider>;
}

export function useStudy() {
  const value = useContext(StudyContext);
  if (!value) throw new Error("useStudy must be used within StudyProvider");
  return value;
}
