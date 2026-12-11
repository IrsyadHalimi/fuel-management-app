import { useCallback, useEffect, useRef, useState } from 'react';
import { apiRequest } from '../api/client';
import { toast } from '../context/ToastContext';

/**
 * DRY Paginated Data Fetching Hook
 * Automatically handles page resets when filters change, loading states, and abort/stale prevention.
 */
export function usePaginatedQuery(path, { params = {}, pageSize = 10, enabled = true } = {}) {
  const [page, setPage] = useState(1);
  const [data, setData] = useState({ items: [], total: 0, page: 1, page_size: pageSize, total_pages: 1 });
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  const paramsKey = JSON.stringify(params);
  const reqCounter = useRef(0);

  // Reset to page 1 when filter parameters change
  useEffect(() => {
    setPage(1);
  }, [paramsKey, path]);

  const fetchPage = useCallback(async () => {
    if (!enabled || !path) return;
    const reqId = ++reqCounter.current;
    setLoading(true);
    setError(null);
    try {
      const parsedParams = JSON.parse(paramsKey);
      const res = await apiRequest(path, {
        params: { ...parsedParams, page, page_size: pageSize },
      });
      if (reqId === reqCounter.current) {
        setData(res);
      }
    } catch (err) {
      if (reqId === reqCounter.current) {
        const msg = err.message || 'Failed to load data.';
        setError(msg);
        toast.error(msg);
      }
    } finally {
      if (reqId === reqCounter.current) {
        setLoading(false);
      }
    }
  }, [enabled, path, paramsKey, page, pageSize]);

  useEffect(() => {
    fetchPage();
  }, [fetchPage]);

  return {
    items: data.items || [],
    total: data.total || 0,
    page,
    pageSize,
    totalPages: data.total_pages || 1,
    setPage,
    loading,
    error,
    refetch: fetchPage,
  };
}
