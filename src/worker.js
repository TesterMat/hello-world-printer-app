// Pokój Studio — serwer (Cloudflare Worker).
// Serwuje stronę z ./public i pośredniczy w wywołaniach OpenAI, trzymając klucz API po stronie serwera.
//
// Sekrety / zmienne (ustawiane w Cloudflare, nigdy w kodzie):
//   OPENAI_API_KEY  – klucz API OpenAI (sekret)
//   ACCESS_CODES    – kody dostępu oddzielone przecinkami, np. "edyta-7Kq2,tester2-9xPz" (sekret)
//   MODEL           – model obrazów, domyślnie "gpt-image-1" (zwykła zmienna w wrangler.toml)

const MAX_IMAGES = 5;
const MAX_IMAGE_BYTES = 15 * 1024 * 1024;
const MAX_PROMPT = 4000;
const QUALITIES = new Set(["low", "medium", "high"]);
const SIZES = new Set(["auto", "1536x1024", "1024x1024", "1024x1536"]);
const FIDELITIES = new Set(["low", "high"]);

const json = (data, status = 200) =>
  new Response(JSON.stringify(data), {
    status,
    headers: { "content-type": "application/json; charset=utf-8", "cache-control": "no-store" },
  });

function safeEqual(a, b) {
  const ea = new TextEncoder().encode(a);
  const eb = new TextEncoder().encode(b);
  let diff = ea.length ^ eb.length;
  for (let i = 0; i < Math.max(ea.length, eb.length); i++) diff |= (ea[i] ?? 0) ^ (eb[i] ?? 0);
  return diff === 0;
}

function checkCode(request, env) {
  const code = (request.headers.get("X-Access-Code") || "").trim();
  if (!code) return false;
  const codes = (env.ACCESS_CODES || "").split(",").map((c) => c.trim()).filter(Boolean);
  let ok = false;
  for (const c of codes) if (safeEqual(code, c)) ok = true;
  return ok;
}

async function callOpenAI(env, { prompt, images, quality, size, fidelity }, withFidelity) {
  const fd = new FormData();
  fd.append("model", env.MODEL || "gpt-image-1");
  fd.append("prompt", prompt);
  images.forEach((img, i) => fd.append("image[]", img, `image${i + 1}.png`));
  fd.append("quality", quality);
  fd.append("size", size);
  if (withFidelity) fd.append("input_fidelity", fidelity);
  fd.append("n", "1");
  const r = await fetch("https://api.openai.com/v1/images/edits", {
    method: "POST",
    headers: { Authorization: `Bearer ${env.OPENAI_API_KEY}` },
    body: fd,
  });
  let j = null;
  try { j = await r.json(); } catch {}
  return { ok: r.ok, status: r.status, j };
}

async function handleEdit(request, env) {
  if (!env.OPENAI_API_KEY) return json({ error: "Serwer nie ma skonfigurowanego klucza OpenAI." }, 500);

  let form;
  try { form = await request.formData(); } catch { return json({ error: "Niepoprawne dane formularza." }, 400); }

  const prompt = String(form.get("prompt") || "").slice(0, MAX_PROMPT);
  const images = form.getAll("image[]").filter((f) => typeof f === "object" && f && "size" in f);
  const quality = QUALITIES.has(form.get("quality")) ? form.get("quality") : "medium";
  const size = SIZES.has(form.get("size")) ? form.get("size") : "auto";
  const fidelity = FIDELITIES.has(form.get("input_fidelity")) ? form.get("input_fidelity") : "high";

  if (!prompt.trim()) return json({ error: "Brak polecenia." }, 400);
  if (!images.length) return json({ error: "Brak zdjęcia pokoju." }, 400);
  if (images.length > MAX_IMAGES) return json({ error: `Maksymalnie ${MAX_IMAGES} obrazków naraz.` }, 400);
  if (images.some((f) => f.size > MAX_IMAGE_BYTES)) return json({ error: "Któryś obrazek jest za duży." }, 400);

  const args = { prompt, images, quality, size, fidelity };
  let res = await callOpenAI(env, args, true);
  // Nowsze/inne modele mogą nie znać input_fidelity — wtedy jeszcze raz bez niego.
  if (!res.ok && /input_fidelity/i.test(res.j?.error?.message || "")) res = await callOpenAI(env, args, false);

  if (!res.ok) {
    const msg = res.j?.error?.message || `HTTP ${res.status}`;
    console.log("OpenAI error", res.status, msg);
    if (res.status === 429) return json({ error: "Limit zapytań albo brak środków na koncie OpenAI. Spróbuj za chwilę." }, 429);
    if (res.status === 400 && /safety|moderation/i.test(msg)) return json({ error: "OpenAI odrzuciło to polecenie/obrazek. Spróbuj sformułować inaczej." }, 400);
    if (res.status === 400) return json({ error: "OpenAI nie przyjęło zapytania: " + msg }, 400);
    return json({ error: "Problem po stronie OpenAI. Spróbuj ponownie." }, 502);
  }

  const b64 = res.j?.data?.[0]?.b64_json;
  if (!b64) return json({ error: "OpenAI nie zwróciło obrazka." }, 502);
  return json({ b64 });
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);

    if (url.pathname.startsWith("/api/")) {
      if (!checkCode(request, env)) return json({ error: "Zły kod dostępu." }, 401);
      if (url.pathname === "/api/check" && request.method === "GET") return json({ ok: true });
      if (url.pathname === "/api/edit" && request.method === "POST") return handleEdit(request, env);
      return json({ error: "Nie znaleziono." }, 404);
    }

    // Wszystko inne: pliki statyczne z ./public
    return env.ASSETS.fetch(request);
  },
};
