// src/app/checkout/page.js
"use client";
import { useState, useEffect } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import Navbar from "@/components/Navbar";
import Footer from "@/components/Footer";
import useCartItems from "@/lib/useCartItems";
import { clearCart } from "@/lib/cart";

const API = "https://bm-chemical-backend.vercel.app";

export default function Checkout() {
  const router = useRouter();
  const { loading, error: loadError, items, total, hasUnavailable } = useCartItems();

  const [loggedIn, setLoggedIn] = useState(null); // null = abhi check ho raha hai
  const [placing, setPlacing] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState(null);

  useEffect(() => {
    setLoggedIn(!!localStorage.getItem("token"));
  }, []);

  const orderLines = items.filter((i) => i.available);
  const totalQty = orderLines.reduce((n, i) => n + i.quantity, 0);

  const handlePlaceOrder = async () => {
    const token = localStorage.getItem("token");
    if (!token) {
      router.push("/login?next=/checkout");
      return;
    }
    setPlacing(true);
    setError("");

    try {
      const res = await fetch(`${API}/orders/checkout`, {
        method: "POST",
        headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` },
        body: JSON.stringify({
          items: orderLines.map((i) => ({ product_id: i.product.id, quantity: i.quantity })),
        }),
      });
      const data = await res.json().catch(() => ({}));

      if (res.status === 401) {
       localStorage.removeItem("token");
setError("Session expire ho gaya. Please dobara login karein.");
        return;
      }
      if (!res.ok) {
        setError(typeof data.detail === "string" ? data.detail : "Order place nahi ho saka. Dobara try karein.");
        return;
      }

      // Order ban gaya: cart khali karo aur is order ka token dikhao
      clearCart();
      let tokenCode = null;
      try {
        const tr = await fetch(`${API}/tokens/my-tokens`, { headers: { Authorization: `Bearer ${token}` } });
        if (tr.ok) {
          const td = await tr.json();
          const t = (td.tokens || []).find((x) => x.order_id === data.id);
          tokenCode = t ? t.token_code : null;
        }
      } catch (e) {}
      setResult({ orderId: data.id, total: data.total_price, token: tokenCode });
    } catch (e) {
      setError("Server se connect nahi ho saka. Dobara try karein.");
    } finally {
      setPlacing(false);
    }
  };

  return (
    <div className="min-h-screen bg-[#f8f9ff] flex flex-col font-sans">
      <Navbar />

      <main className="flex-grow max-w-[1280px] mx-auto w-full px-6 py-12">
        <h1 className="text-3xl font-bold text-[#0d1c2f] tracking-tight">Secure Checkout</h1>
        <p className="text-sm text-[#334155] mt-1">Review your order and confirm your purchase.</p>

        {result ? (
          <div className="mt-10 max-w-xl mx-auto bg-white rounded-2xl border border-slate-200 brand-shadow-lg p-10 text-center">
            <div className="w-14 h-14 mx-auto rounded-full bg-[#eff4ff] flex items-center justify-center mb-5">
              <svg className="w-7 h-7 text-[#0056b3]" fill="none" stroke="currentColor" viewBox="0 0 24 24" strokeWidth="2">
                <path strokeLinecap="round" strokeLinejoin="round" d="M5 13l4 4L19 7" />
              </svg>
            </div>
            <h3 className="text-xl font-bold text-[#0d1c2f]">Order Placed Successfully!</h3>
            <p className="text-sm text-[#334155] mt-2 leading-relaxed">
              Order #{result.orderId} confirm ho gaya (Total: Rs. {result.total}). Aap ka lucky draw token Qurandazi
              scheme mein enroll ho chuka hai.
            </p>
            {result.token && (
              <div className="inline-block bg-[#eff4ff] border border-[#c2c6d4] px-6 py-3 rounded-lg font-mono font-bold text-[#0056b3] text-lg tracking-widest mt-6">
                {result.token}
              </div>
            )}
            <div className="pt-6">
              <Link href="/my-orders" className="text-sm font-semibold text-[#0056b3] hover:underline">
                View My Orders &amp; Issued Tokens →
              </Link>
            </div>
          </div>
        ) : loading || loggedIn === null ? (
          <div className="mt-10 bg-white rounded-2xl h-40 animate-pulse border border-slate-200" />
        ) : items.length === 0 ? (
          <div className="mt-10 bg-white rounded-2xl border border-slate-200 p-12 text-center brand-shadow">
            <p className="text-[#334155] mb-4">Aap ka cart khali hai.</p>
            <Link href="/#products" className="inline-block px-5 py-2.5 bg-[#0056b3] hover:bg-[#003f87] text-white rounded-lg text-sm font-semibold">
              Browse Products
            </Link>
          </div>
        ) : (
          <div className="mt-10 grid grid-cols-1 lg:grid-cols-3 gap-8">
            <div className="lg:col-span-2">
              <div className="bg-white rounded-2xl border border-slate-200 brand-shadow divide-y divide-slate-100">
                {items.map(({ product, quantity, available, lineTotal }) => (
                  <div key={product.id} className="p-5 flex items-center justify-between gap-4">
                    <div className="min-w-0">
                      <h3 className="font-semibold text-[#0d1c2f] truncate">{product.name}</h3>
                      <p className="text-xs text-[#334155] mt-1">
                        {available ? `${quantity} × Rs. ${product.price}` : "Out of stock"}
                      </p>
                    </div>
                    <span className="font-bold text-[#0d1c2f] shrink-0">{available ? `Rs. ${lineTotal}` : "-"}</span>
                  </div>
                ))}
              </div>
              <Link href="/cart" className="inline-block mt-4 text-sm font-semibold text-[#0056b3] hover:underline">
                ← Edit cart
              </Link>
            </div>

            <div className="bg-white rounded-2xl border border-slate-200 brand-shadow p-6 h-fit">
              <h3 className="text-lg font-semibold text-[#0d1c2f] mb-5">Order Summary</h3>
              <div className="flex justify-between text-sm text-[#334155]">
                <span>Items ({totalQty})</span>
                <span>Rs. {total}</span>
              </div>
              <div className="border-t border-slate-200 mt-4 pt-4 flex justify-between items-baseline">
                <span className="font-semibold text-[#0d1c2f]">Total</span>
                <span className="text-2xl font-bold text-[#0d1c2f]">Rs. {total}</span>
              </div>

              {(error || loadError) && (
                <div className="mt-4 bg-red-50 border border-red-200 text-red-700 text-xs p-3 rounded-lg">
                  {error || loadError}{" "}
                  {(error || "").includes("login") && (
                    <Link href="/login?next=/checkout" className="font-semibold underline">Login</Link>
                  )}
                </div>
              )}
              {hasUnavailable && (
                <div className="mt-4 bg-amber-50 border border-amber-200 text-amber-800 text-xs p-3 rounded-lg">
                  Cart mein out-of-stock item hai. <Link href="/cart" className="font-semibold underline">Cart</Link> se hata dein.
                </div>
              )}
              {!loggedIn && (
                <div className="mt-4 bg-[#eff4ff] border border-[#c2c6d4] text-[#334155] text-xs p-3 rounded-lg">
                  Order ke liye login zaroori hai. Login ke baad cart mehfooz rehta hai, wapas Cart par aa jayein.
                </div>
              )}

              <button
                type="button"
                onClick={handlePlaceOrder}
                disabled={placing || hasUnavailable || orderLines.length === 0}
                className="w-full mt-6 bg-[#0056b3] hover:bg-[#003f87] text-white font-semibold py-3 rounded-lg transition-colors disabled:opacity-50 text-sm"
              >
                {placing ? "Processing Order..." : loggedIn ? "Confirm Order & Generate Token" : "Login to Place Order"}
              </button>

              <div className="mt-5 pt-5 border-t border-slate-100 space-y-2.5 text-xs text-[#334155]">
                <div className="flex items-center gap-2">
                  <svg className="w-4 h-4 text-[#0056b3]" fill="none" stroke="currentColor" viewBox="0 0 24 24" strokeWidth="2">
                    <path strokeLinecap="round" strokeLinejoin="round" d="M12 15v2m-6 4h12a2 2 0 002-2v-6a2 2 0 00-2-2H6a2 2 0 00-2 2v6a2 2 0 002 2zm10-10V7a4 4 0 00-8 0v4h8z" />
                  </svg>
                  Secure Transaction (SSL)
                </div>
                <div className="flex items-center gap-2">
                  <svg className="w-4 h-4 text-[#0056b3]" fill="none" stroke="currentColor" viewBox="0 0 24 24" strokeWidth="2">
                    <path strokeLinecap="round" strokeLinejoin="round" d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z" />
                  </svg>
                  The whole cart is 1 order with 1 lucky-draw token
                </div>
              </div>
            </div>
          </div>
        )}
      </main>

      <Footer />
    </div>
  );
}