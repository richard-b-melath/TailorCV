import { useCallback, useRef, useState } from "react";
import type { ResumeDocument } from "../api/types";

const MAX_HISTORY = 50;
const COALESCE_WINDOW_MS = 650;

export function normalizeDocumentInvariants(doc: ResumeDocument): ResumeDocument {
  const sections = doc.sections.map((sec, secIdx) => ({
    ...sec,
    order: secIdx,
    blocks: sec.blocks.map((blk, blkIdx) => ({
      ...blk,
      parent_section_id: sec.id,
      order: blkIdx,
    })),
  }));
  return {
    ...doc,
    sections,
    section_order: sections.map((s) => s.id),
  };
}

export function useDocumentHistory() {
  const [present, setPresent] = useState<ResumeDocument | null>(null);
  const [past, setPast] = useState<ResumeDocument[]>([]);
  const [future, setFuture] = useState<ResumeDocument[]>([]);
  const [isDirty, setIsDirty] = useState(false);

  const lastEditRef = useRef<{ key: string | null; time: number }>({
    key: null,
    time: 0,
  });

  const loadDocument = useCallback((doc: ResumeDocument | null) => {
    setPresent(doc ? normalizeDocumentInvariants(doc) : null);
    setPast([]);
    setFuture([]);
    setIsDirty(false);
    lastEditRef.current = { key: null, time: 0 };
  }, []);

  const applyEdit = useCallback(
    (
      updater: (current: ResumeDocument) => ResumeDocument,
      options?: { coalesceKey?: string }
    ) => {
      setPresent((curr) => {
        if (!curr) return curr;
        const next = normalizeDocumentInvariants(updater(curr));
        const now = Date.now();
        const key = options?.coalesceKey ?? null;
        const shouldCoalesce =
          key !== null &&
          lastEditRef.current.key === key &&
          now - lastEditRef.current.time < COALESCE_WINDOW_MS;

        if (!shouldCoalesce) {
          setPast((prevPast) => [...prevPast.slice(-(MAX_HISTORY - 1)), curr]);
        }
        lastEditRef.current = { key, time: now };
        setFuture([]);
        setIsDirty(true);
        return next;
      });
    },
    []
  );

  const undo = useCallback(() => {
    setPast((prevPast) => {
      if (prevPast.length === 0 || !present) return prevPast;
      const previous = prevPast[prevPast.length - 1];
      setFuture((prevFuture) => [present, ...prevFuture]);
      setPresent(previous);
      setIsDirty(true);
      lastEditRef.current = { key: null, time: 0 };
      return prevPast.slice(0, -1);
    });
  }, [present]);

  const redo = useCallback(() => {
    setFuture((prevFuture) => {
      if (prevFuture.length === 0 || !present) return prevFuture;
      const [next, ...rest] = prevFuture;
      setPast((prevPast) => [...prevPast.slice(-(MAX_HISTORY - 1)), present]);
      setPresent(next);
      setIsDirty(true);
      lastEditRef.current = { key: null, time: 0 };
      return rest;
    });
  }, [present]);

  const markSaved = useCallback((savedDoc: ResumeDocument) => {
    setPresent((curr) => {
      if (!curr) return savedDoc;
      // Preserve newer local edits if user typed while autosave request was in flight
      if (JSON.stringify(curr.sections) !== JSON.stringify(savedDoc.sections)) {
        return {
          ...curr,
          document_version: savedDoc.document_version,
        };
      }
      setIsDirty(false);
      return normalizeDocumentInvariants(savedDoc);
    });
  }, []);

  return {
    document: present,
    canUndo: past.length > 0,
    canRedo: future.length > 0,
    isDirty,
    loadDocument,
    applyEdit,
    undo,
    redo,
    markSaved,
  };
}
