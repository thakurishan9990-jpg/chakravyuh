export const number = (n) => n.toLocaleString("en-IN");
export const rupees = (n) => "₹" + number(n);
const words = ["No", "One", "Two", "Three", "Four", "Five", "Six"];
export const word = (n) => words[n] ?? number(n);
export const duration = (minutes) =>
  minutes < 60
    ? minutes + " minutes"
    : Math.floor(minutes / 60) + " h " + (minutes % 60) + " min";
export function ago(date) {
  const s = Math.max(0, Math.floor((Date.now() - Date.parse(date)) / 1000));
  return s < 60
    ? s + "s ago"
    : s < 3600
      ? Math.floor(s / 60) + "m ago"
      : Math.floor(s / 3600) + "h ago";
}
