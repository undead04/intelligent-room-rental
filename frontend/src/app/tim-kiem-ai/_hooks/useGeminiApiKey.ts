"use client";

import { useCallback, useEffect, useState } from "react";
import { agentApi } from "@/lib/api/client";
import {
  DEFAULT_GEMINI_MODEL,
  type GeminiKeyStorageMode,
  type KeyValidationResult,
  clearStoredGeminiKey,
  maskGeminiApiKey,
  normalizeGeminiApiKey,
  readStoredGeminiKey,
  saveStoredGeminiKey,
  validateGeminiApiKeyFormat,
  verifyGeminiApiKeyDirect,
} from "@/lib/storage/geminiKey";

export function useGeminiApiKey() {
  const [apiKey, setApiKey] = useState<string>("");
  const [storageMode, setStorageMode] = useState<GeminiKeyStorageMode>("session");
  const [isHydrated, setIsHydrated] = useState(false);
  const [isModalOpen, setIsModalOpen] = useState(false);
  const [modalNotice, setModalNotice] = useState<string | null>(null);
  const [serverRequiresKey, setServerRequiresKey] = useState(false);
  const [activeModelName, setActiveModelName] = useState(DEFAULT_GEMINI_MODEL);

  useEffect(() => {
    let cancelled = false;
    const stored = readStoredGeminiKey(window.sessionStorage, window.localStorage);

    queueMicrotask(() => {
      if (cancelled) return;
      if (stored) {
        setApiKey(stored.apiKey);
        setStorageMode(stored.mode);
      }
      setIsHydrated(true);
    });

    agentApi
      .health()
      .then((info) => {
        if (cancelled) return;
        if (typeof info.require_user_api_key === "boolean") {
          setServerRequiresKey(info.require_user_api_key);
        }
        if (typeof info.default_model === "string" && info.default_model.trim()) {
          setActiveModelName(info.default_model.trim());
        }
      })
      .catch(() => {
        // Không hiển thị lỗi ngay khi mở trang nếu server chưa phản hồi health check
      });

    return () => {
      cancelled = true;
    };
  }, []);

  const openModal = useCallback((notice?: string) => {
    setModalNotice(notice ?? null);
    setIsModalOpen(true);
  }, []);

  const closeModal = useCallback(() => {
    setIsModalOpen(false);
    setModalNotice(null);
  }, []);

  const persistKey = useCallback((rawKey: string, mode: GeminiKeyStorageMode) => {
    const cleaned = normalizeGeminiApiKey(rawKey);
    saveStoredGeminiKey(cleaned, mode, window.sessionStorage, window.localStorage);
    setApiKey(cleaned);
    setStorageMode(mode);
    return cleaned;
  }, []);

  const verifyAndSaveKey = useCallback(
    async (rawKey: string, mode: GeminiKeyStorageMode): Promise<KeyValidationResult> => {
      const result = await verifyGeminiApiKeyDirect(rawKey);
      if (!result.ok) {
        return result;
      }
      persistKey(rawKey, mode);
      return { ok: true };
    },
    [persistKey],
  );

  const saveKeyWithoutVerify = useCallback(
    (rawKey: string, mode: GeminiKeyStorageMode): KeyValidationResult => {
      const formatCheck = validateGeminiApiKeyFormat(rawKey);
      if (!formatCheck.ok) {
        return formatCheck;
      }
      persistKey(rawKey, mode);
      return { ok: true };
    },
    [persistKey],
  );

  const clearKey = useCallback(() => {
    clearStoredGeminiKey(window.sessionStorage, window.localStorage);
    setApiKey("");
    setStorageMode("session");
  }, []);

  const hasApiKey = Boolean(apiKey.trim());

  return {
    apiKey,
    hasApiKey,
    maskedApiKey: hasApiKey ? maskGeminiApiKey(apiKey) : "",
    storageMode,
    isHydrated,
    isModalOpen,
    modalNotice,
    serverRequiresKey,
    activeModelName,
    openModal,
    closeModal,
    verifyAndSaveKey,
    saveKeyWithoutVerify,
    clearKey,
  };
}
