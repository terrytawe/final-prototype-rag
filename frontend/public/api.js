/** Fired on every 401, so any screen can tell that the session has ended. */
export const sessionEnded = "session-ended";

/** Call Express and return the status and parsed body; status 0 means unreachable. */
export async function request(path, options = {}) {
  const init = { method: options.method ?? "GET", headers: {} };
  if (options.form !== undefined) {
    init.body = options.form;
  } else if (options.body !== undefined) {
    init.headers["Content-Type"] = "application/json";
    init.body = JSON.stringify(options.body);
  }

  let response;
  try {
    response = await fetch(path, init);
  } catch {
    return { status: 0, body: null };
  }

  if (response.status === 401) window.dispatchEvent(new Event(sessionEnded));

  const text = await response.text();
  try {
    return { status: response.status, body: text ? JSON.parse(text) : null };
  } catch {
    return { status: response.status, body: null };
  }
}

export function detailOf(body) {
  return typeof body?.detail === "string" ? body.detail : null;
}
