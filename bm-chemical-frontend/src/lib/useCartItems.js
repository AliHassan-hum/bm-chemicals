// src/lib/useCartItems.js
"use client";
import { useEffect, useState } from "react";
import { API_BASE_URL } from "@/config";
import { getCart, subscribeCart } from "./cart";

async function fetchProducts() {
  // Neon free tier so jata hai: pehli request fail ho to ek baar retry
  for (let attempt = 0; attempt < 2; attempt++) {
    try {
      const res = await fetch(`${API_BASE_URL}/products/`);
      if (res.ok) return await res.json();
    } catch (e) {}
    await new Promise((r) => setTimeout(r, 1500));
  }
  throw new Error("Products load nahi ho sake. Dobara try karein.");
}

export default function useCartItems() {
  const [lines, setLines] = useState([]);
  const [products, setProducts] = useState(null);
  const [error, setError] = useState("");
  const [ready, setReady] = useState(false);

  useEffect(() => {
    const sync = () => setLines(getCart());
    sync();
    setReady(true);
    return subscribeCart(sync);
  }, []);

  useEffect(() => {
    let cancelled = false;
    fetchProducts()
      .then((data) => {
        if (!cancelled) setProducts(Array.isArray(data) ? data : data.products || []);
      })
      .catch((e) => {
        if (!cancelled) setError(e.message);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const items = lines.map((l) => {
    const product = (products || []).find((p) => Number(p.id) === l.product_id);
    if (!product) {
      return {
        product: { id: l.product_id, name: "Product available nahi", price: 0 },
        quantity: l.quantity,
        available: false,
        lineTotal: 0,
        stock: 0,
      };
    }
    const stock = product.stock ?? product.stock_quantity ?? product.quantity ?? null;
    const available = stock === null || Number(stock) > 0;
    const price = Number(product.price) || 0;
    return {
      product,
      quantity: l.quantity,
      available,
      lineTotal: available ? price * l.quantity : 0,
      stock: stock === null ? null : Number(stock),
    };
  });

  const total = items.reduce((sum, i) => sum + i.lineTotal, 0);
  const hasUnavailable = items.some((i) => !i.available);
  const loading = !ready || (products === null && !error);

  return { loading, error, items, total, hasUnavailable };
}