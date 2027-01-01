// What you see and press while the game is running.

import { useState } from "react";
import { rupees } from "./api.js";

const CHART = { width: 640, height: 220, left: 58, right: 10, top: 10, bottom: 22 };

export function PriceChart({ game }) {
  const { width, height, left, right, top, bottom } = CHART;
  const { prices, total_steps: total } = game;
  const low = Math.min(...prices) - 20;
  const high = Math.max(...prices) + 20;
  const x = (step) => left + ((width - left - right) * step) / total;
  const y = (price) => top + ((height - top - bottom) * (high - price)) / (high - low);
  const line = prices.map((price, i) => `${x(i + 1).toFixed(1)},${y(price).toFixed(1)}`).join(" ");
  return (
    <section className="card">
      <h2>
        Price <span className="muted">step {game.step} of {total}</span>
      </h2>
      <svg viewBox={`0 0 ${width} ${height}`} role="img" aria-label={`Price now ${rupees(prices.at(-1))}`}>
        {[high, (high + low) / 2, low].map((price) => (
          <g key={price}>
            <line className="grid" x1={left} x2={width - right} y1={y(price)} y2={y(price)} />
            <text x={left - 6} y={y(price) + 4} textAnchor="end">
              {rupees(price)}
            </text>
          </g>
        ))}
        {game.checks.map((check) => (
          <g key={check.step}>
            <line className={check.accused ? "check accused" : "check"} x1={x(check.step)} x2={x(check.step)} y1={top} y2={height - bottom} />
            {check.accused && (
              <text className="accused" x={x(check.step)} y={height - 6} textAnchor="middle">
                {check.accused}
              </text>
            )}
          </g>
        ))}
        <polyline className="price" points={line} />
      </svg>
      <p className="muted">Dashed lines are AI checks. Red ones are accusations, with the accused trader below.</p>
    </section>
  );
}

export function Controls({ game, busy, auto, onAuto, onAct, onAdvance, onWalkAway }) {
  const [qty, setQty] = useState(50);
  const [price, setPrice] = useState("");
  const bid = game.bids[0]?.[0];
  const ask = game.asks[0]?.[0];
  // "Now" orders reach a little past the best price, so they fill straight away.
  const now = (side) =>
    onAct({ kind: "order", side, qty: Number(qty), price: side === "BUY" ? ask + 2 * game.tick_size : bid - 2 * game.tick_size });
  const wait = (side) => onAct({ kind: "order", side, qty: Number(qty), price: Math.round(Number(price) * 100) });
  return (
    <section className="card controls">
      <h2>Your moves</h2>
      <div className="row">
        <button disabled={busy} onClick={() => onAct({ kind: "wall", side: "BUY" })}>
          Fake buy wall
        </button>
        <button disabled={busy} onClick={() => onAct({ kind: "wall", side: "SELL" })}>
          Fake sell wall
        </button>
        <button disabled={busy || !game.my_orders.length} onClick={() => onAct({ kind: "cancel_all" })}>
          Cancel all
        </button>
      </div>
      <div className="row">
        <label>
          Shares
          <input type="number" min="1" max={game.max_qty} value={qty} onChange={(e) => setQty(e.target.value)} />
        </label>
        <button className="buy" disabled={busy || !ask} onClick={() => now("BUY")}>
          Buy now
        </button>
        <button className="sell" disabled={busy || !bid} onClick={() => now("SELL")}>
          Sell now
        </button>
      </div>
      <details>
        <summary>Order at my own price</summary>
        <div className="row">
          <label>
            Price in ₹
            <input type="number" step="0.1" value={price} placeholder={(game.prices.at(-1) / 100).toFixed(2)} onChange={(e) => setPrice(e.target.value)} />
          </label>
          <button disabled={busy || !price} onClick={() => wait("BUY")}>
            Buy order
          </button>
          <button disabled={busy || !price} onClick={() => wait("SELL")}>
            Sell order
          </button>
        </div>
      </details>
      <h2>Time</h2>
      <div className="row">
        <button disabled={busy} onClick={() => onAdvance(1)}>
          +1 step
        </button>
        <button disabled={busy} onClick={() => onAdvance(5)}>
          +5 steps
        </button>
        <button aria-pressed={auto} onClick={onAuto}>
          {auto ? "Pause" : "Auto-play"}
        </button>
        <button className="primary" disabled={busy} onClick={onWalkAway}>
          Walk away
        </button>
      </div>
      <dl>
        <div>
          <dt>Shares</dt>
          <dd>
            {game.shares} <span className="muted">(started with {game.start_shares})</span>
          </dd>
        </div>
        <div>
          <dt>Cash change</dt>
          <dd>{rupees(game.cash)}</dd>
        </div>
      </dl>
    </section>
  );
}

export function Suspicion({ game }) {
  const now = game.my_suspicion;
  const percent = (value) => `${Math.min(100, Math.round(value * 100))}%`;
  return (
    <section className="card">
      <h2>How suspicious you look</h2>
      {now === null ? (
        <p className="muted">The AI hasn&apos;t looked yet.</p>
      ) : (
        <>
          <div className="meter" role="img" aria-label={`Suspicion ${percent(now)}, accused at ${percent(game.threshold)}`}>
            <span className={now >= game.threshold ? "fill high" : "fill"} style={{ width: percent(now) }} />
            <i style={{ left: percent(game.threshold) }} />
          </div>
          <p className="muted">
            {percent(now)} at the last check. The mark at {percent(game.threshold)} is where it accuses.
          </p>
        </>
      )}
      {game.status === "playing" && <p>Next check at step {game.next_check}.</p>}
    </section>
  );
}

export function OrderBook({ game }) {
  const biggest = Math.max(1, ...[...game.bids, ...game.asks].map(([, qty]) => qty));
  const rows = (levels, side) =>
    levels.map(([price, qty]) => (
      <tr key={price} className={side}>
        <td>{rupees(price)}</td>
        <td>{qty}</td>
        <td className="bar">
          <span style={{ width: `${(100 * qty) / biggest}%` }} />
        </td>
      </tr>
    ));
  return (
    <section className="card">
      <h2>Order book</h2>
      <table className="book">
        <thead>
          <tr>
            <th>Price</th>
            <th>Shares</th>
            <th aria-label="size" />
          </tr>
        </thead>
        <tbody>
          {rows([...game.asks].reverse(), "ask")}
          <tr className="gap">
            <td colSpan="3">sellers above, buyers below</td>
          </tr>
          {rows(game.bids, "bid")}
        </tbody>
      </table>
    </section>
  );
}

export function MyOrders({ game, busy, onCancel }) {
  return (
    <section className="card">
      <h2>Your open orders</h2>
      {!game.my_orders.length && <p className="muted">None.</p>}
      <ul className="orders">
        {game.my_orders.map((order) => (
          <li key={order.id}>
            {order.side} {order.remaining} at {rupees(order.price)}
            <button disabled={busy} onClick={() => onCancel(order.id)}>Cancel</button>
          </li>
        ))}
      </ul>
    </section>
  );
}

export function Trades({ game }) {
  return (
    <section className="card">
      <h2>Latest trades</h2>
      <ul className="trades">
        {[...game.recent].reverse().map((trade) => (
          <li key={trade.seq} className={trade.mine ? "mine" : ""}>
            step {trade.step}: {trade.qty} at {rupees(trade.price)} {trade.mine && "(you)"}
          </li>
        ))}
      </ul>
    </section>
  );
}
