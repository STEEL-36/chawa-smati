import { api } from "./api";

export async function fetchManagerApprovals() {
  const { data } = await api.get("/manager/approvals");
  return data;
}

export async function approveDiscount(id: number) {
  await api.post(`/manager/discount-requests/${id}/approve`);
}

export async function rejectDiscount(id: number) {
  await api.post(`/manager/discount-requests/${id}/reject`);
}

export async function approveTransfer(id: number) {
  await api.post(`/manager/transfers/${id}/approve`);
}

export async function rejectTransfer(id: number) {
  await api.post(`/manager/transfers/${id}/reject`);
}

export async function approveClaim(id: number) {
  await api.post(`/manager/claims/${id}/approve`);
}

export async function rejectClaim(id: number) {
  await api.post(`/manager/claims/${id}/reject`);
}

export async function fetchManagerOps() {
  const { data } = await api.get("/manager/ops");
  return data;
}

export async function saveManagerOps(payload: Record<string, unknown>) {
  const { data } = await api.put("/manager/ops", payload);
  return data;
}

export async function approveLeave(id: number) {
  await api.post(`/manager/leave-requests/${id}/approve`);
}

export async function rejectLeave(id: number) {
  await api.post(`/manager/leave-requests/${id}/reject`);
}
