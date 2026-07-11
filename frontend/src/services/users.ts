import { api } from "./api";

export async function fetchUsers() {
  const { data } = await api.get("/users");
  return data;
}

export async function createUser(payload: Record<string, unknown>) {
  const { data } = await api.post("/users", payload);
  return data;
}

export async function toggleUserActive(userId: number) {
  const { data } = await api.post(`/users/${userId}/toggle-active`);
  return data;
}

export async function fetchExpenseLimits() {
  const { data } = await api.get("/users/expense-limits");
  return data;
}

export async function setExpenseLimit(payload: Record<string, unknown>) {
  const { data } = await api.post("/users/expense-limits", payload);
  return data;
}

export async function deleteExpenseLimit(limitId: number) {
  const { data } = await api.delete(`/users/expense-limits/${limitId}`);
  return data;
}

export async function updateUserRole(userId: number, role: string) {
  const { data } = await api.patch(`/users/${userId}/role`, { role });
  return data;
}

export async function resetUserPassword(userId: number, newPassword: string) {
  const { data } = await api.post(`/users/${userId}/reset-password`, { new_password: newPassword });
  return data;
}

export async function updateDiscountSettings(userId: number, percentage: number, enabled: boolean) {
  const { data } = await api.patch(`/users/${userId}/discount-settings`, { percentage, enabled });
  return data;
}

export async function fetchDiscountRequests() {
  const { data } = await api.get("/users/discount-requests");
  return data;
}

export async function approveDiscountRequest(id: number) {
  const { data } = await api.post(`/users/discount-requests/${id}/approve`);
  return data;
}

export async function rejectDiscountRequest(id: number, notes = "") {
  const { data } = await api.post(`/users/discount-requests/${id}/reject`, { notes });
  return data;
}
