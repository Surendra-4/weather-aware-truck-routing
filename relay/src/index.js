/**
 * A small authenticated relay for Open-Meteo.
 *
 * Django sends the relay key in X-Relay-Key and the worker forwards only the
 * forecast request.
 */
export default {
  async fetch(request, env) {
    const incoming = new URL(request.url);

    if (incoming.pathname === "/health" && request.method === "GET") {
      return new Response("ok", { status: 200 });
    }

    if (
      incoming.pathname !== "/v1/forecast" ||
      (request.method !== "GET" && request.method !== "POST")
    ) {
      return new Response("Not found", { status: 404 });
    }

    const relayKey = request.headers.get("X-Relay-Key");
    if (!env.RELAY_KEY || relayKey !== env.RELAY_KEY) {
      return new Response("Forbidden", { status: 403 });
    }

    const upstreamUrl = new URL("https://api.open-meteo.com/v1/forecast");
    upstreamUrl.search = incoming.search;
    const headers = new Headers();
    const contentType = request.headers.get("Content-Type");
    if (contentType) {
      headers.set("Content-Type", contentType);
    }

    return fetch(upstreamUrl, {
      method: request.method,
      headers,
      body: request.method === "POST" ? request.body : undefined,
    });
  },
};
