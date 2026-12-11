export const rupees = (n) =>
  `₹${Number(n || 0).toLocaleString("en-IN", { maximumFractionDigits: 2, minimumFractionDigits: 0 })}`;

export const number = (n, digits = 0) =>
  n === null || n === undefined ? "–" : Number(n).toLocaleString("en-IN", { maximumFractionDigits: digits });

// API datetimes are UTC ISO strings ending in "Z"; show them in canteen (India) time.
export const dateTime = (iso) =>
  iso
    ? new Date(iso).toLocaleString("en-IN", {
        timeZone: "Asia/Kolkata", day: "numeric", month: "short", hour: "numeric", minute: "2-digit",
      })
    : "";

// "2026-12-12" -> "Sat, 12 Dec 2026" (a calendar date, no timezone shift)
export const longDate = (ymd) => {
  if (!ymd) return "";
  const [y, m, d] = ymd.split("-").map(Number);
  return new Date(Date.UTC(y, m - 1, d)).toLocaleDateString("en-IN", {
    timeZone: "UTC", weekday: "short", day: "numeric", month: "short", year: "numeric",
  });
};

export const shortDate = (ymd) => {
  const [y, m, d] = ymd.split("-").map(Number);
  return new Date(Date.UTC(y, m - 1, d)).toLocaleDateString("en-IN", { timeZone: "UTC", day: "numeric", month: "short" });
};

export const STATUS_LABEL = {
  pending: "Pending",
  in_preparation: "Preparing",
  ready: "Ready for pickup",
  delivered: "Delivered",
  cancelled: "Cancelled",
};

export const NEXT_STATUS = { pending: "in_preparation", in_preparation: "ready", ready: "delivered" };
export const NEXT_LABEL = { pending: "Start preparing", in_preparation: "Mark ready", ready: "Mark delivered" };
