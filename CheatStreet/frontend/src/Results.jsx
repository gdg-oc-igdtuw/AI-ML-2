// What you see after the game: the verdict, the evidence and the high scores.

import { useEffect, useState } from "react";
import { getLeaderboard, getReport, rupees } from "./api.js";

const ENDINGS = {
  caught: "Caught. Your profit was taken away.",
  walked_away: "You walked away.",
  time_up: "Time is up, and nobody accused you.",
};

export function Verdict({ game, onAgain }) {
  const innocent = game.checks.filter((check) => check.accused && check.accused !== "YOU");
  return (
    <section className={`card verdict ${game.status}`}>
      <h2>{ENDINGS[game.status]}</h2>
      <p className="score">Score: {rupees(game.score)}</p>
      <p>
        You had made {rupees(game.profit)} by trading, compared with just holding your shares.
        {innocent.length > 0 &&
          ` The AI also accused ${innocent.length === 1 ? "an innocent trader" : `innocent traders ${innocent.length} times`}: ${[
            ...new Set(innocent.map((check) => `${check.accused}, really ${game.who_was_who[check.accused]}`)),
          ].join("; ")}.`}
      </p>
      <button className="primary" onClick={onAgain}>
        Play again
      </button>
    </section>
  );
}

export function CaseFile({ game }) {
  const [report, setReport] = useState(null);
  const [error, setError] = useState("");
  useEffect(() => {
    getReport(game.id).then(setReport, (problem) => setError(problem.message));
  }, [game.id]);
  return (
    <section className="card">
      <h2>Your case file</h2>
      {error && <p className="error">{error}</p>}
      {report && (
        <>
          <h3>What stood out</h3>
          {!report.evidence.length && <p className="muted">Nothing unusual.</p>}
          <ul>
            {report.evidence.map((fact) => (
              <li key={fact.feature}>
                {fact.meaning}: <b>{fact.value}</b> <span className="muted">(typical: {fact.typical})</span>
              </li>
            ))}
          </ul>
          <h3>Your biggest actions</h3>
          <ol className="trades">
            {report.events.map((event) => (
              <li key={event.seq}>
                step {event.step}: {event.text} <span className="muted">[event {event.seq}]</span>
              </li>
            ))}
          </ol>
          <h3>Patterns to compare with</h3>
          {report.cards.map((card) => (
            <details key={card.id}>
              <summary>
                {card.title} <span className="muted">[{card.id}]</span>
              </summary>
              <p className="cardtext">{card.text}</p>
            </details>
          ))}
          <p className="muted">This is a summary of evidence, not a verdict. Similar behaviour can be honest.</p>
        </>
      )}
    </section>
  );
}

export function Leaderboard({ detectors = [] }) {
  const [rows, setRows] = useState([]);
  const [detector, setDetector] = useState("");
  useEffect(() => {
    getLeaderboard(detector).then(setRows, () => setRows([]));
  }, [detector]);
  return (
    <section className="card">
      <h2>High scores</h2>
      <div className="row">
        <label>
          Detector{" "}
          <select value={detector} onChange={(e) => setDetector(e.target.value)}>
            <option value="">All</option>
            {detectors.map((one) => (
              <option key={one.name} value={one.name}>
                {one.name}
              </option>
            ))}
          </select>
        </label>
      </div>
      {!rows.length && <p className="muted">No finished games yet.</p>}
      {rows.length > 0 && (
        <table>
          <thead>
            <tr>
              <th>Player</th>
              <th>Score</th>
              <th>Ending</th>
              <th>Detector</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row, i) => (
              <tr key={i}>
                <td>{row.player_name}</td>
                <td>{rupees(row.score)}</td>
                <td>{row.status.replace("_", " ")}</td>
                <td>{row.detector}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}
