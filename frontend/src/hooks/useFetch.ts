/**
 * Custom useFetch Hook
 * Handles data fetching with caching, loading states, and error handling
 */

import { useEffect, useState, useCallback } from 'react';
import apiClient from '../services/api';
import { ApiError, FetchState } from '../types';

/**
 * Cache store for fetch results
 */
interface CacheEntry<T> {
  data: T;
  expiry: number;
}

const cacheStore = new Map<string, CacheEntry<unknown>>();

/**
 * Custom hook for fetching data with caching
 * @param url - The API endpoint URL
 * @param options - Configuration options
 * @returns FetchState with data, loading, error, and refetch function
 */
export function useFetch<T>(
  url: string,
  options?: { skip?: boolean; ttl?: number }
): FetchState<T> {
  const { skip, ttl = 5 * 60 * 1000 } = options ?? {};
  const [attempt, retry] = useState(0);

  const [state, setState] = useState<{
    url: string;
    attempt: number;
    data: T | null;
    loading: boolean;
    error: ApiError | null;
  }>({
    url: '',
    attempt: -1,
    data: null,
    loading: false,
    error: null,
  });

  useEffect(() => {
    if (skip) return;
    const cached = cacheStore.get(url);
    if (cached && Date.now() < cached.expiry) {
      setState({ url, attempt, data: cached.data as T, loading: false, error: null });
      return;
    }
    const controller = new AbortController();
    apiClient
      .get<T>(url, { signal: controller.signal })
      .then(({ data }) => {
        if (controller.signal.aborted) return;
        cacheStore.set(url, { data, expiry: Date.now() + ttl });
        setState({ url, attempt, data, loading: false, error: null });
      })
      .catch((failure) => {
        if (!controller.signal.aborted)
          setState({ url, attempt, data: null, loading: false, error: failure as ApiError });
      });
    return () => controller.abort();
  }, [url, skip, ttl, attempt]);

  /**
   * Refetch data, bypassing cache
   */
  const refetch = useCallback(() => {
    cacheStore.delete(url);
    retry((n) => n + 1);
  }, [url]);

  return {
    ...(!skip && state.url === url && state.attempt === attempt
      ? state
      : { data: null, error: null, loading: !skip }),
    refetch,
  };
}

/**
 * Clear all cached data
 */
export function clearCache(): void {
  cacheStore.clear();
}

/**
 * Clear specific cache entry
 */
export function clearCacheEntry(url: string): void {
  cacheStore.delete(url);
}

export default useFetch;
