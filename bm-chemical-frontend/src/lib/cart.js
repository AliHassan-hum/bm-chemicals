// src/lib/cart.js
// Cart localStorage mein rehta hai: [{ product_id, quantity }]
const KEY = "bm_cart";
const EVENT = "cart-updated";

function read() {
  if (typeof window === "undefined") return [];
  try {
    const raw = JSON.parse(localStorage.getItem(KEY) || "[]");
    if (!Array.isArray(raw)) return [];
    return raw
      .map((l) => ({
        product_id: Number(l.product_id),
        quantity: Math.floor(Number(l.quantity)),
      }))
      .filter((l) => Number.isFinite(l.product_id) && l.quantity > 0);
  } catch (e) {
    return [];
  }
}

function write(lines) {
  if (typeof window === "undefined") return;
  try {
    localStorage.setItem(KEY, JSON.stringify(lines));
  } catch (e) {}
  window.dispatchEvent(new Event(EVENT));
}

export function getCart() {
  return read();
}

export function getCartCount() {
  return read().reduce((n, l) => n + l.quantity, 0);
}

export function addToCart(productId, quantity = 1, maxStock) {
  const id = Number(productId);
  const qty = Math.max(1, Math.floor(Number(quantity) || 1));
  const lines = read();
  const found = lines.find((l) => l.product_id === id);
  const cap =
    maxStock === undefined || maxStock === null || !Number.isFinite(Number(maxStock))
      ? Infinity
      : Math.floor(Number(maxStock));
  if (cap <= 0) return;
  if (found) found.quantity = Math.min(found.quantity + qty, cap);
  else lines.push({ product_id: id, quantity: Math.min(qty, cap) });
  write(lines);
}

export function setQuantity(productId, quantity) {
  const id = Number(productId);
  const qty = Math.floor(Number(quantity) || 0);
  if (qty <= 0) return removeFromCart(id);
  write(read().map((l) => (l.product_id === id ? { ...l, quantity: qty } : l)));
}

export function removeFromCart(productId) {
  const id = Number(productId);
  write(read().filter((l) => l.product_id !== id));
}

export function clearCart() {
  write([]);
}

// Navbar badge / hooks ke liye: cart badle to callback chale
export function subscribeCart(callback) {
  if (typeof window === "undefined") return () => {};
  window.addEventListener(EVENT, callback);
  window.addEventListener("storage", callback);
  return () => {
    window.removeEventListener(EVENT, callback);
    window.removeEventListener("storage", callback);
  };
}
// Navbar compatibility
export const cartCount = getCartCount;