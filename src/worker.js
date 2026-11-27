// Pokój Studio — serwer (Cloudflare Worker).
// Serwuje stronę (public/index.html wbudowany w skrypt) i pośredniczy w wywołaniach modelu obrazów, trzymając klucz API po stronie serwera.
//
// Sekrety (npx wrangler secret put …, nigdy w kodzie):
//   GEMINI_API_KEY  – klucz Google AI Studio (gdy PROVIDER = "gemini")
//   OPENAI_API_KEY  – klucz OpenAI (gdy PROVIDER = "openai")
//   ACCESS_CODES    – kody dostępu oddzielone przecinkami, np. "edyta-7Kq2,tester2-9xPz"
// Zmienne (wrangler.toml):
//   PROVIDER        – "gemini" (domyślnie) albo "openai"
//   GEMINI_MODEL    – np. "gemini-2.5-flash-image"
//   OPENAI_MODEL    – np. "gpt-image-1"

import INDEX_HTML from "../public/index.html";

const MAX_IMAGES = 5;
const MAX_IMAGE_BYTES = 10 * 1024 * 1024;
const MAX_TOTAL_BYTES = 14 * 1024 * 1024; // Gemini przyjmuje do ~20 MB w jednym zapytaniu (po base64)
const MAX_PROMPT = 4000;
const QUALITIES = new Set(["low", "medium", "high"]);
const SIZES = new Set(["auto", "1536x1024", "1024x1024", "1024x1536"]);
const FIDELITIES = new Set(["low", "high"]);
const GEMINI_RATIOS = new Set(["1:1", "2:3", "3:2", "3:4", "4:3", "4:5", "5:4", "9:16", "16:9", "21:9"]);
const GEMINI_ASPECT = { "1536x1024": "3:2", "1024x1024": "1:1", "1024x1536": "2:3" };

class UserError extends Error {
  constructor(message, status = 400) { super(message); this.status = status; }
}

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

const provider = (env) => (env.PROVIDER || "gemini").toLowerCase();

function toBase64(buf) {
  const bytes = new Uint8Array(buf);
  let bin = "";
  for (let i = 0; i < bytes.length; i += 0x8000) bin += String.fromCharCode.apply(null, bytes.subarray(i, i + 0x8000));
  return btoa(bin);
}

// ---------------- Gemini ("Nano Banana") ----------------
async function editWithGemini(env, { prompt, images, size, aspect }) {
  if (!env.GEMINI_API_KEY) throw new UserError("Serwer nie ma skonfigurowanego klucza Gemini.", 500);
  const model = env.GEMINI_MODEL || "gemini-2.5-flash-image";

  const parts = [{ text: prompt }];
  for (const img of images) {
    parts.push({ inline_data: { mime_type: img.type || "image/jpeg", data: toBase64(await img.arrayBuffer()) } });
  }
  const generationConfig = { responseModalities: ["TEXT", "IMAGE"] };
  const ratio = aspect || GEMINI_ASPECT[size];
  if (ratio) generationConfig.imageConfig = { aspectRatio: ratio };

  const key = env.GEMINI_API_KEY.trim();
  const base = `https://generativelanguage.googleapis.com/v1beta/models/${encodeURIComponent(model)}:generateContent`;
  // Klasyczne klucze (AIza…) idą w x-goog-api-key; nowsze „auth keys” (AQ.…) mogą wymagać Authorization: Bearer.
  const authModes = [
    { url: base, headers: { "x-goog-api-key": key } },
    { url: base, headers: { Authorization: `Bearer ${key}` } },
    { url: `${base}?key=${encodeURIComponent(key)}`, headers: {} },
  ];
  let mode = 0;
  const call = (cfg) =>
    fetch(authModes[mode].url, {
      method: "POST",
      headers: { "content-type": "application/json", ...authModes[mode].headers },
      body: JSON.stringify({ contents: [{ role: "user", parts }], generationConfig: cfg }),
    });

  let r = await call(generationConfig);
  while ((r.status === 401 || r.status === 403) && mode < authModes.length - 1) {
    mode++;
    r = await call(generationConfig);
  }
  if (mode) console.log("Gemini auth mode", mode, r.status);
  let j = null;
  try { j = await r.json(); } catch {}
  // Starsze modele mogą nie znać imageConfig — spróbuj bez niego.
  if (!r.ok && generationConfig.imageConfig && /imageConfig|aspect/i.test(j?.error?.message || "")) {
    r = await call({ responseModalities: ["TEXT", "IMAGE"] });
    try { j = await r.json(); } catch { j = null; }
  }

  if (!r.ok) {
    const msg = j?.error?.message || `HTTP ${r.status}`;
    console.log("Gemini error", r.status, msg);
    if (r.status === 402) throw new UserError("Skończyły się środki na generowanie — daj znać Mateuszowi, żeby doładował 😊", 402);
    if (r.status === 429) {
      if (/free_tier|limit: 0|billing|quota/i.test(msg)) throw new UserError("Konto Gemini nie ma aktywnych płatności dla modelu obrazów — trzeba doładować kredyty w Google AI Studio.", 429);
      throw new UserError("Za dużo zapytań naraz — spróbuj za minutę.", 429);
    }
    if (r.status === 400 || r.status === 404) throw new UserError("Gemini nie przyjęło zapytania: " + msg, 400);
    if (r.status === 403) throw new UserError("Klucz Gemini nie ma dostępu do tego modelu (sprawdź billing w AI Studio).", 500);
    throw new UserError(`Problem po stronie Google (${r.status}): ${msg}`.slice(0, 400), 502);
  }

  const cand = j?.candidates?.[0];
  const imgPart = (cand?.content?.parts || []).find((p) => p.inlineData?.data || p.inline_data?.data);
  if (imgPart) return (imgPart.inlineData || imgPart.inline_data).data;

  const text = (cand?.content?.parts || []).map((p) => p.text).filter(Boolean).join(" ").slice(0, 300);
  console.log("Gemini no image", cand?.finishReason, j?.promptFeedback, text);
  if (/SAFETY|PROHIBITED|BLOCK/i.test(cand?.finishReason || j?.promptFeedback?.blockReason || ""))
    throw new UserError("Gemini odrzuciło to polecenie/obrazek. Spróbuj sformułować inaczej.", 400);
  throw new UserError("Model nie zwrócił obrazka" + (text ? `: „${text}”` : ". Spróbuj sformułować polecenie konkretniej."), 502);
}

// ---------------- OpenAI (zapasowo) ----------------
async function editWithOpenAI(env, { prompt, images, quality, size, fidelity }) {
  if (!env.OPENAI_API_KEY) throw new UserError("Serwer nie ma skonfigurowanego klucza OpenAI.", 500);
  const send = async (withFidelity) => {
    const fd = new FormData();
    fd.append("model", env.OPENAI_MODEL || "gpt-image-1");
    fd.append("prompt", prompt);
    images.forEach((img, i) => fd.append("image[]", img, img.name || `image${i + 1}.jpg`));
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
  };
  let res = await send(true);
  if (!res.ok && /input_fidelity/i.test(res.j?.error?.message || "")) res = await send(false);
  if (!res.ok) {
    const msg = res.j?.error?.message || `HTTP ${res.status}`;
    console.log("OpenAI error", res.status, msg);
    if (res.status === 429) throw new UserError("Limit zapytań albo brak środków na koncie OpenAI. Spróbuj za chwilę.", 429);
    if (res.status === 400) throw new UserError("OpenAI nie przyjęło zapytania: " + msg, 400);
    throw new UserError("Problem po stronie OpenAI. Spróbuj ponownie.", 502);
  }
  const b64 = res.j?.data?.[0]?.b64_json;
  if (!b64) throw new UserError("OpenAI nie zwróciło obrazka.", 502);
  return b64;
}

// ---------------- Pobieranie zdjęcia produktu z linku sklepu ----------------
const BROWSER_HEADERS = {
  "user-agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36",
  "accept-language": "pl-PL,pl;q=0.9,en;q=0.8",
};

function findProductImage(html, pageUrl) {
  const decode = (u) => u.replace(/&amp;/g, "&").replace(/\\u002F/g, "/").replace(/\\\//g, "/").trim();
  const candidates = [];
  const meta = (prop) => {
    const re1 = new RegExp(`<meta[^>]+(?:property|name)=["']${prop}["'][^>]*content=["']([^"']+)["']`, "i");
    const re2 = new RegExp(`<meta[^>]+content=["']([^"']+)["'][^>]*(?:property|name)=["']${prop}["']`, "i");
    const m = html.match(re1) || html.match(re2);
    if (m) candidates.push(m[1]);
  };
  meta("og:image:secure_url");
  meta("og:image");
  meta("twitter:image");
  // JSON-LD (schema.org Product): "image": "..." albo ["..."]
  for (const block of html.matchAll(/<script[^>]+application\/ld\+json[^>]*>([\s\S]*?)<\/script>/gi)) {
    const m = block[1].match(/"image"\s*:\s*(?:\[\s*)?(?:\{[^}]*?"url"\s*:\s*)?"([^"]+)"/);
    if (m) candidates.push(m[1]);
  }
  const link = html.match(/<link[^>]+rel=["']image_src["'][^>]*href=["']([^"']+)["']/i);
  if (link) candidates.push(link[1]);
  for (const c of candidates) {
    try { return new URL(decode(c), pageUrl).toString(); } catch {}
  }
  return null;
}

async function handleProductImage(request) {
  let body;
  try { body = await request.json(); } catch { return json({ error: "Brak linku." }, 400); }
  let pageUrl;
  try { pageUrl = new URL(String(body?.url || "").trim()); } catch { return json({ error: "To nie wygląda na link." }, 400); }
  if (!/^https?:$/.test(pageUrl.protocol) || /^(localhost|127\.|10\.|192\.168\.|\[)/.test(pageUrl.hostname))
    return json({ error: "Nieobsługiwany link." }, 400);

  let imgUrl = null;
  const direct = /\.(jpe?g|png|webp|avif)(\?|$)/i.test(pageUrl.pathname);
  if (direct) imgUrl = pageUrl.toString();
  else {
    let r;
    try { r = await fetch(pageUrl.toString(), { headers: { ...BROWSER_HEADERS, accept: "text/html" }, redirect: "follow" }); }
    catch { return json({ error: "Nie udało się otworzyć strony sklepu." }, 502); }
    if (!r.ok) return json({ error: `Sklep nie wpuścił aplikacji (${r.status}). Zrób screenshot produktu i wklej go zamiast linku.` }, 502);
    const html = (await r.text()).slice(0, 3_000_000);
    imgUrl = findProductImage(html, r.url || pageUrl.toString());
    if (!imgUrl) return json({ error: "Nie znalazłam zdjęcia produktu na tej stronie. Zrób screenshot i wklej go." }, 404);
  }

  let ir;
  try { ir = await fetch(imgUrl, { headers: { ...BROWSER_HEADERS, accept: "image/avif,image/webp,image/png,image/jpeg,*/*" }, redirect: "follow" }); }
  catch { return json({ error: "Nie udało się pobrać zdjęcia produktu." }, 502); }
  const type = ir.headers.get("content-type") || "";
  if (!ir.ok || !type.startsWith("image/")) return json({ error: "Nie udało się pobrać zdjęcia produktu. Zrób screenshot i wklej go." }, 502);
  const buf = await ir.arrayBuffer();
  if (buf.byteLength > MAX_IMAGE_BYTES) return json({ error: "Zdjęcie produktu jest za duże." }, 400);
  return new Response(buf, { headers: { "content-type": type, "cache-control": "no-store" } });
}

async function handleEdit(request, env) {
  let form;
  try { form = await request.formData(); } catch { return json({ error: "Niepoprawne dane formularza." }, 400); }

  const prompt = String(form.get("prompt") || "").slice(0, MAX_PROMPT);
  const images = form.getAll("image[]").filter((f) => typeof f === "object" && f && "size" in f);
  const quality = QUALITIES.has(form.get("quality")) ? form.get("quality") : "medium";
  const size = SIZES.has(form.get("size")) ? form.get("size") : "auto";
  const fidelity = FIDELITIES.has(form.get("input_fidelity")) ? form.get("input_fidelity") : "high";
  const aspect = GEMINI_RATIOS.has(form.get("aspect")) ? form.get("aspect") : null;

  if (!prompt.trim()) return json({ error: "Brak polecenia." }, 400);
  if (!images.length) return json({ error: "Brak zdjęcia pokoju." }, 400);
  if (images.length > MAX_IMAGES) return json({ error: `Maksymalnie ${MAX_IMAGES} obrazków naraz.` }, 400);
  if (images.some((f) => f.size > MAX_IMAGE_BYTES)) return json({ error: "Któryś obrazek jest za duży." }, 400);
  if (images.reduce((s, f) => s + f.size, 0) > MAX_TOTAL_BYTES) return json({ error: "Obrazki razem są za duże — usuń któryś element." }, 400);

  try {
    const args = { prompt, images, quality, size, fidelity, aspect };
    const b64 = provider(env) === "openai" ? await editWithOpenAI(env, args) : await editWithGemini(env, args);
    return json({ b64 });
  } catch (e) {
    if (e instanceof UserError) return json({ error: e.message }, e.status);
    console.log("Unexpected", e?.stack || e);
    return json({ error: "Nieoczekiwany błąd serwera. Spróbuj ponownie." }, 500);
  }
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);

    if (url.pathname.startsWith("/api/")) {
      if (!checkCode(request, env)) return json({ error: "Zły kod dostępu." }, 401);
      if (url.pathname === "/api/check" && request.method === "GET") return json({ ok: true, provider: provider(env) });
      if (url.pathname === "/api/edit" && request.method === "POST") return handleEdit(request, env);
      if (url.pathname === "/api/product-image" && request.method === "POST") return handleProductImage(request);
      return json({ error: "Nie znaleziono." }, 404);
    }

    if (url.pathname === "/" || url.pathname === "/index.html") {
      return new Response(INDEX_HTML, {
        headers: { "content-type": "text/html; charset=utf-8", "cache-control": "no-cache" },
      });
    }
    return new Response("Nie znaleziono.", { status: 404 });
  },
};
