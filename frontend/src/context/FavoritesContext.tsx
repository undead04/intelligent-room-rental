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
import {
  FAVORITES_STORAGE_KEY,
  clearFavoriteItems,
  readFavorites,
  removeFavoriteItem,
  toggleFavoriteItem,
  writeFavorites,
  type FavoriteRoom,
} from "@/lib/storage/favorites";
import FavoritesDrawer from "@/components/FavoritesDrawer";

interface FavoritesContextValue {
  favorites: FavoriteRoom[];
  isHydrated: boolean;
  isFavorite: (id: string) => boolean;
  toggleFavorite: (room: Omit<FavoriteRoom, "savedAt">) => boolean;
  removeFavorite: (id: string) => void;
  clearFavorites: () => void;
  isDrawerOpen: boolean;
  openDrawer: () => void;
  closeDrawer: () => void;
}

const FavoritesContext = createContext<FavoritesContextValue | null>(null);

export function FavoritesProvider({ children }: { children: ReactNode }) {
  const [favorites, setFavorites] = useState<FavoriteRoom[]>([]);
  const [isHydrated, setIsHydrated] = useState(false);
  const [isDrawerOpen, setIsDrawerOpen] = useState(false);

  // Hydrate dữ liệu từ localStorage sau khi mount để tránh SSR mismatch
  useEffect(() => {
    const initial = readFavorites(window.localStorage);
    queueMicrotask(() => {
      setFavorites(initial);
      setIsHydrated(true);
    });
  }, []);

  // Đồng bộ realtime danh sách phòng yêu thích giữa nhiều tab trình duyệt
  useEffect(() => {
    const handleStorage = (event: StorageEvent) => {
      if (event.key === FAVORITES_STORAGE_KEY || event.key === null) {
        setFavorites(readFavorites(window.localStorage));
      }
    };
    window.addEventListener("storage", handleStorage);
    return () => window.removeEventListener("storage", handleStorage);
  }, []);

  const favoriteIdSet = useMemo(
    () => new Set(favorites.map((item) => item.id)),
    [favorites],
  );

  const isFavorite = useCallback(
    (id: string) => favoriteIdSet.has(String(id)),
    [favoriteIdSet],
  );

  const toggleFavorite = useCallback((room: Omit<FavoriteRoom, "savedAt">) => {
    let savedResult = false;
    setFavorites((prev) => {
      const { items, saved } = toggleFavoriteItem(prev, room);
      savedResult = saved;
      writeFavorites(items, window.localStorage);
      return items;
    });
    return savedResult;
  }, []);

  const removeFavorite = useCallback((id: string) => {
    setFavorites((prev) => {
      const next = removeFavoriteItem(prev, id);
      writeFavorites(next, window.localStorage);
      return next;
    });
  }, []);

  const clearFavorites = useCallback(() => {
    const next = clearFavoriteItems();
    writeFavorites(next, window.localStorage);
    setFavorites(next);
  }, []);

  const openDrawer = useCallback(() => setIsDrawerOpen(true), []);
  const closeDrawer = useCallback(() => setIsDrawerOpen(false), []);

  const value = useMemo<FavoritesContextValue>(
    () => ({
      favorites,
      isHydrated,
      isFavorite,
      toggleFavorite,
      removeFavorite,
      clearFavorites,
      isDrawerOpen,
      openDrawer,
      closeDrawer,
    }),
    [
      favorites,
      isHydrated,
      isFavorite,
      toggleFavorite,
      removeFavorite,
      clearFavorites,
      isDrawerOpen,
      openDrawer,
      closeDrawer,
    ],
  );

  return (
    <FavoritesContext.Provider value={value}>
      {children}
      <FavoritesDrawer />
    </FavoritesContext.Provider>
  );
}

export function useFavorites(): FavoritesContextValue {
  const ctx = useContext(FavoritesContext);
  if (!ctx) {
    throw new Error("useFavorites phải được sử dụng bên trong FavoritesProvider");
  }
  return ctx;
}
