import { Navigate, useParams, useSearchParams } from "react-router-dom";

/**
 * Flet wall-sticker QR path: /restaurant-order/{org}/{slug}/{sig}
 * Redirect into the React public menu route with token query param.
 */
export default function LegacyRestaurantOrderRedirect() {
  const { orgId, tableSlug, token } = useParams();
  const [params] = useSearchParams();
  const exp = params.get("exp");
  if (!orgId || !tableSlug || !token) {
    return <Navigate to="/" replace />;
  }
  const qs = new URLSearchParams({ token });
  if (exp) qs.set("exp", exp);
  return <Navigate to={`/menu/${orgId}/${tableSlug}?${qs.toString()}`} replace />;
}
