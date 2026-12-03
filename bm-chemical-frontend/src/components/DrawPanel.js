// src/components/DrawPanel.js
"use client";
import { useState, useEffect, useCallback } from "react";

const API = "https://bm-chemical-backend.vercel.app";

// Backend call helper: token lagata hai aur errors ko saaf message mein badalta hai
async function call(path, options = {}) {
  const token = typeof window !== "undefined" ? localStorage.getItem("token") : null;
  try {
    const res = await fetch(`${API}${path}`, {
      ...options,
      headers: {
        ...(options.body ? { "Content-Type": "application/json" } : {}),
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
    });
    let data = null;
    try {
      data = await res.json();
    } catch (e) {}
    if (res.status === 401) {
      return { ok: false, error: "Session expire ho gaya (token 30 minute ka hota hai). Dobara login karein." };
    }
    if (res.status === 403) {
      return { ok: false, error: "Admin access required." };
    }
    if (!res.ok) {
      const detail = data && typeof data.detail === "string" ? data.detail : `Error ${res.status}`;
      return { ok: false, error: detail };
    }
    return { ok: true, data };
  } catch (e) {
    return { ok: false, error: "Server se connect nahi ho saka. Dobara try karein." };
  }
}

const STATUS_LABEL = {
  PENDING_ADMIN_APPROVAL: { text: "Approval pending", cls: "bg-amber-50 text-amber-700 border border-amber-200" },
  WINNER_ANNOUNCED: { text: "Winner announced", cls: "bg-emerald-50 text-emerald-700 border border-emerald-200" },
  DRAW_REJECTED_BY_ADMIN: { text: "Rejected", cls: "bg-red-50 text-red-700 border border-red-200" },
};

function ownerText(owner) {
  if (!owner) return "-";
  if (owner.type === "PHYSICAL") return `${owner.name || "-"} · ${owner.phone || "-"}`;
  return `${owner.email || "-"}${owner.order_id ? ` (Order #${owner.order_id})` : ""}`;
}

export default function DrawPanel() {
  const [pool, setPool] = useState(null);
  const [draws, setDraws] = useState([]);
  const [count, setCount] = useState(20);
  const [codes, setCodes] = useState([]);
  const [busy, setBusy] = useState("");
  const [msg, setMsg] = useState(null);

  const pending = draws.find((d) => d.status === "PENDING_ADMIN_APPROVAL") || null;

  const load = useCallback(async () => {
    const [p, h] = await Promise.all([call("/qurandazi/pool"), call("/qurandazi/draws")]);
    if (p.ok) setPool(p.data);
    if (h.ok) setDraws(h.data.draws);
    if (!p.ok) setMsg({ type: "error", text: p.error });
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const generate = async () => {
    setBusy("generate");
    setMsg(null);
    const r = await call("/qurandazi/generate-tokens", {
      method: "POST",
      body: JSON.stringify({ count: Number(count) }),
    });
    if (r.ok) {
      setCodes(r.data.codes);
      setMsg({ type: "success", text: `${r.data.count} naye physical token codes ban gaye. Inhe packets par print karein.` });
      load();
    } else {
      setMsg({ type: "error", text: r.error });
    }
    setBusy("");
  };

  const startDraw = async () => {
    setBusy("start");
    setMsg(null);
    const r = await call("/qurandazi/start-draw", { method: "POST" });
    if (r.ok) {
      setMsg({ type: "success", text: "Candidate chun liya gaya. Ab Approve ya Reject karein." });
    } else {
      setMsg({ type: "error", text: r.error });
    }
    await load();
    setBusy("");
  };

  const decide = async (approve) => {
    if (!pending) return;
    if (!confirm(approve ? "Is token ko winner announce karna hai?" : "Is draw ko reject karna hai?")) return;
    setBusy("decide");
    setMsg(null);
    const r = await call("/qurandazi/admin-decision", {
      method: "POST",
      body: JSON.stringify({ draw_id: pending.id, approve }),
    });
    if (r.ok) {
      setMsg({ type: "success", text: approve ? "Winner announce ho gaya." : "Draw reject ho gaya. Token wapas pool mein hai." });
    } else {
      setMsg({ type: "error", text: r.error });
    }
    await load();
    setBusy("");
  };

  const copyCodes = async () => {
    try {
      await navigator.clipboard.writeText(codes.join("\n"));
      setMsg({ type: "success", text: "Codes copy ho gaye." });
    } catch (e) {
      setMsg({ type: "error", text: "Copy nahi ho saka, codes ko khud select karke copy karein." });
    }
  };

  const downloadCsv = () => {
    const blob = new Blob(["token_code\n" + codes.join("\n") + "\n"], { type: "text/csv" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "bm-physical-tokens.csv";
    a.click();
    URL.revokeObjectURL(url);
  };

  const card = "bg-white border border-slate-200 rounded-2xl brand-shadow p-6";

  return (
    <div className="space-y-6">
      {msg && (
        <div
          className={`text-sm p-3 rounded-lg border ${
            msg.type === "error"
              ? "bg-red-50 border-red-200 text-red-700"
              : "bg-emerald-50 border-emerald-200 text-emerald-700"
          }`}
        >
          {msg.text}
        </div>
      )}

      {/* Pool summary */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        {[
          ["Eligible tokens", pool?.eligible_total, "text-[#0056b3]"],
          ["Online (orders)", pool?.online_tokens, "text-[#0d1c2f]"],
          ["Market (claimed)", pool?.physical_tokens, "text-[#0d1c2f]"],
          ["Pichle winners", pool?.previous_winners, "text-emerald-600"],
        ].map(([label, value, color]) => (
          <div key={label} className={card}>
            <span className="text-[#334155] text-sm font-medium">{label}</span>
            <p className={`text-3xl font-bold mt-2 ${color}`}>{value ?? "-"}</p>
          </div>
        ))}
      </div>

      {/* Draw */}
      <div className={card}>
        <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
          <div>
            <h3 className="text-lg font-semibold text-[#0d1c2f]">Qurandazi Lucky Draw</h3>
            <p className="text-sm text-[#334155] mt-1">
              Random candidate chuna jata hai, aur winner sirf aap ki approval ke baad announce hota hai.
            </p>
          </div>
          <button
            onClick={startDraw}
            disabled={busy !== "" || !!pending}
            className="px-4 py-2.5 bg-[#0056b3] hover:bg-[#003f87] text-white rounded-lg text-sm font-semibold transition-colors disabled:opacity-50"
          >
            {busy === "start" ? "Draw chal raha hai..." : "Start Draw"}
          </button>
        </div>

        {pending ? (
          <div className="border border-amber-200 bg-amber-50 rounded-xl p-5">
            <p className="text-xs font-semibold uppercase tracking-wider text-amber-700">Draw #{pending.id} - approval pending</p>
            <p className="font-mono text-2xl font-bold text-[#0d1c2f] mt-2 tracking-widest">{pending.candidate_token}</p>
            <p className="text-sm text-[#334155] mt-2">
              <span className="font-semibold">{pending.owner?.type === "PHYSICAL" ? "Market token" : "Online order token"}</span>
              {" · "}
              {ownerText(pending.owner)}
            </p>
            <p className="text-xs text-[#334155] mt-1">{pending.pool_size} tokens mein se chuna gaya.</p>
            <div className="flex gap-3 mt-4">
              <button
                onClick={() => decide(true)}
                disabled={busy !== ""}
                className="px-4 py-2 bg-emerald-600 hover:bg-emerald-700 text-white rounded-lg text-sm font-semibold disabled:opacity-50"
              >
                Approve winner
              </button>
              <button
                onClick={() => decide(false)}
                disabled={busy !== ""}
                className="px-4 py-2 bg-white border border-red-200 text-red-700 hover:bg-red-50 rounded-lg text-sm font-semibold disabled:opacity-50"
              >
                Reject
              </button>
            </div>
          </div>
        ) : (
          <p className="text-sm text-slate-400">Koi draw approval ka intezar nahi kar raha.</p>
        )}
      </div>

      {/* Generate physical tokens */}
      <div className={card}>
        <h3 className="text-lg font-semibold text-[#0d1c2f]">Market Packet Tokens</h3>
        <p className="text-sm text-[#334155] mt-1">
          Naye token codes banayein (packets par print karne ke liye). Customer inhe Token Entry page par claim karta hai.
          Abhi claim hone ke intezar mein: <span className="font-semibold">{pool?.physical_unclaimed ?? "-"}</span>
        </p>
        <div className="flex flex-wrap items-center gap-3 mt-4">
          <input
            type="number"
            min={1}
            max={200}
            value={count}
            onChange={(e) => setCount(e.target.value)}
            className="w-28 bg-white border border-slate-200 rounded-lg p-2.5 text-sm"
          />
          <button
            onClick={generate}
            disabled={busy !== "" || !(Number(count) >= 1 && Number(count) <= 200)}
            className="px-4 py-2.5 bg-[#0056b3] hover:bg-[#003f87] text-white rounded-lg text-sm font-semibold disabled:opacity-50"
          >
            {busy === "generate" ? "Ban rahe hain..." : "Generate Codes"}
          </button>
          <span className="text-xs text-slate-400">Aik waqt mein 1 se 200 tak</span>
        </div>

        {codes.length > 0 && (
          <div className="mt-4">
            <textarea
              readOnly
              value={codes.join("\n")}
              rows={Math.min(codes.length, 8)}
              className="w-full font-mono text-sm bg-[#f8f9ff] border border-slate-200 rounded-lg p-3"
            />
            <div className="flex gap-3 mt-2">
              <button onClick={copyCodes} className="px-3 py-2 bg-white border border-slate-200 rounded-lg text-xs font-semibold text-[#334155] hover:bg-slate-50">
                Copy all
              </button>
              <button onClick={downloadCsv} className="px-3 py-2 bg-white border border-slate-200 rounded-lg text-xs font-semibold text-[#334155] hover:bg-slate-50">
                Download CSV
              </button>
            </div>
          </div>
        )}
      </div>

      {/* History */}
      <div className={card}>
        <h3 className="text-lg font-semibold text-[#0d1c2f] mb-4">Draw History</h3>
        {draws.length === 0 ? (
          <p className="text-sm text-slate-400">Abhi koi draw nahi hua.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="border-b border-slate-200 text-slate-500 text-xs uppercase">
                  <th className="pb-3">#</th>
                  <th className="pb-3">Token</th>
                  <th className="pb-3">Owner</th>
                  <th className="pb-3">Pool</th>
                  <th className="pb-3">Status</th>
                  <th className="pb-3">Decided by</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {draws.map((d) => {
                  const st = STATUS_LABEL[d.status] || { text: d.status, cls: "bg-slate-50 text-slate-700 border border-slate-200" };
                  return (
                    <tr key={d.id}>
                      <td className="py-3 font-mono text-[#0056b3]">{d.id}</td>
                      <td className="py-3 font-mono font-semibold">{d.candidate_token}</td>
                      <td className="py-3 text-[#334155]">{ownerText(d.owner)}</td>
                      <td className="py-3">{d.pool_size}</td>
                      <td className="py-3">
                        <span className={`px-2.5 py-1 rounded-full text-xs font-semibold ${st.cls}`}>{st.text}</span>
                      </td>
                      <td className="py-3 text-[#334155]">{d.decided_by || "-"}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}