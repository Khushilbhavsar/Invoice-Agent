import {
  keepPreviousData,
  useMutation,
  useQuery,
  useQueryClient,
  type QueryClient,
} from "@tanstack/react-query";
import { request, send } from "./client";
import type {
  AuditEntry,
  Dashboard,
  Health,
  Invoice,
  InvoiceFields,
  InvoicePage,
  Sample,
} from "./types";

export const useHealth = () =>
  useQuery({ queryKey: ["health"], queryFn: () => request<Health>("/health") });

export const useDashboard = () =>
  useQuery({ queryKey: ["dashboard"], queryFn: () => request<Dashboard>("/dashboard") });

export const useSamples = () =>
  useQuery({
    queryKey: ["samples"],
    queryFn: () => request<Sample[]>("/samples"),
    staleTime: Infinity,
  });

export const useInvoiceList = (filters: string) =>
  useQuery({
    queryKey: ["invoices", filters],
    queryFn: () => request<InvoicePage>(`/invoices?${filters}`),
    placeholderData: keepPreviousData, // keep the old rows on screen while new ones load
  });

export const useInvoice = (id: string) =>
  useQuery({
    queryKey: ["invoice", id],
    queryFn: () => request<Invoice>(`/invoices/${id}`),
    enabled: id !== "",
    // Ask again every second while the agent is working, then stop.
    refetchInterval: (query) => (query.state.data?.status === "processing" ? 1000 : false),
  });

export const useAudit = (id: string) =>
  useQuery({
    queryKey: ["audit", id],
    queryFn: () => request<AuditEntry[]>(`/invoices/${id}/audit`),
  });

/** After a change, everything that shows this invoice or counts it is out of date. */
function refreshAfterChange(client: QueryClient, invoice?: Invoice) {
  if (invoice) {
    client.setQueryData(["invoice", invoice.id], invoice);
    void client.invalidateQueries({ queryKey: ["audit", invoice.id] });
  }
  void client.invalidateQueries({ queryKey: ["invoices"] });
  void client.invalidateQueries({ queryKey: ["dashboard"] });
}

export function useUpload() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (file: File) => {
      const body = new FormData();
      body.append("file", file);
      return request<{ id: string }>("/invoices", { method: "POST", body });
    },
    onSuccess: () => refreshAfterChange(client),
  });
}

export function useRunSample() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (name: string) => send<{ id: string }>("POST", `/samples/${name}`),
    onSuccess: () => refreshAfterChange(client),
  });
}

export function useRetry(id: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: () => send<Invoice>("POST", `/invoices/${id}/retry`),
    onSuccess: (invoice) => refreshAfterChange(client, invoice),
  });
}

export function useSaveEdit(id: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: { version: number; name: string; fields: InvoiceFields }) =>
      send<Invoice>("PATCH", `/invoices/${id}`, body),
    onSuccess: (invoice) => refreshAfterChange(client, invoice),
  });
}

export function useDecide(id: string, action: "approve" | "reject") {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: { version: number; name: string; reason?: string }) =>
      send<Invoice>("POST", `/invoices/${id}/${action}`, body),
    onSuccess: (invoice) => refreshAfterChange(client, invoice),
  });
}
