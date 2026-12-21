// src/app/cart/page.js
"use client";
import Link from "next/link";
import Navbar from "@/components/Navbar";
import Footer from "@/components/Footer";
import useCartItems from "@/lib/useCartItems";
import { setQuantity, removeFromCart } from "@/lib/cart";

export default function CartPage() {
  const { loading, error, items, total, hasUnavailable } = useCartItems();
  const canCheckout = items.some((i) => i.available);

  return (
    <div className="min-h-screen bg-[#f8f9ff] flex flex-col font-sans">
      <Navbar />

      <main className="flex-grow max-w-[1280px] mx-auto w-full px-6 py-12">
        <h1 className="text-3xl font-bold text-[#0d1c2f] tracking-tight">Your Cart</h1>
        <p className="text-sm text-[#334155] mt-1">Quantity badlein ya items hata dein, phir checkout karein.</p>

        {loading ? (
          <div className="mt-10 bg-white rounded-2xl h-40 animate-pulse border border-slate-200" />
        ) : error && items.length > 0 ? (
          <div className="mt-10 bg-white rounded-2xl border border-slate-200 p-8 text-center text-[#334155]">{error}</div>
        ) : items.length === 0 ? (
          <div className="mt-10 bg-white rounded-2xl border border-slate-200 p-12 text-center brand-shadow">
            <p className="text-[#334155] mb-4">Aap ka cart khali hai.</p>
            <Link href="/#products" className="inline-block px-5 py-2.5 bg-[#0056b3] hover:bg-[#003f87] text-white rounded-lg text-sm font-semibold">
              Browse Products
            </Link>
          </div>
        ) : (
          <div className="mt-10 grid grid-cols-1 lg:grid-cols-3 gap-8">
            <div className="lg:col-span-2 bg-white rounded-2xl border border-slate-200 brand-shadow divide-y divide-slate-100">
              {items.map(({ product, quantity, available, lineTotal, stock }) => (
                <div key={product.id} className="p-5 flex items-center justify-between gap-4">
                  <div className="min-w-0">
                    <h3 className="font-semibold text-[#0d1c2f] truncate">{product.name}</h3>
                    <p className="text-xs text-[#334155] mt-1">
                      {available ? `Rs. ${product.price} each` : "Out of stock"}
                    </p>
                    <button
                      onClick={() => removeFromCart(product.id)}
                      className="text-xs text-red-600 hover:underline mt-2"
                    >
                      Remove
                    </button>
                  </div>

                  <div className="flex items-center gap-4 shrink-0">
                    <div className="flex items-center border border-slate-200 rounded-lg">
                      <button
                        onClick={() => setQuantity(product.id, quantity - 1)}
                        className="px-3 py-1.5 text-[#0d1c2f] hover:bg-slate-50"
                        aria-label="Decrease quantity"
                      >
                        -
                      </button>
                      <span className="px-3 text-sm font-semibold text-[#0d1c2f]">{quantity}</span>
                      <button
                        onClick={() => setQuantity(product.id, quantity + 1)}
                        disabled={stock !== null && quantity >= stock}
                        className="px-3 py-1.5 text-[#0d1c2f] hover:bg-slate-50 disabled:opacity-40"
                        aria-label="Increase quantity"
                      >
                        +
                      </button>
                    </div>
                    <span className="font-bold text-[#0d1c2f] w-24 text-right">
                      {available ? `Rs. ${lineTotal}` : "-"}
                    </span>
                  </div>
                </div>
              ))}
            </div>

            <aside className="bg-white rounded-2xl border border-slate-200 brand-shadow p-6 h-fit">
              <h2 className="font-bold text-[#0d1c2f]">Order Summary</h2>
              <div className="flex justify-between mt-4 text-sm text-[#334155]">
                <span>Total</span>
                <span className="font-bold text-[#0d1c2f] text-lg">Rs. {total}</span>
              </div>
              {hasUnavailable && (
                <p className="text-xs text-amber-700 mt-3">
                  Out of stock items order mein shamil nahi honge.
                </p>
              )}
              <p className="text-xs text-[#334155] mt-3">Ek cart = 1 order = 1 lucky draw token.</p>
              {canCheckout ? (
                <Link
                  href="/checkout"
                  className="block text-center mt-5 px-5 py-3 bg-[#0056b3] hover:bg-[#003f87] text-white rounded-lg text-sm font-semibold"
                >
                  Proceed to Checkout
                </Link>
              ) : (
                <span className="block text-center mt-5 px-5 py-3 bg-slate-200 text-slate-500 rounded-lg text-sm font-semibold">
                  Checkout available nahi
                </span>
              )}
              <Link href="/#products" className="block text-center mt-3 text-sm font-semibold text-[#0056b3] hover:underline">
                Continue Shopping
              </Link>
            </aside>
          </div>
        )}
      </main>

      <Footer />
    </div>
  );
}