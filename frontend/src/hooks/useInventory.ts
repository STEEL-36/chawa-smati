import { useQuery } from "@tanstack/react-query";
import { fetchProducts } from "@/services/inventory";

export function useProducts() {
  return useQuery({
    queryKey: ["inventory", "products"],
    queryFn: () => fetchProducts(),
    staleTime: 30_000,
  });
}
