import { api } from "./api";

export async function fetchExpenses(page = 1, pageSize = 25) {
  const { data } = await api.get("/expenses", { params: { page, page_size: pageSize } });
  return data;
}

export async function fetchExpenseCategories() {
  const { data } = await api.get("/expenses/categories");
  return data.categories as string[];
}

export async function fetchExpenseTotals() {
  const { data } = await api.get("/expenses/totals");
  return data;
}

export async function addExpense(
  title: string,
  amount: number,
  category: string,
  businessLine: "inventory" | "service" | "shared" = "shared",
) {
  const { data } = await api.post("/expenses", {
    title,
    amount,
    category,
    business_line: businessLine,
  });
  return data;
}

export async function deleteExpense(id: number) {
  await api.delete(`/expenses/${id}`);
}
