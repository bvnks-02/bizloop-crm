import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useEffect, useState } from 'react';
import { api } from './api';

export function useList(path, params, options = {}) {
  return useQuery({
    queryKey: [path, params],
    queryFn: ({ signal }) => api.get(path, params, { signal }),
    placeholderData: keepPreviousData,
    ...options,
  });
}

export function useItem(path, options = {}) {
  return useQuery({
    queryKey: [path],
    queryFn: ({ signal }) => api.get(path, undefined, { signal }),
    enabled: Boolean(path),
    ...options,
  });
}

// Mutation that refreshes every cached query whose key starts with one of `invalidate`.
export function useSave(fn, invalidate = [], options = {}) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: fn,
    ...options,
    onSuccess: (...args) => {
      invalidate.forEach((prefix) => qc.invalidateQueries({
        predicate: (q) => typeof q.queryKey[0] === 'string' && q.queryKey[0].startsWith(prefix),
      }));
      options.onSuccess?.(...args);
    },
  });
}

export function useDebounced(value, delay = 300) {
  const [v, setV] = useState(value);
  useEffect(() => {
    const id = setTimeout(() => setV(value), delay);
    return () => clearTimeout(id);
  }, [value, delay]);
  return v;
}

// Small lookup lists (users, services, categories…) cached for 5 minutes.
export function useOptions(path, map, params) {
  const q = useQuery({
    queryKey: [path, params, 'options'],
    queryFn: ({ signal }) => api.get(path, { page_size: 200, ...params }, { signal }),
    staleTime: 5 * 60 * 1000,
  });
  const rows = Array.isArray(q.data) ? q.data : q.data?.results || [];
  return rows.map(map);
}

export const userOption = (u) => ({ value: u.id, label: u.name || u.username });
export const nameOption = (r) => ({ value: r.id, label: r.name });
