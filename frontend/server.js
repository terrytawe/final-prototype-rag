import express from "express";
import session from "express-session";
import * as oidc from "openid-client";
import { randomBytes } from "node:crypto";
import { fileURLToPath } from "node:url";

const port = Number(process.env.WEB_PORT);
const backendUrl = process.env.BACKEND_URL;
const keycloakUrl = process.env.KEYCLOAK_URL;
const keycloakRealm = process.env.KEYCLOAK_REALM;
const clientId = process.env.KEYCLOAK_CLIENT_ID;
if (!Number.isInteger(port) || port <= 0 || !backendUrl) {
  console.error("WEB_PORT and BACKEND_URL must be set in the repository's .env");
  process.exit(1);
}
if (!keycloakUrl || !keycloakRealm || !clientId) {
  console.error("KEYCLOAK_URL, KEYCLOAK_REALM and KEYCLOAK_CLIENT_ID must be set in the repository's .env");
  process.exit(1);
}

const issuer = new URL(`${keycloakUrl.replace(/\/$/, "")}/realms/${encodeURIComponent(keycloakRealm)}`);
const appUrl = `http://localhost:${port}`;
const redirectUri = `${appUrl}/auth/callback`;

// Sessions live in memory and end on restart anyway, so a per-process secret
// costs nothing. A platform can still supply a fixed one through the environment.
const sessionSecret = process.env.SESSION_SECRET ?? randomBytes(32).toString("hex");

// Generation can be slow; past this the user gets a clear timeout instead of a hang.
const backendTimeoutMs = 120_000;
const healthTimeoutMs = 5_000;

// Refresh a little early so a token cannot expire between this check and the backend's.
const refreshMarginSeconds = 30;

const app = express();

app.use(express.json({ limit: "100kb" }));
app.use(
  session({
    name: "session",
    secret: sessionSecret,
    resave: false,
    saveUninitialized: false,
    // Lax, not strict: the cookie must come back on the redirect from Keycloak
    // so the callback can find the PKCE verifier and state. No secure flag: plain HTTP.
    cookie: { httpOnly: true, sameSite: "lax" },
  }),
);
app.use(express.static(fileURLToPath(new URL("./public", import.meta.url))));

let discovered = null;

/** Return the realm's OpenID configuration, discovering it on first use. */
function oidcConfig() {
  discovered ??= oidc
    .discovery(issuer, clientId, undefined, oidc.None(), {
      // openid-client refuses plain HTTP by default; the local Keycloak serves only HTTP.
      execute: issuer.protocol === "http:" ? [oidc.allowInsecureRequests] : [],
    })
    .catch((error) => {
      // Forget the failure so the next request tries again once Keycloak is up.
      discovered = null;
      throw error;
    });
  return discovered;
}

function storeTokens(target, tokens) {
  target.accessToken = tokens.access_token;
  target.expiresAt = Date.now() / 1000 + (tokens.expiresIn() ?? 0);
  if (tokens.refresh_token) target.refreshToken = tokens.refresh_token;
  if (tokens.id_token) target.idToken = tokens.id_token;
}

/** Return a current access token for the session, refreshing it if needed; null if signed out. */
async function accessToken(req) {
  const tokens = req.session.tokens;
  if (!tokens) return null;
  if (tokens.expiresAt - refreshMarginSeconds > Date.now() / 1000) return tokens.accessToken;
  if (!tokens.refreshToken) return null;
  try {
    const config = await oidcConfig();
    storeTokens(tokens, await oidc.refreshTokenGrant(config, tokens.refreshToken));
    return tokens.accessToken;
  } catch (error) {
    // A rejected refresh token means the Keycloak session has ended: sign out here too.
    if (error instanceof oidc.ResponseBodyError) {
      delete req.session.tokens;
      return null;
    }
    throw error;
  }
}

function requireUser(req, res, next) {
  if (!req.session.tokens) {
    return res.status(401).json({ detail: "not signed in" });
  }
  next();
}

async function backendReady() {
  try {
    const response = await fetch(`${backendUrl}/health`, {
      signal: AbortSignal.timeout(healthTimeoutMs),
    });
    if (!response.ok) return false;
    const body = await response.json();
    return body.ready === true;
  } catch {
    return false;
  }
}

async function forward(req, res, path, init) {
  let token;
  try {
    token = await accessToken(req);
  } catch {
    return res.status(503).json({ detail: "the sign-in service could not be reached" });
  }
  if (!token) {
    return res.status(401).json({ detail: "your session has ended; sign in again" });
  }

  let response;
  try {
    response = await fetch(`${backendUrl}${path}`, {
      ...init,
      headers: { ...init.headers, Authorization: `Bearer ${token}` },
      signal: AbortSignal.timeout(backendTimeoutMs),
    });
  } catch (error) {
    const timedOut = error.name === "TimeoutError";
    return res.status(timedOut ? 504 : 502).json({
      detail: timedOut ? "the backend took too long to answer" : "the backend could not be reached",
    });
  }

  // Status and body pass through as-is so the screen can tell 403 from 503.
  const body = await response.text();
  res
    .status(response.status)
    .type(response.headers.get("content-type") ?? "application/json")
    .send(body);
}

app.get("/auth/login", async (req, res) => {
  let config;
  try {
    config = await oidcConfig();
  } catch {
    return res.redirect("/?sign-in=unavailable");
  }
  const verifier = oidc.randomPKCECodeVerifier();
  const state = oidc.randomState();
  req.session.login = { verifier, state };
  const url = oidc.buildAuthorizationUrl(config, {
    redirect_uri: redirectUri,
    scope: "openid",
    code_challenge: await oidc.calculatePKCECodeChallenge(verifier),
    code_challenge_method: "S256",
    state,
  });
  res.redirect(url.href);
});

app.get("/auth/callback", async (req, res, next) => {
  const login = req.session.login;
  delete req.session.login;
  if (!login) return res.redirect("/?sign-in=failed");

  let tokens;
  try {
    const config = await oidcConfig();
    tokens = await oidc.authorizationCodeGrant(config, new URL(req.originalUrl, appUrl), {
      pkceCodeVerifier: login.verifier,
      expectedState: login.state,
    });
  } catch (error) {
    console.error(`sign-in failed: ${error.message}`);
    return res.redirect("/?sign-in=failed");
  }

  const claims = tokens.claims();
  // New session id on sign-in, so an id issued before sign-in cannot be reused.
  req.session.regenerate((error) => {
    if (error) return next(error);
    req.session.user = claims?.preferred_username ?? claims?.sub;
    req.session.tokens = {};
    storeTokens(req.session.tokens, tokens);
    res.redirect("/");
  });
});

// Readiness only. The backend's per-dependency detail stays on port 8000.
app.get("/api/health", async (req, res) => {
  const ready = await backendReady();
  res.set("Cache-Control", "no-store").status(ready ? 200 : 503).json({ ready });
});

app.post("/api/sign-out", async (req, res, next) => {
  const idToken = req.session.tokens?.idToken;
  let logoutUrl = "/";
  try {
    const config = await oidcConfig();
    const parameters = { client_id: clientId, post_logout_redirect_uri: appUrl };
    if (idToken) parameters.id_token_hint = idToken;
    logoutUrl = oidc.buildEndSessionUrl(config, parameters).href;
  } catch {
    // Keycloak is unreachable: end the local session anyway.
  }
  req.session.destroy((error) => {
    if (error) return next(error);
    res.clearCookie("session").json({ redirect: logoutUrl });
  });
});

app.get("/api/session", requireUser, (req, res) => {
  res.json({ user: req.session.user });
});

app.post("/api/ask", requireUser, async (req, res) => {
  const question = String(req.body?.question ?? "").trim();
  if (!question) {
    return res.status(400).json({ detail: "enter a question" });
  }

  await forward(req, res, "/ask", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question }),
  });
});

// Admin calls pass through unchanged, uploads included; the backend makes every permission decision.
app.use(
  "/api/admin",
  requireUser,
  express.raw({ type: "multipart/form-data", limit: "25mb" }),
  async (req, res) => {
    const init = { method: req.method, headers: {} };
    if (Buffer.isBuffer(req.body)) {
      init.headers["Content-Type"] = req.get("content-type");
      init.body = req.body;
    } else if (req.body && Object.keys(req.body).length > 0) {
      init.headers["Content-Type"] = "application/json";
      init.body = JSON.stringify(req.body);
    }
    await forward(req, res, `/admin${req.url}`, init);
  },
);

app.use((error, req, res, next) => {
  const status = error.status ?? 500;
  if (status >= 500) console.error(error);
  res.status(status).json({ detail: status >= 500 ? "web server error" : "bad request" });
});

app.listen(port, async () => {
  console.log(`web server on ${appUrl}`);
  const ready = await backendReady();
  console.log(
    ready
      ? `backend ready at ${backendUrl}`
      : `backend not ready at ${backendUrl}, questions will be refused until it is`,
  );
});
