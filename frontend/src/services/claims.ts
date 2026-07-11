import { api } from "./api";

export async function fetchMyClaims() {
  const { data } = await api.get("/claims/mine");
  return data;
}

export async function submitClaim(payload: Record<string, unknown>) {
  const { data } = await api.post("/claims", payload);
  return data;
}
