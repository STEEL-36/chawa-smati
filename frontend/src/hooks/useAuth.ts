import { useQuery } from "@tanstack/react-query";
import { fetchMe } from "@/services/auth";

export function useAuthMe(enabled = true) {
  return useQuery({
    queryKey: ["auth", "me"],
    queryFn: fetchMe,
    enabled,
    staleTime: 120_000,
  });
}
