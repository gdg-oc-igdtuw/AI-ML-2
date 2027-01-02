// The whole app: a start screen, the game, and the result. Each screen's parts live
// in Market.jsx (while you play) and Results.jsx (after you play).

import { StrictMode, useCallback, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import * as api from "./api.js";
import { Controls, MyOrders, OrderBook, PriceChart, Suspicion, Trades } from "./Market.jsx";
import { CaseFile, Leaderboard, Verdict } from "./Results.jsx";
import "./styles.css";

const AUTO_PLAY_MS = 700;

function StartScreen({ info, onStart }) {
  const [name, setName] = useState("");
  const [detector, setDetector] = useState("");
  return (
    <div className="start">
      <section className="card">
        <h2>How to play</h2>
        <ol>
          <li>You own 500 shares of an invented company. Bots are trading it.</li>
          <li>
            Put up a <b>fake buy wall</b>: a huge order you don&apos;t want filled. Bots see the demand and the price
            creeps up.
          </li>
          <li>Sell some shares at the better price, then cancel the wall.</li>
          <li>Do the same with a fake sell wall to buy your shares back cheaper.</li>
          <li>
            Every 25 steps an AI looks at everyone&apos;s last 50 steps and may accuse one trader. If it picks you, your
            profit is gone.
          </li>
          <li>Walk away whenever you like. The AI gets one last look at you first.</li>
        </ol>
        <p className="muted">
          This trick is called spoofing and it is illegal on real markets. Here it is a way to learn how it gets caught.
        </p>
      </section>
      <form
        className="card"
        onSubmit={(event) => {
          event.preventDefault();
          onStart(name.trim() || "Anonymous", detector);
        }}
      >
        <h2>New game</h2>
        <label>
          Your name
          <input value={name} maxLength={40} placeholder="Anonymous" onChange={(e) => setName(e.target.value)} />
        </label>
        <label>
          Detector hunting you
          <select value={detector || info?.default_detector || ""} onChange={(e) => setDetector(e.target.value)}>
            {(info?.detectors ?? []).map((one) => (
              <option key={one.name} value={one.name}>
                {one.name} ({one.level})
              </option>
            ))}
          </select>
        </label>
        {info?.detectors.length === 1 && (
          <p className="muted">Only the hand-written rules are ready. Run python run.py train for the real AI.</p>
        )}
        <button className="primary" disabled={!info}>
          Start trading
        </button>
      </form>
      <Leaderboard detectors={info?.detectors} />
    </div>
  );
}

function App() {
  const [info, setInfo] = useState(null);
  const [game, setGame] = useState(null);
  const [error, setError] = useState("");
  const [auto, setAuto] = useState(false);
  const [busy, setBusy] = useState(false);

  // Runs one call to the backend and shows whatever comes back.
  const run = useCallback(async (job) => {
    setBusy(true);
    try {
      setGame(await job());
      setError("");
    } catch (problem) {
      setError(problem.message);
      setAuto(false);
      if (problem.status === 404) setGame(null); // the server forgot this game
    } finally {
      setBusy(false);
    }
  }, []);

  // Keep asking until the backend is up, in case the page was opened first.
  useEffect(() => {
    let timer;
    const ask = () =>
      api.getInfo().then(
        (answer) => {
          setInfo(answer);
          setError("");
        },
        (problem) => {
          setError(problem.message);
          timer = setTimeout(ask, 2000);
        },
      );
    ask();
    return () => clearTimeout(timer);
  }, []);

  const playing = game?.status === "playing";
  const id = game?.id;

  useEffect(() => {
    if (!auto || !playing || busy) return undefined;
    const timer = setTimeout(() => run(() => api.advance(id, 1)), AUTO_PLAY_MS);
    return () => clearTimeout(timer);
  }, [auto, playing, busy, id, game?.step, run]);

  return (
    <main>
      <header>
        <h1>CheatStreet</h1>
        <p>Can you cheat a stock market without the AI catching you?</p>
      </header>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      {!game && <StartScreen info={info} onStart={(name, detector) => run(() => api.newGame(name, detector))} />}
      {game && (
        <>
          {!playing && (
            <Verdict
              game={game}
              onAgain={() => {
                setGame(null);
                setAuto(false);
              }}
            />
          )}
          <div className="board">
            <div className="column">
              <PriceChart game={game} />
              {playing ? <Trades game={game} /> : <CaseFile game={game} />}
            </div>
            <div className="column">
              {playing && (
                <Controls
                  game={game}
                  busy={busy}
                  auto={auto}
                  onAuto={() => setAuto((on) => !on)}
                  onAct={(action) => run(() => api.act(id, action))}
                  onAdvance={(steps) => run(() => api.advance(id, steps))}
                  onWalkAway={() => run(() => api.walkAway(id))}
                />
              )}
              <Suspicion game={game} />
              {playing && <MyOrders game={game} busy={busy} onCancel={(order_id) => run(() => api.act(id, { kind: "cancel", order_id }))} />}
              <OrderBook game={game} />
              {!playing && <Leaderboard detectors={info?.detectors} />}
            </div>
          </div>
        </>
      )}
      <footer>Invented company, invented prices. A learning project, not trading advice.</footer>
    </main>
  );
}

createRoot(document.getElementById("root")).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
