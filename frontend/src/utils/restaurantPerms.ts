const ROLE_RESTAURANT_PERMS: Record<string, Set<string>> = {
  admin: new Set([
    "catalog", "catalog_manage", "menu", "menu_manage", "qr_orders",
    "tables", "floor", "kitchen", "kitchen_manage", "settlement", "shift",
  ]),
  manager: new Set([
    "catalog", "catalog_manage", "menu", "menu_manage", "qr_orders",
    "tables", "floor", "kitchen", "kitchen_manage", "settlement", "shift",
  ]),
  sales: new Set(["menu", "qr_orders", "kitchen", "kitchen_manage", "settlement"]),
  inventory: new Set(["catalog", "catalog_manage", "menu", "menu_manage"]),
  restaurant_cashier: new Set(["qr_orders", "settlement"]),
  restaurant_waiter: new Set(["qr_orders", "tables"]),
  restaurant_kitchen: new Set(["kitchen"]),
};

export function restaurantCan(role: string, perm: string): boolean {
  const perms = ROLE_RESTAURANT_PERMS[role] ?? new Set(["menu"]);
  return perms.has(perm);
}
