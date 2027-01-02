// Every call to the backend, in one place.

const NO_BACKEND = "No answer from the backend. Is `python run.py api` running? Its terminal shows any error.";

async function call(path, body) {
  let reply;
  try {
    reply = await fetch(`/api${path}`, {
      method: body === undefined ? "GET" : "POST",
      headers: { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new Error(NO_BACKEND);
  }
  const data = await reply.json().catch(() => null);
  if (!reply.ok) {
    const detail = data?.detail;
    // Without a detail it came from the Vite proxy or from a crash, not from our own checks.
    const text = detail ? (typeof detail === "string" ? detail : detail[0].msg) : NO_BACKEND;
    throw Object.assign(new Error(text), { status: reply.status });
  }
  return data;
}

export const getInfo = () => call("/info");
export const getLeaderboard = (detector) =>
  call(detector ? `/leaderboard?detector=${encodeURIComponent(detector)}` : "/leaderboard");
export const newGame = (player_name, detector) => call("/games", { player_name, detector });
export const act = (id, action) => call(`/games/${id}/actions`, action);
export const advance = (id, steps) => call(`/games/${id}/advance`, { steps });
export const walkAway = (id) => call(`/games/${id}/walk-away`, {});
export const getReport = (id) => call(`/games/${id}/report`);

// Prices travel as whole paise. Only convert when showing them.
export const rupees = (paise, digits = 2) =>
  `${paise < 0 ? "-" : ""}₹${(Math.abs(paise) / 100).toLocaleString("en-IN", {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  })}`;
