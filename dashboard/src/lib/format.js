export const number = (n) => n.toLocaleString("en-IN");
export const rupees = (n) => "₹" + number(n);
export function ago(date) {
  const s = Math.max(0, Math.floor((Date.now() - Date.parse(date)) / 1000));
  return s < 60
    ? s + "s ago"
    : s < 3600
      ? Math.floor(s / 60) + "m ago"
      : Math.floor(s / 3600) + "h ago";
}
